"""robots.txt and sitemaps: what the crawler may fetch, how slowly, and which pages the site says it has."""

import xml.etree.ElementTree as ET
import zlib
from typing import List, Optional, Tuple
from urllib.robotparser import RobotFileParser


class Robots:
    def __init__(self, text: Optional[str], status: int, agent: str):
        self.status = status
        self.found = status == 200 and text is not None
        self.agent = agent
        self._parser = RobotFileParser()
        self._parser.parse((text or "").splitlines() if self.found else [])

    def allowed(self, url: str) -> bool:
        return self._parser.can_fetch(self.agent, url)

    def blocks_everyone(self, root: str) -> bool:
        return self.found and not self._parser.can_fetch("*", root) and not self._parser.can_fetch("Googlebot", root)

    @property
    def sitemaps(self) -> List[str]:
        return list(self._parser.site_maps() or [])

    @property
    def crawl_delay(self) -> Optional[float]:
        try:
            delay = self._parser.crawl_delay(self.agent)
        except (TypeError, ValueError):
            return None
        return float(delay) if delay is not None else None


def parse_sitemap(data: bytes, limit: int = 50000) -> Tuple[List[str], List[str], str]:
    if data[:2] == b"\x1f\x8b":
        try:
            data = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, 50 << 20)
        except zlib.error:
            return [], [], "the sitemap is gzipped but cannot be unpacked"
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        return [], [], f"the sitemap is not valid XML ({e})"
    kind = root.tag.rsplit("}", 1)[-1].lower()
    if kind not in ("urlset", "sitemapindex"):
        return [], [], f"the file is not a sitemap (its root is <{kind}>)"
    locs = []
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1].lower() == "loc" and el.text and el.text.strip():
            locs.append(el.text.strip())
            if len(locs) >= limit:
                break
    return (locs, [], "") if kind == "urlset" else ([], locs, "")
