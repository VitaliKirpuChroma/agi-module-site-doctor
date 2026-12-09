"""The doctor: starts audits as background jobs, stores their results, answers questions about them, exports reports, compares runs, watches sites and tells the AGI what happened."""

import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from kit import Cancelled, Context, Jobs, Result, ToolError
from kit.text import ago, plural, table

from . import report
from .audit import SiteAudit
from .db import AuditDb
from .fetch import cert_days
from .rules import CATEGORIES, LABELS, RULES, SEVERITIES
from .scoring import score
from .settings import AuditSettings
from .summary import compare, group
from .urls import short, site_key, start_url


class Doctor:
    def __init__(self, db: AuditDb, jobs: Jobs, agi: Any, settings: AuditSettings, out_dir: Callable[[], Path],
                 cert_check: Callable[[str, int], Tuple[Optional[int], str]] = cert_days,
                 clock: Callable[[], float] = time.time):
        self.db = db
        self.jobs = jobs
        self.agi = agi
        self.settings = settings
        self.out_dir = out_dir
        self.cert_check = cert_check
        self.clock = clock
        self._start_lock = threading.Lock()
        db.fail_unfinished()

    def address(self, url: str) -> str:
        try:
            return start_url(url)
        except ValueError as e:
            raise ToolError(str(e)) from None

    def start(self, url: str, max_pages: Optional[int] = None, source: str = "manual"):
        start = self.address(url)
        site = site_key(start)
        pages = max(1, min(5000, int(max_pages or self.settings.max_pages)))
        with self._start_lock:
            for audit in self.db.running():
                if audit["site"] == site:
                    raise ToolError(f"An audit of {site} is already running (audit {audit['id']}, job {audit['job']}). "
                                    f"Call get_audit with audit_id \"{audit['id']}\" to follow it.")
            audit_id = "a" + secrets.token_hex(3)
            self.db.create(audit_id, start, site, pages, source)
            job = self.jobs.start("audit", f"Audit of {site}", lambda ctx: self._run(audit_id, ctx))
            self.db.set_job(audit_id, job.id)
        return audit_id, job

    def _run(self, audit_id: str, ctx: Context) -> Result:
        audit = self.db.get(audit_id)
        self.db.set_state(audit_id, "running")
        run = SiteAudit(audit["url"], self.settings, max_pages=audit["max_pages"], cert_check=self.cert_check,
                        cancelled=lambda: ctx.cancelled, progress=ctx.progress)
        try:
            outcome = run.run()
        except ConnectionError as e:
            self.db.set_state(audit_id, "failed", str(e))
            raise ToolError(f"{e}. Check the address and that the site is up, then call start_audit again.") from None
        except Exception as e:
            self.db.set_state(audit_id, "failed", f"{type(e).__name__}: {e}")
            raise
        issues = self._issues(outcome.findings)
        overall, grade, scores = score(((r, u) for r, _, _, u, _ in issues), outcome.checked_pages)
        cancelled = bool(outcome.stats.get("cancelled"))
        self.db.finish(audit_id, "cancelled" if cancelled else "done", overall, grade, scores, outcome.stats,
                       outcome.pages, issues, "stopped before it finished; the results are partial" if cancelled else "")
        if cancelled:
            raise Cancelled("stopped")
        done = self.db.get(audit_id)
        self._announce(done)
        return Result(self.describe(done), data=self.summary(done))

    @staticmethod
    def _issues(findings) -> List[Tuple[str, str, str, str, str]]:
        merged: Dict[Tuple[str, str], List[str]] = {}
        for rule_id, url, detail in findings:
            if rule_id not in RULES:
                continue
            details = merged.setdefault((rule_id, url), [])
            if detail and detail not in details:
                details.append(detail)
        return [(r, RULES[r].category, RULES[r].severity, u, "; ".join(d)) for (r, u), d in merged.items()]

    def _announce(self, audit: Dict[str, Any]) -> None:
        site = audit["site"]
        counts = self.db.counts(audit["id"])
        self.agi.event("audit_done", f"{site}: grade {audit['grade']} ({audit['score']}/100), "
                       f"{sum(counts.values())} issues on {audit['pages']} pages", key=audit["id"], name=site)
        previous = self.db.previous(audit)
        if previous and int(previous["score"] or 0) - int(audit["score"] or 0) >= self.settings.score_drop:
            text = (f"{site} dropped from {previous['grade']} ({previous['score']}) to {audit['grade']} "
                    f"({audit['score']}). compare_audits shows what changed.")
            self.agi.event("score_dropped", text, key=audit["id"], name=site)
            if audit.get("source") == "watch":
                self.agi.notify(text, "warn")
        days = (audit.get("stats") or {}).get("cert_days")
        if days is not None and int(days) <= self.settings.cert_warn_days:
            self.agi.event("cert_expiring", f"The TLS certificate of {site} expires in {days} days.", key=audit["id"], name=site)

    def find(self, audit_id: str = "", site: str = "") -> Dict[str, Any]:
        audit_id = (audit_id or "").strip()
        if audit_id:
            audit = self.db.get(audit_id)
            if audit is None:
                raise ToolError(f"There is no audit {audit_id}. Call list_audits to see them.")
            return audit
        audit = self.db.latest(site_key(self.address(site)) if site else "")
        if audit is None:
            raise ToolError("No audits yet" + (f" of {site}" if site else "") + ". Call start_audit with the site's address first.")
        return audit

    def finished(self, audit_id: str = "") -> Dict[str, Any]:
        audit = self.find(audit_id)
        if audit["state"] in ("queued", "running"):
            raise ToolError(f"Audit {audit['id']} is still running. {self.progress_text(audit)} "
                            f"Call get_job with id \"{audit['job']}\" to wait for it.")
        if audit["state"] == "failed":
            raise ToolError(f"Audit {audit['id']} failed: {audit['message']}. Start a new one with start_audit.")
        return audit

    def progress_text(self, audit: Dict[str, Any]) -> str:
        job = self.jobs.get(audit.get("job") or "")
        if job is None:
            return "It has not reported progress yet."
        where = job.where()
        return f"Progress: {where}." if where else "It is starting."

    def summary(self, audit: Dict[str, Any], top: int = 10) -> Dict[str, Any]:
        issues, _ = self.db.issues(audit["id"])
        groups = group(issues, int(audit.get("pages") or 1), max_pages=50)
        out = dict(audit)
        out["counts"] = self.db.counts(audit["id"])
        out["groups"] = groups[:top] if top else groups
        out["group_count"] = len(groups)
        job = self.jobs.get(audit.get("job") or "")
        out["progress"] = job.snapshot() if job is not None and audit["state"] in ("queued", "running") else None
        return out

    def describe(self, audit: Dict[str, Any], top: int = 8) -> str:
        head = f"Audit {audit['id']} of {audit['site']}"
        if audit["state"] in ("queued", "running"):
            return (f"{head} is {audit['state']}. {self.progress_text(audit)} "
                    f"Call get_job with id \"{audit['job']}\" to wait for the result.")
        if audit["state"] == "failed":
            return f"{head} failed: {audit['message']}"
        stats = audit.get("stats") or {}
        counts = self.db.counts(audit["id"])
        lines = [f"{head}: grade {audit['grade']} ({audit['score']}/100), {plural(int(stats.get('pages', 0)), 'page')} "
                 f"checked, finished {ago(audit['ended'] or audit['started'])}"
                 + (" (stopped early: partial)" if audit["state"] == "cancelled" else "") + "."]
        lines.append(table([{"c": LABELS[c], "s": audit["scores"].get(c, 0)} for c in CATEGORIES], [("c", "category"), ("s", "score")]))
        lines.append("Issues: " + ", ".join(f"{counts.get(s, 0)} {s}" for s in SEVERITIES) + ".")
        facts = []
        if stats.get("cert_days") is not None:
            facts.append(f"certificate: {stats['cert_days']} days left")
        if stats.get("trackers"):
            facts.append("trackers: " + ", ".join(stats["trackers"]))
        if stats.get("skipped"):
            facts.append(f"{stats['skipped']} more pages found than max_pages allowed")
        if stats.get("start_blocked"):
            facts.append("robots.txt does not let crawlers fetch the start page, so no pages were crawled")
        if facts:
            joined = "; ".join(facts)
            lines.append(joined[:1].upper() + joined[1:] + ".")
        issues, _ = self.db.issues(audit["id"])
        groups = group(issues, int(audit.get("pages") or 1))
        if groups:
            lines.append("Fix these first:")
            lines.append(table([{"sev": g["severity"], "t": g["title"], "n": g["count"], "r": g["rule"]} for g in groups[:top]],
                               [("sev", "severity"), ("t", "issue"), ("n", "pages"), ("r", "rule")]))
            lines.append(f"Next: list_issues with audit_id \"{audit['id']}\" and a rule for the pages and the fix; "
                         f"export_report for a report to send to your developer.")
        else:
            lines.append("No issues found.")
        return "\n".join(lines)

    def issues(self, audit_id: str, category: str = "", severity: str = "", page: str = "", rule: str = "",
               limit: int = 30, offset: int = 0) -> Tuple[List[Dict[str, Any]], int, Dict[str, Any]]:
        audit = self.finished(audit_id)
        rows, total = self.db.issues(audit["id"], category, severity, page, rule, limit, offset)
        return rows, total, audit

    def groups(self, audit_id: str) -> List[Dict[str, Any]]:
        audit = self.find(audit_id)
        issues, _ = self.db.issues(audit["id"])
        return group(issues, int(audit.get("pages") or 1))

    def check_page(self, url: str, check_links: bool = True) -> Dict[str, Any]:
        start = self.address(url)
        settings = AuditSettings(**{**self.settings.__dict__, "check_external": check_links,
                                    "max_external": 40 if check_links else 0})
        run = SiteAudit(start, settings, single=True, cert_check=self.cert_check)
        try:
            outcome = run.run()
        except ConnectionError as e:
            raise ToolError(f"{e}. Check the address.") from None
        issues = self._issues(outcome.findings)
        overall, grade, scores = score(((r, u) for r, _, _, u, _ in issues), 1)
        rows = [{"rule": r, "category": c, "severity": s, "url": u, "detail": d} for r, c, s, u, d in issues]
        page = outcome.pages[0] if outcome.pages else None
        return {"url": start, "score": overall, "grade": grade, "scores": scores, "groups": group(rows, 1),
                "status": page.status if page else 0, "ms": page.ms if page else 0,
                "bytes": page.bytes if page else 0, "stats": outcome.stats}

    def compare(self, old_id: str = "", new_id: str = "") -> Dict[str, Any]:
        if new_id:
            new = self.finished(new_id)
        else:
            latest = self.db.latest(self.find(old_id)["site"] if old_id else "", done=True)
            if latest is None:
                raise ToolError("No finished audits to compare. Call start_audit first.")
            new = latest
        if old_id:
            old = self.finished(old_id)
        else:
            old = self.db.previous(new)
            if old is None:
                raise ToolError(f"{new['site']} has only one finished audit ({new['id']}). Run start_audit again after "
                                f"changes, then compare.")
        if old["id"] == new["id"]:
            raise ToolError("Give two different audits.")
        if old["started"] > new["started"]:
            old, new = new, old
        old_issues, _ = self.db.issues(old["id"])
        new_issues, _ = self.db.issues(new["id"])
        return compare(old, new, old_issues, new_issues)

    def export(self, audit_id: str = "", formats: Optional[List[str]] = None, out_dir: str = "") -> List[str]:
        audit = self.finished(audit_id)
        issues, _ = self.db.issues(audit["id"])
        groups = group(issues, int(audit.get("pages") or 1))
        titles = {r.id: {"title": r.title, "fix": r.fix} for r in RULES.values()}
        target = Path(out_dir).expanduser() if out_dir else self.out_dir()
        try:
            return report.write(target, audit, groups, issues, self.db.counts(audit["id"]), titles,
                                formats or list(report.FORMATS))
        except OSError as e:
            raise ToolError(f"Could not write to {target}: {e.strerror or e}. Choose another out_dir.") from None

    def scorecard(self, audit_id: str) -> str:
        from .scorecard import svg
        audit = self.finished(audit_id)
        return svg(audit, self.db.counts(audit["id"]))

    def watch(self, url: str, every_days: Optional[float] = None, max_pages: Optional[int] = None) -> Dict[str, Any]:
        start = self.address(url)
        site = site_key(start)
        every = float(every_days or self.settings.watch_days)
        last = self.db.latest(site, done=True)
        now = self.clock()
        next_at = now + 60
        if last is not None and last["started"] + every * 86400 > now:
            next_at = last["started"] + every * 86400
        self.db.watch(site, start, int(max_pages or self.settings.max_pages), every, next_at)
        return {"site": site, "url": start, "every_days": every, "next_at": next_at}

    def unwatch(self, url: str) -> bool:
        site = site_key(self.address(url)) if "/" in url or "." in url else url
        return self.db.unwatch(site)

    def tick(self, now: Optional[float] = None) -> List[str]:
        now = self.clock() if now is None else now
        started = []
        for w in self.db.due(now):
            try:
                audit_id, _ = self.start(w["url"], w["max_pages"], source="watch")
            except ToolError:
                continue
            self.db.watched(w["site"], audit_id, now + float(w["every_days"]) * 86400)
            started.append(audit_id)
        return started

    def status(self) -> Dict[str, Any]:
        running = []
        for audit in self.db.running():
            job = self.jobs.get(audit.get("job") or "")
            running.append({"id": audit["id"], "site": audit["site"], "job": audit["job"],
                            "progress": job.snapshot() if job else None})
        recent, total = self.db.list(limit=5)
        return {"running": running, "watches": self.db.watches(), "recent": recent, "audits": total,
                "settings": {k: v for k, v in self.settings.__dict__.items() if k != "workers"}}

    def page_label(self, url: str, site: str) -> str:
        return short(url, site)
