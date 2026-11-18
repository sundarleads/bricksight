"""The deploy and the app need no internet: Databricks installs nothing, and the packages are in app/vendor."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"
VENDOR = APP / "vendor"


def _pins(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            name, version = line.split("==")
            out[re.sub(r"[-_.]+", "-", name).lower()] = version
    return out


def test_databricks_installs_nothing():
    # Any of these files makes Databricks Apps install packages from a package index.
    for name in ("requirements.txt", "pyproject.toml", "uv.lock", "uv-requirements.txt", "package.json"):
        assert not (APP / name).exists(), f"app/{name} makes Databricks install packages"


def test_bundle_starts_from_vendor_with_no_terraform():
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text(encoding="utf-8"))
    assert bundle["bundle"]["engine"] == "direct"
    assert "app/vendor/**" in bundle["sync"]["include"]
    app = bundle["resources"]["apps"]["bricksight"]
    assert app["config"]["command"] == ["python", "main.py"]


def test_lock_has_every_pin_and_no_cryptography():
    wanted, lock = _pins(ROOT / "requirements-app.txt"), _pins(ROOT / "requirements-app.lock")
    assert {k: lock.get(k) for k in wanted} == wanted
    # cryptography has a file larger than 10 MB, which Databricks Apps does not accept.
    assert "cryptography" not in lock


@pytest.mark.skipif(not (VENDOR / "MANIFEST.json").is_file(), reason="app/vendor is not made on this machine")
def test_vendor_matches_the_lock_and_the_file_limit():
    import hashlib

    manifest = json.loads((VENDOR / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["lock_sha256"] == hashlib.sha256((ROOT / "requirements-app.lock").read_bytes()).hexdigest()
    assert manifest["python"] == "3.11" and set(manifest["arches"]) == {"x86_64", "aarch64"}
    got = {re.sub(r"[-_.]+", "-", k).lower(): v for k, v in manifest["packages"].items()}
    assert got == _pins(ROOT / "requirements-app.lock")
    big = [p for p in VENDOR.rglob("*") if p.is_file() and p.stat().st_size > 10 * 1024 * 1024]
    assert not big
    # Few files, so the deploy is fast: the shared packages are in one zip.
    assert manifest["layout"] == 2 and (VENDOR / "common.zip").is_file()
    assert len([p for p in VENDOR.rglob("*") if p.is_file() and "__pycache__" not in p.parts]) < 150


@pytest.mark.skipif(not (VENDOR / "common.zip").is_file(), reason="app/vendor is not made on this machine")
def test_zip_has_no_namespace_folder_and_no_compiled_file():
    import zipfile

    names = zipfile.ZipFile(VENDOR / "common.zip").namelist()
    assert not [n for n in names if n.endswith((".so", ".pyd"))]
    folders = {n.rsplit("/", 1)[0] for n in names if n.endswith(".py") and "/" in n}
    # Python cannot load a package from a zip without __init__.py at each level.
    missing = [f for f in folders if ".dist-info" not in f and f"{f}/__init__.py" not in names]
    assert not missing
