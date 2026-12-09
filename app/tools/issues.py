"""Tools to page through an audit's issues and to check one page right now."""

from kit import Result, Tool, ToolError, boolean, integer, obj, string
from kit.text import clip, more, table

from ..rules import CATEGORIES, LABELS, RULES, SEVERITIES
from ..urls import short


class ListIssues(Tool):
    name = "list_issues"
    title = "Audit issues"
    description = ("List an audit's issues, worst first, filtered by category, severity, rule or page, with the "
                   "plain-language fix for each kind. Paged: pass offset for more.")
    input_schema = obj({
        "audit_id": string("The audit id, like a1b2c3. Leave out for the latest audit."),
        "category": string("Only this category.", enum=CATEGORIES),
        "severity": string("Only this severity.", enum=SEVERITIES),
        "rule": string("Only this rule, like seo.title_missing (get_audit lists them)."),
        "page": string("Only pages whose address contains this text, like /blog."),
        "limit": integer("How many issues to show.", minimum=1, maximum=200, default=30),
        "offset": integer("How many to skip, for the next page.", minimum=0, default=0),
    })
    read_only = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        rule = args.get("rule", "").strip()
        if rule and rule not in RULES:
            near = [r for r in RULES if rule.split(".")[-1] in r][:5]
            raise ToolError(f"There is no rule '{rule}'." + (f" Did you mean {', '.join(near)}?" if near else " get_audit lists the rules found."))
        rows, total, audit = self.doctor.issues(args.get("audit_id", ""), args.get("category", ""),
                                                args.get("severity", ""), args.get("page", ""), rule,
                                                args["limit"], args["offset"])
        if not rows:
            return Result(f"No issues in audit {audit['id']} match.", data={"issues": [], "total": total})
        shown = [{"sev": r["severity"], "rule": r["rule"], "page": short(r["url"], audit["site"]),
                  "detail": clip(r["detail"], 120)} for r in rows]
        fixes = [f"{r}: {RULES[r].fix}" for r in dict.fromkeys(x["rule"] for x in rows)]
        text = "\n".join(filter(None, [
            f"{total} issues in audit {audit['id']} of {audit['site']}.",
            table(shown, [("sev", "severity"), "rule", "page", "detail"]),
            more(len(rows), total, args["offset"], "issues"),
            "How to fix:", "\n".join(fixes)]))
        return Result(text, data={"issues": rows, "total": total})


class CheckPage(Tool):
    name = "check_page"
    title = "Check one page now"
    description = ("Fetch one web page now and run every check on it (SEO, accessibility, security headers and "
                   "cookies, trackers, performance, and its links). Gives back its score and each problem with "
                   "its fix. Use it to verify a fix without a full audit.")
    input_schema = obj({
        "url": string("The page's full address, like https://example.com/contact.", max_length=2000),
        "check_links": boolean("Also check the links on the page (up to 40 to other sites).", default=True),
    }, required=["url"])
    read_only = True
    open_world = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        got = self.doctor.check_page(args["url"], args["check_links"])
        head = (f"{got['url']}: {got['grade']} ({got['score']}/100), status {got['status']}, "
                f"{got['ms']} ms, {got['bytes'] // 1024} KB.")
        cats = ", ".join(f"{LABELS[c]} {got['scores'][c]}" for c in CATEGORIES)
        if not got["groups"]:
            return Result(f"{head}\n{cats}\nNo problems found.", data=got)
        rows = [{"sev": g["severity"], "issue": g["title"],
                 "detail": clip("; ".join(p["detail"] for p in g["pages"] if p["detail"]), 110)} for g in got["groups"]]
        fixes = "\n".join(f"- {g['title']}: {g['fix']}" for g in got["groups"])
        return Result(f"{head}\n{cats}\n" + table(rows, [("sev", "severity"), "issue", "detail"]) + "\nHow to fix:\n" + fixes,
                      data=got)
