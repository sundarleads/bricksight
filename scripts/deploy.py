"""Deploy Bricksight to one workspace: build, admin checks, workspace values, bundle deploy and run.

Each step checks first and asks before a change, so you can run it again at any time.

Usage (the default target is prod):
    python scripts/deploy.py --profile DEFAULT

Without questions, for a pipeline:
    python scripts/deploy.py --profile agency-a --target prod --yes \
        --serverless-interactive-id <id> --serverless-automated-id <id> --time-zone Asia/Singapore \
        --uc-sql-warehouse-id <id or none> --usage-policy-id <id>
"""

from __future__ import annotations

import argparse
import configparser
import json
import re
import subprocess
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import iam
from databricks.sdk.service.workspace import WorkspaceObjectAccessControlRequest, WorkspaceObjectPermissionLevel

ROOT = Path(__file__).resolve().parents[1]
# Front end source. A change to any of these needs a new build.
FRONTEND_SOURCES = ["src", "public", "index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json"]
ADMIN_FOLDER = "/Workspace/Admins"
APP_KEY = "bricksight"
WORKSPACES_FILE = ROOT / "config" / "workspaces.yml"
CLI_CONFIG = Path.home() / ".databrickscfg"
ID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def say(text: str) -> None:
    print(text, flush=True)


def step(n: int, text: str) -> None:
    say(f"\nStep {n}. {text}")


def ask_yes(question: str, auto: bool) -> bool:
    if auto:
        return True
    return input(f"  {question} [y/N] ").strip().lower() in {"y", "yes"}


def run(cmd: list[str], capture: bool = False, stop: bool = True) -> str | None:
    """Run a command. Show its output live, unless `capture` returns it as data."""
    say("  $ " + " ".join(cmd))
    # Fixed argument list from this script, no shell.
    result = subprocess.run(cmd, cwd=ROOT, capture_output=capture, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        if not stop:
            return None
        if capture:
            say((result.stdout or "") + (result.stderr or ""))
        sys.exit(f"Stopped: the command failed (exit code {result.returncode}). Fix the error above, then run this script again.")
    return result.stdout or ""


def build_needed() -> str | None:
    """Return why a build is needed, or None when the last build is up to date."""
    built = ROOT / "app" / "static" / "index.html"
    if not built.exists():
        return "there is no build yet"
    built_at = built.stat().st_mtime
    for name in FRONTEND_SOURCES:
        path = ROOT / "frontend" / name
        files = [path] if path.is_file() else (p for p in path.rglob("*") if p.is_file())
        for f in files:
            if f.stat().st_mtime > built_at:
                return f"{f.relative_to(ROOT)} changed after the last build"
    return None


# Oldest supported Databricks CLI. The app usage_policy_id field needs CLI 0.283.0 or later.
MIN_CLI = (1, 16, 1)


def cli_version(text: str) -> tuple[int, int, int] | None:
    """'Databricks CLI v1.16.1' to (1, 16, 1). None when the text has no version."""
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", text)
    return tuple(int(x) for x in found.groups()) if found else None  # type: ignore[return-value]


def check_cli() -> None:
    try:
        cmd = ["databricks", "--version"]  # The CLI on PATH.
        out = subprocess.run(cmd, capture_output=True, text=True, check=False).stdout  # noqa: S603
    except FileNotFoundError:
        sys.exit("Stopped: the Databricks CLI is not installed. See docs/setup.md.")
    found = cli_version(out)
    need = ".".join(map(str, MIN_CLI))
    if found is None or found < MIN_CLI:
        have = ".".join(map(str, found)) if found else "not known"
        sys.exit(
            f"Stopped: Databricks CLI {have} is too old. This bundle needs {need} or newer.\n"
            "Update it, then run this script again. With Homebrew: brew upgrade databricks"
        )
    say(f"  OK: Databricks CLI {'.'.join(map(str, found))} (needs {need} or newer).")


def check_admin(w: WorkspaceClient) -> str:
    me = w.current_user.me()
    groups = {g.display for g in (me.groups or [])}
    if "admins" not in groups:
        sys.exit(f"Stopped: {me.user_name} is not a workspace admin. A workspace admin must run this script.")
    say(f"  OK: {me.user_name} is a workspace admin.")
    return me.user_name


def admin_folder(w: WorkspaceClient, me: str, auto: bool) -> None:
    w.workspace.mkdirs(ADMIN_FOLDER)  # Does nothing if the folder is there.
    info = w.workspace.get_status(ADMIN_FOLDER)
    perms = w.workspace.get_permissions("directories", str(info.object_id))
    others = []
    for acl in perms.access_control_list or []:
        name = acl.group_name or acl.user_name or acl.service_principal_name
        if name not in {"admins", me}:
            others.append((name, [p.permission_level.value for p in acl.all_permissions or []]))
    if not others:
        say(f"  OK: only admins can open {ADMIN_FOLDER}.")
        return
    say(f"  These principals can also open {ADMIN_FOLDER}:")
    for name, levels in others:
        say(f"    {name}: {', '.join(levels)}")
    if ask_yes("Set the folder to admins only?", auto):
        w.workspace.set_permissions(
            "directories",
            str(info.object_id),
            access_control_list=[
                WorkspaceObjectAccessControlRequest(
                    group_name="admins", permission_level=WorkspaceObjectPermissionLevel.CAN_MANAGE
                )
            ],
        )
        say("  Done. Inherited permissions cannot be removed here. Check the folder in Workspace > Admins > Share.")


def _show(path: Path) -> str:
    """Path for messages: relative to the project when possible."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _host(url: str | None) -> str:
    return (url or "").strip().rstrip("/").lower()


def read_workspaces() -> list[dict[str, str]]:
    """Read config/workspaces.yml. No file means no other workspaces."""
    if not WORKSPACES_FILE.exists():
        return []
    try:
        import yaml
    except ImportError:
        sys.exit("Stopped: PyYAML is missing. Run: pip install -r requirements-dev.txt")
    data = yaml.safe_load(WORKSPACES_FILE.read_text()) or {}
    items = data.get("workspaces") or []
    out = []
    for item in items:
        name, url = str(item.get("name", "")).strip(), _host(item.get("url"))
        if not name or not url.startswith("https://"):
            sys.exit(f"Stopped: each workspace in {_show(WORKSPACES_FILE)} needs a name and an https:// url.")
        out.append(
            {"name": name, "url": url, "app": str(item.get("app") or "bricksight"), "profile": str(item.get("profile") or "")}
        )
    return out


def profile_for(url: str) -> str | None:
    """The first CLI profile in ~/.databrickscfg for this workspace URL."""
    cfg = configparser.ConfigParser()
    cfg.read(CLI_CONFIG)
    for section in ["DEFAULT", *cfg.sections()]:
        if _host(cfg[section].get("host")) == url:
            return section
    return None


def workspace_links(current_url: str, current_id: int | None = None) -> tuple[str | None, list[dict[str, str]], dict[str, str]]:
    """This workspace name, the app URLs of other workspaces (for the menu), and workspace ID to name."""
    name, links, names = None, [], {}
    for ws in read_workspaces():
        if ws["url"] == _host(current_url):
            name = ws["name"]
            if current_id:
                names[str(current_id)] = ws["name"]
            continue
        profile = ws["profile"] or profile_for(ws["url"])
        if not profile:
            say(f"  Skipped {ws['name']}: no CLI login for {ws['url']}. Run: databricks auth login --host {ws['url']}")
            continue
        client = WorkspaceClient(profile=profile)
        try:
            names[str(client.get_workspace_id())] = ws["name"]
        except Exception:  # noqa: BLE001 - the name is only for the bindings view
            say(f"  {ws['name']}: the workspace ID was not found, so the bindings view shows its ID.")
        try:
            url = client.apps.get(ws["app"]).url
        except Exception as err:  # noqa: BLE001 - one workspace must not stop the deploy
            say(f"  Skipped {ws['name']}: the app {ws['app']} was not found there ({type(err).__name__}). Deploy it there first.")
            continue
        links.append({"name": ws["name"], "url": url})
        say(f"  Link: {ws['name']} -> {url}")
    return name, links, names


def check_warehouse(w: WorkspaceClient | None, value: str) -> None:
    """Stop when the warehouse ID is not a warehouse in this workspace. "none" turns the SQL reads off."""
    if w is None or value in {"", "none"}:
        return
    try:
        w.warehouses.get(value)
    except Exception as err:  # noqa: BLE001 - any error means the ID cannot be used
        reason = type(err).__name__
        sys.exit(
            f"Stopped: '{value}' is not a SQL warehouse that you can see ({reason}). "
            "Find the ID in the workspace: SQL Warehouses > open the warehouse > Overview. Or enter none."
        )


def bundle_default(name: str) -> str:
    """The default of a bundle variable in databricks.yml, or "" when it has none."""
    text = (ROOT / "databricks.yml").read_text() if (ROOT / "databricks.yml").exists() else ""
    found = re.search(rf"^  {re.escape(name)}:\n(?:    .*\n)*?    default: \"?([^\"\n]*)\"?", text, re.M)
    return found.group(1).strip() if found else ""


def workspace_values(
    target: str, args: argparse.Namespace, current_url: str = "", current_id: int | None = None, w: WorkspaceClient | None = None
) -> None:
    path = ROOT / ".databricks" / "bundle" / target / "variable-overrides.json"
    values = json.loads(path.read_text()) if path.exists() else {}
    # The workspace API gives no name, so it comes from config/workspaces.yml, or else from the URL.
    values.pop("workspace_label", None)
    if WORKSPACES_FILE.exists():
        say(f"  Reading {_show(WORKSPACES_FILE)}")
        own_name, links, names = workspace_links(current_url, current_id)
        values["workspace_links"] = json.dumps(links)
        values["workspace_names"] = json.dumps(names)
        if own_name:
            values["workspace_label"] = own_name
            say(f"  Workspace name on the page: {own_name}")
    if "workspace_label" not in values:
        say("  Workspace name on the page: the first part of the URL.")
        say(f"  To show a name, add this workspace to {_show(WORKSPACES_FILE)}.")
    wanted = [
        ("serverless_interactive_id", args.serverless_interactive_id, "ID of Default interactive compute"),
        ("serverless_automated_id", args.serverless_automated_id, "ID of Default automated compute"),
        ("display_time_zone", args.time_zone, "Time zone, for example Asia/Singapore or UTC"),
        ("uc_sql_warehouse_id", getattr(args, "uc_sql_warehouse_id", ""), "SQL warehouse ID for Unity Catalog reads (none: off)"),
        ("usage_policy_id", getattr(args, "usage_policy_id", ""), "Serverless usage policy ID for cost tags"),
    ]
    if any(not values.get(k) and not given for k, given, _ in wanted[:2]) and not args.yes:
        say("  Find the serverless IDs in the workspace: Compute > Serverless > open the object > Copy compute ID.")
        say("  Press Enter to keep the value in brackets, or to leave it empty.")
    for key, given, label in wanted:
        value = given or values.get(key, "")
        if key == "usage_policy_id":
            value = value or bundle_default(key)
        if key == "uc_sql_warehouse_id":
            value = value or bundle_default(key) or "none"
        if not args.yes:
            entered = input(f"  {label} [{value}]: ").strip()
            value = entered or value
        if (key.startswith("serverless") or key == "usage_policy_id") and value and not ID_PATTERN.match(value):
            sys.exit(f"Stopped: '{value}' is not an ID. It looks like d9de8ccc-a590-3c71-9458-80a7801e63c3.")
        if key == "uc_sql_warehouse_id":
            check_warehouse(w, value)
        if value:
            values[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n")
    say(f"  Saved in {_show(path)} (Git ignores this file).")


def add_app_to_admins(w: WorkspaceClient, app_name: str, auto: bool) -> None:
    app = w.apps.get(app_name)
    sp_id = str(app.service_principal_id)
    admins = next(iter(w.groups.list(filter='displayName eq "admins"', attributes="id,members")))
    if any(m.value == sp_id for m in admins.members or []):
        say(f"  OK: the app service principal ({app.service_principal_name}) is in admins.")
    elif ask_yes(f"Add the app service principal {app.service_principal_name} to admins?", auto):
        w.groups.patch(
            admins.id,
            operations=[iam.Patch(op=iam.PatchOp.ADD, path="members", value=[{"value": sp_id}])],
            schemas=[iam.PatchSchema.URN_IETF_PARAMS_SCIM_API_MESSAGES_2_0_PATCH_OP],
        )
        say("  Done.")
    else:
        say("  Skipped. The app shows 'Not available' for admin reads until you add it.")
    say(f"\nThe app is ready: {app.url}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy Bricksight to one workspace.")
    parser.add_argument("--profile", required=True, help="Databricks CLI profile of the workspace")
    parser.add_argument("--target", default="prod", help="Bundle target: prod (default), dev or demo")
    parser.add_argument("--serverless-interactive-id", default="")
    parser.add_argument("--serverless-automated-id", default="")
    parser.add_argument("--time-zone", default="")
    parser.add_argument("--uc-sql-warehouse-id", default="", help="SQL warehouse for Unity Catalog reads, or none")
    parser.add_argument("--usage-policy-id", default="", help="Serverless usage policy for the app compute (cost tags)")
    parser.add_argument("--yes", action="store_true", help="Answer yes to all questions (for a pipeline)")
    parser.add_argument("--force-build", action="store_true", help="Build the front end even if it is up to date")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="No internet on this laptop: use the front end build and app/vendor as they are, build nothing",
    )
    args = parser.parse_args()

    w = WorkspaceClient(profile=args.profile)
    bundle = ["databricks", "bundle"]
    flags = ["-t", args.target, "--profile", args.profile]

    step(0, "Check the Databricks CLI version")
    check_cli()
    step(1, "Build the front end (only if the page changed)")
    reason = "you asked for it" if args.force_build else build_needed()
    if args.offline:
        if not (ROOT / "app" / "static" / "index.html").exists():
            sys.exit("Stopped: --offline needs the front end build in app/static. Copy it from the release folder.")
        say("  Not built (--offline): the app/static build is used as it is.")
    elif reason:
        say(f"  Building, because {reason}.")
        run(["bash", "scripts/build_frontend.sh"])
    else:
        say("  Not needed: the last build is up to date.")
    step(2, "Put the Python packages in app/vendor (only if the lock changed)")
    if (ROOT / "app" / "requirements.txt").exists():
        sys.exit("Stopped: app/requirements.txt makes Databricks install packages from the internet. Delete it.")
    if run([sys.executable, "scripts/vendor_packages.py", "--check"], capture=True, stop=False) is not None:
        say("  Not needed: app/vendor is up to date.")
    elif args.offline:
        sys.exit("Stopped: app/vendor is missing or old, and --offline gets no packages. Copy it from the release folder.")
    else:
        run([sys.executable, "scripts/vendor_packages.py"])
    step(3, "Check that you are a workspace admin")
    me = check_admin(w)
    step(4, f"Make the admin folder {ADMIN_FOLDER} and check who can open it")
    admin_folder(w, me, args.yes)
    step(5, "Values for this workspace")
    try:
        current_id = w.get_workspace_id()
    except Exception:  # noqa: BLE001 - the ID is only for the workspace names
        current_id = None
    workspace_values(args.target, args, w.config.host, current_id, w)
    step(6, "Validate, deploy and start the app")
    plan = json.loads(run([*bundle, "validate", "--strict", "--output", "json", *flags], capture=True))
    app_name = plan["resources"]["apps"][APP_KEY]["name"]
    run([*bundle, "deploy", *flags])
    run([*bundle, "run", APP_KEY, *flags])
    step(7, "Give the app its read rights")
    add_app_to_admins(w, app_name, args.yes)


if __name__ == "__main__":
    main()
