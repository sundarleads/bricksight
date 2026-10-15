"""Unit tests for scripts/deploy.py (no network, no CLI)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

SPEC = importlib.util.spec_from_file_location("deploy", Path(__file__).resolve().parents[2] / "scripts" / "deploy.py")
deploy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy)


def test_values_are_saved_for_the_target(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "ROOT", tmp_path)
    monkeypatch.setattr(deploy, "WORKSPACES_FILE", tmp_path / "none.yml")
    args = SimpleNamespace(
        yes=True,
        serverless_interactive_id="d9de8ccc-a590-3c71-9458-80a7801e63c3",
        serverless_automated_id="d488e5ba-053d-3b5b-b7ab-17190c5af56a",
        time_zone="Asia/Singapore",
    )
    old = tmp_path / ".databricks/bundle/prod/variable-overrides.json"
    old.parent.mkdir(parents=True)
    old.write_text('{"workspace_label": "Agency A prod"}')
    deploy.workspace_values("prod", args)
    saved = json.loads((tmp_path / ".databricks/bundle/prod/variable-overrides.json").read_text())
    assert saved == {
        "serverless_interactive_id": "d9de8ccc-a590-3c71-9458-80a7801e63c3",
        "serverless_automated_id": "d488e5ba-053d-3b5b-b7ab-17190c5af56a",
        "display_time_zone": "Asia/Singapore",
        "uc_sql_warehouse_id": "none",
    }


def test_sql_warehouse_is_checked_and_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "ROOT", tmp_path)
    monkeypatch.setattr(deploy, "WORKSPACES_FILE", tmp_path / "none.yml")
    w = MagicMock()
    w.warehouses.get.return_value = SimpleNamespace(name="Serverless Starter Warehouse")
    args = SimpleNamespace(
        yes=True, serverless_interactive_id="", serverless_automated_id="", time_zone="", uc_sql_warehouse_id="abc123"
    )
    deploy.workspace_values("dev", args, w=w)
    saved = json.loads((tmp_path / ".databricks/bundle/dev/variable-overrides.json").read_text())
    assert saved["uc_sql_warehouse_id"] == "abc123"
    w.warehouses.get.side_effect = RuntimeError("not found")
    with pytest.raises(SystemExit):
        deploy.workspace_values("dev", args, w=w)


def test_bad_serverless_id_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "ROOT", tmp_path)
    monkeypatch.setattr(deploy, "WORKSPACES_FILE", tmp_path / "none.yml")
    args = SimpleNamespace(yes=True, serverless_interactive_id="not-an-id", serverless_automated_id="", time_zone="")
    with pytest.raises(SystemExit):
        deploy.workspace_values("dev", args)


def test_app_is_added_to_admins_once(capsys):
    w = MagicMock()
    w.apps.get.return_value = SimpleNamespace(service_principal_id=42, service_principal_name="app-sp", url="https://x")
    w.groups.list.return_value = iter([SimpleNamespace(id="g1", members=[])])
    deploy.add_app_to_admins(w, "bricksight", auto=True)
    w.groups.patch.assert_called_once()
    w.groups.list.return_value = iter([SimpleNamespace(id="g1", members=[SimpleNamespace(value="42")])])
    w.groups.patch.reset_mock()
    deploy.add_app_to_admins(w, "bricksight", auto=True)
    w.groups.patch.assert_not_called()


def test_build_only_when_the_page_changed(tmp_path, monkeypatch):
    import os
    import time

    monkeypatch.setattr(deploy, "ROOT", tmp_path)
    src = tmp_path / "frontend" / "src"
    src.mkdir(parents=True)
    (src / "App.tsx").write_text("a")
    assert deploy.build_needed() == "there is no build yet"
    built = tmp_path / "app" / "static" / "index.html"
    built.parent.mkdir(parents=True)
    built.write_text("x")
    old = time.time() - 100
    os.utime(src / "App.tsx", (old, old))
    assert deploy.build_needed() is None
    (src / "App.tsx").write_text("b")
    assert "App.tsx changed" in deploy.build_needed()


def test_workspace_file_gives_name_and_app_links(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "WORKSPACES_FILE", tmp_path / "workspaces.yml")
    monkeypatch.setattr(deploy, "CLI_CONFIG", tmp_path / ".databrickscfg")
    (tmp_path / "workspaces.yml").write_text(
        "workspaces:\n"
        "  - name: Agency A dev\n    url: https://dev.example/\n    app: bricksight-dev\n"
        "  - name: Agency A prod\n    url: https://prod.example\n"
        "  - name: Agency B\n    url: https://nologin.example\n"
    )
    (tmp_path / ".databrickscfg").write_text("[prod]\nhost = https://prod.example\n")
    clients = {}

    def fake_client(profile):
        clients[profile] = MagicMock()
        clients[profile].apps.get.return_value = SimpleNamespace(url="https://bricksight-1.example")
        clients[profile].get_workspace_id.return_value = 222
        return clients[profile]

    monkeypatch.setattr(deploy, "WorkspaceClient", fake_client)
    name, links, names = deploy.workspace_links("https://dev.example", 111)
    assert name == "Agency A dev"
    assert links == [{"name": "Agency A prod", "url": "https://bricksight-1.example"}]
    assert names == {"111": "Agency A dev", "222": "Agency A prod"}
    clients["prod"].apps.get.assert_called_once_with("bricksight")


def test_workspace_name_comes_from_the_file(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "ROOT", tmp_path)
    monkeypatch.setattr(deploy, "WORKSPACES_FILE", tmp_path / "workspaces.yml")
    (tmp_path / "workspaces.yml").write_text("workspaces:\n  - name: Agency A dev\n    url: https://dev.example\n")
    args = SimpleNamespace(yes=True, serverless_interactive_id="", serverless_automated_id="", time_zone="")
    deploy.workspace_values("dev", args, "https://dev.example/")
    saved = json.loads((tmp_path / ".databricks/bundle/dev/variable-overrides.json").read_text())
    assert saved["workspace_label"] == "Agency A dev"
    (tmp_path / "workspaces.yml").write_text("workspaces: []\n")
    deploy.workspace_values("dev", args, "https://dev.example/")
    saved = json.loads((tmp_path / ".databricks/bundle/dev/variable-overrides.json").read_text())
    assert "workspace_label" not in saved


def test_cli_version_check(monkeypatch):
    assert deploy.cli_version("Databricks CLI v1.16.1") == (1, 16, 1)
    assert deploy.cli_version("no version here") is None
    monkeypatch.setattr(deploy.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="Databricks CLI v0.240.0"))
    with pytest.raises(SystemExit) as err:
        deploy.check_cli()
    assert "too old" in str(err.value) and "brew upgrade databricks" in str(err.value)
    monkeypatch.setattr(deploy.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="Databricks CLI v1.20.0"))
    deploy.check_cli()
