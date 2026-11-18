"""Unit tests for the live readers (no network).

The fake WorkspaceClient returns real SDK objects, so the field names are checked.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from databricks.sdk.errors import PermissionDenied, ResourceDoesNotExist
from databricks.sdk.service import catalog, compute, iam, jobs, oauth2, pipelines, settings, settingsv2, sql, workspace


@pytest.fixture()
def ctx():
    from bricksight.progress import ReadContext, RefreshRun

    run = RefreshRun(user_key="t", force=True, plan_hint={})
    return lambda section: ReadContext(run, section, lambda fn, items: [fn(i) for i in items])


def _patch(monkeypatch, module: str, client):
    import importlib

    monkeypatch.setattr(importlib.import_module(f"bricksight.readers.{module}"), "get_client", lambda: client)


def test_identity(monkeypatch, ctx):
    w = MagicMock()
    w.service_principals.list.return_value = iter(
        [
            iam.ServicePrincipal(id="1", application_id="app-1", display_name="sp-ingest", active=True),
            iam.ServicePrincipal(id="2", application_id="app-2", display_name="sp-locked", active=True),
        ]
    )
    w.users.list.return_value = iter(
        [
            iam.User(
                id="10", user_name="a@agency-a.example", display_name="A", active=False, groups=[iam.ComplexValue(display="g1")]
            )
        ]
    )
    w.groups.list.return_value = iter(
        [
            iam.Group(
                id="g",
                display_name="g1",
                members=[iam.ComplexValue(value="10", ref="Users/10"), iam.ComplexValue(value="1", ref="ServicePrincipals/1")],
            )
        ]
    )

    def secrets(sp_id):
        if sp_id == "2":
            raise PermissionDenied("no")
        return iter(
            [oauth2.SecretInfo(id="s1", create_time="2026-01-01T00:00:00Z", expire_time="2027-01-01T00:00:00Z", secret_hash="x")]
        )

    w.service_principal_secrets_proxy.list.side_effect = secrets
    _patch(monkeypatch, "identity_tab", w)
    from bricksight.readers.identity_tab import read_identity

    out = read_identity(ctx("identity"), None)
    sp1, sp2 = out["service_principals"]
    assert sp1["secrets"][0]["expire_time"] == 1798761600000
    assert "secret_hash" not in str(out)
    assert sp2["secrets_available"] is False and sp2["secrets_reason"].startswith("No permission for this read")
    assert out["groups"][0]["members"] == [
        {"type": "user", "name": "a@agency-a.example"},
        {"type": "service_principal", "name": "app-1"},
    ]
    assert out["users"][0]["active"] is False and out["users"][0]["groups"] == ["g1"]


def _acl(group, level):
    return compute.ClusterAccessControlResponse(
        group_name=group, all_permissions=[compute.ClusterPermission(permission_level=compute.ClusterPermissionLevel(level))]
    )


def test_compute(monkeypatch, ctx):
    from bricksight import config

    monkeypatch.setenv("SERVERLESS_INTERACTIVE_ID", "i-1")
    monkeypatch.setenv("SERVERLESS_AUTOMATED_ID", "a-1")
    config.get_settings.cache_clear()
    w = MagicMock()
    w.clusters.spark_versions.return_value = compute.GetSparkVersionsResponse(
        versions=[compute.SparkVersion(key="16.4.x-scala2.12", name="16.4 LTS (Scala 2.12)")]
    )
    w.clusters.list.return_value = iter(
        [
            compute.ClusterDetails(
                cluster_id="c1",
                cluster_name="etl",
                cluster_source=compute.ClusterSource.UI,
                state=compute.State.RUNNING,
                data_security_mode=compute.DataSecurityMode.NONE,
                spark_version="16.4.x-scala2.12",
                autotermination_minutes=0,
                policy_id="p1",
            ),
            compute.ClusterDetails(cluster_id="c2", cluster_name="job-run", cluster_source=compute.ClusterSource.JOB),
        ]
    )
    w.cluster_policies.list.return_value = iter([compute.Policy(policy_id="p1", name="etl-policy")])
    w.warehouses.list.return_value = iter(
        [sql.EndpointInfo(id="w1", name="bi", state=sql.State.RUNNING, enable_serverless_compute=True)]
    )
    w.clusters.get_permissions.return_value = compute.ClusterPermissions(access_control_list=[_acl("users", "CAN_ATTACH_TO")])
    w.warehouses.get_permissions.side_effect = PermissionDenied("no")
    w.permissions.get.return_value = iam.ObjectPermissions(
        access_control_list=[
            iam.AccessControlResponse(
                group_name="users", all_permissions=[iam.Permission(permission_level=iam.PermissionLevel.CAN_USE)]
            )
        ]
    )
    _patch(monkeypatch, "compute", w)
    from bricksight.readers.compute import read_compute

    out = read_compute(ctx("compute"), None)
    config.get_settings.cache_clear()
    assert [c["cluster_name"] for c in out["clusters"]] == ["etl"]
    c = out["clusters"][0]
    assert c["data_security_mode"] == "NONE" and c["policy_name"] == "etl-policy" and c["state"] == "RUNNING"
    assert c["permissions"] == [{"principal": "users", "type": "group", "level": "CAN_ATTACH_TO", "inherited": False}]
    assert out["warehouses"][0]["permissions"] is None
    assert out["runtimes"]["16.4.x-scala2.12"].startswith("16.4 LTS")
    assert out["serverless"]["configured"] is True
    assert [o["key"] for o in out["serverless"]["objects"]] == ["interactive", "automated"]
    w.permissions.get.assert_any_call("serverless-compute", "i-1")


def test_jobs(monkeypatch, ctx):
    w = MagicMock()
    w.service_principals.list.return_value = iter([iam.ServicePrincipal(application_id="app-1")])
    w.jobs.list.return_value = iter([jobs.BaseJob(job_id=1, settings=jobs.JobSettings(name="a")), jobs.BaseJob(job_id=2)])
    full = {
        1: jobs.Job(
            job_id=1,
            run_as_user_name="app-1",
            effective_usage_policy_id="pol-1",
            settings=jobs.JobSettings(name="a", tasks=[jobs.Task(task_key="t", existing_cluster_id="c1")]),
        ),
        2: jobs.Job(
            job_id=2,
            run_as_user_name="ben@agency-a.example",
            settings=jobs.JobSettings(
                name="b", schedule=jobs.CronSchedule(quartz_cron_expression="0 0 2 * * ?", timezone_id="Asia/Singapore")
            ),
        ),
    }
    w.jobs.get.side_effect = lambda job_id: full[job_id]
    w.jobs.list_runs.return_value = iter(
        [
            jobs.BaseRun(
                job_id=1,
                run_id=9,
                start_time=1,
                state=jobs.RunState(result_state=jobs.RunResultState.FAILED, state_message="boom"),
            )
        ]
    )
    w.pipelines.list_pipelines.return_value = iter([pipelines.PipelineStateInfo(pipeline_id="p", name="pl", health=None)])
    w.pipelines.get.return_value = pipelines.GetPipelineResponse(
        spec=pipelines.PipelineSpec(continuous=True, usage_policy_id="pol-1")
    )
    _patch(monkeypatch, "jobs", w)
    from bricksight.readers.jobs import read_jobs

    out = read_jobs(ctx("jobs"), None)
    a, b = out["jobs"]
    assert a["run_as_type"] == "service_principal" and a["all_purpose_clusters"] == ["c1"]
    assert b["run_as_type"] == "user" and b["schedule"].startswith("0 0 2")
    assert out["runs"][0] == {"job_id": 1, "run_id": 9, "job_name": "a", "start_time": 1, "result": "FAILED", "message": "boom"}
    assert out["pipelines"][0]["continuous"] is True
    assert [a["usage_policy_id"], b["usage_policy_id"], out["pipelines"][0]["usage_policy_id"]] == ["pol-1", None, "pol-1"]


def test_secrets(monkeypatch, ctx):
    w = MagicMock()
    w.secrets.list_scopes.return_value = iter(
        [workspace.SecretScope(name="s", backend_type=workspace.ScopeBackendType.DATABRICKS)]
    )
    w.secrets.list_secrets.return_value = iter([workspace.SecretMetadata(key="k1"), workspace.SecretMetadata(key="k2")])
    w.secrets.list_acls.return_value = iter([workspace.AclItem(principal="users", permission=workspace.AclPermission.MANAGE)])
    w.token_management.list.return_value = iter(
        [
            settings.TokenInfo(token_id="t1", created_by_username="a", expiry_time=-1, creation_time=5),
            settings.TokenInfo(token_id="t2", created_by_username="b", expiry_time=99),
        ]
    )
    _patch(monkeypatch, "secrets", w)
    from bricksight.readers.secrets import read_secrets

    out = read_secrets(ctx("secrets"), None)
    assert out["scopes"][0] == {
        "name": "s",
        "backend": "DATABRICKS",
        "keys": 2,
        "acl": [{"principal": "users", "permission": "MANAGE"}],
        "reason": None,
    }
    assert [t["expiry_time"] for t in out["tokens"]] == [None, 99]
    w.secrets.get_secret.assert_not_called()


def test_settings(monkeypatch, ctx):
    w = MagicMock()
    s = w.settings
    s.restrict_workspace_admins.get.return_value = settings.RestrictWorkspaceAdminsSetting(
        restrict_workspace_admins=settings.RestrictWorkspaceAdminsMessage(
            status=settings.RestrictWorkspaceAdminsMessageStatus.ALLOW_ALL
        )
    )
    s.compliance_security_profile.get.side_effect = PermissionDenied("tier")
    s.disable_legacy_dbfs.get.return_value = settings.DisableLegacyDbfs(disable_legacy_dbfs=settings.BooleanMessage(value=True))
    s.disable_legacy_access.get.return_value = settings.DisableLegacyAccess(
        disable_legacy_access=settings.BooleanMessage(value=False)
    )
    s.sql_results_download.get.return_value = settings.SqlResultsDownload(boolean_val=settings.BooleanMessage(value=True))
    conf = {
        "maxTokenLifetimeDays": "90",
        "enableIpAccessLists": "false",
        "enableProjectsAllowList": "true",
        "projectsAllowList": "https://github.com/agency-a/, https://dev.azure.com/agency-a/",
        "projectsAllowListPermissions": "ALLOWLISTED_CLONE_COMMIT_PUSH",
    }
    w.workspace_conf.get_status.side_effect = lambda keys: {keys: conf.get(keys)}
    # An admin never changed these settings: the API gives "Setting not found".
    s.enable_results_downloading.get_enable_results_downloading.side_effect = ResourceDoesNotExist("Setting not found")
    w.workspace_settings_v2.get_public_workspace_setting.side_effect = lambda name: {
        "reposIpynbResultsExportPermissions": settingsv2.Setting(effective_string_val=settingsv2.StringMessage(value="ALLOW")),
        "enforceGitAppDeployments": settingsv2.Setting(effective_boolean_val=settingsv2.BooleanMessage(value=False)),
        "allowedAppsUserApiScopes": settingsv2.Setting(
            effective_allowed_apps_user_api_scopes=settingsv2.AllowedAppsUserApiScopesMessage(allowed_scopes=["*"])
        ),
        "customerApprovedWSLoginExpirationTime": settingsv2.Setting(
            effective_string_val=settingsv2.StringMessage(value="1998-01-01T00:00:00.000Z")
        ),
    }[name]
    w.metastores.summary.return_value = catalog.GetMetastoreSummaryResponse(name="m", region="ap-southeast-1", cloud="aws")
    w.metastores.current.return_value = catalog.MetastoreAssignment(workspace_id=1, metastore_id="m", default_catalog_name="main")
    w.ip_access_lists.list.return_value = iter([])
    w.global_init_scripts.list.return_value = iter([])
    _patch(monkeypatch, "settings_tab", w)
    from bricksight.readers.settings_tab import read_settings

    out = read_settings(ctx("settings"), None)
    items = {i["key"]: i for i in out["items"]}
    assert items["restrict_workspace_admins"]["value"] == "Off" and items["restrict_workspace_admins"]["level"] == "warn"
    assert items["compliance_security_profile"]["value"] == "Not available"
    assert items["disable_legacy_access"]["value"] == "Enabled"
    assert out["flags"] == {
        "restrict_workspace_admins": False,
        "disable_legacy_dbfs": True,
        "disable_legacy_access": False,
        "ip_access_lists_enabled": False,
    }
    assert out["max_token_lifetime_days"] == 90
    assert out["metastore"]["default_catalog"] == "main"
    # Default values, Git folders and apps.
    assert items["enable_results_downloading"]["value"] == "Allowed (default)"
    assert items["upload_data_ui"]["value"] == "Allowed (default)"
    assert items["git_url_allow_list"]["value"] == "On"
    assert items["git_allowed_urls"]["value"] == "https://github.com/agency-a/, https://dev.azure.com/agency-a/"
    assert items["git_allow_list_permission"]["value"] == "Clone, commit and push to allowed URLs only"
    assert items["repos_ipynb_output"]["value"] == "Allowed"
    assert items["apps_user_api_scopes"]["value"] == "All APIs"
    assert items["databricks_personnel_access"]["value"] == "Off"
    # No public API gives the volume file download setting, so the page does not show it.
    assert "volume_file_download" not in items
    # Each workspace-conf key is read alone.
    assert all("," not in c.kwargs["keys"] for c in w.workspace_conf.get_status.call_args_list)


def test_token_scopes_shows_names_only():
    import base64
    import json

    from bricksight.readers.me import token_scopes

    body = base64.urlsafe_b64encode(json.dumps({"scope": "catalog.catalogs iam.current-user:read"}).encode()).decode().rstrip("=")
    assert token_scopes(f"head.{body}.signature") == "catalog.catalogs iam.current-user:read"
    assert token_scopes("not-a-jwt") == "not readable (the token is not a JWT)"


def test_acl_rows_keeps_strongest_level():
    from bricksight.readers.common import acl_rows

    item = SimpleNamespace(
        group_name=None,
        service_principal_name=None,
        user_name="u",
        all_permissions=[
            SimpleNamespace(permission_level="CAN_ATTACH_TO", inherited=True),
            SimpleNamespace(permission_level="CAN_MANAGE", inherited=False),
        ],
    )
    assert acl_rows([item]) == [{"principal": "u", "type": "user", "level": "CAN_MANAGE", "inherited": False}]


def test_failed_call_is_named():
    from bricksight.progress import _call_name

    # No client is made, so no network call happens.
    assert _call_name(settings.TokenManagementAPI.list) == "token_management.list"
    assert _call_name(oauth2.ServicePrincipalSecretsProxyAPI.list) == "service_principal_secrets_proxy.list"


def test_identity_reads_groups_one_by_one_when_list_has_no_members(monkeypatch, ctx):
    w = MagicMock()
    w.service_principals.list.return_value = iter([])
    w.users.list.return_value = iter([iam.User(id="10", user_name="a@agency-a.example")])
    w.users.get.return_value = iam.User(id="10", user_name="a@agency-a.example", groups=[iam.ComplexValue(display="admins")])
    w.groups.list.return_value = iter([iam.Group(id="g", display_name="admins")])
    w.groups.get.return_value = iam.Group(id="g", display_name="admins", members=[iam.ComplexValue(value="10", ref="Users/10")])
    _patch(monkeypatch, "identity_tab", w)
    from bricksight.readers.identity_tab import read_identity

    out = read_identity(ctx("identity"), None)
    assert out["groups"][0]["members"] == [{"type": "user", "name": "a@agency-a.example"}]
    assert out["users"][0]["groups"] == ["admins"]


def test_secrets_keep_scopes_when_tokens_fail(monkeypatch, ctx):
    w = MagicMock()
    w.secrets.list_scopes.return_value = iter([])
    w.token_management.list.side_effect = PermissionDenied("no")
    _patch(monkeypatch, "secrets", w)
    from bricksight.readers.secrets import read_secrets

    out = read_secrets(ctx("secrets"), None)
    assert out["scopes_available"] is True and out["tokens_available"] is False
    assert out["tokens_reason"].startswith("No permission for this read")


def test_me_reads_the_user_record(monkeypatch, ctx):
    w = MagicMock()
    w.users.list.side_effect = lambda **_: iter([iam.User(id="10", user_name="a@agency-a.example")])
    w.users.get.return_value = iam.User(
        id="10",
        user_name="a@agency-a.example",
        display_name="Alex Tan",
        groups=[
            iam.ComplexValue(display="admins"),
            iam.ComplexValue(display="users-clone-2026-08-05-1916-UTC (created by Databricks)"),
        ],
    )
    w.metastores.summary.side_effect = PermissionDenied("no")
    w.catalogs.list.return_value = iter([catalog.CatalogInfo(name="sp_sees_this", owner="a@agency-a.example")])
    w.token_management.list.side_effect = lambda **_: iter([])
    _patch(monkeypatch, "me", w)
    from bricksight.readers import me

    # No user token: the catalog items are unknown. The app service principal list is not used.
    out = me.read_me(ctx("me"), "a@agency-a.example")
    assert out["roles"]["workspace_admin"] is True and out["groups"] == ["admins"]
    assert out["catalogs_owned"] is None and any("user token" in n for n in out["notes"])

    # With a user token: the catalogs are read as the user.
    u = MagicMock()
    u.catalogs.list.return_value = iter(
        [
            catalog.CatalogInfo(name="citybike_dev", owner="a@agency-a.example"),
            catalog.CatalogInfo(name="citybike_prod", owner="a@agency-a.example"),
            catalog.CatalogInfo(name="system", owner="System user"),
        ]
    )
    tokens = []
    monkeypatch.setattr(me, "user_client", lambda token: tokens.append(token) or u)
    c = ctx("me")
    c.run.user_token = "user-token"
    out = me.read_me(c, "a@agency-a.example")
    assert out["catalogs_owned"] == 2 and tokens == ["user-token"]
    assert "user-token" not in str(out) and "user-token" not in str(c.run.to_dict())


def test_uc_reads_as_the_user_and_never_copies_secret_values(monkeypatch, ctx):
    from bricksight.readers import uc

    w = MagicMock()
    w.get_workspace_id.return_value = 111
    u = MagicMock()
    u.current_user.me.return_value = iam.User(user_name="a@agency-a.example")
    u.catalogs.list.side_effect = lambda **_: iter(
        [
            catalog.CatalogInfo(
                name="prod",
                owner="data-platform",
                catalog_type=catalog.CatalogType.MANAGED_CATALOG,
                isolation_mode=catalog.CatalogIsolationMode.ISOLATED,
            ),
            catalog.CatalogInfo(name="system", owner="System user", catalog_type=catalog.CatalogType.SYSTEM_CATALOG),
            catalog.CatalogInfo(
                name="crm",
                owner="a@agency-a.example",
                catalog_type=catalog.CatalogType.FOREIGN_CATALOG,
                isolation_mode=catalog.CatalogIsolationMode.OPEN,
            ),
        ]
    )
    u.workspace_bindings.get_bindings.side_effect = lambda *_: iter(
        [catalog.WorkspaceBinding(workspace_id=111, binding_type=catalog.WorkspaceBindingBindingType.BINDING_TYPE_READ_ONLY)]
    )
    u.grants.get.return_value = catalog.GetPermissionsResponse(
        privilege_assignments=[
            catalog.PrivilegeAssignment(
                principal="analysts", privileges=[catalog.Privilege.SELECT, catalog.Privilege.USE_CATALOG]
            )
        ]
    )
    u.schemas.list.side_effect = lambda *a, **k: iter(
        [catalog.SchemaInfo(name="ai"), catalog.SchemaInfo(name="information_schema")]
    )
    u.registered_models.list.side_effect = lambda **_: iter([])
    u.secrets_uc.list_secrets.side_effect = lambda **_: iter(
        [
            catalog.Secret(
                name="k", catalog_name="prod", schema_name="ai", value="TOP-SECRET", effective_value="TOP-SECRET", owner="o"
            )
        ]
    )
    provider = catalog.ModelProviderService.from_dict(
        {
            "name": "modelProviderServices/prod.ai.azure",
            "effective_owner": "o",
            "config": {
                "azure_openai": {
                    "direct": {"base_url": "https://x.example", "api_key": {"secret_reference": {"name": "secrets/prod.ai.k"}}}
                },
                "targets": [{"model": "gpt-5"}],
            },
        }
    )
    u.ai_gateway.list_model_provider_services.side_effect = lambda **_: iter([provider])
    u.ai_gateway.list_model_services.side_effect = PermissionDenied("does not have required scopes: ai-gateway")
    u.ai_gateway.list_mcp_services.side_effect = lambda **_: iter([])
    for api in ("external_locations", "storage_credentials", "connections", "recipients"):
        getattr(u, api).list.side_effect = lambda **_: iter([])
    u.credentials.list_credentials.side_effect = lambda **_: iter([])
    u.shares.list_shares.side_effect = lambda **_: iter([])
    monkeypatch.setattr(uc, "get_client", lambda: w)
    monkeypatch.setattr(uc, "user_client", lambda token: u)

    c = ctx("uc")
    c.run.user_token = "user-token"
    out = uc.read_uc(c, "a@agency-a.example")
    assert [x["name"] for x in out["catalogs"]] == ["crm", "prod"]
    prod = out["catalogs"][1]
    assert prod["bindings"] == [{"workspace_id": 111, "mode": "ro"}]
    assert prod["grants"] == [{"principal": "analysts", "privileges": ["SELECT", "USE_CATALOG"]}]
    assert out["catalogs"][0]["bindings"] is None  # open: no bindings read
    assert "TOP-SECRET" not in str(out) and "user-token" not in str(out)
    assert prod["schemas"] == 1 and len(out["secrets"]) == 2  # one "ai" schema in each catalog
    u.secrets_uc.list_secrets.assert_any_call(catalog_name="prod", schema_name="ai")
    p = out["gateway"]["providers"][0]
    assert (p["full_name"], p["provider"], p["key_kind"], p["key_ref"]) == (
        "prod.ai.azure",
        "azure_openai",
        "secret",
        "prod.ai.k",
    )
    assert p["base_url"] == "https://x.example" and p["targets"] == ["gpt-5"]
    assert out["gateway"]["models"] is None and "no ai-gateway scope" in out["notes"]["gateway_models"]
    assert out["read_as"] == "a@agency-a.example" and out["workspace_id"] == 111


def test_uc_secrets_not_known_when_schemas_fail(monkeypatch, ctx):
    from bricksight.readers import uc

    u = MagicMock()
    u.current_user.me.return_value = iam.User(user_name="a@agency-a.example")
    u.catalogs.list.side_effect = lambda **_: iter([catalog.CatalogInfo(name="prod", owner="data-platform")])
    u.schemas.list.side_effect = PermissionDenied("does not have required scopes: unity-catalog")
    u.grants.get.return_value = catalog.GetPermissionsResponse()
    monkeypatch.setattr(uc, "get_client", MagicMock)
    monkeypatch.setattr(uc, "user_client", lambda token: u)

    c = ctx("uc")
    c.run.user_token = "user-token"
    out = uc.read_uc(c, "a@agency-a.example")
    assert out["secrets"] is None  # "Not known", not 0
    assert "schemas could not be read" in out["notes"]["secrets"]
    assert out["catalogs"][0]["schemas"] is None
    u.secrets_uc.list_secrets.assert_not_called()


def test_uc_catalog_failure_names_the_token_scopes(monkeypatch, ctx):
    import base64
    import json

    from bricksight.readers import uc
    from bricksight.safe import reason_for

    claims = base64.urlsafe_b64encode(json.dumps({"scope": "openid catalog.catalogs"}).encode()).decode().rstrip("=")
    u = MagicMock()
    u.catalogs.list.side_effect = PermissionDenied("does not have required scopes: unity-catalog")
    monkeypatch.setattr(uc, "get_client", MagicMock)
    monkeypatch.setattr(uc, "user_client", lambda token: u)

    c = ctx("uc")
    c.run.user_token = f"head.{claims}.sig"
    with pytest.raises(PermissionError) as err:
        uc.read_uc(c, "a@agency-a.example")
    text = reason_for(err.value)
    assert "unity-catalog" in text and "Scopes in your user token: openid catalog.catalogs" in text
    assert claims not in text  # scope names only, never the token


def test_uc_old_sign_in_says_how_to_fix(monkeypatch, ctx):
    import base64
    import json

    from bricksight.readers import uc
    from bricksight.safe import reason_for

    claims = base64.urlsafe_b64encode(json.dumps({"scope": "openid iam.current-user:read"}).encode()).decode().rstrip("=")
    u = MagicMock()
    u.catalogs.list.side_effect = PermissionDenied("does not have required scopes: unity-catalog")
    monkeypatch.setattr(uc, "get_client", MagicMock)
    monkeypatch.setattr(uc, "user_client", lambda token: u)
    c = ctx("uc")
    c.run.user_token = f"head.{claims}.sig"
    with pytest.raises(PermissionError) as err:
        uc.read_uc(c, "a@agency-a.example")
    assert "older sign-in" in reason_for(err.value) and "private window" in reason_for(err.value)


def test_uc_without_user_token_says_so(monkeypatch, ctx):
    from bricksight.readers import uc
    from bricksight.safe import reason_for

    monkeypatch.setattr(uc, "get_client", lambda: MagicMock())
    with pytest.raises(PermissionError) as err:
        uc.read_uc(ctx("uc"), "a@agency-a.example")
    assert "user token" in reason_for(err.value)


def test_version_text():
    from bricksight.uc_detail import version_text

    assert version_text([7, 1, 2, 3, 4, 5, 6]) == "v1 to v7"
    assert version_text([2, 4, 5]) == "v2, v4, v5"
    assert version_text([1, 2]) == "v1, v2"
    assert version_text([]) == "None"


def test_catalog_assets_skips_information_schema(monkeypatch):
    from bricksight import uc_detail

    u = MagicMock()
    u.schemas.list.side_effect = lambda *a, **k: iter(
        [catalog.SchemaInfo(name="information_schema"), catalog.SchemaInfo(name="silver")]
    )
    u.tables.list_summaries.side_effect = lambda *a, **k: iter(
        [
            catalog.TableSummary(full_name="c.silver.t1", table_type=catalog.TableType.MANAGED),
            catalog.TableSummary(full_name="c.silver.v1", table_type=catalog.TableType.MATERIALIZED_VIEW),
            catalog.TableSummary(full_name="c.information_schema.tables", table_type=catalog.TableType.VIEW),
        ]
    )
    u.volumes.list.side_effect = PermissionDenied("no scope")
    u.functions.list.side_effect = lambda *a, **k: iter(
        [catalog.FunctionInfo(name="f", routine_body=catalog.FunctionInfoRoutineBody.EXTERNAL, external_language="PYTHON")]
    )
    out = uc_detail.catalog_assets(u, "c")
    assert [s["name"] for s in out["schemas"]] == ["silver"]
    assert {(a["name"], a["kind"], a["sub"]) for a in out["assets"]} == {
        ("t1", "table", "managed"),
        ("v1", "view", "materialized"),
        ("f", "function", "Python"),
    }
    assert "volumes" in out["notes"]


def test_uc_hides_the_workspace_catalog():
    from bricksight.readers.uc import is_hidden_catalog

    ws = catalog.CatalogInfo(name="workspace", owner="_workspace_admins_workspace_885014237297240")
    assert is_hidden_catalog(ws)
    assert is_hidden_catalog(catalog.CatalogInfo(name="system", catalog_type=catalog.CatalogType.SYSTEM_CATALOG))
    assert not is_hidden_catalog(catalog.CatalogInfo(name="citybike_dev", owner="a@agency-a.example"))


def test_reason_drops_request_id_and_config():
    from bricksight.safe import reason_for

    err = PermissionDenied(
        "Provided OAuth token does not have required scopes: unity-catalog [ReqId: 459ecd8c]. "
        "Config: host=https://dbc-1.cloud.databricks.com, account_id=594cef13"
    )
    text = reason_for(err)
    assert text.startswith("Your user token has no unity-catalog scope. Ask a workspace admin")
    assert "ReqId" not in text and "host=" not in text and "account_id" not in text
