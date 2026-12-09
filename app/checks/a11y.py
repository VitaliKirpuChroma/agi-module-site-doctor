"""Static WCAG checks on one page: alt text, link and button names, field labels, language, inline contrast, ids, skip link, tab order, autoplay, frames and zoom."""

import re
from typing import List, Tuple

from ..contrast import inline_pair
from ..page import Page

LANG = re.compile(r"^[a-z]{2,3}(-[a-z0-9]{2,8})*$", re.I)
SKIP_WORDS = ("skip", "jump", "main", "content", "springen", "aller au", "saltar", "siirry")


def _name(item: dict) -> str:
    return (item.get("text", "") + item.get("aria", "") + item.get("title", "")).strip()


def check(page: Page) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    doc = page.doc
    no_alt = [i for i in doc.images if i.get("alt") is None and not i.get("aria") and i.get("role") != "presentation"]
    if no_alt:
        first = (no_alt[0].get("src") or "")[-60:]
        out.append(("a11y.img_alt", f"{len(no_alt)} images, like {first}" if first else f"{len(no_alt)} images"))
    empty_links = [a for a in doc.anchors if a.get("has_href") and not _name(a)]
    if empty_links:
        sample = ", ".join(a.get("href", "")[:50] for a in empty_links[:3])
        out.append(("a11y.link_empty", f"{len(empty_links)} links: {sample}"))
    empty_buttons = [b for b in doc.buttons if not _name(b)]
    if empty_buttons:
        out.append(("a11y.button_empty", f"{len(empty_buttons)} buttons"))
    unlabelled = [c for c in doc.controls
                  if not (c.get("wrapped") or c.get("aria") or c.get("title") or (c.get("id") and c["id"] in doc.labels_for))]
    if unlabelled:
        sample = ", ".join(f"{c['tag']}[{c.get('name') or c.get('id') or c.get('type')}]" for c in unlabelled[:4])
        out.append(("a11y.input_label", f"{len(unlabelled)} fields: {sample}"))
    lang = (doc.lang or "").strip()
    if not lang:
        out.append(("a11y.lang", "no lang on <html>"))
    elif not LANG.match(lang):
        out.append(("a11y.lang", f"lang=\"{lang}\" is not a language code"))
    low = []
    for tag, style in doc.colored:
        pair = inline_pair(style)
        if pair and pair[2] < 4.5:
            low.append(f"{pair[0]} on {pair[1]} is {pair[2]:.1f}:1")
    if low:
        out.append(("a11y.contrast", f"{len(low)} elements; " + "; ".join(low[:3]) + " (needs 4.5:1)"))
    dupes = [i for i, n in doc.ids.items() if n > 1]
    if dupes:
        out.append(("a11y.duplicate_id", ", ".join(f"#{d}" for d in dupes[:6]) + (f" and {len(dupes) - 6} more" if len(dupes) > 6 else "")))
    if doc.has_nav and len(doc.anchors) >= 15:
        firsts = doc.anchors[:3]
        if not any(a.get("href", "").startswith("#") and any(w in (_name(a)).lower() for w in SKIP_WORDS) for a in firsts):
            out.append(("a11y.skip_link", ""))
    if doc.tabindex:
        out.append(("a11y.tabindex", f"{len(doc.tabindex)} elements, like <{doc.tabindex[0][0]} tabindex=\"{doc.tabindex[0][1]}\">"))
    loud = [m for m in doc.media if m.get("autoplay") and (m["tag"] == "audio" or not m.get("muted"))]
    if loud:
        what = ", ".join(sorted({"audio" if m["tag"] == "audio" else "video with sound" for m in loud}))
        out.append(("a11y.autoplay", f"{what} starts by itself"))
    frames = [f for f in doc.iframes if not f.get("title", "").strip() and not f.get("hidden")]
    if frames:
        out.append(("a11y.iframe_title", f"{len(frames)} frames"))
    viewport = (doc.meta("viewport") or "").lower().replace(" ", "")
    if "user-scalable=no" in viewport or "user-scalable=0" in viewport:
        out.append(("a11y.zoom_disabled", "user-scalable=no"))
    else:
        found = re.search(r"maximum-scale=([\d.]+)", viewport)
        if found:
            try:
                if float(found.group(1)) < 2:
                    out.append(("a11y.zoom_disabled", f"maximum-scale={found.group(1)}"))
            except ValueError:
                pass
    return out
