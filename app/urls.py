"""URL helpers: normalising links, telling the audited site from everything else, and registrable domains for counting third parties."""

import re
from typing import Optional
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

SKIP = ("mailto:", "tel:", "javascript:", "data:", "sms:", "ftp:", "file:", "blob:", "about:", "whatsapp:", "skype:")
NON_HTML = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".ico", ".bmp", ".zip", ".gz", ".rar",
            ".7z", ".mp4", ".mp3", ".webm", ".ogg", ".wav", ".mov", ".css", ".js", ".mjs", ".json", ".xml", ".txt",
            ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".exe",
            ".dmg", ".csv", ".rss", ".atom"}
TWO_LEVEL = {"co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz", "co.jp", "co.za", "com.br",
             "com.mx", "com.tr", "co.in", "co.kr", "com.cn", "com.hk", "com.sg", "com.ar", "co.il", "com.ua"}
DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize(href: str, base: Optional[str] = None) -> Optional[str]:
    href = (href or "").strip()
    if not href or href.startswith("#") or href.lower().startswith(SKIP):
        return None
    try:
        url = urljoin(base, href) if base else href
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS or not parts.hostname:
        return None
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    netloc = host if port is None or port == DEFAULT_PORTS[scheme] else f"{host}:{port}"
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def start_url(text: str) -> str:
    text = (text or "").strip()
    if not text:
        raise ValueError("give the site's address, like https://example.com")
    if "://" not in text:
        text = "https://" + text
    url = normalize(text)
    host = urlsplit(url).hostname if url else ""
    if not url or not host or not re.fullmatch(r"[a-z0-9._-]+|[0-9a-f:]+", host) or ".." in host:
        raise ValueError(f"'{text}' is not a web address: use one like https://example.com")
    return url


def host_port(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    scheme = parts.scheme.lower()
    try:
        port = parts.port
    except ValueError:
        port = None
    if port is not None and port != DEFAULT_PORTS.get(scheme):
        return f"{host}:{port}"
    return host


def site_key(url: str) -> str:
    key = host_port(url)
    return key[4:] if key.startswith("www.") else key


def same_site(url: str, site: str) -> bool:
    return site_key(url) == site


def looks_like_page(url: str) -> bool:
    path = urlsplit(url).path.lower()
    last = path.rsplit("/", 1)[-1]
    if "." not in last:
        return True
    return "." + last.rsplit(".", 1)[-1] not in NON_HTML


def registrable(host: str) -> str:
    host = (host or "").lower().strip(".")
    if host.startswith("[") or host.replace(".", "").isdigit():
        return host
    labels = host.split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in TWO_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def short(url: str, site: str = "") -> str:
    parts = urlsplit(url)
    if site and same_site(url, site):
        return (parts.path or "/") + ("?" + parts.query if parts.query else "")
    return url
