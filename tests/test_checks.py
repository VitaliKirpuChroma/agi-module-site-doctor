"""Tests for each check family on hand-made pages, and for scoring and grouping."""

import unittest

from app import checks
from app.checks import a11y, perf, privacy, security, seo
from app.fetch import Fetched
from app.page import Page
from app.rules import CATEGORIES, RULES, SEVERITIES
from app.scoring import grade, score
from app.summary import compare, group
from app.urls import site_key

GOOD = """<!doctype html><html lang="en"><head><title>A good page title for tests</title>
<meta name="description" content="A description that is long enough to be useful in search results for this page here.">
<link rel="canonical" href="https://example.com/">
<meta property="og:title" content="t"><meta property="og:description" content="d"><meta property="og:image" content="https://example.com/i.png">
<meta name="twitter:card" content="summary"><script defer src="/app.js"></script>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebSite"}</script></head>
<body><h1>Hello</h1><h2>Part</h2><img src="/i.png" alt="x" width="1" height="1"><a href="/a">A link</a></body></html>"""
SAFE = {"Strict-Transport-Security": "max-age=31536000", "Content-Security-Policy": "default-src 'self'; frame-ancestors 'self'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=()",
        "Content-Encoding": "gzip"}


def make(html: str, url: str = "https://example.com/", headers=None, cookies=None, elapsed: float = 0.1) -> Page:
    f = Fetched(url, final_url=url, status=200, headers={k.lower(): v for k, v in (headers or {}).items()},
                cookies=list(cookies or []), body=html.encode("utf-8"), elapsed=elapsed)
    return Page.build(f, site_key(url))


def rules_of(found):
    return {r for r, _ in found}


class Catalogue(unittest.TestCase):
    def test_every_rule_is_complete(self):
        for r in RULES.values():
            self.assertIn(r.category, CATEGORIES, r.id)
            self.assertIn(r.severity, SEVERITIES, r.id)
            self.assertGreater(len(r.fix), 30, r.id)

    def test_a_good_page_is_clean(self):
        self.assertEqual(checks.run(make(GOOD, headers=SAFE)), [])


class Seo(unittest.TestCase):
    def test_finds_seo_problems(self):
        html = """<html><head><meta name="robots" content="noindex"><link rel="canonical" href="https://other.com/">
            <link rel="alternate" hreflang="english" href="/en"><script type="application/ld+json">{bad</script></head>
            <body><h1>a</h1><h1>b</h1><h3>c</h3><img src="x.png"></body></html>"""
        page = make(html, elapsed=3.0)
        got = rules_of(seo.check(page))
        for rule in ("seo.title_missing", "seo.description_missing", "seo.h1_multiple", "seo.heading_order",
                     "seo.canonical_problem", "seo.hreflang", "seo.img_alt", "seo.open_graph", "seo.twitter_card",
                     "seo.structured_data_invalid", "seo.slow_page"):
            self.assertIn(rule, got)
        self.assertTrue(page.facts["noindex"])

    def test_lengths_and_size(self):
        page = make("<title>Hi</title><meta name='description' content='short'><h1>x</h1>" + "x" * 600_000)
        got = rules_of(seo.check(page))
        self.assertTrue({"seo.title_length", "seo.description_length", "seo.huge_page"} <= got)


class Accessibility(unittest.TestCase):
    def test_finds_a11y_problems(self):
        html = """<html lang="english-ish!"><head><meta name="viewport" content="maximum-scale=1"></head><body>
            <img src="a.png"><a href="/x"></a><button></button><input name="q"><span style="color:#999;background:#aaa">x</span>
            <i id="d"></i><b id="d"></b><div tabindex="2"></div><video autoplay src="v.mp4"></video><iframe src="/m"></iframe></body></html>"""
        got = rules_of(a11y.check(make(html)))
        for rule in ("a11y.img_alt", "a11y.link_empty", "a11y.button_empty", "a11y.input_label", "a11y.lang", "a11y.contrast",
                     "a11y.duplicate_id", "a11y.tabindex", "a11y.autoplay", "a11y.iframe_title", "a11y.zoom_disabled"):
            self.assertIn(rule, got)

    def test_skip_link(self):
        links = "".join(f'<a href="/p{i}">Page {i}</a>' for i in range(20))
        self.assertIn("a11y.skip_link", rules_of(a11y.check(make(f"<html lang=en><nav>{links}</nav></html>"))))
        ok = f'<html lang=en><a href="#main">Skip to content</a><nav>{links}</nav></html>'
        self.assertNotIn("a11y.skip_link", rules_of(a11y.check(make(ok))))

    def test_labelled_fields_pass(self):
        html = '<html lang="en"><label for="a">A</label><input id="a"><input aria-label="B"><img src="x" alt=""></html>'
        self.assertEqual(a11y.check(make(html)), [])


class Security(unittest.TestCase):
    def test_missing_headers_on_https(self):
        got = rules_of(security.check(make(GOOD, headers={"Server": "Apache/2.4.1", "X-Powered-By": "PHP/8"})))
        for rule in ("sec.hsts", "sec.csp", "sec.nosniff", "sec.framing", "sec.referrer_policy", "sec.permissions_policy",
                     "sec.server_banner"):
            self.assertIn(rule, got)

    def test_http_page_with_password(self):
        got = rules_of(security.check(make('<input type="password">', url="http://example.com/")))
        self.assertTrue({"sec.no_https", "sec.password_http"} <= got)

    def test_cookies_mixed_content_and_weak_csp(self):
        page = make('<img src="http://cdn.example.com/a.png"><form action="http://example.com/post"></form>',
                    headers=dict(SAFE, **{"Content-Security-Policy": "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'"}),
                    cookies=["sessionid=1; Path=/", "pref=dark; Secure; SameSite=Lax"])
        found = dict(security.check(page))
        self.assertIn("sessionid", found["sec.cookie_secure"])
        self.assertIn("sessionid", found["sec.cookie_httponly"])
        self.assertNotIn("pref", found["sec.cookie_samesite"])
        self.assertIn("2 files", found["sec.mixed_content"])
        self.assertIn("'unsafe-inline'", found["sec.csp_weak"])

    def test_short_hsts(self):
        found = dict(security.check(make(GOOD, headers=dict(SAFE, **{"Strict-Transport-Security": "max-age=300"}))))
        self.assertIn("300", found["sec.hsts"])


class Privacy(unittest.TestCase):
    def test_trackers_without_consent(self):
        html = """<script async src="https://www.googletagmanager.com/gtag/js?id=G-1"></script>
            <script>!function(f,b,e,v,n,t,s){};fbq('init', '123');</script>
            <iframe src="https://www.youtube.com/embed/x" title="v"></iframe>"""
        page = make(html, cookies=["_ga=1; Path=/", "_fbp=2"])
        found = dict(privacy.check(page))
        self.assertIn("Google Analytics", found["privacy.trackers"])
        self.assertIn("Meta Pixel", found["privacy.trackers"])
        self.assertIn("privacy.no_consent", found)
        self.assertIn("_ga (Google Analytics)", found["privacy.tracking_cookies"])
        self.assertIn("privacy.youtube", found)

    def test_consent_tool_quiets_the_warning(self):
        html = ('<script src="https://consent.cookiebot.com/uc.js"></script>'
                '<script src="https://www.googletagmanager.com/gtag/js?id=G-1"></script>')
        got = rules_of(privacy.check(make(html)))
        self.assertIn("privacy.trackers", got)
        self.assertNotIn("privacy.no_consent", got)

    def test_many_third_parties(self):
        imgs = "".join(f'<img src="https://cdn{i}.site{i}.com/x.png" alt="">' for i in range(9))
        page = make(imgs)
        self.assertIn("privacy.third_parties", rules_of(privacy.check(page)))
        self.assertEqual(len(page.facts["third_parties"]), 9)


class Performance(unittest.TestCase):
    def test_performance_hygiene(self):
        imgs = "".join(f'<img src="/i{i}.png" alt="">' for i in range(55))
        html = "<html><head><script src='/a.js'></script><script type=module src='/m.js'></script></head><body>" + imgs
        found = dict(perf.check(make(html + "x" * 2000)))
        self.assertIn("1 scripts", found["perf.render_blocking"])
        self.assertIn("55 of 55", found["perf.img_dimensions"])
        self.assertIn("perf.many_requests", found)
        self.assertIn("perf.no_compression", found)


class Scoring(unittest.TestCase):
    def test_clean_site_gets_a_plus(self):
        overall, letter, scores = score([], 10)
        self.assertEqual((overall, letter), (100, "A+"))
        self.assertEqual(set(scores), set(CATEGORIES))

    def test_spread_matters_and_critical_caps(self):
        one = score([("seo.h1_missing", "u1")], 10)[2]["seo"]
        all_ = score([("seo.h1_missing", f"u{i}") for i in range(10)], 10)[2]["seo"]
        self.assertGreater(one, all_)
        overall, letter, _ = score([("sec.no_https", "u1")], 1)
        self.assertLessEqual(overall, 79)
        self.assertNotIn(letter, ("A+", "A", "B"))
        self.assertEqual(grade(85), "B")
        self.assertEqual(grade(10), "F")

    def test_group_and_compare(self):
        old = [{"rule": "seo.h1_missing", "url": "a", "detail": ""}, {"rule": "links.broken_internal", "url": "a", "detail": "/x (404)"}]
        new = [{"rule": "seo.h1_missing", "url": "a", "detail": ""}, {"rule": "sec.csp", "url": "b", "detail": ""}]
        groups = group(old, 1)
        self.assertEqual(groups[0]["rule"], "links.broken_internal")
        got = compare({"id": "1", "score": 70, "scores": {"seo": 80}}, {"id": "2", "score": 75, "scores": {"seo": 90}}, old, new)
        self.assertEqual(got["delta"], 5)
        self.assertEqual([r["rule"] for r in got["fixed"]], ["links.broken_internal"])
        self.assertEqual([r["rule"] for r in got["new_issues"]], ["sec.csp"])
        self.assertEqual(got["still"], 1)


if __name__ == "__main__":
    unittest.main()
