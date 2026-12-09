"""One fetched HTML page with its parsed document: resolves its links and lists the files it loads, for the checks."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .fetch import Fetched
from .htmldoc import Doc, parse
from .urls import normalize, same_site


@dataclass
class Page:
    url: str
    fetched: Fetched
    doc: Doc
    site: str
    facts: Dict[str, object] = field(default_factory=dict)

    @classmethod
    def build(cls, fetched: Fetched, site: str) -> "Page":
        return cls(fetched.final_url or fetched.url, fetched, parse(fetched.text()), site)

    @property
    def https(self) -> bool:
        return self.url.lower().startswith("https://")

    @property
    def base(self) -> str:
        if self.doc.base:
            return normalize(self.doc.base, self.url) or self.url
        return self.url

    def resolve(self, href: str) -> Optional[str]:
        return normalize(href, self.base)

    def anchors(self) -> List[Tuple[str, Dict[str, str]]]:
        out = []
        for a in self.doc.anchors:
            url = self.resolve(a.get("href", ""))
            if url:
                out.append((url, a))
        return out

    def resources(self) -> List[Tuple[str, str]]:
        found: List[Tuple[str, str]] = []
        seen: Set[str] = set()

        def add(kind: str, raw: str) -> None:
            url = self.resolve(raw) if raw else None
            if url and url not in seen:
                seen.add(url)
                found.append((kind, url))
        for s in self.doc.scripts:
            add("script", s.get("src", ""))
        for s in self.doc.stylesheets:
            add("style", s.get("href", ""))
        for i in self.doc.images:
            add("image", i.get("src") or "")
        for f in self.doc.iframes:
            add("frame", f.get("src", ""))
        for m in self.doc.media:
            add("media", m.get("src", ""))
        for l in self.doc.link_tags:
            rels = l.get("rel", "").lower().split()
            if "icon" in rels or "preload" in rels or "manifest" in rels:
                add("other", l.get("href", ""))
        return found

    def raw_sources(self) -> List[str]:
        doc = self.doc
        return ([s.get("src", "") for s in doc.scripts] + [s.get("href", "") for s in doc.stylesheets]
                + [i.get("src") or "" for i in doc.images] + [f.get("src", "") for f in doc.iframes]
                + [m.get("src", "") for m in doc.media])

    def own(self, url: str) -> bool:
        return same_site(url, self.site)
