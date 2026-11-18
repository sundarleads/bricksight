"""Section readers. One function for each section: fn(ctx, email) -> dict."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..progress import ReadContext
from .ai import read_ai
from .compute import read_compute
from .cost import read_cost
from .identity_tab import read_identity
from .jobs import read_jobs
from .me import read_me
from .secrets import read_secrets
from .settings_tab import read_settings
from .uc import read_uc
from .zero_trust import read_zerotrust

Reader = Callable[[ReadContext, "str | None"], dict[str, Any]]


LIVE_READERS: dict[str, Reader] = {
    "me": read_me,
    "identity": read_identity,
    "compute": read_compute,
    "jobs": read_jobs,
    "secrets": read_secrets,
    "ai": read_ai,
    "settings": read_settings,
    "uc": read_uc,
    "zerotrust": read_zerotrust,
    "cost": read_cost,
}
