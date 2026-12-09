"""Issues grouped by rule and ranked by how many points fixing them wins back, and the comparison of two audits of a site."""

from collections import defaultdict
from typing import Any, Dict, List

from .rules import CATEGORIES, LABELS, RULES, SEVERITIES, WEIGHTS


def group(issues: List[Dict[str, Any]], pages: int, max_pages: int = 0) -> List[Dict[str, Any]]:
    by_rule: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for issue in issues:
        by_rule[issue["rule"]].append(issue)
    out = []
    for rule_id, items in by_rule.items():
        rule = RULES.get(rule_id)
        if rule is None:
            continue
        urls = {i["url"] for i in items}
        share = 1.0 if rule.site else min(1.0, len(urls) / max(1, pages))
        affected = [{"url": i["url"], "detail": i.get("detail") or ""} for i in items]
        out.append({
            "rule": rule_id, "category": rule.category, "category_label": LABELS[rule.category],
            "severity": rule.severity, "title": rule.title, "fix": rule.fix, "count": len(urls),
            "impact": round(WEIGHTS[rule.severity] * (0.35 + 0.65 * share), 1),
            "pages": affected[:max_pages] if max_pages else affected,
        })
    out.sort(key=lambda g: (-g["impact"], SEVERITIES.index(g["severity"]), g["rule"]))
    return out


def compare(old: Dict[str, Any], new: Dict[str, Any], old_issues: List[Dict[str, Any]],
            new_issues: List[Dict[str, Any]]) -> Dict[str, Any]:
    before = {(i["rule"], i["url"]) for i in old_issues}
    after = {(i["rule"], i["url"]) for i in new_issues}

    def rules(keys) -> List[Dict[str, Any]]:
        counts: Dict[str, int] = defaultdict(int)
        for rule_id, _ in keys:
            counts[rule_id] += 1
        rows = []
        for rule_id, n in counts.items():
            rule = RULES.get(rule_id)
            if rule:
                rows.append({"rule": rule_id, "title": rule.title, "severity": rule.severity,
                             "category": rule.category, "pages": n})
        rows.sort(key=lambda r: (SEVERITIES.index(r["severity"]), -r["pages"], r["rule"]))
        return rows

    categories = []
    for c in CATEGORIES:
        a = int((old.get("scores") or {}).get(c, 0))
        b = int((new.get("scores") or {}).get(c, 0))
        categories.append({"category": c, "label": LABELS[c], "old": a, "new": b, "delta": b - a})

    def brief(audit: Dict[str, Any]) -> Dict[str, Any]:
        return {k: audit.get(k) for k in ("id", "url", "site", "score", "grade", "started", "pages")}
    return {
        "old": brief(old), "new": brief(new),
        "delta": int(new.get("score") or 0) - int(old.get("score") or 0),
        "categories": categories,
        "fixed": rules(before - after), "new_issues": rules(after - before),
        "fixed_count": len(before - after), "new_count": len(after - before), "still": len(before & after),
    }
