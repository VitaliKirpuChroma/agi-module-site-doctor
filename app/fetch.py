"""Polite HTTP: one request at a time per host with a delay between them, redirects followed by hand and recorded, gzip read with a size cap, and the TLS certificate's days left."""

import http.client
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

REDIRECTS = (301, 302, 303, 307, 308)
LOOPBACK = ("127.0.0.1", "localhost", "::1")
CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([a-zA-Z0-9_\-]+)""", re.I)


@dataclass
class Fetched:
    url: str
    final_url: str = ""
    status: int = 0
    headers: Dict[str, str] = field(default_factory=dict)
    cookies: List[str] = field(default_factory=list)
    body: bytes = b""
    wire_bytes: int = 0
    elapsed: float = 0.0
    redirects: List[Tuple[str, int]] = field(default_factory=list)
    error: str = ""
    cert_error: bool = False
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def broken(self) -> bool:
        return self.status == 0 or self.status >= 400

    def header(self, name: str) -> str:
        return self.headers.get(name.lower(), "")

    @property
    def content_type(self) -> str:
        return self.header("content-type").split(";")[0].strip().lower()

    @property
    def is_html(self) -> bool:
        kind = self.content_type
        if kind:
            return kind in ("text/html", "application/xhtml+xml")
        head = self.body[:512].lstrip().lower()
        return head.startswith((b"<!doctype html", b"<html"))

    def text(self) -> str:
        match = re.search(r"charset=([\w\-]+)", self.header("content-type"), re.I)
        charset = match.group(1) if match else None
        if not charset:
            found = CHARSET.search(self.body[:4096])
            charset = found.group(1).decode("ascii", "ignore") if found else "utf-8"
        try:
            return self.body.decode(charset, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")

    def where(self) -> str:
        if self.error:
            return self.error
        return str(self.status)


class HostGate:
    def __init__(self, delay: float, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self._delay = max(0.0, delay)
        self._sleep = sleep
        self._clock = clock
        self._lock = threading.Lock()
        self._next: Dict[str, float] = {}
        self._custom: Dict[str, float] = {}

    def set_delay(self, host: str, delay: float) -> None:
        with self._lock:
            self._custom[host] = max(0.0, delay)

    def wait(self, host: str) -> None:
        with self._lock:
            now = self._clock()
            at = max(now, self._next.get(host, 0.0))
            self._next[host] = at + self._custom.get(host, self._delay)
        if at > now:
            self._sleep(at - now)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _inflate(data: bytes, encoding: str, limit: int) -> bytes:
    if encoding in ("gzip", "x-gzip"):
        engine = zlib.decompressobj(16 + zlib.MAX_WBITS)
    elif encoding == "deflate":
        engine = zlib.decompressobj()
    else:
        return data
    try:
        return engine.decompress(data, limit)
    except zlib.error:
        try:
            return zlib.decompressobj(-zlib.MAX_WBITS).decompress(data, limit)
        except zlib.error:
            return data


class Fetcher:
    def __init__(self, user_agent: str, timeout: float = 15.0, gate: Optional[HostGate] = None,
                 max_bytes: int = 5 << 20, verify: bool = True):
        self.user_agent = user_agent
        self.timeout = timeout
        self.gate = gate or HostGate(0.0)
        self.max_bytes = max_bytes
        self.verify = verify

    def _opener(self, host: str) -> urllib.request.OpenerDirector:
        context = ssl.create_default_context()
        if not self.verify:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        handlers = [_NoRedirect(), urllib.request.HTTPSHandler(context=context)]
        if host in LOOPBACK:
            handlers.append(urllib.request.ProxyHandler({}))
        return urllib.request.build_opener(*handlers)

    def fetch(self, url: str, method: str = "GET", follow: bool = True, max_bytes: Optional[int] = None) -> Fetched:
        out = Fetched(url)
        current, seen = url, {url}
        for _ in range(11):
            host = (urlsplit(current).hostname or "").lower()
            self.gate.wait(host)
            started = time.monotonic()
            status, headers, cookies, body, wire, error, cert, truncated = self._once(current, method, max_bytes)
            out.elapsed += time.monotonic() - started
            if error:
                out.error, out.cert_error = error, cert
                break
            location = headers.get("location", "")
            if follow and status in REDIRECTS and location:
                target = urljoin(current, location.strip())
                out.redirects.append((current, status))
                if target in seen:
                    out.error = "redirect loop"
                    break
                seen.add(target)
                if status == 303:
                    method = "GET" if method != "HEAD" else "HEAD"
                current = target
                continue
            out.status, out.headers, out.cookies = status, headers, cookies
            out.body, out.wire_bytes, out.truncated = body, wire, truncated
            break
        else:
            out.error = "more than 10 redirects"
        out.final_url = current
        return out

    def _once(self, url: str, method: str, max_bytes: Optional[int]):
        host = (urlsplit(url).hostname or "").lower()
        req = urllib.request.Request(url, method=method, headers={
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "en;q=0.9, *;q=0.5",
        })
        limit = self.max_bytes if max_bytes is None else max_bytes
        try:
            try:
                resp = self._opener(host).open(req, timeout=self.timeout)
            except urllib.error.HTTPError as e:
                resp = e
            with resp:
                status = resp.status if hasattr(resp, "status") and resp.status else resp.code
                msg = resp.headers
                headers = {k.lower(): v for k, v in msg.items()}
                cookies = list(msg.get_all("Set-Cookie") or [])
                raw = b"" if method == "HEAD" else (resp.read(limit + 1) if limit > 0 else b"")
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, ssl.SSLCertVerificationError):
                return 0, {}, [], b"", 0, f"certificate not trusted: {reason.verify_message}", True, False
            return 0, {}, [], b"", 0, _why(reason), False, False
        except (socket.timeout, TimeoutError):
            return 0, {}, [], b"", 0, "timed out", False, False
        except (http.client.HTTPException, OSError, ValueError) as e:
            return 0, {}, [], b"", 0, _why(e), False, False
        truncated = limit > 0 and len(raw) > limit
        raw = raw[:limit] if truncated else raw
        body = _inflate(raw, headers.get("content-encoding", "").strip().lower(), max(limit, 1) * 4)
        return status, headers, cookies, body, len(raw), "", False, truncated


def _why(reason) -> str:
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "timed out"
    if isinstance(reason, socket.gaierror):
        return "domain does not resolve"
    if isinstance(reason, ConnectionRefusedError):
        return "connection refused"
    text = str(reason) or type(reason).__name__
    return text[:160]


def days_left(cert: dict, now: Optional[float] = None) -> Optional[int]:
    after = (cert or {}).get("notAfter")
    if not after:
        return None
    now = time.time() if now is None else now
    return int((ssl.cert_time_to_seconds(after) - now) // 86400)


def cert_days(host: str, port: int = 443, timeout: float = 10.0) -> Tuple[Optional[int], str]:
    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                return days_left(tls.getpeercert()), ""
    except ssl.SSLCertVerificationError as e:
        return None, f"certificate not trusted: {e.verify_message}"
    except (OSError, ssl.SSLError) as e:
        return None, _why(e)
