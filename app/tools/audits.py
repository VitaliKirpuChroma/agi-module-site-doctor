"""Tools to start an audit, read its result and list past audits."""

from kit import Result, Tool, integer, obj, string
from kit.text import ago, more, table

from ..urls import site_key


class StartAudit(Tool):
    name = "start_audit"
    title = "Audit a website"
    description = ("Crawl a website politely (same site only, robots.txt respected) and check every page for SEO, "
                   "accessibility, broken links, security headers, trackers and performance. Runs in the background; "
                   "gives back the audit id and, when it finishes in time, the grade and the top issues.")
    input_schema = obj({
        "url": string("The site's address, like https://example.com (https:// is added when left out).", max_length=2000),
        "max_pages": integer("Most pages to crawl; leave out for the setting's value.", minimum=1, maximum=5000),
    }, required=["url"])
    open_world = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        audit_id, job = self.doctor.start(args["url"], args.get("max_pages"))
        result = self.doctor.jobs.watch(ctx, job, wait=20)
        if not job.finished.is_set():
            result.text = (f"Audit {audit_id} started. " + result.text +
                           f" Or call get_audit with audit_id \"{audit_id}\".")
        return result


class GetAudit(Tool):
    name = "get_audit"
    title = "Audit result"
    description = ("Get an audit's grade, the score of each category, issue counts and the issues to fix first "
                   "(or its progress while it runs). Without an id: the latest audit, or the latest of `site`.")
    input_schema = obj({
        "audit_id": string("The audit id start_audit gave, like a1b2c3. Leave out for the latest."),
        "site": string("Instead of an id: the latest audit of this site, like example.com."),
        "top": integer("How many top issues to list.", minimum=1, maximum=40, default=8),
    })
    read_only = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        audit = self.doctor.find(args.get("audit_id", ""), args.get("site", ""))
        return Result(self.doctor.describe(audit, args["top"]), data=self.doctor.summary(audit, args["top"]))


class ListAudits(Tool):
    name = "list_audits"
    title = "Past audits"
    description = "List past audits, newest first, with grade, score, pages and state; filter by site. Gives back their ids."
    input_schema = obj({
        "site": string("Only audits of this site, like example.com."),
        "limit": integer("How many to show.", minimum=1, maximum=100, default=20),
        "offset": integer("How many to skip, for the next page.", minimum=0, default=0),
    })
    read_only = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        site = args.get("site", "")
        key = site_key(self.doctor.address(site)) if site else ""
        rows, total = self.doctor.db.list(key, args["limit"], args["offset"])
        if not rows:
            return "No audits yet. Call start_audit with a site's address."
        shown = [{"id": r["id"], "site": r["site"], "grade": r["grade"] or "", "score": r["score"],
                  "pages": r["pages"], "state": r["state"], "when": ago(r["started"])} for r in rows]
        text = table(shown, ["id", "site", "grade", "score", "pages", "state", "when"])
        return Result("\n".join(filter(None, [f"{total} audits.", text, more(len(rows), total, args["offset"], "audits")])),
                      data={"audits": rows, "total": total})
