"""Security checks on one page: HTTPS, the security headers, cookie flags, mixed content, passwords over plain HTTP and version banners."""

import re
from typing import List, Tuple

from ..page import Page
from ..trackers import is_session_cookie

HALF_YEAR = 15552000


def cookie_parts(header: str) -> Tuple[str, set]:
    parts = [p.strip() for p in header.split(";")]
    name = parts[0].split("=", 1)[0].strip() if parts else ""
    flags = {p.split("=", 1)[0].strip().lower() for p in parts[1:] if p}
    return name, flags


def check(page: Page) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    f = page.fetched
    doc = page.doc
    if not page.https:
        out.append(("sec.no_https", "served over http://"))
        if any(c.get("type") == "password" for c in doc.controls):
            out.append(("sec.password_http", ""))
    else:
        hsts = f.header("strict-transport-security")
        if not hsts:
            out.append(("sec.hsts", "no Strict-Transport-Security header"))
        else:
            found = re.search(r"max-age\s*=\s*\"?(\d+)", hsts, re.I)
            if not found or int(found.group(1)) < HALF_YEAR:
                out.append(("sec.hsts", f"max-age is {found.group(1) if found else 'missing'} (use at least 15552000)"))
    csp = f.header("content-security-policy") or doc.http_equiv("content-security-policy") or ""
    if not csp:
        out.append(("sec.csp", ""))
    else:
        script = re.search(r"(?:^|;)\s*script-src\s+([^;]*)", csp, re.I) or re.search(r"(?:^|;)\s*default-src\s+([^;]*)", csp, re.I)
        if script and ("'unsafe-inline'" in script.group(1) or "'unsafe-eval'" in script.group(1)):
            if "'nonce-" not in script.group(1) and "'strict-dynamic'" not in script.group(1):
                out.append(("sec.csp_weak", " ".join(w for w in ("'unsafe-inline'", "'unsafe-eval'") if w in script.group(1))))
    if f.header("x-content-type-options").strip().lower() != "nosniff":
        out.append(("sec.nosniff", ""))
    if not f.header("x-frame-options") and "frame-ancestors" not in f.header("content-security-policy").lower():
        out.append(("sec.framing", ""))
    if not f.header("referrer-policy") and not (doc.meta("referrer") or "").strip():
        out.append(("sec.referrer_policy", ""))
    if not f.header("permissions-policy") and not f.header("feature-policy"):
        out.append(("sec.permissions_policy", ""))
    insecure, httponly, samesite = [], [], []
    for header in f.cookies:
        name, flags = cookie_parts(header)
        if not name:
            continue
        if "secure" not in flags:
            insecure.append(name)
        if "httponly" not in flags and is_session_cookie(name):
            httponly.append(name)
        if "samesite" not in flags:
            samesite.append(name)
    if insecure:
        out.append(("sec.cookie_secure", ", ".join(insecure[:6])))
    if httponly:
        out.append(("sec.cookie_httponly", ", ".join(httponly[:6])))
    if samesite:
        out.append(("sec.cookie_samesite", ", ".join(samesite[:6])))
    if page.https:
        mixed = [u for u in page.raw_sources() if u.strip().lower().startswith("http://")]
        mixed += [fm.get("action", "") for fm in doc.forms if fm.get("action", "").strip().lower().startswith("http://")]
        if mixed:
            out.append(("sec.mixed_content", f"{len(mixed)} files, like {mixed[0][:80]}"))
    banner = []
    server = f.header("server")
    if re.search(r"\d", server):
        banner.append(f"Server: {server[:40]}")
    powered = f.header("x-powered-by")
    if powered:
        banner.append(f"X-Powered-By: {powered[:40]}")
    if banner:
        out.append(("sec.server_banner", "; ".join(banner)))
    return out
