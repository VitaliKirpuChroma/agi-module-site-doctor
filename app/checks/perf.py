"""Performance hygiene on one page: render-blocking scripts, images without dimensions, file count and compression."""

from typing import List, Tuple

from ..page import Page

MANY_FILES = 50


def check(page: Page) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    doc = page.doc
    blocking = [s for s in doc.scripts if s.get("in_head") and s.get("src") and not s.get("async") and not s.get("defer")
                and s.get("type", "").lower().strip() != "module"]
    if blocking:
        out.append(("perf.render_blocking", f"{len(blocking)} scripts in <head>, like {blocking[0]['src'][-70:]}"))
    sized = [i for i in doc.images if not (i.get("width") and i.get("height")) and (i.get("src") or "")]
    if sized:
        out.append(("perf.img_dimensions", f"{len(sized)} of {len(doc.images)} images"))
    files = page.resources()
    page.facts["files"] = len(files)
    if len(files) > MANY_FILES:
        out.append(("perf.many_requests", f"{len(files)} files"))
    encoding = page.fetched.header("content-encoding").lower()
    if len(page.fetched.body) > 1400 and not encoding and not page.fetched.truncated:
        out.append(("perf.no_compression", f"{len(page.fetched.body) // 1024 or 1} KB sent uncompressed"))
    return out
