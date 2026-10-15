"""Test set-up: import the app from app/ and run it in mock mode with no delay."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP_DIR))


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("USE_MOCK_DATA", "true")
    monkeypatch.setenv("MOCK_DELAY_SECONDS", "0")
    monkeypatch.setenv("CACHE_SECONDS", "60")
    monkeypatch.setenv("DEV_USER_EMAIL", "alex.t@agency-a.example")

    from bricksight import config, runner

    config.get_settings.cache_clear()
    runner._manager = None

    from fastapi.testclient import TestClient

    from bricksight.api import create_app

    with TestClient(create_app()) as c:
        yield c
    config.get_settings.cache_clear()
    runner._manager = None
