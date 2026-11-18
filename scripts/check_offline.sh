#!/usr/bin/env bash
# Prove that the app starts and works with no network, and with only the packages in app/vendor.
# Linux with Python 3.11 and unshare only. Sample data mode: the app reads no workspace.
# It starts the app in a network namespace with no network, reads every section, and sends a sample alert.
set -euo pipefail
cd "$(dirname "$0")/../app"
test -f vendor/MANIFEST.json || { echo "app/vendor is missing. Run: python scripts/vendor_packages.py"; exit 1; }
probe=$(mktemp)
cat > "$probe" <<'PY'
import json, socket, sys, time, urllib.request as u
# No proxy: the app is on this machine.
web = u.build_opener(u.ProxyHandler({}))
base = "http://127.0.0.1:8799"
def call(path, body=None):
    req = u.Request(base + path, data=None if body is None else json.dumps(body).encode(), method="POST" if body is not None or path.startswith("/api/refresh?") else "GET", headers={"Content-Type": "application/json"})
    return json.loads(web.open(req, timeout=5).read())
for _ in range(60):
    try:
        health = call("/api/health"); break
    except OSError:
        time.sleep(0.25)
else:
    sys.exit("The app did not start")
try:
    socket.create_connection(("pypi.org", 443), 2)
    sys.exit("The network is open: this is not a test")
except OSError:
    pass
run = call("/api/refresh?force=true")
for _ in range(200):
    state = call(f"/api/refresh/{run['refresh_id']}")
    if state["state"] == "done": break
    time.sleep(0.05)
bad = [s["name"] for s in state["sections"] if s["state"] != "done"]
if bad: sys.exit(f"Sections not read: {bad}")
for name in health["sections"]:
    if not call(f"/api/data/{name}")["available"]: sys.exit(f"No data: {name}")
sent = call("/api/alerts/send", {"check": "SC-21", "mode": "watch", "value": "3", "result": "fail", "destinations": ["dest-secops"]})
print(f"Version {health['version']}, SDK {health['sdk_version']}: {len(health['sections'])} sections read, alert '{sent['name']}' made.")
PY
# shellcheck disable=SC2016 # The inner script expands its own variables.
unshare -rn bash -c '
  # Turn on the loopback interface only (no "ip" tool needed).
  python3.11 -c "import socket,fcntl,struct; s=socket.socket(); f=struct.unpack(\"16sH\", fcntl.ioctl(s, 0x8913, struct.pack(\"16sH\", b\"lo\", 0)))[1]; fcntl.ioctl(s, 0x8914, struct.pack(\"16sH\", b\"lo\", f | 1))"
  USE_MOCK_DATA=true MOCK_DELAY_SECONDS=0 DEV_USER_EMAIL=alex.t@agency-a.example DATABRICKS_APP_PORT=8799 python3.11 main.py >/tmp/bricksight-offline.log 2>&1 &
  pid=$!
  status=0
  python3.11 -I "$1" || status=$?
  # The live path: load every Databricks API module from app/vendor, with no network.
  # A live client is not made here: it calls the workspace, and this test has no workspace.
  [ $status = 0 ] && { python3.11 -c "import main, pkgutil, importlib, databricks.sdk.service as svc; [importlib.import_module(\"databricks.sdk.service.\" + m.name) for m in pkgutil.iter_modules(svc.__path__)]; import certifi, pydantic_core, google.auth, google.protobuf; assert certifi.contents().startswith(\"\\n# Issuer\") or \"BEGIN CERTIFICATE\" in certifi.contents(); print(\"All Databricks API modules load from\", svc.__path__[0].split(\"/app/\")[1]); print(\"Compiled packages from\", pydantic_core.__file__.split(\"/app/\")[1].split(\"/pydantic\")[0], \"and CA certificates from\", certifi.where().split(\"/\")[1])" || status=$?; }
  kill $pid
  [ $status = 0 ] || cat /tmp/bricksight-offline.log
  exit $status
' _ "$probe"
rm -f "$probe"
echo "The app works with no network and only app/vendor."
