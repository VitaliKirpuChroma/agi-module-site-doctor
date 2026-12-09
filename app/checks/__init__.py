"""Every per-page check family in one call."""

from typing import List, Tuple

from ..page import Page
from . import a11y, perf, privacy, security, seo

FAMILIES = (seo, a11y, security, privacy, perf)


def run(page: Page) -> List[Tuple[str, str]]:
    found: List[Tuple[str, str]] = []
    for family in FAMILIES:
        found.extend(family.check(page))
    return found
