"""Synthetic "Agency A" data for mock mode (spec rule R4).

Times move forward by (now - base_time) on load, so the data always looks current.
"""

from __future__ import annotations

import copy
import json
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

_FILE = Path(__file__).with_name("agency_a.json")
_TIME_KEYS = ("_time", "last_used_day")


@lru_cache(maxsize=1)
def _raw() -> dict[str, Any]:
    return json.loads(_FILE.read_text(encoding="utf-8"))


def _shift(value: Any, delta: int) -> Any:
    if isinstance(value, dict):
        return {k: (v + delta if isinstance(v, int) and k.endswith(_TIME_KEYS) else _shift(v, delta)) for k, v in value.items()}
    if isinstance(value, list):
        return [_shift(v, delta) for v in value]
    return value


def _delta() -> int:
    return int(time.time() * 1000) - int(_raw()["base_time"])


def load() -> dict[str, Any]:
    data = copy.deepcopy(_raw())
    data["sections"] = _shift(data["sections"], _delta())
    return data


# Unity Catalog detail reads. Only one catalog has full detail; others get a small generic answer.


def _uc() -> dict[str, Any]:
    return _raw()["uc_detail"]


def uc_catalog(name: str) -> dict[str, Any]:
    found = _uc()["catalogs"].get(name)
    if found:
        out = copy.deepcopy(found)
        # Like the live reads: no "default" schema.
        out["schemas"] = [s for s in out["schemas"] if s["name"] != "default"]
        out["assets"] = [a for a in out["assets"] if a["schema"] != "default"]
        return out
    return {
        "catalog": name,
        "schemas": [{"name": "landing", "owner": "data-platform", "comment": None}],
        "assets": [{"schema": "landing", "name": f"sample_{i}", "kind": "table", "sub": "managed"} for i in range(1, 4)],
        "notes": {},
    }


def uc_asset(kind: str, name: str) -> dict[str, Any]:
    found = _uc()["assets"].get(name)
    if found is None:
        found = copy.deepcopy(_uc()["assets"]["_" + kind if "_" + kind in _uc()["assets"] else "_table"])
        found["full_name"] = name
    return _shift(copy.deepcopy(found), _delta())


def uc_versions(names: list[str]) -> dict[str, Any]:
    known = _uc()["versions"]
    out = {n: known.get(n, known["_default"]) for n in names}
    return {"versions": _shift(copy.deepcopy(out), _delta()), "notes": {}}
