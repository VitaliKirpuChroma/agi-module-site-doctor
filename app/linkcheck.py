"""Checking many URLs at a low rate: HEAD first, GET when the server refuses HEAD or answers with an error, a few at a time."""

from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, Iterable

from .fetch import Fetched, Fetcher

UNVERIFIABLE = (401, 403, 429, 999)


def check_urls(fetcher: Fetcher, urls: Iterable[str], workers: int = 4,
               cancelled: Callable[[], bool] = lambda: False) -> Dict[str, Fetched]:
    def one(url: str) -> Fetched:
        if cancelled():
            return Fetched(url, error="skipped")
        got = fetcher.fetch(url, method="HEAD")
        if got.status == 0 and got.error == "timed out":
            return got
        if got.broken or got.status in (405, 501):
            again = fetcher.fetch(url, method="GET", max_bytes=16384)
            if again.status or not got.status:
                return again
        return got
    todo = list(dict.fromkeys(urls))
    if not todo:
        return {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        return dict(zip(todo, pool.map(one, todo)))


def is_broken(got: Fetched) -> bool:
    if got.error in ("timed out", "skipped"):
        return False
    if got.status in UNVERIFIABLE:
        return False
    return got.broken
