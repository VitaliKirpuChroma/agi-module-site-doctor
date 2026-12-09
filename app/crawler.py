"""The crawler: a frontier of same-site pages worked by a few threads, within the page and depth limits, skipping what robots.txt forbids."""

import threading
import traceback
from collections import deque
from typing import Callable, Deque, Iterable, List, Optional, Set, Tuple

from .fetch import Fetched, Fetcher
from .robots import Robots
from .urls import looks_like_page, same_site

OnPage = Callable[[str, int, Fetched], Iterable[str]]


class Crawler:
    def __init__(self, fetcher: Fetcher, robots: Robots, site: str, *, max_pages: int, max_depth: int,
                 on_page: OnPage, workers: int = 4, cancelled: Callable[[], bool] = lambda: False,
                 progress: Optional[Callable[[int, int, str], None]] = None):
        self.fetcher = fetcher
        self.robots = robots
        self.site = site
        self.max_pages = max(1, max_pages)
        self.max_depth = max(0, max_depth)
        self.on_page = on_page
        self.workers = max(1, workers)
        self.cancelled = cancelled
        self.progress = progress or (lambda done, total, msg: None)
        self.seen: Set[str] = set()
        self.blocked: Set[str] = set()
        self.skipped = 0
        self.done = 0
        self._queue: Deque[Tuple[str, int]] = deque()
        self._busy = 0
        self._cond = threading.Condition()

    def mark(self, url: str) -> None:
        with self._cond:
            self.seen.add(url)

    def offer(self, url: str, depth: int) -> bool:
        with self._cond:
            return self._offer(url, depth)

    def _offer(self, url: str, depth: int) -> bool:
        if url in self.seen or url in self.blocked or not same_site(url, self.site) or not looks_like_page(url):
            return False
        if depth > self.max_depth:
            return False
        if len(self.seen) >= self.max_pages:
            self.skipped += 1
            return False
        if not self.robots.allowed(url):
            self.blocked.add(url)
            return False
        self.seen.add(url)
        self._queue.append((url, depth))
        self._cond.notify()
        return True

    def run(self, seeds: List[Tuple[str, int]]) -> None:
        with self._cond:
            for url, depth in seeds:
                self._offer(url, depth)
        threads = [threading.Thread(target=self._work, name=f"crawl-{i}", daemon=True) for i in range(self.workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def _work(self) -> None:
        while True:
            with self._cond:
                while not self._queue and self._busy and not self.cancelled():
                    self._cond.wait(0.2)
                if self.cancelled() or not self._queue:
                    self._cond.notify_all()
                    return
                url, depth = self._queue.popleft()
                self._busy += 1
            links: Iterable[str] = ()
            try:
                fetched = self.fetcher.fetch(url)
                links = list(self.on_page(url, depth, fetched) or ())
            except Exception:
                traceback.print_exc()
            finally:
                with self._cond:
                    self._busy -= 1
                    self.done += 1
                    for link in links:
                        self._offer(link, depth + 1)
                    total = self.done + len(self._queue) + self._busy
                    self._cond.notify_all()
                self.progress(self.done, total, url)
