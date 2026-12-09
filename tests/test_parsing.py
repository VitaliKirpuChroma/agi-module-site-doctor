"""Tests for the building blocks: URLs, the HTML reader, contrast, robots.txt and sitemaps, the polite fetcher and certificates."""

import gzip
import ssl
import time
import unittest

from app.contrast import inline_pair, parse_color, ratio
from app.fetch import Fetched, HostGate, _inflate, days_left
from app.htmldoc import parse
from app.robots import Robots, parse_sitemap
from app.urls import looks_like_page, normalize, registrable, same_site, site_key, start_url


class Urls(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("../b?x=1#top", "https://Example.com:443/a/c"), "https://example.com/b?x=1")
        self.assertEqual(normalize("http://example.com:80"), "http://example.com/")
        self.assertIsNone(normalize("mailto:a@b.c"))
        self.assertIsNone(normalize("#top"))
        self.assertIsNone(normalize("javascript:void(0)"))

    def test_start_url(self):
        self.assertEqual(start_url("example.com"), "https://example.com/")
        for bad in ("", "not a url", "ftp://x.com"):
            with self.assertRaises(ValueError):
                start_url(bad)

    def test_site_identity(self):
        self.assertEqual(site_key("https://www.example.com/a"), "example.com")
        self.assertTrue(same_site("http://example.com/x", "example.com"))
        self.assertFalse(same_site("http://example.com:8080/x", "example.com"))
        self.assertEqual(registrable("cdn.shop.co.uk"), "shop.co.uk")
        self.assertFalse(looks_like_page("https://x.com/a.pdf"))
        self.assertTrue(looks_like_page("https://x.com/blog/post"))


class HtmlDoc(unittest.TestCase):
    def test_reads_what_checks_need(self):
        doc = parse("""<html lang="fi"><head><title>Hi there</title><meta name="description" content="d">
            <script src="/a.js"></script><script defer src="/b.js"></script>
            <script type="application/ld+json">{"@context":"https://schema.org"}</script></head>
            <body><h1>Top</h1><svg><title>icon</title></svg><a href="/x"><img src="i.png" alt="Logo"></a>
            <a href="/y" aria-label="Close"></a><a href="/z"> </a><label for="e">Email</label><input id="e">
            <label>Name <input name="n"></label><input name="bare"><input type="hidden" name="h">
            <button><svg aria-label="Menu"></svg></button><img src="d.png" alt=""></body></html>""")
        self.assertEqual(doc.lang, "fi")
        self.assertEqual(doc.titles, ["Hi there"])
        self.assertEqual(doc.meta("description"), "d")
        self.assertEqual([s["in_head"] for s in doc.scripts if s["src"]], ["1", "1"])
        self.assertEqual(len(doc.json_ld()), 1)
        self.assertEqual([a["text"] for a in doc.anchors], ["Logo", "", ""])
        self.assertEqual(doc.anchors[1]["aria"], "Close")
        self.assertEqual(doc.buttons[0]["text"], "Menu")
        self.assertEqual([c["name"] or c["id"] for c in doc.controls], ["e", "n", "bare"])
        self.assertEqual(doc.controls[1]["wrapped"], "1")
        self.assertIn("e", doc.labels_for)
        self.assertEqual([i["alt"] for i in doc.images], ["Logo", ""])

    def test_broken_html_does_not_crash(self):
        doc = parse("<html><body><a href='/a'>one<div><h2>x</a></h2><p unclosed")
        self.assertEqual(doc.anchors[0]["text"], "one x")


class Contrast(unittest.TestCase):
    def test_colours(self):
        self.assertEqual(parse_color("#fff"), (255, 255, 255))
        self.assertEqual(parse_color("rgb(0, 0, 0)"), (0, 0, 0))
        self.assertIsNone(parse_color("rgba(0,0,0,0.5)"))
        self.assertAlmostEqual(ratio((0, 0, 0), (255, 255, 255)), 21, places=1)

    def test_inline_pair(self):
        fg, bg, r = inline_pair("color: #777; background-color: #888")
        self.assertLess(r, 4.5)
        self.assertIsNone(inline_pair("color: red"))


class RobotsAndSitemaps(unittest.TestCase):
    def test_robots(self):
        r = Robots("User-agent: *\nDisallow: /private/\nCrawl-delay: 2\nSitemap: https://x.com/s.xml\n", 200, "SINNON-SiteDoctor/1")
        self.assertFalse(r.allowed("https://x.com/private/a"))
        self.assertTrue(r.allowed("https://x.com/public"))
        self.assertEqual(r.sitemaps, ["https://x.com/s.xml"])
        self.assertEqual(r.crawl_delay, 2.0)
        self.assertTrue(Robots("User-agent: *\nDisallow: /\n", 200, "a").blocks_everyone("https://x.com/"))
        self.assertTrue(Robots(None, 404, "a").allowed("https://x.com/anything"))

    def test_sitemaps(self):
        urlset = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://x.com/a</loc></url></urlset>'
        self.assertEqual(parse_sitemap(urlset), (["https://x.com/a"], [], ""))
        index = b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>https://x.com/s1.xml</loc></sitemap></sitemapindex>'
        self.assertEqual(parse_sitemap(index)[1], ["https://x.com/s1.xml"])
        self.assertEqual(parse_sitemap(gzip.compress(urlset))[0], ["https://x.com/a"])
        self.assertIn("not valid XML", parse_sitemap(b"<html>")[2])
        self.assertIn("not a sitemap", parse_sitemap(b"<html></html>")[2])


class Fetching(unittest.TestCase):
    def test_gate_spaces_requests_per_host(self):
        now = [100.0]
        slept = []
        gate = HostGate(0.5, sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)), clock=lambda: now[0])
        gate.wait("a.com")
        gate.wait("a.com")
        gate.wait("b.com")
        self.assertEqual(slept, [0.5])

    def test_inflate_and_text(self):
        self.assertEqual(_inflate(gzip.compress(b"hello"), "gzip", 100), b"hello")
        f = Fetched("u", headers={"content-type": "text/html; charset=iso-8859-1"}, body="é".encode("latin-1"))
        self.assertEqual(f.text(), "é")
        self.assertTrue(f.is_html)

    def test_days_left(self):
        future = time.time() + 10 * 86400 + 60
        stamp = time.strftime("%b %d %H:%M:%S %Y GMT", time.gmtime(future))
        self.assertEqual(days_left({"notAfter": stamp}), 10)
        self.assertIsNone(days_left({}))
        self.assertTrue(ssl.cert_time_to_seconds(stamp) > time.time())


if __name__ == "__main__":
    unittest.main()
