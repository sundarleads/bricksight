"""Entry point for Databricks Apps: python main.py.

The Python packages are in vendor/ (made by scripts/vendor_packages.py). Databricks installs nothing,
so the deploy and the app need no internet. On the laptop, the packages come from .venv.
"""

import os
import platform
import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "vendor"
_ARCH = {"amd64": "x86_64", "arm64": "aarch64"}


def use_vendor() -> None:
    """Put the packages of this CPU type first on the import path. Only on Linux, where the app runs."""
    if sys.platform != "linux" or not VENDOR.is_dir():
        return
    arch = platform.machine().lower()
    arch = _ARCH.get(arch, arch)
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    if version != "3.11" or not (VENDOR / arch).is_dir():
        sys.exit(f"Bricksight: app/vendor has no packages for Python {version} on {arch}. Run scripts/vendor_packages.py.")
    # Only app/vendor: the libraries that Databricks installs in the app environment are not used,
    # so a different version there can never change the app.
    kept = [p for p in sys.path if not p.rstrip("/").endswith(("site-packages", "dist-packages"))]
    sys.path[:] = [str(VENDOR / arch), str(VENDOR / "common.zip"), *kept]
    # The compiled protobuf engine is not in app/vendor (see scripts/vendor_packages.py).
    os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
    print(f"Bricksight: packages from app/vendor ({arch}, Python {version})", flush=True)


use_vendor()

from bricksight.api import create_app  # noqa: E402 - after the import path is set

app = create_app()

if __name__ == "__main__":
    import uvicorn

    # Databricks Apps sends the traffic to this port.
    port = int(os.environ.get("DATABRICKS_APP_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)  # nosec B104  # noqa: S104
