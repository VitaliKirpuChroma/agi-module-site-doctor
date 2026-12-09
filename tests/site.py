"""A small website served in-process on 127.0.0.1 with deliberately broken pages, plus a second server that plays "another site", so audits run without the network."""

import gzip
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, Optional, Tuple

GOOD_HEAD = """<meta charset="utf-8">
<meta name="description" content="{desc}">
<link rel="canonical" href="{base}{path}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:image" content="{base}/img/ok.png"><meta name="twitter:card" content="summary_large_image">
<meta name="viewport" content="width=device-width, initial-scale=1">"""


def page(title: str, body: str, *, base: str, path: str, head: str = "", lang: str = "en", desc: str = "") -> str:
    desc = desc or f"{title}: a page of the Site Doctor test site, written to be long enough for a meta description."
    return (f"<!doctype html><html lang=\"{lang}\"><head><title>{title}</title>"
            + GOOD_HEAD.format(desc=desc, base=base, path=path, title=title) + head
            + f"</head><body>{body}</body></html>")


class Site:
    def __init__(self):
        self.fixed = False
        self.requests: List[Tuple[str, str, str]] = []
        self.main: Optional[ThreadingHTTPServer] = None
        self.other: Optional[ThreadingHTTPServer] = None
        self.base = ""
        self.other_base = ""

    def start(self) -> "Site":
        self.other = self._serve(self._other_routes)
        self.other_base = f"http://127.0.0.1:{self.other.server_address[1]}"
        self.main = self._serve(self._routes)
        self.base = f"http://127.0.0.1:{self.main.server_address[1]}"
        return self

    def stop(self) -> None:
        for server in (self.main, self.other):
            if server is not None:
                server.shutdown()
                server.server_close()

    def paths(self) -> List[str]:
        return [p for _, p, _ in self.requests]

    def _serve(self, routes) -> ThreadingHTTPServer:
        site = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self, head_only: bool):
                site.requests.append((self.command, self.path, self.headers.get("User-Agent", "")))
                status, headers, body = routes(self.path.split("?")[0], self.headers)
                if isinstance(body, str):
                    body = body.encode("utf-8")
                if "gzip" in self.headers.get("Accept-Encoding", "") and headers.get("Content-Type", "").startswith("text/html") and site.fixed:
                    body = gzip.compress(body)
                    headers = dict(headers, **{"Content-Encoding": "gzip"})
                self.send_response(status)
                for name, value in headers.items():
                    if isinstance(value, list):
                        for v in value:
                            self.send_header(name, v)
                    else:
                        self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)

            def do_GET(self):
                self._answer(False)

            def do_HEAD(self):
                self._answer(True)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def _other_routes(self, path: str, headers) -> Tuple[int, Dict, str]:
        if path == "/ok":
            return 200, {"Content-Type": "text/html"}, "<html><title>ok</title></html>"
        return 404, {"Content-Type": "text/html"}, "<html><title>gone</title></html>"

    def _html(self, status: int, text: str, extra: Optional[Dict] = None) -> Tuple[int, Dict, str]:
        headers: Dict = {"Content-Type": "text/html; charset=utf-8"}
        if self.fixed:
            headers.update({"Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'",
                            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
                            "Permissions-Policy": "camera=()"})
        headers.update(extra or {})
        return status, headers, text

    def _routes(self, path: str, headers) -> Tuple[int, Dict, object]:
        b, o = self.base, self.other_base
        nav = ('<a href="#main">Skip to content</a><nav><a href="/">Home</a> <a href="/about">About</a> '
               '<a href="/privacy">Privacy policy</a></nav><main id="main">')
        if path == "/robots.txt":
            return 200, {"Content-Type": "text/plain"}, f"User-agent: *\nDisallow: /private/\n\nSitemap: {b}/sitemap.xml\n"
        if path == "/sitemap.xml":
            urls = ["/", "/about", "/noindex", "/orphan"] + ([] if self.fixed else ["/gone"])
            locs = "".join(f"<url><loc>{b}{u}</loc></url>" for u in urls)
            return 200, {"Content-Type": "application/xml"}, f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{locs}</urlset>'
        if path == "/":
            ld = '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"Test"}</script>'
            tracker = "" if self.fixed else '<script async src="https://www.googletagmanager.com/gtag/js?id=G-TEST"></script>'
            body = (nav + "<h1>Welcome to the test site</h1><h2>What we do</h2><p>Words.</p>"
                    f'<a href="/bad">Bad page</a> <a href="/broken-links">Links page</a> <a href="/private/secret">Secret</a> '
                    f'<a href="/docs/file.pdf">Brochure</a> <a href="{o}/ok">Partner</a> <a href="{o}/dead">Old partner</a>'
                    '<img src="/img/ok.png" alt="Logo" width="10" height="10"></main>')
            extra = {} if self.fixed else {"Set-Cookie": ["_ga=GA1.1.123; Path=/", "sessionid=abc; Path=/"]}
            return self._html(200, page("Test site home page", body, base=b, path="/", head=ld + tracker), extra)
        if path == "/about":
            body = nav + '<h1>About the test site</h1><p>About.</p><a href="/huge">Big page</a></main>'
            return self._html(200, page("About the test site", body, base=b, path="/about"))
        if path == "/privacy":
            return self._html(200, page("Privacy policy of the test site", nav + "<h1>Privacy</h1></main>", base=b, path="/privacy"))
        if path == "/orphan":
            return self._html(200, page("Orphan page of the test site", "<h1>Orphan</h1>", base=b, path="/orphan"))
        if path == "/noindex":
            return self._html(200, page("Hidden page of the test site", "<h1>Hidden</h1>", base=b, path="/noindex",
                                        head='<meta name="robots" content="noindex">'))
        if path == "/huge":
            filler = "<p>" + ("lorem ipsum dolor sit amet " * 40) + "</p>"
            return self._html(200, page("A very large page of the test site", "<h1>Huge</h1>" + filler * 600, base=b, path="/huge"))
        if path == "/bad":
            if self.fixed:
                return self._html(200, page("A page that used to be bad", "<h1>Fixed</h1>", base=b, path="/bad"))
            html = ("<!doctype html><html><head>"
                    '<script src="/js/app.js"></script>'
                    '<script src="https://connect.facebook.net/en_US/fbevents.js"></script>'
                    '<script type="application/ld+json">{not json</script>'
                    '<meta name="viewport" content="width=device-width, user-scalable=no">'
                    "</head><body>"
                    '<h1>One</h1><h1>Two</h1><h4>Skipped</h4>'
                    '<img src="/img/ok.png"><a href="/about"></a><button></button>'
                    '<form><input type="text" name="email" placeholder="Email"><input type="password" name="pw"></form>'
                    '<p style="color:#777;background-color:#888">grey on grey</p>'
                    '<div id="x"></div><div id="x"></div><span tabindex="3">tab</span>'
                    '<audio src="/a.mp3" autoplay></audio>'
                    '<iframe src="https://www.youtube.com/embed/abc"></iframe>'
                    "</body></html>")
            return self._html(200, html)
        if path == "/broken-links":
            if self.fixed:
                body = nav + '<h1>Links</h1><a href="/about">About</a></main>'
            else:
                body = (nav + '<h1>Links</h1><a href="/missing">Missing</a> <a href="/old">Old</a> '
                        '<a href="/moved">Moved</a><img src="/img/missing.png" alt="gone" width="1" height="1"></main>')
            return self._html(200, page("Links page of the test site", body, base=b, path="/broken-links"))
        if path == "/old":
            return 301, {"Location": "/older"}, ""
        if path == "/older":
            return 301, {"Location": "/about"}, ""
        if path == "/moved":
            return 301, {"Location": f"{b}/about"}, ""
        if path == "/docs/file.pdf":
            return 200, {"Content-Type": "application/pdf"}, b"%PDF-1.4"
        if path == "/img/ok.png":
            return 200, {"Content-Type": "image/png", **({"Cache-Control": "max-age=31536000"} if self.fixed else {})}, b"\x89PNG"
        if path == "/js/app.js":
            return 200, {"Content-Type": "text/javascript"}, "1"
        return self._html(404, "<html><title>Not found</title><h1>404</h1></html>")
