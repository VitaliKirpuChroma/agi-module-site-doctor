"""One audit run: reads robots.txt and the sitemap, crawls the site, runs every page check, checks links, files and the certificate, then adds the site-wide findings."""

import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import urlsplit

from . import checks
from .crawler import Crawler
from .fetch import Fetched, Fetcher, HostGate, cert_days
from .linkcheck import check_urls, is_broken
from .page import Page
from .robots import Robots, parse_sitemap
from .settings import AuditSettings
from .urls import looks_like_page, normalize, origin, same_site, short, site_key

PRIVACY_WORDS = ("privacy", "datenschutz", "confidentialit", "privacidad", "privacit", "tietosuoja", "integritet",
                 "personvern", "privatliv", "gdpr", "rgpd", "cookie")
HEAVY = int(2.5 * 1024 * 1024)
MAX_RESOURCES = 300


@dataclass
class PageRow:
    url: str
    status: int
    depth: int
    ms: int
    bytes: int
    title: str = ""
    kind: str = "page"
    final: str = ""
    error: str = ""
    redirects: List[Tuple[str, int]] = field(default_factory=list)


@dataclass
class Outcome:
    url: str
    site: str
    pages: List[PageRow]
    findings: List[Tuple[str, str, str]]
    stats: Dict[str, object]
    checked_pages: int


class SiteAudit:
    def __init__(self, start: str, settings: AuditSettings, *, max_pages: Optional[int] = None, single: bool = False,
                 cert_check: Callable[[str, int], Tuple[Optional[int], str]] = cert_days,
                 cancelled: Callable[[], bool] = lambda: False,
                 progress: Callable[[float, Optional[float], str], None] = lambda d, t, m: None):
        self.start = start
        self.site = site_key(start)
        self.s = settings
        self.max_pages = 1 if single else max(1, max_pages or settings.max_pages)
        self.single = single
        self.cert_check = cert_check
        self.cancelled = cancelled
        self.progress = progress
        self.gate = HostGate(settings.delay)
        self.fetcher = Fetcher(settings.user_agent, settings.timeout, self.gate)
        self._lock = threading.Lock()
        self.rows: Dict[str, PageRow] = {}
        self.fetched: Dict[str, Fetched] = {}
        self.parsed: Set[str] = set()
        self.facts: Dict[str, dict] = {}
        self.findings: List[Tuple[str, str, str]] = []
        self.internal: Dict[str, List[str]] = defaultdict(list)
        self.external: Dict[str, Set[str]] = defaultdict(set)
        self.resources: Dict[str, Set[str]] = defaultdict(set)
        self.kinds: Dict[str, str] = {}
        self.home = ""
        self.crawler: Optional[Crawler] = None
        self.stats: Dict[str, object] = {}

    def add(self, rule: str, url: str, detail: str = "") -> None:
        with self._lock:
            self.findings.append((rule, url, detail))

    def run(self) -> Outcome:
        began = time.time()
        probe = self.fetcher.fetch(self.start, max_bytes=0)
        if probe.cert_error:
            self.add("sec.cert_invalid", self.start, probe.error)
            self.fetcher.verify = False
        elif probe.status == 0:
            raise ConnectionError(f"could not reach {self.start}: {probe.error}")
        self.home = probe.final_url or self.start
        robots = self._robots()
        sitemap: List[str] = [] if self.single else self._sitemaps(robots)
        blocked = not self.single and not robots.allowed(self.start)
        crawler = Crawler(self.fetcher, robots, self.site, max_pages=self.max_pages,
                          max_depth=0 if self.single else self.s.max_depth, on_page=self._on_page,
                          workers=self.s.workers, cancelled=self.cancelled,
                          progress=lambda d, t, m: self.progress(d, t, "crawled " + short(m, self.site)))
        self.crawler = crawler
        if not blocked:
            seeds = [(self.start, 0)] + [(u, 1) for u in sitemap[: max(0, self.max_pages // 2)]]
            crawler.run(seeds)
        if self.cancelled():
            self.stats["cancelled"] = True
        else:
            self.progress(crawler.done, None, "checking links and files")
            self._links()
            self._resources()
            if self.s.check_external and self.s.max_external > 0:
                self._externals()
            self._certificate()
            if not self.single:
                self._site(robots, sitemap)
        pages = [r for r in self.rows.values()]
        html = [r for r in pages if r.kind == "page"]
        self.stats.update({
            "pages": len(html), "fetched": len(pages), "skipped": crawler.skipped, "robots_blocked": len(crawler.blocked),
            "start_blocked": blocked, "external_links": len(self.external), "resources": len(self.resources),
            "seconds": round(time.time() - began, 1),
            "avg_ms": round(sum(r.ms for r in html) / len(html)) if html else 0,
            "html_bytes": sum(r.bytes for r in html), "robots": robots.found, "sitemap_urls": len(sitemap),
            "trackers": sorted({t for f in self.facts.values() for t in f.get("trackers", [])}),
            "third_parties": sorted({t for f in self.facts.values() for t in f.get("third_parties", [])}),
            "home": self.home or self.start,
        })
        return Outcome(self.start, self.site, pages, list(self.findings), self.stats, max(1, len(self.parsed)))

    def _robots(self) -> Robots:
        if self.single:
            return Robots(None, 0, self.s.user_agent)
        got = self.fetcher.fetch(origin(self.start) + "/robots.txt", max_bytes=512 * 1024)
        text = got.text() if got.ok else None
        robots = Robots(text, got.status if got.ok else (got.status or 0), self.s.user_agent)
        delay = robots.crawl_delay
        if delay:
            self.gate.set_delay((urlsplit(self.start).hostname or "").lower(), min(10.0, max(self.s.delay, delay)))
        self.stats["robots_status"] = got.status
        return robots

    def _sitemaps(self, robots: Robots) -> List[str]:
        todo = list(dict.fromkeys(robots.sitemaps or [origin(self.start) + "/sitemap.xml"]))
        urls: List[str] = []
        problems: List[str] = []
        found = False
        fetched = 0
        while todo and fetched < 6 and len(urls) < self.max_pages * 2:
            where = todo.pop(0)
            fetched += 1
            got = self.fetcher.fetch(where, max_bytes=10 << 20)
            if not got.ok:
                if robots.sitemaps:
                    problems.append(f"{short(where, self.site)} answers {got.where()}")
                continue
            locs, children, error = parse_sitemap(got.body)
            if error:
                problems.append(f"{short(where, self.site)}: {error}")
                continue
            found = True
            todo.extend(c for c in children if c not in todo)
            for loc in locs:
                url = normalize(loc)
                if url and same_site(url, self.site):
                    urls.append(url)
        self.stats["sitemap_found"] = found
        if not found:
            self.add("seo.sitemap_missing", self.start, "; ".join(problems[:2]))
        elif problems:
            self.add("seo.sitemap_problem", self.start, "; ".join(problems[:3]))
        return list(dict.fromkeys(urls))

    def _on_page(self, url: str, depth: int, got: Fetched) -> List[str]:
        final = got.final_url or url
        kind = "page" if got.ok and got.is_html else ("error" if got.broken else "file")
        row = PageRow(url, got.status, depth, int(got.elapsed * 1000), len(got.body), kind=kind, final=final,
                      error=got.error, redirects=list(got.redirects))
        with self._lock:
            self.fetched[url] = got
            self.rows[url] = row
            if kind != "page":
                return []
            if final in self.parsed or not same_site(final, self.site):
                row.kind = "redirect"
                return []
            self.parsed.add(final)
            if final != url and self.crawler is not None:
                self.crawler.mark(final)
        page = Page.build(got, self.site)
        found = checks.run(page)
        row.title = str(page.facts.get("title", ""))
        links: List[str] = []
        internal: List[str] = []
        for target, _ in page.anchors():
            if same_site(target, self.site):
                internal.append(target)
                if looks_like_page(target):
                    links.append(target)
            else:
                with self._lock:
                    self.external[target].add(page.url)
        with self._lock:
            for rule, detail in found:
                self.findings.append((rule, page.url, detail))
            self.facts[page.url] = dict(page.facts, html_bytes=len(got.body), resources=[u for _, u in page.resources()],
                                        privacy_link=_privacy_link(page))
            self.internal[page.url] = list(dict.fromkeys(internal))
            for target in internal:
                if not looks_like_page(target):
                    self.resources[target].add(page.url)
                    self.kinds.setdefault(target, "file")
            for kind_, target in page.resources():
                if same_site(target, self.site):
                    self.resources[target].add(page.url)
                    self.kinds.setdefault(target, kind_)
        return [] if page.facts.get("nofollow") else links

    def _links(self) -> None:
        if self.single:
            unknown = [t for targets in self.internal.values() for t in targets
                       if looks_like_page(t) and t not in self.fetched][:40]
            self.fetched.update(check_urls(self.fetcher, unknown, self.s.workers, self.cancelled))
        for page, targets in self.internal.items():
            broken, chains, hops = [], [], []
            for target in targets:
                got = self.fetched.get(target)
                if got is None:
                    continue
                if is_broken(got):
                    broken.append(f"{short(target, self.site)} ({got.where()})")
                elif len(got.redirects) >= 2:
                    chain = " -> ".join(str(s) for _, s in got.redirects)
                    chains.append(f"{short(target, self.site)} ({chain} -> {got.status})")
                elif len(got.redirects) == 1:
                    hops.append(f"{short(target, self.site)} -> {short(got.final_url, self.site)}")
            for rule, items in (("links.broken_internal", broken), ("links.redirect_chain", chains), ("links.redirect", hops)):
                if items:
                    self.add(rule, page, _sample(items))

    def _resources(self) -> None:
        todo = [u for u in self.resources if u not in self.fetched][:MAX_RESOURCES]
        got = check_urls(self.fetcher, todo, self.s.workers, self.cancelled)
        sizes: Dict[str, int] = {}
        uncached: List[str] = []
        static = 0
        for url, res in got.items():
            try:
                sizes[url] = int(res.header("content-length") or 0)
            except ValueError:
                sizes[url] = 0
            if res.ok and self.kinds.get(url) in ("script", "style", "image"):
                static += 1
                control = res.header("cache-control").lower()
                if not res.header("expires") and ("max-age" not in control or "max-age=0" in control.replace(" ", "")):
                    uncached.append(short(url, self.site))
        by_page: Dict[str, List[str]] = defaultdict(list)
        for url, res in got.items():
            if is_broken(res):
                for page in self.resources[url]:
                    by_page[page].append(f"{short(url, self.site)} ({res.where()})")
        for page, items in by_page.items():
            self.add("links.broken_resource", page, _sample(items))
        if uncached:
            self.add("perf.no_caching", self.home or self.start, f"{len(uncached)} of {static} files, like {uncached[0]}")
        for page, facts in self.facts.items():
            weight = int(facts.get("html_bytes", 0)) + sum(sizes.get(u, 0) for u in facts.get("resources", []))
            facts["weight"] = weight
            if weight > HEAVY:
                self.add("perf.page_weight", page, f"{weight / 1048576:.1f} MB")

    def _externals(self) -> None:
        ranked = sorted(self.external, key=lambda u: -len(self.external[u]))[: self.s.max_external]
        self.progress(len(self.parsed), None, f"checking {len(ranked)} links to other sites")
        checker = Fetcher(self.s.user_agent, min(self.s.timeout, 10.0), HostGate(max(self.s.delay, 1.0)))
        got = check_urls(checker, ranked, self.s.workers, self.cancelled)
        by_page: Dict[str, List[str]] = defaultdict(list)
        broken = 0
        for url, res in got.items():
            if is_broken(res):
                broken += 1
                for page in self.external[url]:
                    by_page[page].append(f"{url} ({res.where()})")
        for page, items in by_page.items():
            self.add("links.broken_external", page, _sample(items))
        self.stats["external_checked"] = len(got)
        self.stats["external_broken"] = broken

    def _certificate(self) -> None:
        parts = urlsplit(self.start)
        if parts.scheme != "https" or any(r == "sec.cert_invalid" for r, _, _ in self.findings):
            return
        days, error = self.cert_check(parts.hostname or "", parts.port or 443)
        self.stats["cert_days"] = days
        if error.startswith("certificate"):
            self.add("sec.cert_invalid", self.start, error)
        elif days is not None and days < 0:
            self.add("sec.cert_invalid", self.start, f"expired {-days} days ago")
        elif days is not None and days <= self.s.cert_warn_days:
            self.add("sec.cert_expiring", self.start, f"{days} days left")

    def _site(self, robots: Robots, sitemap: List[str]) -> None:
        home = self.home or self.start
        if not robots.found:
            self.add("seo.robots_missing", home, f"robots.txt answers {self.stats.get('robots_status') or 'nothing'}")
        elif robots.blocks_everyone(origin(self.start) + "/"):
            self.add("seo.robots_blocks_all", home, "Disallow: / for every crawler")
        titles: Dict[str, List[str]] = defaultdict(list)
        descriptions: Dict[str, List[str]] = defaultdict(list)
        in_sitemap = set(sitemap)
        for url, facts in self.facts.items():
            if facts.get("noindex"):
                self.add("seo.noindex", url, "it is in your sitemap" if url in in_sitemap else "")
                continue
            if facts.get("title"):
                titles[str(facts["title"]).strip().lower()].append(url)
            if facts.get("description"):
                descriptions[str(facts["description"]).strip().lower()].append(url)
        for rule, groups in (("seo.title_duplicate", titles), ("seo.description_duplicate", descriptions)):
            for urls in groups.values():
                if len(urls) > 1:
                    for url in urls:
                        others = [short(u, self.site) for u in urls if u != url]
                        self.add(rule, url, f"same as {_sample(others)}")
        home_facts = self.facts.get(home)
        if home_facts is not None:
            if not home_facts.get("json_ld"):
                self.add("seo.structured_data_missing", home, "")
            if not any(f.get("privacy_link") for f in self.facts.values()):
                self.add("privacy.policy_missing", home, "no link mentions privacy on the pages crawled")
        bad = []
        for url in sitemap:
            got = self.fetched.get(url)
            if got is None:
                continue
            if is_broken(got):
                bad.append(f"{short(url, self.site)} ({got.where()})")
            elif got.redirects:
                bad.append(f"{short(url, self.site)} (redirects)")
        if bad:
            self.add("seo.sitemap_problem", home, f"{len(bad)} URL{'s' if len(bad) != 1 else ''}: {_sample(bad)}")


def _privacy_link(page: Page) -> bool:
    for url, anchor in page.anchors():
        text = (anchor.get("text", "") + " " + url).lower()
        if any(w in text for w in PRIVACY_WORDS):
            return True
    return False


def _sample(items: List[str], n: int = 3) -> str:
    head = ", ".join(items[:n])
    return head + (f" and {len(items) - n} more" if len(items) > n else "")
