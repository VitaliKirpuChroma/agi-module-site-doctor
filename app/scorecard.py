"""The shareable scorecard: a 1200x630 SVG (the size social sites preview) with the overall grade ring, one ring per category and the issue counts."""

import datetime
import math
from html import escape
from typing import Any, Dict

from .rules import CATEGORIES, LABELS

FONT = "Inter, 'Segoe UI', system-ui, -apple-system, Helvetica, Arial, sans-serif"


def tone(score: int) -> str:
    if score >= 90:
        return "#3ddc84"
    if score >= 75:
        return "#a3d94a"
    if score >= 60:
        return "#f2cc4d"
    if score >= 40:
        return "#ff8a4c"
    return "#f14c4c"


def ring(cx: float, cy: float, r: float, width: float, score: int, track: str = "rgba(255,255,255,0.09)") -> str:
    circ = 2 * math.pi * r
    length = circ * max(0, min(100, score)) / 100
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{track}" stroke-width="{width}"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{tone(score)}" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-dasharray="{length:.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})"/>')


def svg(audit: Dict[str, Any], counts: Dict[str, int]) -> str:
    score = int(audit.get("score") or 0)
    grade = escape(str(audit.get("grade") or "?"))
    scores = audit.get("scores") or {}
    site = escape(str(audit.get("site") or ""))
    when = datetime.datetime.fromtimestamp(float(audit.get("ended") or audit.get("started") or 0)).strftime("%d %b %Y")
    pages = int((audit.get("stats") or {}).get("pages", audit.get("pages") or 0))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" font-family="{FONT}">',
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0e1525"/>'
        '<stop offset="1" stop-color="#1c2744"/></linearGradient>'
        f'<radialGradient id="glow" cx="0.2" cy="0.6" r="0.5"><stop offset="0" stop-color="{tone(score)}" stop-opacity="0.16"/>'
        f'<stop offset="1" stop-color="{tone(score)}" stop-opacity="0"/></radialGradient></defs>',
        '<rect width="1200" height="630" rx="28" fill="url(#bg)"/>',
        '<rect width="1200" height="630" rx="28" fill="url(#glow)"/>',
        '<text x="64" y="84" fill="#8fa3c7" font-size="20" font-weight="600" letter-spacing="4">SITE DOCTOR REPORT</text>',
        f'<text x="64" y="138" fill="#ffffff" font-size="46" font-weight="700">{site}</text>',
        f'<text x="64" y="176" fill="#8fa3c7" font-size="20">{escape(when)} · {pages} pages checked</text>',
        ring(250, 365, 140, 26, score),
        f'<text x="250" y="383" text-anchor="middle" fill="#ffffff" font-size="112" font-weight="800">{grade}</text>',
        f'<text x="250" y="435" text-anchor="middle" fill="#c7d2e8" font-size="26" font-weight="600">{score} / 100</text>',
    ]
    for i, cat in enumerate(CATEGORIES):
        col, row = i % 3, i // 3
        cx, cy = 620 + col * 205, 265 + row * 170
        value = int(scores.get(cat, 0))
        parts.append(ring(cx, cy, 58, 12, value))
        parts.append(f'<text x="{cx}" y="{cy + 13}" text-anchor="middle" fill="#ffffff" font-size="38" font-weight="700">{value}</text>')
        parts.append(f'<text x="{cx}" y="{cy + 90}" text-anchor="middle" fill="#c7d2e8" font-size="20" font-weight="600">{LABELS[cat]}</text>')
    pills = [("critical", "#f14c4c"), ("error", "#ff8a4c"), ("warning", "#f2cc4d"), ("notice", "#8fa3c7")]
    x = 64
    for sev, colour in pills:
        n = int(counts.get(sev, 0))
        label = f"{n} {sev if n == 1 or sev == 'critical' else sev + 's'}"
        width = 34 + 11 * len(label)
        parts.append(f'<rect x="{x}" y="568" width="{width}" height="34" rx="17" fill="{colour}" fill-opacity="0.16"/>')
        parts.append(f'<circle cx="{x + 18}" cy="585" r="5" fill="{colour}"/>')
        parts.append(f'<text x="{x + 30}" y="591" fill="{colour}" font-size="17" font-weight="600">{label}</text>')
        x += width + 12
    parts.append('<text x="1136" y="592" text-anchor="end" fill="#6f81a6" font-size="17">Site Doctor · sinnon.net</text>')
    parts.append("</svg>")
    return "".join(parts)
