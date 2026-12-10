<p align="center">
  <a href="https://www.sinnon.net"><img src=".github/logo.svg" width="84" height="84" alt="SINNON.NET AGI"></a>
</p>

<h1 align="center">Site Doctor</h1>

<p align="center"><b>A website audit like the paid SEO tools give you: crawls your site and grades SEO, accessibility, broken links, security, privacy and performance, with a plain-language fix for every problem.</b></p>

<p align="center">
  <a href="../../actions/workflows/ci.yml"><img src="../../actions/workflows/ci.yml/badge.svg" alt="Tests"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <a href="https://www.sinnon.net"><img src="https://img.shields.io/badge/for-SINNON.NET%20AGI-1f5fbf?logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNiAyNiI+PGRlZnM+PHJhZGlhbEdyYWRpZW50IGlkPSJjb3JlIiBjeD0iNTAlIiBjeT0iNTAlIiByPSI1MCUiPjxzdG9wIG9mZnNldD0iMCIgc3RvcC1jb2xvcj0iI2ZmZmZmZiIvPjxzdG9wIG9mZnNldD0iLjM1IiBzdG9wLWNvbG9yPSIjOWZkMGZmIi8+PHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjNGQ5ZmZmIiBzdG9wLW9wYWNpdHk9IjAiLz48L3JhZGlhbEdyYWRpZW50PjwvZGVmcz48cGF0aCBmaWxsPSIjZTlmMWZmIiBzdHJva2U9IiMwMDAwMDAzZCIgc3Ryb2tlLXdpZHRoPSIuMzUiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGQ9Ik0xMyAuMyAyNCA2LjY1IDEzIDEzIDIgNi42NVoiLz48cGF0aCBmaWxsPSIjMGExNDI2IiBkPSJNMiAxOS4zNSAxMyAyNS43IDEzIDEzIDIgNi42NVoiLz48cGF0aCBmaWxsPSIjMWY1ZmJmIiBkPSJNMjQgMTkuMzUgMTMgMjUuNyAxMyAxMyAyNCA2LjY1WiIvPjxwYXRoIGZpbGw9Im5vbmUiIHN0cm9rZT0iIzRkOWZmZiIgc3Ryb2tlLXdpZHRoPSIuNyIgZD0iTTQuMiA5LjZ2Ni44TTYuNiAxMXY2LjhNOC45IDEyLjR2Ni44TTE3LjEgMTIuNHY2LjhNMTkuNCAxMXY2LjhNMjEuOCA5LjZ2Ni44IiBvcGFjaXR5PSIuNTUiLz48Y2lyY2xlIGN4PSIxMyIgY3k9IjEzIiByPSI1IiBmaWxsPSJ1cmwoI2NvcmUpIi8+PGNpcmNsZSBjeD0iMTMiIGN5PSIxMyIgcj0iMS42IiBmaWxsPSIjZmZmIi8+PC9zdmc+Cg==" alt="For SINNON.NET AGI"></a>
</p>

<p align="center">
  <a href="https://www.sinnon.net"><b>sinnon.net</b></a> ·
  <a href="https://www.sinnon.net/support">Request a module or a feature</a> ·
  <a href="https://www.sinnon.net/support">Something does not work</a>
</p>

<p align="center">
  <img src="docs/screenshot.png" width="900" alt="A site's report card: grade, six category scores and what to fix first">
</p>

## What it does for you

- **Know what is wrong with your site in minutes.** One score per area (SEO, Accessibility, Links,
  Security, Privacy, Performance) and an overall grade from A+ to F.
- **Fix it without being an expert.** Every problem comes with what to change, in words you can
  pass to whoever built the site, and the pages it affects.
- **Catch what costs you visitors:** broken links and images, missing titles and descriptions,
  pages hidden from Google by mistake, slow or huge pages, redirect chains.
- **Stay on the right side of the law:** inaccessible forms and images, tracking scripts and
  cookies set before consent, missing privacy policy.
- **Close the easy security holes:** no HTTPS, missing security headers, unsafe cookies, mixed
  content, a certificate about to expire.
- **Send a report.** One HTML file your developer can open, a CSV of every issue, and a scorecard
  image worth sharing when the grade goes up.
- **Never be surprised again.** Watch a site and it is re-audited every week; your AGI hears when
  the score drops or the certificate is about to run out.

## Try it

Ask your AGI:

- "Audit https://my-bakery.com and tell me the three things to fix first."
- "Check my contact page again, I fixed the form labels."
- "Watch my site weekly and tell me if the score drops."

## Tools

| Tool | What it does |
|---|---|
| `start_audit` | Crawls a site in the background and gives back the grade and the top issues |
| `get_audit` | The grade, category scores, issue counts and what to fix first (or the progress) |
| `list_issues` | Issues filtered by category, severity, rule or page, with fixes, paged |
| `check_page` | Runs every check on one page right now, with its links |
| `compare_audits` | What got better or worse between two audits |
| `export_report` | Writes the HTML report, Markdown, CSV of issues and SVG scorecard |
| `list_audits` | Past audits with grades |
| `watch_site` / `unwatch_site` | Start or stop scheduled re-audits |
| `get_status` | Running audits, watched sites, settings |
| `get_job` / `cancel_job` | Follow or stop a running audit |

## Settings

| Setting | Default | What it is |
|---|---|---|
| Pages per audit | 200 | The most pages one audit crawls |
| Link depth | 6 | Clicks from the start page |
| Delay between requests | 300 ms | Per site; robots.txt `Crawl-delay` wins when longer |
| Timeout | 15 s | Per request |
| Check links to other sites | on | One request per second per site, HEAD first |
| Links to other sites per audit | 150 | The most-used first |
| Certificate warning | 21 days | When `cert_expiring` fires |
| Score drop alert | 5 points | When `score_dropped` fires |
| Watch every | 7 days | Default schedule for watched sites |

## Events

| Event | When |
|---|---|
| `audit_done` | An audit finished (site, grade, score, issue count) |
| `score_dropped` | A site's score fell since its previous audit |
| `cert_expiring` | The TLS certificate expires within the warning days |

Automations start on them as `agi.site_doctor.<event>`.

## How it crawls

Politely: same site only, `robots.txt` respected (including `Crawl-delay`), the sitemap used as
a starting point, four requests at a time with a delay per host, redirects followed and recorded,
only HTML read, and it says who it is (`User-Agent: SINNON-SiteDoctor/<version>`). Links to other
sites get a `HEAD` request (a `GET` when the server refuses it), slowly. The checks are static:
what is in the HTML and the headers. Contrast is checked where both colours are inline; colours
from style sheets need a person (or a browser-based tool) to confirm.

## Privacy

- It stores audits (pages, issues, scores) in a SQLite file in its own data folder, and the
  reports you export in your work folder.
- What leaves the PC: requests to the sites you audit (and to the sites they link to, when
  external link checks are on), and a TLS handshake with the audited host to read its
  certificate. Nothing else, no analytics.

## Layout

```
main.py            composition root: the doctor, tools, page, watch thread
module.json        id, run, ui, settings, events
kit/               the shared module kit (a copy)
app/
  rules.py         every check: category, severity, title, fix
  urls.py          normalising links, same-site, registrable domains
  fetch.py         polite fetcher: per-host delay, manual redirects, gzip, cert days
  robots.py        robots.txt and sitemaps
  htmldoc.py       reads a page into facts the checks need
  page.py          a fetched page with its document
  checks/          seo, a11y, security, privacy, perf (one page each)
  contrast.py      WCAG contrast of inline colours
  trackers.py      known trackers, consent tools, tracking cookies
  crawler.py       the threaded frontier within limits and robots.txt
  linkcheck.py     HEAD-then-GET checks at a low rate
  audit.py         one audit: crawl, checks, links, files, certificate, site-wide findings
  scoring.py       category scores and the grade
  summary.py       issues grouped by impact; comparing audits
  scorecard.py     the 1200x630 SVG scorecard
  report.py        HTML, Markdown and CSV exports
  db.py            SQLite storage
  service.py       jobs, events, questions about audits, watching
  watcher.py       the weekly re-audit thread
  routes.py        the page's JSON routes
  tools/           the tools
ui/                the page (app.js, app.css)
tests/             unittest, with a local test site (no network)
```

## Tests

```
python -m unittest -v
agi module check .
```

The tests serve a small website with deliberately broken pages from `http.server` inside the
test run (and a second server that plays "another site"), so nothing touches the internet.

## License

MIT, see `LICENSE`.
