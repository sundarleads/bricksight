"""Progress of one refresh: section states, SDK call counts and a percentage.

The page polls it every 500 ms for the Data status card (spec API-03, FR-13).
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

SECTIONS: tuple[str, ...] = ("me", "identity", "compute", "jobs", "secrets", "ai", "settings", "uc", "zerotrust", "cost")
# Sections read as the logged-in user. The runner keeps one copy for each user.
USER_SECTIONS: frozenset[str] = frozenset({"me", "uc", "zerotrust", "cost"})
LABELS: dict[str, str] = {
    "me": "Me",
    "identity": "Identity",
    "compute": "Compute",
    "jobs": "Jobs",
    "secrets": "Secrets",
    "ai": "AI & apps",
    "settings": "Settings",
    "uc": "Unity Catalog",
    "zerotrust": "Zero Trust",
    "cost": "Cost",
}
# First guess of SDK calls per section. Later refreshes use the last real count.
DEFAULT_PLAN = 5


@dataclass
class SectionProgress:
    name: str
    planned: int
    state: str = "waiting"  # waiting, reading, done, failed
    calls: int = 0
    started: float | None = None
    seconds: float | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": LABELS[self.name],
            "state": self.state,
            "calls": self.calls,
            "seconds": None if self.seconds is None else round(self.seconds, 1),
            "reason": self.reason,
        }


@dataclass
class RefreshRun:
    user_key: str
    force: bool
    plan_hint: dict[str, int]
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    state: str = "running"  # running, done
    from_cache: bool = False
    sections: dict[str, SectionProgress] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    # User token for the Me and Unity Catalog reads. Never in to_dict() or a log; cleared after the read.
    user_token: str | None = field(default=None, repr=False)
    _last_percent: int = 0

    def __post_init__(self) -> None:
        for name in SECTIONS:
            self.sections[name] = SectionProgress(name=name, planned=self.plan_hint.get(name, DEFAULT_PLAN))

    # Called by readers through ReadContext.
    def add_planned(self, section: str, count: int) -> None:
        with self._lock:
            sec = self.sections[section]
            sec.planned = max(sec.planned, sec.calls + count)

    def add_call(self, section: str) -> None:
        with self._lock:
            sec = self.sections[section]
            sec.calls += 1
            sec.planned = max(sec.planned, sec.calls)

    def mark(self, section: str, state: str, reason: str | None = None) -> None:
        with self._lock:
            sec = self.sections[section]
            now = time.time()
            if state == "reading":
                sec.started = now
            if state in ("done", "failed"):
                sec.seconds = now - (sec.started or now)
                sec.planned = sec.calls
            sec.state = state
            sec.reason = reason

    def finish(self) -> None:
        with self._lock:
            self.state = "done"
            self.finished_at = time.time()

    def percent(self) -> int:
        """Percentage of planned calls that are done. It never decreases."""
        if self.state == "done":
            return 100
        done = sum(s.calls for s in self.sections.values())
        planned = sum(max(s.planned, s.calls) for s in self.sections.values()) or 1
        value = min(99, int(done * 100 / planned))
        self._last_percent = max(self._last_percent, value)
        return self._last_percent

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            sections = [self.sections[name].to_dict() for name in SECTIONS]
            calls_done = sum(s.calls for s in self.sections.values())
            calls_planned = sum(max(s.planned, s.calls) for s in self.sections.values())
            pct = self.percent()
        return {
            "refresh_id": self.id,
            "state": self.state,
            "from_cache": self.from_cache,
            "percent": pct,
            "calls_done": calls_done,
            "calls_planned": calls_planned,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "sections": sections,
        }


def _call_name(fn: Callable[..., Any]) -> str:
    """TokenManagementAPI.list to token_management.list."""
    qual = getattr(fn, "__qualname__", "") or getattr(fn, "__name__", "call")
    if "." not in qual:
        return qual
    cls, method = qual.rsplit(".", 1)
    cls = cls.removesuffix("API").removesuffix("Ext")
    snake = "".join(f"_{c.lower()}" if c.isupper() else c for c in cls).lstrip("_")
    return f"{snake}.{method}"


class ReadContext:
    """Given to each reader. Counts each SDK call for the progress."""

    def __init__(self, run: RefreshRun, section: str, pool_map: Callable[..., list[Any]]):
        self.run = run
        self.section = section
        self._pool_map = pool_map

    def plan(self, count: int) -> None:
        """Tell the progress that `count` more calls will come."""
        self.run.add_planned(self.section, count)

    def call(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run one SDK call and count it. List results are read to the end."""
        try:
            result = fn(*args, **kwargs)
            if isinstance(result, Iterator):
                result = list(result)
            return result
        except Exception as err:
            # Keep the name of the failed call, for example "token_management.list", for the reason text.
            if not hasattr(err, "bricksight_call"):
                err.bricksight_call = _call_name(fn)  # type: ignore[attr-defined]
            raise
        finally:
            self.run.add_call(self.section)

    def tick(self) -> None:
        """Count one call without running one (mock mode)."""
        self.run.add_call(self.section)

    def map(self, fn: Callable[[Any], Any], items: Iterable[Any]) -> list[Any]:
        """Run `fn` for each item in parallel. Each `fn` uses ctx.call for its SDK calls."""
        return self._pool_map(fn, list(items))
