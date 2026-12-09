"""Tools to watch a site with regular re-audits, stop watching it, and see what the module is doing."""

import datetime

from kit import Result, Tool, ToolError, integer, number, obj, string
from kit.text import ago, table


def _when(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


class WatchSite(Tool):
    name = "watch_site"
    title = "Watch a site"
    description = ("Re-audit a site on a schedule (weekly by default) and send events when an audit finishes, the "
                   "score drops or the certificate is about to expire. Gives back when the next audit runs.")
    input_schema = obj({
        "url": string("The site's address, like https://example.com.", max_length=2000),
        "every_days": number("Days between audits; leave out for the setting's value.", minimum=0.01, maximum=365),
        "max_pages": integer("Most pages per audit; leave out for the setting's value.", minimum=1, maximum=5000),
    }, required=["url"])
    idempotent = True
    open_world = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        got = self.doctor.watch(args["url"], args.get("every_days"), args.get("max_pages"))
        return Result(f"Watching {got['site']} every {got['every_days']:g} days; the next audit runs {_when(got['next_at'])}. "
                      f"Automations can start on agi.<module>.score_dropped and cert_expiring.", data=got)


class UnwatchSite(Tool):
    name = "unwatch_site"
    title = "Stop watching a site"
    description = "Stop the scheduled re-audits of a site. Its past audits are kept. Gives back whether it was watched."
    input_schema = obj({"url": string("The site's address or name, like example.com.", max_length=2000)}, required=["url"])
    idempotent = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        if not self.doctor.unwatch(args["url"]):
            watched = ", ".join(w["site"] for w in self.doctor.db.watches()) or "none"
            raise ToolError(f"{args['url']} was not being watched. Watched sites: {watched}.")
        return f"Stopped watching {args['url']}. Its audits are kept."


class GetStatus(Tool):
    name = "get_status"
    title = "Site Doctor status"
    description = ("Show what Site Doctor is doing: audits running with their progress, watched sites with their "
                   "next audit, the latest audits and the crawl settings.")
    input_schema = obj({})
    read_only = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        got = self.doctor.status()
        lines = []
        if got["running"]:
            lines.append("Running:")
            lines.append(table([{"id": r["id"], "site": r["site"], "job": r["job"],
                                 "progress": f"{int((r['progress'] or {}).get('done') or 0)} pages"} for r in got["running"]],
                               ["id", "site", "job", "progress"]))
        else:
            lines.append("No audit running.")
        if got["watches"]:
            lines.append("Watched:")
            lines.append(table([{"site": w["site"], "every": f"{w['every_days']:g} d", "next": _when(w["next_at"]),
                                 "last": w["last_audit"]} for w in got["watches"]], ["site", "every", "next", "last"]))
        if got["recent"]:
            lines.append(f"Latest audits ({got['audits']} in all):")
            lines.append(table([{"id": a["id"], "site": a["site"], "grade": a["grade"] or "", "state": a["state"],
                                 "when": ago(a["started"])} for a in got["recent"]], ["id", "site", "grade", "state", "when"]))
        s = got["settings"]
        lines.append(f"Settings: up to {s['max_pages']} pages, depth {s['max_depth']}, {int(s['delay'] * 1000)} ms between "
                     f"requests, external links {'checked' if s['check_external'] else 'not checked'}.")
        return Result("\n".join(lines), data=got)
