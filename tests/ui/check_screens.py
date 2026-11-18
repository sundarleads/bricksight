"""Browser check of the positive and negative paths, in sample data mode. Optional: needs Playwright and Chromium.

    python tests/ui/check_screens.py [--shots <folder>]

It starts the app two times on this machine:
1. With all data: every tab shows its content, the Send alert window works, and the page has no console error.
2. With failures (MOCK_FAIL): each failed tab shows why, what access it needs and who can give it,
   the security checks show "Not available" and never "All pass", and Send alert gives a plain reason.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".venv" / "bin" / "python"
TABS = ["Identity", "Compute", "Jobs", "Secrets", "AI & apps", "Settings", "Unity Catalog", "Zero Trust", "Cost"]
FAILS = "identity:admin,zerotrust:grant,cost:warehouse,uc:scope,send:admin"
# Glyphs that the writing rules do not allow on the page.
BANNED = ["·", "—", "–", "…", "→", "✓", "×"]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(fail: str) -> tuple[subprocess.Popen, str]:
    port = free_port()
    env = {
        **os.environ,
        "USE_MOCK_DATA": "true",
        "MOCK_DELAY_SECONDS": "0",
        "DEV_USER_EMAIL": "alex.t@agency-a.example",
        "MOCK_FAIL": fail,
        "NO_PROXY": "127.0.0.1,localhost",
    }
    cmd = [str(PYTHON), "-m", "uvicorn", "main:app", "--port", str(port), "--log-level", "warning"]
    proc = subprocess.Popen(cmd, cwd=ROOT / "app", env=env)  # noqa: S603 - fixed command
    for _ in range(80):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return proc, f"http://127.0.0.1:{port}"
        except OSError:
            time.sleep(0.1)
    proc.kill()
    sys.exit("The app did not start")


def open_page(page: Page, url: str) -> list[str]:
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    expect(page.get_by_text("Security checks").first).to_be_visible(timeout=15000)
    page.wait_for_function("() => !document.body.innerText.includes('Reading the data')", timeout=20000)
    return errors


def tab(page: Page, name: str) -> None:
    page.get_by_role("tab", name=name, exact=True).click()
    page.wait_for_timeout(150)


def no_banned_glyphs(page: Page, where: str) -> None:
    text = page.inner_text("body")
    found = [g for g in BANNED if g in text]
    assert not found, f"{where}: glyphs {found}"


def no_side_scroll(page: Page, where: str) -> None:
    wide = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1")
    assert not wide, f"{where}: the page scrolls sideways"


def shot(page: Page, folder: Path | None, name: str) -> None:
    if folder:
        page.screenshot(path=str(folder / f"{name}.png"))


def positive(page: Page, url: str, folder: Path | None) -> list[str]:
    errors = open_page(page, url)
    for name in TABS:
        tab(page, name)
        body = page.inner_text("main") if page.locator("main").count() else page.inner_text("body")
        assert "you cannot see this data" not in body, f"{name}: shows no access with all data"
        no_banned_glyphs(page, name)
        shot(page, folder, f"ok-{name.replace(' ', '-').replace('&', 'and').lower()}")
    # Send alert: open from a check, pick a user, send. Sample mode makes no alert.
    page.get_by_role("button", name="Send alert: Failed logins in the last 7 days").first.click()
    dialog = page.get_by_role("dialog", name="Send alert")
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="alex.t@agency-a.example").click()
    dialog.get_by_role("button", name="Send alert", exact=True).click()
    expect(dialog.get_by_text("Sample data: no alert was made in Databricks.")).to_be_visible()
    shot(page, folder, "ok-send-alert")
    dialog.get_by_role("button", name="Close", exact=True).last.click()
    for width in (390, 768, 1280, 1680):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(150)
        no_side_scroll(page, f"all data at {width} px")
    return errors


def negative(page: Page, url: str, folder: Path | None) -> list[str]:
    errors = open_page(page, url)
    need = {
        "Identity": ("Only workspace admins", "app service principal of Bricksight is in the workspace admins group"),
        "Zero Trust": ("No access to system.access.audit", "USE SCHEMA and SELECT on the schema system.access"),
        "Cost": ("the SQL warehouse of Bricksight is not set", "USE SCHEMA and SELECT on the schema system.billing"),
        "Unity Catalog": ("Your user token has no sql scope", "Unity Catalog scopes of the app"),
    }
    for name, (why, access) in need.items():
        tab(page, name)
        panel = page.get_by_role("status").filter(has_text="you cannot see this data")
        expect(panel).to_be_visible()
        text = panel.inner_text()
        assert why in text and access in text and "Who can give it" in text, f"{name}: {text}"
        assert ".." not in text, f"{name}: double full stop"
        no_banned_glyphs(page, name)
        panel.scroll_into_view_if_needed()
        shot(page, folder, f"no-access-{name.replace(' ', '-').lower()}")
    # The other tabs still show their data.
    for name in ("Compute", "Jobs", "Secrets", "Settings"):
        tab(page, name)
        assert page.get_by_role("status").filter(has_text="you cannot see this data").count() == 0, name
    # Security checks: no "All pass" for a group that was not read, and no bell on a check that was not read.
    page.set_viewport_size({"width": 1680, "height": 950})
    page.wait_for_timeout(200)
    heads = page.locator("section > button").filter(has_text="Zero Trust")
    expect(heads.first).to_be_visible()
    for group in ("Zero Trust", "Cost", "Identity"):
        head = page.locator("section > button").filter(has_text=group).first.inner_text()
        assert "All pass" not in head and "Not available" in head, f"{group} group: {head}"
    assert page.get_by_role("button", name="Send alert: Failed logins in the last 7 days").count() == 0
    shot(page, folder, "no-access-checks")
    # Send alert with no Identity read: the window says why.
    page.get_by_role("button", name="Send alert: Clusters with no isolation").first.click()
    dialog = page.get_by_role("dialog", name="Send alert")
    expect(dialog.get_by_text("The recipients were not read")).to_be_visible()
    expect(dialog.get_by_text("user list of the Identity tab")).to_be_visible()
    expect(dialog.get_by_role("button", name="Send alert", exact=True)).to_be_disabled()
    shot(page, folder, "no-access-send-alert")
    dialog.get_by_role("button", name="Cancel").click()
    # The browser logs each refused call (409) itself. The page shows the reason.
    return [e for e in errors if not e.startswith("Failed to load resource")]


def denied_send(page: Page, url: str, folder: Path | None) -> list[str]:
    """Identity is read, but Databricks refuses to make the alert."""
    errors = open_page(page, url)
    page.get_by_role("button", name="Send alert: Clusters with no isolation").first.click()
    dialog = page.get_by_role("dialog", name="Send alert")
    dialog.get_by_role("button", name="alex.t@agency-a.example").click()
    dialog.get_by_role("button", name="Send alert", exact=True).click()
    expect(dialog.get_by_text("The alert was not made.")).to_be_visible()
    expect(dialog.get_by_text("CAN USE on the SQL warehouse of Bricksight").first).to_be_visible()
    shot(page, folder, "denied-send-alert")
    # The browser logs the refused call (403) itself. The page shows the reason.
    return [e for e in errors if not e.startswith("Failed to load resource")]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", type=Path, help="Folder for screenshots")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for title, fail, check in (
            ("All data", "", positive),
            ("No access", FAILS, negative),
            ("Alert refused", "send:admin", denied_send),
        ):
            proc, url = start(fail)
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = check(page, url, args.shots)
                assert not errors, f"{title}: console errors {errors}"
                results.append(title)
                page.close()
            finally:
                proc.terminate()
                proc.wait()
        browser.close()
    print("Browser checks passed: " + ", ".join(results) + ".")


if __name__ == "__main__":
    main()
