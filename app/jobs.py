"""A tiny in-process job registry for work that outlives a request.

Mining a hundred games takes minutes once the engine has to supply the
evaluations itself. That cannot happen inside a request: the browser gives up,
the user has no idea whether anything is happening, and cancelling means
killing the tab. So imports run on a worker thread and the browser polls.

Deliberately not Celery. There is one user, one process, and no durability
requirement -- a job that dies with the server is a job you re-run.
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

MAX_JOBS = 40


@dataclass
class Job:
    """One unit of background work, and everything the UI needs to show it."""

    id: str
    kind: str
    state: str = "running"           # running | done | failed | cancelled
    done: int = 0
    total: int = 0
    message: str = ""
    result: dict | None = None
    error: str | None = None
    started: float = field(default_factory=time.time)
    finished: float | None = None
    _cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    @property
    def elapsed(self) -> float:
        return (self.finished or time.time()) - self.started

    @property
    def eta(self) -> float | None:
        """Seconds remaining, from the rate so far. None until it means anything."""
        if self.state != "running" or self.done < 2 or not self.total:
            return None
        rate = self.elapsed / self.done
        return max(0.0, rate * (self.total - self.done))

    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "done": self.done,
            "total": self.total,
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "elapsed": round(self.elapsed, 1),
            "eta": round(self.eta) if self.eta is not None else None,
        }


class Jobs:
    """Bounded registry of background jobs, oldest finished ones evicted."""

    def __init__(self, limit: int = MAX_JOBS):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._limit = limit

    def start(self, kind: str, work: Callable[[Job], dict], total: int = 0) -> Job:
        """Run ``work(job)`` on a thread. Whatever it returns becomes the result."""
        job = Job(id=secrets.token_urlsafe(8), kind=kind, total=total)
        with self._lock:
            self._evict()
            self._jobs[job.id] = job

        def runner() -> None:
            try:
                job.result = work(job)
                job.state = "cancelled" if job.cancelled() else "done"
            except Exception as exc:                    # noqa: BLE001
                job.state = "failed"
                job.error = str(exc) or exc.__class__.__name__
            finally:
                job.finished = time.time()

        threading.Thread(target=runner, name=f"job-{kind}", daemon=True).start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        job = self.get(job_id)
        if job is None or job.state != "running":
            return False
        job._cancel.set()
        job.message = "Stopping…"
        return True

    def active(self, kind: str | None = None) -> list[Job]:
        with self._lock:
            return [
                j for j in self._jobs.values()
                if j.state == "running" and (kind is None or j.kind == kind)
            ]

    def _evict(self) -> None:
        while len(self._jobs) >= self._limit:
            finished = [j for j in self._jobs.values() if j.state != "running"]
            if not finished:
                return
            oldest = min(finished, key=lambda j: j.finished or j.started)
            self._jobs.pop(oldest.id, None)
