"""Tests for the tools over MCP, the events, watching, report export and the page's routes, with the local test site and a recording AGI."""

import csv
import io
import json
import shutil
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import main
from kit import RecordingAgi
from kit.testing import Client, config, tool_problems
from tests.site import Site

HERE = Path(__file__).resolve().parent.parent
TOOLS = ["start_audit", "get_audit", "list_issues", "check_page", "compare_audits", "export_report", "list_audits",
         "watch_site", "unwatch_site", "get_status", "get_job", "cancel_job"]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Site().start()

    @classmethod
    def tearDownClass(cls):
        cls.site.stop()

    def setUp(self):
        self.site.fixed = False
        self.tmp = Path(tempfile.mkdtemp())
        self.agi = RecordingAgi()
        self.cfg = config(self.tmp, HERE, crawl_delay_ms="0", timeout_s="5")
        self.app = main.build(self.cfg, agi=self.agi, cert_check=lambda h, p: (None, ""))
        self.doctor = self.app.doctor
        self.c = Client(self.app)

    def tearDown(self):
        for job in self.doctor.jobs.running():
            job.cancel()
            job.finished.wait(10)
        self.doctor.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def audit(self) -> str:
        text = self.c.text("start_audit", {"url": self.site.base + "/"})
        self.assertIn("grade", text)
        return self.doctor.db.latest()["id"]


class Contract(Base):
    def test_tools_listed_and_clean(self):
        names = [t["name"] for t in self.c.rpc("tools/list")["tools"]]
        self.assertEqual(names, TOOLS)
        self.assertEqual(tool_problems(self.app), [])
        reads = {t.name for t in self.app.tools if t.read_only}
        self.assertTrue({"get_audit", "list_issues", "check_page", "compare_audits", "list_audits", "get_status"} <= reads)


class AuditTools(Base):
    def test_audit_then_read_it(self):
        audit_id = self.audit()
        text = self.c.text("get_audit", {"audit_id": audit_id})
        self.assertIn("Fix these first", text)
        self.assertIn("Security", text)
        self.assertIn(audit_id, self.c.text("get_audit", {}))
        self.assertIn(audit_id, self.c.text("list_audits", {}))
        self.assertEqual(self.agi.types(), ["audit_done"])
        self.assertEqual(self.agi.events[0]["key"], audit_id)

    def test_list_issues_filters_and_pages(self):
        audit_id = self.audit()
        text = self.c.text("list_issues", {"audit_id": audit_id, "category": "links", "limit": 2})
        self.assertIn("links.", text)
        self.assertIn("Pass offset=2", text)
        self.assertIn("How to fix", text)
        text = self.c.text("list_issues", {"rule": "links.broken_internal"})
        self.assertIn("/missing (404)", text)
        self.assertIn("/bad", self.c.text("list_issues", {"page": "/bad", "severity": "critical"}))
        self.assertIn("no rule", self.c.error("list_issues", {"rule": "seo.nope"}))
        self.assertIn("must be one of", self.c.error("list_issues", {"category": "colour"}))

    def test_bad_inputs(self):
        self.assertIn("not a web address", self.c.error("start_audit", {"url": "not a url"}))
        self.assertIn("'url' is required", self.c.error("start_audit", {}))
        self.assertIn("No audits yet", self.c.error("get_audit", {}))
        self.assertIn("There is no audit", self.c.error("get_audit", {"audit_id": "zzz"}))
        self.assertIn("No finished audits", self.c.error("compare_audits", {}))

    def test_unreachable_site_fails_clearly(self):
        text = self.c.error("start_audit", {"url": "http://127.0.0.1:9/"})
        self.assertIn("could not reach", text)
        self.assertEqual(self.doctor.db.latest()["state"], "failed")

    def test_check_page(self):
        text = self.c.text("check_page", {"url": self.site.base + "/broken-links"})
        self.assertIn("Broken links to your own pages", text)
        self.assertIn("How to fix", text)
        self.assertIn("must be true or false", self.c.error("check_page", {"url": self.site.base, "check_links": "maybe"}))

    def test_compare_after_a_fix_and_score_drop_event(self):
        first = self.audit()
        self.site.fixed = True
        second = self.audit()
        text = self.c.text("compare_audits", {})
        self.assertIn(f"on audit {first}", text)
        self.assertIn("Better (fixed)", text)
        self.assertIn("links.broken_internal", text)
        got = self.doctor.compare(first, second)
        self.assertGreater(got["delta"], 0)
        self.site.fixed = False
        self.audit()
        self.assertIn("score_dropped", self.agi.types())

    def test_export_report(self):
        self.audit()
        out = self.tmp / "reports"
        result = self.c.call("export_report", {"out_dir": str(out)})
        self.assertFalse(result.get("isError"))
        files = sorted(out.iterdir())
        self.assertEqual(sorted(f.suffix for f in files), [".csv", ".html", ".md", ".svg"])
        html = next(f for f in files if f.suffix == ".html").read_text(encoding="utf-8")
        self.assertIn("How to fix", html)
        self.assertIn("<svg", html)
        rows = list(csv.DictReader(io.StringIO(next(f for f in files if f.suffix == ".csv").read_text(encoding="utf-8"))))
        self.assertTrue(any(r["rule"] == "links.broken_internal" for r in rows))
        svg = ET.fromstring(next(f for f in files if f.suffix == ".svg").read_text(encoding="utf-8"))
        self.assertTrue(svg.tag.endswith("svg"))
        md = next(f for f in files if f.suffix == ".md").read_text(encoding="utf-8")
        self.assertIn("## Fix these first", md)
        only = self.c.text("export_report", {"formats": ["svg"]})
        self.assertIn("scorecard.svg", only)
        self.assertTrue(Path(only.splitlines()[1]).is_file())


class Watching(Base):
    def test_watch_tick_and_unwatch(self):
        text = self.c.text("watch_site", {"url": self.site.base + "/", "every_days": 7})
        self.assertIn("Watching 127.0.0.1", text)
        started = self.doctor.tick(time.time() + 120)
        self.assertEqual(len(started), 1)
        job = self.doctor.jobs.get(self.doctor.db.get(started[0])["job"])
        self.assertTrue(job.finished.wait(60))
        self.assertEqual(self.doctor.db.get(started[0])["source"], "watch")
        self.assertEqual(self.doctor.tick(time.time() + 120), [])
        self.assertIn("Watched:", self.c.text("get_status"))
        self.assertIn("Stopped watching", self.c.text("unwatch_site", {"url": self.site.base + "/"}))
        self.assertIn("was not being watched", self.c.error("unwatch_site", {"url": "example.com"}))

    def test_cert_expiring_event(self):
        self.doctor.db.create("a1", "https://example.com/", "example.com", 10)
        self.doctor.db.finish("a1", "done", 90, "A", {}, {"pages": 1, "cert_days": 5}, [], [])
        self.doctor._announce(self.doctor.db.get("a1"))
        self.assertIn("cert_expiring", self.agi.types())
        self.assertIn("5 days", self.agi.events[-1]["text"])

    def test_cancel_job(self):
        slow = main.build(config(self.tmp / "slow", HERE, crawl_delay_ms="400", timeout_s="5"), agi=RecordingAgi())
        audit_id, job = slow.doctor.start(self.site.base + "/")
        self.assertIn("already running", Client(slow).error("start_audit", {"url": self.site.base}))
        text = Client(slow).text("cancel_job", {"id": job.id})
        self.assertIn(job.id, text)
        self.assertTrue(job.finished.wait(20))
        self.assertEqual(slow.doctor.db.get(audit_id)["state"], "cancelled")
        slow.doctor.db.close()


class Page(Base):
    def test_page_and_routes(self):
        page = self.c.request("GET", "/ui/")
        self.assertEqual(page.status, 200)
        body = page.body.decode()
        self.assertIn('src="static/app.js"', body)
        self.assertIn('href="static/app.css"', body)
        self.assertEqual(self.c.request("GET", "/ui/static/app.js").status, 200)
        self.assertEqual(self.c.request("GET", "/ui/", key=None).status, 401)
        meta = self.c.get("api/meta")
        self.assertEqual(len(meta["categories"]), 6)
        self.assertEqual(self.c.get("api/audits")["audits"], [])
        started = self.c.post("api/audits", {"url": self.site.base + "/"})
        job = self.doctor.jobs.get(started["job_id"])
        self.assertTrue(job.finished.wait(60))
        one = self.c.get(f"api/audits/{started['audit_id']}")
        self.assertEqual(one["state"], "done")
        self.assertEqual(set(one["scores"]), {"seo", "accessibility", "links", "security", "privacy", "performance"})
        groups = self.c.get(f"api/audits/{started['audit_id']}/issues")["groups"]
        self.assertTrue(groups and all(g["fix"] for g in groups))
        svg = self.c.request("GET", f"/ui/api/audits/{started['audit_id']}/scorecard.svg")
        self.assertEqual(svg.content_type, "image/svg+xml")
        ET.fromstring(svg.body)
        files = self.c.post(f"api/audits/{started['audit_id']}/export", {"out_dir": str(self.tmp / "x")})["files"]
        self.assertEqual(len(files), 4)
        checked = self.c.post("api/check", {"url": self.site.base + "/about", "check_links": False})
        self.assertIn("groups", checked)
        self.assertEqual(self.c.post("api/watches", {"url": self.site.base})["site"], self.site.base[7:])
        self.assertEqual(len(self.c.get("api/watches")["watches"]), 1)
        self.c.post("api/watches/remove", {"site": self.site.base[7:]})
        self.assertEqual(self.c.get("api/watches")["watches"], [])
        bad = self.c.request("POST", "/ui/api/audits", json_body={"url": "::"})
        self.assertEqual(bad.status, 400)
        self.assertIn("error", json.loads(bad.body))


if __name__ == "__main__":
    unittest.main()
