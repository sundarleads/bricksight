"""Refresh runner and cache (spec section 7). Reads sections in parallel.

Me and Unity Catalog are cached per user; other sections per workspace. State is in memory: use one uvicorn worker.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from . import mock, mock_fail
from .config import Settings, get_settings
from .progress import SECTIONS, USER_SECTIONS, ReadContext, RefreshRun
from .readers import LIVE_READERS
from .readers.zero_trust import RULES as ZERO_TRUST_RULES
from .safe import reason_for

SECTION_WORKERS = len(SECTIONS)
CALL_WORKERS = 8
KEEP_RUNS = 20


@dataclass
class CachedSection:
    data: dict[str, Any] | None
    available: bool
    reason: str | None
    read_at: float
    calls: int
    seconds: float


class RefreshManager:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._lock = threading.Lock()
        self._runs: dict[str, RefreshRun] = {}
        self._shared: dict[str, CachedSection] = {}
        self._per_user: dict[tuple[str, str], CachedSection] = {}
        self._sections_pool = ThreadPoolExecutor(max_workers=SECTION_WORKERS, thread_name_prefix="section")
        self._calls_pool = ThreadPoolExecutor(max_workers=CALL_WORKERS, thread_name_prefix="sdkcall")

    # Cache
    def _cached(self, section: str, user_key: str) -> CachedSection | None:
        return self._per_user.get((section, user_key)) if section in USER_SECTIONS else self._shared.get(section)

    def _store(self, section: str, user_key: str, entry: CachedSection) -> None:
        if section in USER_SECTIONS:
            self._per_user[(section, user_key)] = entry
        else:
            self._shared[section] = entry

    def _fresh(self, entry: CachedSection | None) -> bool:
        return entry is not None and (time.time() - entry.read_at) < self.settings.cache_seconds

    # Refresh
    def start(self, email: str | None, force: bool, section: str | None = None, user_token: str | None = None) -> RefreshRun:
        """Start a refresh. With `section`, read only that section (always forced)."""
        user_key = email or "_local"
        with self._lock:
            for run in self._runs.values():
                if run.state == "running" and run.user_key == user_key:
                    return run
            plan_hint = {s: (self._cached(s, user_key).calls if self._cached(s, user_key) else 5) for s in SECTIONS}
            run = RefreshRun(user_key=user_key, force=force, plan_hint=plan_hint, user_token=user_token)
            self._runs[run.id] = run
            if len(self._runs) > KEEP_RUNS:
                for old in sorted(self._runs.values(), key=lambda r: r.started_at)[: len(self._runs) - KEEP_RUNS]:
                    if old.state == "done":
                        self._runs.pop(old.id, None)

        if section:
            to_read = [section]
        else:
            to_read = [s for s in SECTIONS if force or not self._fresh(self._cached(s, user_key))]
        for name in SECTIONS:
            if name not in to_read:
                entry = self._cached(name, user_key)
                sec = run.sections[name]
                if entry is None:
                    # Not read yet, and not in this refresh.
                    sec.planned = 0
                    continue
                sec.state = "done" if entry.available else "failed"
                sec.calls, sec.planned, sec.seconds, sec.reason = entry.calls, entry.calls, entry.seconds, entry.reason
        if not to_read:
            run.from_cache = True
            run.user_token = None
            run.finish()
            return run

        threading.Thread(target=self._run, args=(run, email, to_read), daemon=True, name=f"refresh-{run.id}").start()
        return run

    def _run(self, run: RefreshRun, email: str | None, to_read: list[str]) -> None:
        futures = [self._sections_pool.submit(self._read_section, run, email, s) for s in to_read]
        for f in futures:
            f.result()
        run.user_token = None
        run.finish()

    def _read_section(self, run: RefreshRun, email: str | None, section: str) -> None:
        ctx = ReadContext(run, section, self._pool_map)
        run.mark(section, "reading")
        started = time.time()
        try:
            data = self._mock_section(ctx, section) if self.settings.use_mock_data else LIVE_READERS[section](ctx, email)
            entry = CachedSection(data, True, None, time.time(), run.sections[section].calls, time.time() - started)
            run.mark(section, "done")
        except Exception as err:  # noqa: BLE001 - a failed section must not stop the others
            reason = reason_for(err)
            entry = CachedSection(None, False, reason, time.time(), run.sections[section].calls, time.time() - started)
            run.mark(section, "failed", reason)
        self._store(section, run.user_key, entry)

    def _pool_map(self, fn: Any, items: list[Any]) -> list[Any]:
        return list(self._calls_pool.map(fn, items))

    def _mock_section(self, ctx: ReadContext, section: str) -> dict[str, Any]:
        fail = dict(self.settings.mock_fail).get(section)
        if fail:
            raise mock_fail.error_for(section, fail)
        data = mock.load()
        calls = int(data["calls"].get(section, 5))
        ctx.plan(calls)
        # Spread the mock calls over time so that the progress is visible.
        order = SECTIONS.index(section) + 1
        step = self.settings.mock_delay_seconds * order / max(calls, 1)
        for _ in range(calls):
            time.sleep(step)
            ctx.tick()
        out = data["sections"][section]
        if section == "zerotrust":
            out["rules"] = ZERO_TRUST_RULES
        return out

    # Queries
    def get_run(self, refresh_id: str) -> RefreshRun | None:
        return self._runs.get(refresh_id)

    def get_section(self, section: str, email: str | None) -> dict[str, Any]:
        entry = self._cached(section, email or "_local")
        if entry is None:
            return {"section": section, "available": False, "reason": "Not read yet", "read_at": None, "data": None}
        return {
            "section": section,
            "available": entry.available,
            "reason": entry.reason,
            "read_at": entry.read_at,
            "data": entry.data,
        }


_manager: RefreshManager | None = None
_manager_lock = threading.Lock()


def get_manager() -> RefreshManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = RefreshManager()
        return _manager
