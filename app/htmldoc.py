"""Reads one HTML page into the facts the checks need: title, metas, headings, links, images, scripts, form fields, ids and inline colours."""

from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Dict, List, Optional, Set, Tuple

CAPTURE = {"a", "button", "label", "title", "h1", "h2", "h3", "h4", "h5", "h6", "script", "style", "summary"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "param"}
BODY = {"body", "div", "p", "span", "a", "img", "h1", "h2", "h3", "h4", "h5", "h6", "main", "nav", "header", "footer",
        "section", "article", "form", "table", "ul", "ol", "button", "input", "picture", "video", "audio", "iframe"}
INLINE = {"span", "a", "b", "i", "em", "strong", "small", "abbr", "code", "sup", "sub", "mark", "u", "s", "q", "time",
          "label", "font", "bdi", "bdo", "cite", "kbd", "var", "data"}
FIELD_SKIP ={"hidden", "submit", "button", "reset", "image"}
SCRIPT_TEXT = 200_000


@dataclass
class Doc:
    lang: Optional[str] = None
    titles: List[str] = field(default_factory=list)
    metas: List[Dict[str, str]] = field(default_factory=list)
    link_tags: List[Dict[str, str]] = field(default_factory=list)
    anchors: List[Dict[str, str]] = field(default_factory=list)
    headings: List[Tuple[int, str]] = field(default_factory=list)
    images: List[Dict[str, Optional[str]]] = field(default_factory=list)
    scripts: List[Dict[str, str]] = field(default_factory=list)
    stylesheets: List[Dict[str, str]] = field(default_factory=list)
    iframes: List[Dict[str, str]] = field(default_factory=list)
    media: List[Dict[str, str]] = field(default_factory=list)
    controls: List[Dict[str, str]] = field(default_factory=list)
    buttons: List[Dict[str, str]] = field(default_factory=list)
    forms: List[Dict[str, str]] = field(default_factory=list)
    labels_for: Set[str] = field(default_factory=set)
    ids: Counter = field(default_factory=Counter)
    tabindex: List[Tuple[str, str]] = field(default_factory=list)
    colored: List[Tuple[str, str]] = field(default_factory=list)
    base: Optional[str] = None
    has_nav: bool = False
    has_main: bool = False

    def meta(self, name: str) -> Optional[str]:
        name = name.lower()
        for m in self.metas:
            if m.get("name", "").lower() == name or m.get("property", "").lower() == name:
                return m.get("content", "")
        return None

    def http_equiv(self, name: str) -> Optional[str]:
        name = name.lower()
        for m in self.metas:
            if m.get("http-equiv", "").lower() == name:
                return m.get("content", "")
        return None

    def rel(self, value: str) -> List[Dict[str, str]]:
        value = value.lower()
        return [l for l in self.link_tags if value in l.get("rel", "").lower().split()]

    def json_ld(self) -> List[str]:
        return [s.get("text", "") for s in self.scripts if s.get("type", "").lower().strip() == "application/ld+json"]


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.doc = Doc()
        self.stack: List[Tuple[str, Dict[str, str], List[str]]] = []
        self.body = False
        self.svg = 0

    def _say(self, text: str) -> None:
        for _, _, parts in self.stack:
            parts.append(text)

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        has = {k.lower() for k, _ in attrs}
        d = self.doc
        if tag in BODY:
            self.body = True
        if tag not in INLINE:
            self._say(" ")
        if tag == "svg":
            self.svg += 1
        ident = a.get("id", "").strip()
        if ident:
            d.ids[ident] += 1
        if "tabindex" in a:
            try:
                if int(a["tabindex"].strip()) > 0:
                    d.tabindex.append((tag, a["tabindex"].strip()))
            except ValueError:
                pass
        style = a.get("style", "")
        if style and "color" in style.lower():
            d.colored.append((tag, style))
        if a.get("aria-label", "").strip():
            self._say(" " + a["aria-label"] + " ")
        if a.get("role", "").lower() == "main":
            d.has_main = True
        record = None
        if tag == "html":
            d.lang = a.get("lang") if "lang" in has else a.get("xml:lang") if "xml:lang" in has else None
        elif tag == "meta":
            d.metas.append(a)
        elif tag == "link":
            d.link_tags.append(a)
            if "stylesheet" in a.get("rel", "").lower().split():
                d.stylesheets.append({"href": a.get("href", ""), "in_head": "" if self.body else "1",
                                      "media": a.get("media", "")})
        elif tag == "base" and d.base is None:
            d.base = a.get("href")
        elif tag == "title" and not self.svg:
            record = {}
        elif tag == "a":
            record = {"href": a.get("href", ""), "has_href": "1" if "href" in has else "", "rel": a.get("rel", ""),
                      "aria": a.get("aria-label", "") or a.get("aria-labelledby", ""), "title": a.get("title", "")}
            d.anchors.append(record)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            record = {"level": tag[1]}
        elif tag == "img":
            d.images.append({"src": a.get("src") or a.get("data-src") or "", "alt": a["alt"] if "alt" in has else None,
                             "width": a.get("width", ""), "height": a.get("height", ""), "role": a.get("role", ""),
                             "aria": "1" if a.get("aria-hidden") == "true" else ""})
            if a.get("alt", "").strip():
                self._say(" " + a["alt"] + " ")
        elif tag == "script":
            record = {"src": a.get("src", ""), "type": a.get("type", ""), "async": "1" if "async" in has else "",
                      "defer": "1" if "defer" in has else "", "in_head": "" if self.body else "1", "text": ""}
            d.scripts.append(record)
        elif tag == "iframe":
            d.iframes.append({"src": a.get("src", ""), "title": a.get("title", "") or a.get("aria-label", ""),
                              "hidden": "1" if a.get("aria-hidden") == "true" or "display:none" in style.replace(" ", "") else ""})
        elif tag in ("video", "audio"):
            d.media.append({"tag": tag, "src": a.get("src", ""), "autoplay": "1" if "autoplay" in has else "",
                            "muted": "1" if "muted" in has else "", "controls": "1" if "controls" in has else ""})
        elif tag == "source" and d.media and not d.media[-1]["src"]:
            d.media[-1]["src"] = a.get("src", "")
        elif tag == "form":
            d.forms.append({"action": a.get("action", ""), "method": a.get("method", "get").lower()})
        elif tag == "label":
            if a.get("for"):
                d.labels_for.add(a["for"])
            record = {}
        elif tag == "button":
            record = {"aria": a.get("aria-label", "") or a.get("aria-labelledby", ""), "title": a.get("title", "")}
            d.buttons.append(record)
        elif tag in ("input", "select", "textarea"):
            kind = a.get("type", "text").lower() if tag == "input" else tag
            if kind in ("submit", "button", "reset"):
                d.buttons.append({"aria": a.get("aria-label", ""), "title": a.get("title", ""),
                                  "text": a.get("value", "") or ("Submit" if kind == "submit" and "value" not in has else "")})
            elif kind == "image":
                d.buttons.append({"aria": a.get("aria-label", ""), "title": a.get("title", ""), "text": a.get("alt", "")})
            elif kind not in FIELD_SKIP:
                wrapped = any(t == "label" for t, _, _ in self.stack)
                d.controls.append({"tag": tag, "type": kind, "id": a.get("id", ""), "name": a.get("name", ""),
                                   "aria": a.get("aria-label", "") or a.get("aria-labelledby", ""),
                                   "title": a.get("title", ""), "wrapped": "1" if wrapped else ""})
        elif tag == "nav":
            d.has_nav = True
        elif tag == "main":
            d.has_main = True
        if record is not None and tag not in VOID:
            self.stack.append((tag, record, []))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self._close(*self.stack.pop())
        if tag == "svg":
            self.svg = max(0, self.svg - 1)

    def handle_endtag(self, tag):
        if tag == "head":
            self.body = True
        if tag == "svg":
            self.svg = max(0, self.svg - 1)
        if not any(t == tag for t, _, _ in self.stack):
            return
        while self.stack:
            item = self.stack.pop()
            self._close(*item)
            if item[0] == tag:
                break

    def handle_data(self, data):
        if self.stack:
            top = self.stack[-1]
            if top[0] in ("script", "style"):
                if sum(len(p) for p in top[2]) < SCRIPT_TEXT:
                    top[2].append(data)
                return
            self._say(data)

    def _close(self, tag: str, record: Dict[str, str], parts: List[str]) -> None:
        text = "".join(parts)
        d = self.doc
        if tag in ("script", "style"):
            record["text"] = text
            return
        text = " ".join(text.split())
        if tag == "title":
            d.titles.append(text)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            d.headings.append((int(tag[1]), text))
        else:
            record["text"] = text

    def finish(self) -> Doc:
        self.close()
        while self.stack:
            self._close(*self.stack.pop())
        for anchor in self.doc.anchors:
            anchor.setdefault("text", "")
        for button in self.doc.buttons:
            button.setdefault("text", "")
        return self.doc


def parse(html: str) -> Doc:
    parser = _Parser()
    try:
        parser.feed(html)
    except (AssertionError, ValueError):
        pass
    return parser.finish()
