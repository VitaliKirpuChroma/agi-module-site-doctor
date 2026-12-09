"""Tools to compare two audits of a site and to export a report."""

from kit import Result, Tool, array, obj, string
from kit.text import table

from ..report import FORMATS


class CompareAudits(Tool):
    name = "compare_audits"
    title = "Compare two audits"
    description = ("Show what got better or worse between two audits of a site: score changes per category, issues "
                   "fixed and new issues. Without ids: the latest audit against the one before it.")
    input_schema = obj({
        "old_id": string("The earlier audit id. Leave out for the one before the newer audit."),
        "new_id": string("The newer audit id. Leave out for the latest finished audit."),
    })
    read_only = True

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        got = self.doctor.compare(args.get("old_id", ""), args.get("new_id", ""))
        old, new = got["old"], got["new"]
        sign = lambda n: f"+{n}" if n > 0 else str(n)
        lines = [f"{new['site']}: {old['grade']} ({old['score']}) on audit {old['id']} -> {new['grade']} ({new['score']}) "
                 f"on audit {new['id']}, {sign(got['delta'])} points. {got['fixed_count']} issues fixed, "
                 f"{got['new_count']} new, {got['still']} still open.",
                 table([{"c": c["label"], "o": c["old"], "n": c["new"], "d": sign(c["delta"])} for c in got["categories"]],
                       [("c", "category"), ("o", "before"), ("n", "after"), ("d", "change")])]
        if got["new_issues"]:
            lines.append("Worse (new issues):")
            lines.append(table(got["new_issues"][:15], ["severity", "title", "pages", "rule"]))
        if got["fixed"]:
            lines.append("Better (fixed):")
            lines.append(table(got["fixed"][:15], ["severity", "title", "pages", "rule"]))
        return Result("\n".join(lines), data=got)


class ExportReport(Tool):
    name = "export_report"
    title = "Export a report"
    description = ("Write an audit's report to files: a self-contained HTML report to send to a developer, Markdown, "
                   "a CSV of every issue and a shareable SVG scorecard. Gives back the file paths.")
    input_schema = obj({
        "audit_id": string("The audit id. Leave out for the latest audit."),
        "formats": array("Which files to write; leave out for all.", string("A format.", enum=FORMATS), min_items=1),
        "out_dir": string("Folder to write to. Leave out for the module's work folder."),
    })

    def __init__(self, doctor):
        self.doctor = doctor

    def run(self, args, ctx):
        files = self.doctor.export(args.get("audit_id", ""), args.get("formats"), args.get("out_dir", ""))
        return Result("Wrote:\n" + "\n".join(files) + "\nThe HTML report opens in any browser and can be sent as is.",
                      data={"files": files}, files=files)
