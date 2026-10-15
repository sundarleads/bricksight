"""Turn SDK errors into short, plain reasons for the page (spec rule R7)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, TypeVar

from databricks.sdk.errors import DatabricksError, NotFound, PermissionDenied, Unauthenticated

T = TypeVar("T")


class NotBuiltError(Exception):
    """Raised by a reader that is not built."""


class SqlReadError(Exception):
    """A SQL warehouse read that did not succeed. The message is plain text for the page."""


class PartsReadError(Exception):
    """All parts of a section failed. The message lists the reason of each part."""


def reason_for(err: BaseException) -> str:
    """Short reason for the page, with the failed SDK call when it is known."""
    text = _reason(err)
    call = getattr(err, "bricksight_call", None)
    return f"{text} ({call})" if call else text


# Error text that the page does not need: the request ID and the client config (host, account ID).
_NOISE = re.compile(r"\s*(\[ReqId:[^\]]*\]\.?|Config:.*$)")


def _clean(text: str) -> str:
    return _NOISE.sub("", text).strip().rstrip(".")


def _reason(err: BaseException) -> str:
    if isinstance(err, NotBuiltError):
        return "Not built yet"
    if isinstance(err, (PartsReadError, SqlReadError)):
        return str(err)
    if isinstance(err, PermissionDenied):
        # Keep the Databricks message: it names the missing permission or scope.
        detail = _clean(str(err).splitlines()[0]) if str(err) else ""
        return f"No permission for this read: {detail[:200]}" if detail else "No permission for this read"
    if isinstance(err, PermissionError):
        # Raised by Bricksight with a plain message, for example for a missing user token.
        return str(err)
    if isinstance(err, Unauthenticated):
        return "The app could not sign in"
    if isinstance(err, NotFound):
        return "Not found on this workspace"
    if isinstance(err, ValueError) and "auth" in str(err).lower():
        return "The app could not sign in"
    if isinstance(err, DatabricksError):
        text = _clean(str(err).splitlines()[0]) if str(err) else type(err).__name__
        return text[:160]
    return f"Read failed ({type(err).__name__})"


def try_part(fn: Callable[[], T], default: T) -> tuple[T, str | None]:
    """Run one part of a reader. On error, return the default and the reason."""
    try:
        return fn(), None
    except Exception as err:  # noqa: BLE001 - one failed part must not stop the section
        return default, reason_for(err)


def as_text(value: Any) -> str | None:
    """Enum or value to plain text, for JSON."""
    if value is None:
        return None
    return getattr(value, "value", None) or str(value)
