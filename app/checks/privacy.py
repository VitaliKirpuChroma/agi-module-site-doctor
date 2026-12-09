"""Privacy checks on one page: known trackers, consent tools, tracking cookies set on the first response, YouTube embeds and third-party domains."""

from typing import List, Tuple
from urllib.parse import urlsplit

from .. import trackers
from ..page import Page
from ..urls import registrable
from .security import cookie_parts

MANY_THIRD_PARTIES = 8


def check(page: Page) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    doc = page.doc
    sources = page.raw_sources()
    code = [s.get("text", "") for s in doc.scripts if not s.get("src")]
    found = trackers.from_urls(sources) | trackers.from_code(code)
    page.facts["trackers"] = sorted(found)
    consent = trackers.consent_tool(sources, code)
    page.facts["consent"] = consent
    if found:
        out.append(("privacy.trackers", ", ".join(sorted(found))))
        if not consent and found - trackers.PRIVACY_FRIENDLY:
            out.append(("privacy.no_consent", ", ".join(sorted(found - trackers.PRIVACY_FRIENDLY))))
    names = [cookie_parts(c)[0] for c in page.fetched.cookies]
    tracking = trackers.from_cookies(n for n in names if n)
    if tracking:
        out.append(("privacy.tracking_cookies", ", ".join(tracking[:6])))
    youtube = [f.get("src", "") for f in doc.iframes if "youtube.com/embed" in f.get("src", "").lower()]
    if youtube:
        out.append(("privacy.youtube", f"{len(youtube)} embeds"))
    own = registrable(urlsplit(page.url).hostname or "")
    third = set()
    for kind, url in page.resources():
        host = urlsplit(url).hostname or ""
        dom = registrable(host)
        if dom and dom != own:
            third.add(dom)
    page.facts["third_parties"] = sorted(third)
    if len(third) >= MANY_THIRD_PARTIES:
        out.append(("privacy.third_parties", f"{len(third)} domains: " + ", ".join(sorted(third)[:8])))
    return out
