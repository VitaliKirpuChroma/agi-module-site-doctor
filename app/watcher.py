"""The watch thread: once a minute it starts the re-audits that are due."""

import threading
import traceback


class Watcher:
    def __init__(self, doctor, every: float = 60.0):
        self.doctor = doctor
        self.every = every
        self._stop = threading.Event()
        self._thread = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="site-watch", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.every):
            try:
                self.doctor.tick()
            except Exception:
                traceback.print_exc()
