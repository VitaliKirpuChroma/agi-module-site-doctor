"""Tests for whole audits on the local test site: polite crawling, robots.txt and the sitemap, link and file checks, site-wide findings, the certificate, limits and cancelling."""

import threading
import unittest

from app.audit import SiteAudit
from app.settings import AuditSettings
from tests.site import Site


def settings(**over) -> AuditSettings:
    return AuditSettings(**{"delay": 0.0, "timeout": 5.0, "user_agent": "SINNON-SiteDoctor/9.9.9", **over})


class FullAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Site().start()
        cls.out = SiteAudit(cls.site.base + "/", settings(), cert_check=lambda h, p: (None, "")).run()
        cls.found = {}
        for rule, url, detail in cls.out.findings:
            cls.found.setdefault(rule, []).append((url.replace(cls.site.base, ""), detail))

    @classmethod
    def tearDownClass(cls):
        cls.site.stop()

    def test_respects_robots_and_identifies_itself(self):
        paths = self.site.paths()
        self.assertNotIn("/private/secret", paths)
        self.assertIn("/robots.txt", paths)
        self.assertTrue(all(ua.startswith("SINNON-SiteDoctor/9.9.9") for _, _, ua in self.site.requests))
        self.assertEqual(self.out.stats["robots_blocked"], 1)

    def test_sitemap_seeds_and_problems(self):
        crawled = {p.url.replace(self.site.base, "") for p in self.out.pages}
        self.assertIn("/orphan", crawled)
        self.assertIn("/gone (404)", self.found["seo.sitemap_problem"][0][1])
        self.assertEqual(self.found["seo.noindex"], [("/noindex", "it is in your sitemap")])

    def test_links(self):
        self.assertIn("/missing (404)", self.found["links.broken_internal"][0][1])
        self.assertIn("301 -> 301 -> 200", self.found["links.redirect_chain"][0][1])
        self.assertIn("/moved -> /about", self.found["links.redirect"][0][1])
        self.assertIn("/dead (404)", self.found["links.broken_external"][0][1])
        missing = " ".join(d for _, d in self.found["links.broken_resource"])
        self.assertIn("/img/missing.png (404)", missing)
        self.assertEqual(self.out.stats["external_checked"], 2)

    def test_only_html_is_parsed(self):
        kinds = {p.url.replace(self.site.base, ""): p.kind for p in self.out.pages}
        self.assertNotIn("/docs/file.pdf", kinds)
        self.assertIn(("HEAD", "/docs/file.pdf"), {(m, p) for m, p, _ in self.site.requests})
        self.assertEqual(kinds["/old"], "redirect")

    def test_page_families_reach_the_audit(self):
        for rule in ("seo.title_missing", "a11y.contrast", "sec.no_https", "sec.password_http", "privacy.tracking_cookies",
                     "privacy.no_consent", "perf.render_blocking", "perf.no_caching", "seo.huge_page"):
            self.assertIn(rule, self.found, rule)
        self.assertNotIn("privacy.policy_missing", self.found)
        self.assertNotIn("seo.structured_data_missing", self.found)
        self.assertEqual(self.out.stats["trackers"], ["Google Analytics", "Meta Pixel"])

    def test_limits(self):
        small = SiteAudit(self.site.base + "/", settings(check_external=False), max_pages=3).run()
        self.assertLessEqual(len(small.pages), 3)
        self.assertGreater(small.stats["skipped"], 0)
        shallow = SiteAudit(self.site.base + "/about", settings(max_depth=0, check_external=False)).run()
        self.assertNotIn("/huge", {p.url.replace(self.site.base, "") for p in shallow.pages})


class SiteWide(unittest.TestCase):
    def test_certificate(self):
        def findings(result):
            audit = SiteAudit("https://example.com/", settings(cert_warn_days=21), cert_check=lambda h, p: result)
            audit._certificate()
            return {r: d for r, _, d in audit.findings}, audit.stats.get("cert_days")
        self.assertEqual(findings((10, "")), ({"sec.cert_expiring": "10 days left"}, 10))
        self.assertEqual(findings((90, "")), ({}, 90))
        self.assertIn("sec.cert_invalid", findings((-2, ""))[0])
        self.assertIn("sec.cert_invalid", findings((None, "certificate not trusted: self signed"))[0])

    def test_duplicates_robots_and_missing_files(self):
        site = Site()
        site._routes = lambda path, headers: (
            (404, {"Content-Type": "text/plain"}, "no") if path in ("/robots.txt", "/sitemap.xml") else
            (200, {"Content-Type": "text/html"}, '<html lang="en"><title>Same title on every page here</title>'
             '<a href="/one">one</a><a href="/two">two</a></html>'))
        site.start()
        try:
            out = SiteAudit(site.base + "/", settings(check_external=False)).run()
        finally:
            site.stop()
        rules = {r for r, _, _ in out.findings}
        self.assertTrue({"seo.robots_missing", "seo.sitemap_missing", "seo.title_duplicate",
                         "seo.structured_data_missing", "privacy.policy_missing"} <= rules)

    def test_unreachable_site(self):
        with self.assertRaises(ConnectionError):
            SiteAudit("http://127.0.0.1:9/", settings(timeout=2.0)).run()

    def test_cancel_keeps_partial_results(self):
        site = Site().start()
        stop = threading.Event()
        try:
            audit = SiteAudit(site.base + "/", settings(delay=0.2), cancelled=stop.is_set,
                              progress=lambda d, t, m: stop.set() if d >= 1 else None)
            out = audit.run()
        finally:
            site.stop()
        self.assertTrue(out.stats.get("cancelled"))
        self.assertGreaterEqual(len(out.pages), 1)


if __name__ == "__main__":
    unittest.main()
