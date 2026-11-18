"""Put the Python packages of the app in app/vendor, so the deploy and the app need no internet.

Databricks Apps installs nothing: the app folder has no requirements.txt. main.py loads the packages
from app/vendor. Run this script on the laptop. It needs a package index one time (PyPI, or a mirror
in PIP_INDEX_URL). After that, the deploy uploads app/vendor with the app.

    python scripts/vendor_packages.py               # use requirements-app.lock
    python scripts/vendor_packages.py --update-lock # resolve requirements-app.txt again, write the lock

app/vendor/common.zip holds the packages that are the same on both Linux CPU types. Python loads them
from the zip, so the deploy copies few files. app/vendor/x86_64 and app/vendor/aarch64 hold the packages
with compiled files, which Python cannot load from a zip. Python 3.11, as on Databricks Apps.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "requirements-app.txt"
LOCK = ROOT / "requirements-app.lock"
VENDOR = ROOT / "app" / "vendor"
MANIFEST = VENDOR / "MANIFEST.json"
ARCHES = ("x86_64", "aarch64")
PYTHON = "3.11"
# Databricks Apps does not accept a file larger than 10 MB.
MAX_FILE_BYTES = 10 * 1024 * 1024
# 2: the shared packages are in one zip file, so the deploy copies few files.
LAYOUT = 2
# Left out: the compiled protobuf engine. It sits in the google/ namespace folder, and Python cannot
# join a namespace folder that is split between a zip and a folder. main.py sets the pure Python
# engine of protobuf (PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python), so google/ is all in the zip.
LEFT_OUT = ("google/_upb",)


def say(text: str) -> None:
    print(text, flush=True)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pip_install(target: Path, arch: str, args: list[str]) -> None:
    cmd = [
        sys.executable, "-m", "pip", "install", "--isolated", "--quiet", "--no-compile",
        "--target", str(target), "--platform", f"manylinux2014_{arch}",
        "--python-version", PYTHON, "--implementation", "cp", "--only-binary=:all:", *args,
    ]  # fmt: skip
    # Fixed argument list from this script, no shell.
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        say(result.stdout + result.stderr)
        sys.exit(
            "Stopped: pip could not get the packages. This step needs a package index one time: "
            "PyPI, or a mirror in PIP_INDEX_URL."
        )


def installed(folder: Path) -> dict[str, str]:
    """Package name to version, from the dist-info folders."""
    out = {}
    for info in folder.glob("*.dist-info"):
        meta = (info / "METADATA").read_text(encoding="utf-8").splitlines()
        name = next(line.split(":", 1)[1].strip() for line in meta if line.startswith("Name:"))
        version = next(line.split(":", 1)[1].strip() for line in meta if line.startswith("Version:"))
        out[name.lower()] = version
    return dict(sorted(out.items()))


def write_lock(tmp: Path) -> None:
    """Resolve requirements-app.txt for Linux and write every package with its exact version."""
    folder = tmp / "resolve"
    pip_install(folder, ARCHES[0], ["-r", str(REQUIREMENTS)])
    pins = installed(folder)
    lines = [
        "# Every app package with its exact version, made by scripts/vendor_packages.py --update-lock.",
        "# Do not edit by hand. Change requirements-app.txt, then make the lock again.",
        *(f"{name}=={version}" for name, version in pins.items()),
    ]
    LOCK.write_text("\n".join(lines) + "\n", encoding="utf-8")
    say(f"  Wrote {LOCK.name} with {len(pins)} packages.")


def tree_hash(path: Path) -> str:
    """Hash of a file or of all files in a folder, with their relative paths."""
    digest = hashlib.sha256()
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
    for f in files:
        digest.update(str(f.relative_to(path.parent)).encode())
        digest.update(f.read_bytes())
    return digest.hexdigest()


def units(folder: Path) -> list[Path]:
    """The parts to compare between CPU types, relative to the folder.

    A package or a file is one part. A namespace folder (no __init__.py, for example google/) is split
    into its children, so a package in it can go to the zip while its neighbour stays in a folder.
    """
    out = []
    for entry in sorted(folder.iterdir()):
        namespace = entry.is_dir() and not entry.name.endswith(".dist-info") and not (entry / "__init__.py").exists()
        if namespace and any((child / "__init__.py").exists() for child in entry.iterdir()):
            out.extend(child.relative_to(folder) for child in sorted(entry.iterdir()))
        else:
            out.append(entry.relative_to(folder))
    return out


def write_zip(source: Path, target: Path) -> None:
    """Zip a folder with fixed file times, so the same packages give the same zip."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in sorted(p for p in source.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(str(f.relative_to(source)), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, f.read_bytes())


def build(tmp: Path) -> dict:
    folders = {}
    for arch in ARCHES:
        folders[arch] = tmp / arch
        say(f"  Getting the packages for Linux {arch}, Python {PYTHON}.")
        pip_install(folders[arch], arch, ["--no-deps", "-r", str(LOCK)])
        shutil.rmtree(folders[arch] / "bin", ignore_errors=True)  # Start scripts: not used.
        for part in LEFT_OUT:
            shutil.rmtree(folders[arch] / part, ignore_errors=True)
    packages = installed(folders[ARCHES[0]])
    if packages != installed(folders[ARCHES[1]]):
        sys.exit("Stopped: the two CPU types got different packages.")
    # A part that is the same on both CPU types goes to common.zip. Python loads it from the zip.
    # A part with compiled files stays in the folder of its CPU type: Python cannot load those from a zip.
    common = tmp / "common"
    common.mkdir()
    for part in units(folders[ARCHES[0]]):
        paths = [folders[a] / part for a in ARCHES]
        if all(p.exists() for p in paths) and len({tree_hash(p) for p in paths}) == 1:
            (common / part).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(paths[0]), common / part)
            for p in paths[1:]:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    # A namespace folder must not be split between the zip and a folder: the import would fail.
    for arch in ARCHES:
        for d in folders[arch].iterdir():
            if d.is_dir() and any(d.iterdir()) and (common / d.name).is_dir() and not (d / "__init__.py").exists():
                sys.exit(f"Stopped: {d.name}/ is split between common.zip and {arch}/. Add the compiled part to LEFT_OUT.")
    # Python cannot load a namespace package (a folder with no __init__.py) from a zip.
    # So each such folder in the zip gets an __init__.py. The app uses only app/vendor, so no other part joins.
    for d in sorted(p for p in common.rglob("*") if p.is_dir()):
        is_code = any(d.rglob("*.py")) and not any(part.endswith(".dist-info") for part in d.relative_to(common).parts)
        if is_code and not (d / "__init__.py").exists():
            (d / "__init__.py").write_text("# Added by scripts/vendor_packages.py: a package in a zip needs this file.\n")
    write_zip(common, tmp / "common.zip")
    shutil.rmtree(common)
    for arch in ARCHES:  # Empty namespace folders that are left.
        for d in sorted(folders[arch].rglob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
    big = [p for p in tmp.rglob("*") if p.is_file() and p.stat().st_size > MAX_FILE_BYTES]
    if big:
        sys.exit(f"Stopped: {big[0].relative_to(tmp)} is larger than 10 MB. Databricks Apps does not accept it.")
    return {
        "lock_sha256": sha256(LOCK),
        "layout": LAYOUT,
        "python": PYTHON,
        "arches": list(ARCHES),
        "packages": packages,
    }


def is_current() -> bool:
    """True when app/vendor was made from the lock as it is now, in this layout."""
    if not (MANIFEST.is_file() and LOCK.is_file()):
        return False
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return (
        manifest.get("lock_sha256") == sha256(LOCK)
        and manifest.get("layout") == LAYOUT
        and (VENDOR / "common.zip").is_file()
        and all((VENDOR / a).is_dir() for a in ARCHES)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update-lock", action="store_true", help="Resolve requirements-app.txt again")
    parser.add_argument("--check", action="store_true", help="Only check that app/vendor is up to date")
    args = parser.parse_args()
    if args.check:
        sys.exit(0 if is_current() else "app/vendor is missing or old. Run: python scripts/vendor_packages.py")
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        if args.update_lock or not LOCK.is_file():
            write_lock(tmp)
        manifest = build(tmp / "vendor")
        (tmp / "vendor" / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        shutil.rmtree(VENDOR, ignore_errors=True)
        shutil.move(str(tmp / "vendor"), VENDOR)
    files = [p for p in VENDOR.rglob("*") if p.is_file()]
    size = sum(p.stat().st_size for p in files) / 1024 / 1024
    say(f"  app/vendor is ready: {len(manifest['packages'])} packages in {len(files)} files, {size:.0f} MB.")


if __name__ == "__main__":
    main()
