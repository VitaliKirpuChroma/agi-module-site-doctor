"""Exports of an audit: a self-contained HTML report to send to a developer, Markdown, a CSV of every issue, and the SVG scorecard."""

import csv
import datetime
import io
import re
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Sequence

from .rules import CATEGORIES, LABELS, SEVERITIES
from .scorecard import svg, tone

FORMATS = ("html", "md", "csv", "svg")
PER_RULE = 100


def _when(audit: Dict[str, Any]) -> str:
    return datetime.datetime.fromtimestamp(float(audit.get("ended") or audit.get("started") or 0)).strftime("%Y-%m-%d %H:%M")


def base_name(audit: Dict[str, Any]) -> str:
    site = re.sub(r"[^a-zA-Z0-9.-]+", "-", str(audit.get("site") or "site")).strip("-")
    day = datetime.datetime.fromtimestamp(float(audit.get("ended") or audit.get("started") or 0)).strftime("%Y-%m-%d")
    return f"site-doctor-{site}-{day}-{audit['id']}"


def html_report(audit: Dict[str, Any], groups: List[Dict[str, Any]], counts: Dict[str, int]) -> str:
    stats = audit.get("stats") or {}
    rows = []
    for cat in CATEGORIES:
        value = int((audit.get("scores") or {}).get(cat, 0))
        rows.append(f'<div class="cat"><b style="color:{tone(value)}">{value}</b><span>{LABELS[cat]}</span></div>')
    top = "".join(f'<li><span class="sev {g["severity"]}">{g["severity"]}</span> <b>{escape(g["title"])}</b> '
                  f'<span class="muted">({g["count"]} pages, {escape(g["category_label"])})</span></li>' for g in groups[:10])
    sections = []
    for cat in CATEGORIES:
        mine = [g for g in groups if g["category"] == cat]
        if not mine:
            continue
        items = []
        for g in mine:
            pages = "".join(f'<tr><td><a href="{escape(p["url"])}">{escape(p["url"])}</a></td><td>{escape(p["detail"])}</td></tr>'
                            for p in g["pages"][:PER_RULE])
            more = f'<p class="muted">and {len(g["pages"]) - PER_RULE} more (see the CSV)</p>' if len(g["pages"]) > PER_RULE else ""
            items.append(
                f'<details{" open" if g["severity"] in ("critical", "error") else ""}><summary>'
                f'<span class="sev {g["severity"]}">{g["severity"]}</span> <b>{escape(g["title"])}</b> '
                f'<span class="muted">{g["count"]} pages · {escape(g["rule"])}</span></summary>'
                f'<p class="fix"><b>How to fix:</b> {escape(g["fix"])}</p>'
                f'<table><thead><tr><th>Page</th><th>What we found</th></tr></thead><tbody>{pages}</tbody></table>{more}</details>')
        sections.append(f'<section><h2>{LABELS[cat]} <span class="muted">{int((audit.get("scores") or {}).get(cat, 0))}/100</span></h2>{"".join(items)}</section>')
    trackers = ", ".join(stats.get("trackers") or []) or "none found"
    third = ", ".join((stats.get("third_parties") or [])[:30]) or "none"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Site Doctor report: {escape(str(audit.get("site")))}</title>
<style>
body{{font:15px/1.55 Inter,"Segoe UI",system-ui,sans-serif;color:#1f2328;background:#f6f7f9;margin:0}}
main{{max-width:1040px;margin:0 auto;padding:32px 20px 64px}}
h1{{font-size:26px;margin:0 0 4px}} h2{{font-size:20px;margin:32px 0 12px;border-bottom:1px solid #dde1e6;padding-bottom:6px}}
.muted{{color:#6b7480;font-weight:400}} .card{{background:#fff;border:1px solid #dde1e6;border-radius:12px;padding:20px;margin:16px 0}}
.scorecard svg{{width:100%;height:auto;border-radius:12px;display:block}}
.cats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px}}
.cat{{background:#fff;border:1px solid #dde1e6;border-radius:10px;padding:12px;display:grid}} .cat b{{font-size:28px}}
details{{background:#fff;border:1px solid #dde1e6;border-radius:10px;margin:10px 0;padding:10px 14px}}
summary{{cursor:pointer}} .fix{{background:#eef5ff;border-left:3px solid #2b6fd6;padding:8px 12px;border-radius:4px}}
table{{width:100%;border-collapse:collapse;font-size:13px}} td,th{{text-align:left;padding:5px 8px;border-bottom:1px solid #eceef2;vertical-align:top;word-break:break-all}}
th{{background:#f6f7f9}} .sev{{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;text-transform:uppercase}}
.critical{{background:#fde2e2;color:#b42318}} .error{{background:#ffe9d9;color:#bc4c00}} .warning{{background:#fff4cc;color:#8a6100}} .notice{{background:#eceef2;color:#4c5562}}
ol li{{margin:4px 0}} a{{color:#1f5fbf}}
@media print{{details{{break-inside:avoid}} body{{background:#fff}}}}
</style></head><body><main>
<h1>Website health report: {escape(str(audit.get("site")))}</h1>
<p class="muted">{escape(str(audit.get("url")))} · checked {_when(audit)} · {int(stats.get("pages", 0))} pages · grade {escape(str(audit.get("grade")))} ({int(audit.get("score") or 0)}/100)</p>
<div class="card scorecard">{svg(audit, counts)}</div>
<div class="cats">{"".join(rows)}</div>
<div class="card"><h2 style="margin-top:0;border:0">Fix these first</h2><ol>{top or "<li>Nothing to fix. Well done.</li>"}</ol>
<p class="muted">Issues: {", ".join(f"{counts.get(s, 0)} {s}" for s in SEVERITIES)}. Trackers: {escape(trackers)}. Third-party domains: {escape(third)}.</p></div>
{"".join(sections)}
<p class="muted">Made with Site Doctor for SINNON.NET AGI. Automated checks find most common problems; some (like contrast in style sheets) need a person to confirm.</p>
</main></body></html>
"""


def markdown_report(audit: Dict[str, Any], groups: List[Dict[str, Any]], counts: Dict[str, int]) -> str:
    stats = audit.get("stats") or {}
    lines = [f"# Website health report: {audit.get('site')}", "",
             f"{audit.get('url')} · checked {_when(audit)} · {int(stats.get('pages', 0))} pages", "",
             f"**Grade {audit.get('grade')} ({int(audit.get('score') or 0)}/100)**", "",
             "| Category | Score |", "|---|---|"]
    for cat in CATEGORIES:
        lines.append(f"| {LABELS[cat]} | {int((audit.get('scores') or {}).get(cat, 0))} |")
    lines += ["", "Issues: " + ", ".join(f"{counts.get(s, 0)} {s}" for s in SEVERITIES), "", "## Fix these first", ""]
    for i, g in enumerate(groups[:10], 1):
        lines.append(f"{i}. **{g['title']}** ({g['severity']}, {g['count']} pages): {g['fix']}")
    for cat in CATEGORIES:
        mine = [g for g in groups if g["category"] == cat]
        if not mine:
            continue
        lines += ["", f"## {LABELS[cat]}", ""]
        for g in mine:
            lines += [f"### {g['title']} ({g['severity']}, {g['count']} pages)", "", f"How to fix: {g['fix']}", ""]
            for p in g["pages"][:20]:
                lines.append(f"- {p['url']}" + (f": {p['detail']}" if p["detail"] else ""))
            if len(g["pages"]) > 20:
                lines.append(f"- and {len(g['pages']) - 20} more")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _cell(value: Any) -> str:
    text = str(value or "")
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def csv_report(issues: List[Dict[str, Any]], titles: Dict[str, Dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["severity", "category", "rule", "issue", "page", "detail", "fix"])
    for i in issues:
        meta = titles.get(i["rule"], {})
        writer.writerow([_cell(i["severity"]), _cell(i["category"]), _cell(i["rule"]), _cell(meta.get("title")),
                         _cell(i["url"]), _cell(i.get("detail")), _cell(meta.get("fix"))])
    return out.getvalue()


def write(out_dir: Path, audit: Dict[str, Any], groups: List[Dict[str, Any]], issues: List[Dict[str, Any]],
          counts: Dict[str, int], titles: Dict[str, Dict[str, str]], formats: Sequence[str] = FORMATS) -> List[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    base = base_name(audit)
    made = {
        "html": lambda: html_report(audit, groups, counts),
        "md": lambda: markdown_report(audit, groups, counts),
        "csv": lambda: csv_report(issues, titles),
        "svg": lambda: svg(audit, counts),
    }
    files = []
    for fmt in formats:
        path = out_dir / f"{base}{'-scorecard' if fmt == 'svg' else ''}.{fmt}"
        path.write_text(made[fmt](), encoding="utf-8", newline="\n")
        files.append(str(path))
    return files
