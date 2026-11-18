"""Turn SDK errors into short, plain reasons for the page (spec rule R7)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, TypeVar

from databricks.sdk.errors import DatabricksError, NotFound, PermissionDenied, Unauthenticated

T = TypeVar("T")


# One text for a missing user token, in all places.
NO_CONSENT = (
    "The app did not get your user token. Open the app again and give consent. "
    "If this stays, ask a workspace admin to turn on user authorisation for the app"
)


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


def databricks_text(err: BaseException) -> str:
    """The first line of the Databricks message, with no request ID or client config."""
    return _clean(str(err).splitlines()[0])[:200] if str(err) else type(err).__name__


def _reason(err: BaseException) -> str:
    if isinstance(err, NotBuiltError):
        return "Not built yet"
    if isinstance(err, (PartsReadError, SqlReadError)):
        return str(err)
    if isinstance(err, PermissionDenied):
        # Keep the Databricks message: it names the missing permission or scope.
        detail = _clean(str(err).splitlines()[0]) if str(err) else ""
        scope = scope_hint(detail)
        if scope:
            return scope
        return f"No permission for this read: {detail[:200]}" if detail else "No permission for this read"
    if isinstance(err, PermissionError):
        # Raised by Bricksight with a plain message, for example for a missing user token.
        return str(err)
    if isinstance(err, Unauthenticated):
        return "The app could not sign in. Open the app again. If this stays, ask a workspace admin to check the app"
    if isinstance(err, NotFound):
        return "Not found on this workspace"
    if isinstance(err, ValueError) and "auth" in str(err).lower():
        return "The app could not sign in"
    if isinstance(err, DatabricksError):
        text = _clean(str(err).splitlines()[0]) if str(err) else type(err).__name__
        return text[:160]
    return f"Read failed ({type(err).__name__})"


# A user token with no scope for the API, for example "does not have required scopes: sql".
_SCOPE = re.compile(r"required scopes?\W+([a-z][\w.,:* -]*)", re.I)


def scope_hint(detail: str) -> str | None:
    """Plain text for a missing scope of the user token: which scope, and who can add it."""
    found = _SCOPE.search(detail or "")
    if not found:
        return None
    scopes = found.group(1).strip(" .")[:80]
    return (
        f"Your user token has no {scopes} scope. Ask a workspace admin to add the scope to the user "
        "authorisation of the app, then open the app again and give consent"
    )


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
