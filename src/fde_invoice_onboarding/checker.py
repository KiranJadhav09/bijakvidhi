"""Run the official rules in a separate process.

The rule engine crashes when a web server calls it from different threads. In its own
process it always stays on one thread, and if it crashes, the service keeps running.
"""

from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from multiprocessing import get_context
from threading import Lock

from .rules import Failure, RuleChecker

_checker: RuleChecker | None = None  # exists only inside the separate process


def start() -> None:
    global _checker
    _checker = RuleChecker()


def run(name: str, xml: str) -> list:
    return getattr(_checker, name)(xml)


class CheckerProcess:
    def __init__(self):
        self.lock, self.pool = Lock(), self.new_pool()

    def new_pool(self) -> ProcessPoolExecutor:
        return ProcessPoolExecutor(1, mp_context=get_context("spawn"), initializer=start)

    def ask(self, name: str, xml: str) -> list:
        pool = self.pool
        try:
            return pool.submit(run, name, xml).result()
        except BrokenProcessPool:  # start a new process and try once more
            with self.lock:
                if self.pool is pool:
                    self.pool = self.new_pool()
            return self.pool.submit(run, name, xml).result()

    def errors(self, xml: str) -> list[Failure]:
        return self.ask("errors", xml)

    def structure(self, xml: str) -> list[str]:
        return self.ask("structure", xml)

    def close(self) -> None:
        self.pool.shutdown()
