"""Email of the logged-in user: the X-Forwarded-Email header, or DEV_USER_EMAIL on a laptop."""

from __future__ import annotations

from fastapi import Request

from .config import get_settings


def current_email(request: Request) -> str | None:
    email = request.headers.get("x-forwarded-email", "").strip()
    if email:
        return email.lower()
    dev = get_settings().dev_user_email
    return dev.lower() if dev else None
