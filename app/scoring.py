"""Scores: each category starts at 100 and loses points per rule broken, by severity and by how many pages it touches; the overall grade weighs the categories and is capped while anything critical is left."""

from collections import defaultdict
from typing import Dict, Iterable, Set, Tuple

from .rules import CATEGORIES, CATEGORY_WEIGHTS, RULES, WEIGHTS


def grade(score: int) -> str:
    for floor, letter in ((97, "A+"), (90, "A"), (80, "B"), (70, "C"), (60, "D")):
        if score >= floor:
            return letter
    return "F"


def score(findings: Iterable[Tuple[str, str]], pages: int) -> Tuple[int, str, Dict[str, int]]:
    pages = max(1, pages)
    hit: Dict[str, Set[str]] = defaultdict(set)
    for rule_id, url in findings:
        if rule_id in RULES:
            hit[rule_id].add(url)
    lost: Dict[str, float] = defaultdict(float)
    critical = False
    for rule_id, urls in hit.items():
        rule = RULES[rule_id]
        share = 1.0 if rule.site else min(1.0, len(urls) / pages)
        lost[rule.category] += WEIGHTS[rule.severity] * (0.35 + 0.65 * share)
        critical = critical or rule.severity == "critical"
    scores = {c: max(0, min(100, round(100 - lost[c]))) for c in CATEGORIES}
    total = sum(CATEGORY_WEIGHTS[c] * scores[c] for c in CATEGORIES) / sum(CATEGORY_WEIGHTS.values())
    overall = round(total)
    if critical:
        overall = min(round(total * 0.85), 79)
    return overall, grade(overall), scores
