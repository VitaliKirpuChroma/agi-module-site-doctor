"""SEO checks on one page: title, description, headings, canonical, robots directives, hreflang, social tags, structured data, size and speed."""

import json
import re
from typing import List, Tuple

from ..page import Page
from ..urls import site_key

HREFLANG = re.compile(r"^(x-default|[a-z]{2,3}(-[a-z]{4})?(-([a-z]{2}|\d{3}))?)$", re.I)
SLOW_SECONDS = 2.5
HUGE_BYTES = 500 * 1024


def _clip(text: str, n: int = 70) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def check(page: Page) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    doc = page.doc
    title = doc.titles[0].strip() if doc.titles else ""
    page.facts["title"] = title
    if not title:
        out.append(("seo.title_missing", ""))
    elif not 15 <= len(title) <= 65:
        out.append(("seo.title_length", f"{len(title)} characters: \"{_clip(title)}\""))
    desc = (doc.meta("description") or "").strip()
    page.facts["description"] = desc
    if not desc:
        out.append(("seo.description_missing", ""))
    elif not 70 <= len(desc) <= 160:
        out.append(("seo.description_length", f"{len(desc)} characters"))
    h1 = [t for level, t in doc.headings if level == 1]
    if not h1:
        out.append(("seo.h1_missing", ""))
    elif len(h1) > 1:
        out.append(("seo.h1_multiple", f"{len(h1)} h1 headings"))
    previous = 0
    for level, text in doc.headings:
        if previous and level > previous + 1:
            out.append(("seo.heading_order", f"h{previous} then h{level} (\"{_clip(text, 40)}\")"))
            break
        previous = level
    canon = doc.rel("canonical")
    if not canon:
        out.append(("seo.canonical_missing", ""))
    elif len(canon) > 1:
        out.append(("seo.canonical_problem", f"{len(canon)} canonical links"))
    else:
        target = page.resolve(canon[0].get("href", ""))
        if not target:
            out.append(("seo.canonical_problem", "the canonical link is empty or not a web address"))
        elif site_key(target) != page.site:
            out.append(("seo.canonical_problem", f"points to another site: {target}"))
        page.facts["canonical"] = target or ""
    robots = " ".join(filter(None, [doc.meta("robots") or "", doc.meta("googlebot") or "",
                                    page.fetched.header("x-robots-tag")])).lower()
    page.facts["noindex"] = "noindex" in robots or "none" in robots.replace(",", " ").split()
    page.facts["nofollow"] = "nofollow" in robots
    alternates = [l for l in doc.rel("alternate") if l.get("hreflang")]
    if alternates:
        bad = [l.get("hreflang", "") for l in alternates if not HREFLANG.match(l.get("hreflang", "").strip())]
        rel = [l.get("href", "") for l in alternates if not l.get("href", "").lower().startswith(("http://", "https://"))]
        targets = {page.resolve(l.get("href", "")) for l in alternates}
        problems = []
        if bad:
            problems.append("invalid codes: " + ", ".join(bad[:5]))
        if rel:
            problems.append("relative URLs: " + ", ".join(rel[:3]))
        if page.url not in targets:
            problems.append("the page does not list itself")
        if problems:
            out.append(("seo.hreflang", "; ".join(problems)))
    missing_alt = [i for i in doc.images if i.get("alt") is None]
    if missing_alt:
        out.append(("seo.img_alt", f"{len(missing_alt)} of {len(doc.images)} images"))
    og = [p for p in ("og:title", "og:description", "og:image") if not (doc.meta(p) or "").strip()]
    if og:
        out.append(("seo.open_graph", "missing " + ", ".join(og)))
    if not (doc.meta("twitter:card") or "").strip():
        out.append(("seo.twitter_card", ""))
    blocks = doc.json_ld()
    good = 0
    for block in blocks:
        try:
            data = json.loads(block.strip() or "null")
        except ValueError as e:
            out.append(("seo.structured_data_invalid", f"not valid JSON: {_clip(str(e), 80)}"))
            continue
        items = data if isinstance(data, list) else [data]
        if any(isinstance(i, dict) and "@context" in i and ("@type" in i or "@graph" in i) for i in items):
            good += 1
        else:
            out.append(("seo.structured_data_invalid", "no @context or @type"))
    page.facts["json_ld"] = good
    if page.fetched.elapsed > SLOW_SECONDS:
        out.append(("seo.slow_page", f"{page.fetched.elapsed:.1f} s to answer"))
    if len(page.fetched.body) > HUGE_BYTES:
        out.append(("seo.huge_page", f"{len(page.fetched.body) // 1024} KB of HTML"))
    return out
