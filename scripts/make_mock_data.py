"""Write the synthetic "Agency A" mock data to app/bricksight/mock/agency_a.json. Times are relative to BASE_TIME.

Run:
    .venv/bin/python scripts/make_mock_data.py
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

BASE_TIME = 1792022400000  # 15 Oct 2026 00:00 UTC, epoch milliseconds
DAY = 86_400_000
DOMAIN = "agency-a.example"
OUT = Path(__file__).resolve().parents[1] / "app" / "bricksight" / "mock" / "agency_a.json"


def at(days: float) -> int:
    """Epoch ms, `days` from BASE_TIME (negative is in the past)."""
    return int(BASE_TIME + days * DAY)


def uid(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}.{DOMAIN}"))


def email(short: str) -> str:
    return f"{short}@{DOMAIN}"


# Users
FIRST = [
    "aisha",
    "ben",
    "chen",
    "dev",
    "farah",
    "gopal",
    "hana",
    "ivan",
    "jia",
    "kumar",
    "lina",
    "mei",
    "nadia",
    "omar",
    "priya",
    "qi",
    "raj",
    "sara",
    "tan",
    "uma",
    "vik",
    "wei",
    "xin",
    "yusuf",
    "zara",
    "amir",
    "bella",
    "chandra",
    "dina",
    "eric",
    "fiona",
    "guo",
    "hari",
    "irene",
    "jon",
    "kai",
    "leo",
    "maya",
    "nur",
    "oscar",
    "paul",
]
LETTERS = "rtwkpslmhnbcdgy"
ME = "alex.t"

users = []
group_members: dict[str, list[dict[str, str]]] = {
    "admins": [],
    "data-eng": [],
    "bi-team": [],
    "analysts": [],
    "agency-a-viewers": [],
    "etl-runners": [],
}
for i, first in enumerate(FIRST):
    short = f"{first}.{LETTERS[i % 15]}"
    group = ["data-eng", "analysts", "bi-team"][i % 3]
    in_group = i not in (3, 21, 30, 38)
    users.append(
        {
            "id": str(1000 + i),
            "user_name": email(short),
            "display_name": f"{first.capitalize()} {LETTERS[i % 15].upper()}.",
            "active": i not in (2, 17),
            "groups": [group] if in_group else [],
            "entitlements": ["workspace-access", "databricks-sql-access"]
            + (["allow-cluster-create"] if group == "data-eng" else []),
        }
    )
    if in_group:
        group_members[group].append({"type": "user", "name": email(short)})

users.insert(
    4,
    {
        "id": "999",
        "user_name": email(ME),
        "display_name": "Alex Tan",
        "active": True,
        "groups": ["admins", "data-eng"],
        "entitlements": ["workspace-access", "databricks-sql-access", "allow-cluster-create"],
    },
)
group_members["data-eng"].append({"type": "user", "name": email(ME)})
for short in (ME, "mei.c", "raj.t"):
    group_members["admins"].append({"type": "user", "name": email(short)})
for u in users:
    if u["user_name"] in (email("mei.c"), email("raj.t")) and "admins" not in u["groups"]:
        u["groups"].append("admins")

# Service principals
sps = [
    ("sp-ingest", ["etl-runners"], [(-368, 9), (-44, 500)]),
    ("sp-dashboards", ["bi-team"], [(-347, 18), (-10, 600)]),
    ("sp-serving", [], [(-215, 150)]),
    ("sp-dq-checks", ["etl-runners"], [(-107, 258)]),
    ("sp-old-export", [], []),
]
service_principals = []
for n, (name, groups, secrets) in enumerate(sps):
    app_id = uid(name)
    service_principals.append(
        {
            "id": str(5000 + n),
            "application_id": app_id,
            "display_name": name,
            "active": True,
            "groups": groups,
            "entitlements": ["workspace-access"] + (["databricks-sql-access"] if name == "sp-dashboards" else []),
            "secrets": [
                {"id": f"s-{uid(name + str(k))[:4]}", "create_time": at(c), "expire_time": at(e)}
                for k, (c, e) in enumerate(secrets)
            ],
        }
    )
    for g in groups:
        group_members[g].append({"type": "service_principal", "name": app_id})

groups_out = [
    {
        "id": str(7000 + i),
        "display_name": g,
        "members": m,
        "entitlements": {
            "admins": ["workspace-access", "databricks-sql-access", "allow-cluster-create"],
            "data-eng": ["workspace-access", "databricks-sql-access", "allow-cluster-create"],
        }.get(g, ["workspace-access", "databricks-sql-access"]),
    }
    for i, (g, m) in enumerate(group_members.items())
]

# Compute
RUNTIMES = {
    "17.3.x-scala2.13": "17.3 LTS",
    "17.3.x-cpu-ml-scala2.13": "17.3 LTS ML",
    "16.4.x-scala2.12": "16.4 LTS",
    "15.4.x-scala2.12": "15.4 LTS",
    "14.3.x-scala2.12": "14.3 LTS",
    "13.3.x-scala2.12": "13.3 LTS",
    "12.2.x-scala2.12": "12.2 LTS",
}
C = [  # name, mode, single_user, runtime key, running, docker, owner, auto-stop, policy, permissions
    (
        "etl-shared",
        "USER_ISOLATION",
        None,
        "16.4.x-scala2.12",
        True,
        None,
        "data-eng",
        30,
        "etl-policy",
        [("data-eng", "group", "CAN_RESTART"), ("admins", "group", "CAN_MANAGE")],
    ),
    (
        "bi-extracts",
        "USER_ISOLATION",
        None,
        "15.4.x-scala2.12",
        False,
        None,
        "bi-team",
        20,
        "bi-policy",
        [("bi-team", "group", "CAN_ATTACH_TO"), ("admins", "group", "CAN_MANAGE")],
    ),
    (
        "ml-sandbox",
        "SINGLE_USER",
        email("aisha.r"),
        "17.3.x-cpu-ml-scala2.13",
        True,
        None,
        email("aisha.r"),
        0,
        None,
        [(email("aisha.r"), "user", "CAN_MANAGE")],
    ),
    (
        "geo-tools",
        "SINGLE_USER",
        email("dev.k"),
        "16.4.x-scala2.12",
        False,
        "registry.agency-a.example/geo:2.1",
        email("dev.k"),
        45,
        "ds-policy",
        [(email("dev.k"), "user", "CAN_MANAGE")],
    ),
    (
        "adhoc-qa",
        "DATA_SECURITY_MODE_DEDICATED",
        "qa-team",
        "14.3.x-scala2.12",
        True,
        None,
        email("dev.k"),
        0,
        None,
        [("qa-team", "group", "CAN_ATTACH_TO"), (email("dev.k"), "user", "CAN_MANAGE")],
    ),
    (
        "legacy-reports",
        "NONE",
        None,
        "12.2.x-scala2.12",
        False,
        None,
        "bi-team",
        60,
        "bi-policy",
        [("users", "group", "CAN_ATTACH_TO"), ("bi-team", "group", "CAN_MANAGE")],
    ),
    (
        "etl-dev",
        "USER_ISOLATION",
        None,
        "16.4.x-scala2.12",
        True,
        None,
        "data-eng",
        30,
        "etl-policy",
        [("data-eng", "group", "CAN_RESTART")],
    ),
    (
        "ds-team",
        "USER_ISOLATION",
        None,
        "17.3.x-scala2.13",
        False,
        None,
        "ds-team",
        45,
        "ds-policy",
        [("ds-team", "group", "CAN_ATTACH_TO")],
    ),
    (
        "fin-analysis",
        "DATA_SECURITY_MODE_DEDICATED",
        "fin-team",
        "15.4.x-scala2.12",
        False,
        None,
        email("omar.g"),
        60,
        "bi-policy",
        [("fin-team", "group", "CAN_ATTACH_TO")],
    ),
    (
        "ml-training",
        "DATA_SECURITY_MODE_DEDICATED",
        "ml-team",
        "17.3.x-cpu-ml-scala2.13",
        True,
        "registry.agency-a.example/ml:1.4",
        email("aisha.r"),
        30,
        "ml-policy",
        [("ml-team", "group", "CAN_RESTART"), (email("aisha.r"), "user", "CAN_MANAGE")],
    ),
    (
        "report-builder",
        "USER_ISOLATION",
        None,
        "16.4.x-scala2.12",
        False,
        None,
        "bi-team",
        20,
        "bi-policy",
        [("bi-team", "group", "CAN_ATTACH_TO")],
    ),
    (
        "old-etl",
        "NONE",
        None,
        "15.4.x-scala2.12",
        False,
        None,
        "data-eng",
        0,
        None,
        [("users", "group", "CAN_ATTACH_TO"), ("data-eng", "group", "CAN_MANAGE")],
    ),
    (
        "ingest-runner",
        "SINGLE_USER",
        uid("sp-ingest"),
        "16.4.x-scala2.12",
        True,
        None,
        "sp-ingest",
        15,
        "etl-policy",
        [("sp-ingest", "service_principal", "CAN_MANAGE")],
    ),
    (
        "qa-old",
        "DATA_SECURITY_MODE_DEDICATED",
        "qa-team",
        "13.3.x-scala2.12",
        False,
        None,
        email("dev.k"),
        60,
        "ds-policy",
        [("qa-team", "group", "CAN_ATTACH_TO"), (email("dev.k"), "user", "CAN_MANAGE")],
    ),
    (
        "shared-legacy-13",
        "USER_ISOLATION",
        None,
        "13.3.x-scala2.12",
        False,
        None,
        "bi-team",
        30,
        "bi-policy",
        [("bi-team", "group", "CAN_ATTACH_TO"), ("analysts", "group", "CAN_ATTACH_TO"), ("admins", "group", "CAN_MANAGE")],
    ),
    (
        "genai-lab",
        "SINGLE_USER",
        email("raj.t"),
        "17.3.x-scala2.13",
        False,
        None,
        email("raj.t"),
        30,
        "ds-policy",
        [(email("raj.t"), "user", "CAN_MANAGE")],
    ),
]
clusters = [
    {
        "cluster_id": f"1015-{uid(c[0])[:6]}",
        "cluster_name": c[0],
        "state": "RUNNING" if c[4] else "TERMINATED",
        "cluster_source": "UI",
        "data_security_mode": c[1],
        "single_user_name": c[2],
        "spark_version": c[3],
        "docker_image": c[5],
        "creator": c[6],
        "autotermination_minutes": c[7],
        "policy_name": c[8],
        "permissions": [{"principal": p, "type": t, "level": lv} for p, t, lv in c[9]],
    }
    for c in C
]

warehouses = [
    {
        "id": uid("bi-wh")[:16].replace("-", ""),
        "name": "bi-warehouse",
        "state": "RUNNING",
        "warehouse_type": "PRO",
        "serverless": True,
        "cluster_size": "Small",
        "min_num_clusters": 1,
        "max_num_clusters": 2,
        "auto_stop_mins": 10,
        "creator": "bi-team",
        "permissions": [
            {"principal": "bi-team", "type": "group", "level": "CAN_USE"},
            {"principal": "sp-dashboards", "type": "service_principal", "level": "CAN_USE"},
            {"principal": "admins", "type": "group", "level": "CAN_MANAGE"},
        ],
    },
    {
        "id": uid("eng-wh")[:16].replace("-", ""),
        "name": "eng-warehouse",
        "state": "STOPPED",
        "warehouse_type": "PRO",
        "serverless": False,
        "cluster_size": "Medium",
        "min_num_clusters": 1,
        "max_num_clusters": 1,
        "auto_stop_mins": 120,
        "creator": "data-eng",
        "permissions": [
            {"principal": "data-eng", "type": "group", "level": "CAN_USE"},
            {"principal": "admins", "type": "group", "level": "CAN_MANAGE"},
        ],
    },
]
serverless = {
    "configured": True,
    "objects": [
        {
            "key": "interactive",
            "name": "Default interactive compute",
            "id": uid("serverless-interactive"),
            "used_for": "Notebooks, Databricks Connect",
            "permissions": [
                {"principal": "users", "type": "group", "level": "CAN_USE"},
                {"principal": "admins", "type": "group", "level": "CAN_MANAGE"},
            ],
        },
        {
            "key": "automated",
            "name": "Default automated compute",
            "id": uid("serverless-automated"),
            "used_for": "Jobs, Lakeflow pipelines",
            "permissions": [
                {"principal": "data-eng", "type": "group", "level": "CAN_USE"},
                {"principal": "admins", "type": "group", "level": "CAN_MANAGE"},
                {"principal": "sp-ingest", "type": "service_principal", "level": "CAN_USE"},
                {"principal": "sp-dq-checks", "type": "service_principal", "level": "CAN_USE"},
                {"principal": email("aisha.r"), "type": "user", "level": "CAN_USE"},
            ],
        },
    ],
}

# Jobs
JOB_NAMES = [
    "bronze_ingest_daily",
    "silver_merge_cases",
    "gold_kpi_refresh",
    "dq_checks_hourly",
    "ml_score_cases",
    "export_partner_feed",
    "bronze_api_pull",
    "silver_dedupe",
    "gold_finance_view",
    "archive_landing",
    "refresh_dashboards",
    "vacuum_tables",
    "sync_reference",
    "weekly_report",
    "bronze_sftp_files",
    "silver_address_clean",
    "gold_ops_summary",
    "ml_retrain_monthly",
    "pii_scan",
    "backup_configs",
    "bronze_events_stream",
    "silver_case_events",
    "gold_case_sla",
    "notify_owners",
    "cost_snapshot",
    "audit_extract",
    "sandbox_test",
]
FAIL_AGO = {0: 1, 1: 2, 2: 4, 4: 9, 6: 12, 9: 20, 12: 27}
MESSAGES = [
    "Permission denied on volume",
    "Schema mismatch on column case_id",
    "Timed out after 2 hours",
    "Cluster failed to start",
]
PEOPLE = ["ben.t", "aisha.r", "dev.k", "hana.l", "raj.t", "omar.g", "lina.b", "chen.w", "guo.t"]
jobs, runs = [], []
for i, name in enumerate(JOB_NAMES):
    person = i % 3 == 1
    run_as = (
        email(PEOPLE[(i - 1) // 3]) if person else uid(["sp-ingest", "sp-dashboards", "sp-dq-checks"][0 if i % 3 == 0 else 2])
    )
    job_id = 100000 + i
    schedule = None if i % 5 == 4 else ("0 0 2 * * ?" if i % 4 == 0 else "0 0 * * * ?")
    # Some jobs use an all-purpose cluster (existing_cluster_id); others use job compute or serverless.
    on_cluster = {3: "etl-shared", 8: "bi-extracts", 13: "etl-shared", 22: "report-builder"}.get(i)
    jobs.append(
        {
            "job_id": job_id,
            "name": name,
            "run_as": run_as,
            "run_as_type": "user" if person else "service_principal",
            "schedule": schedule,
            "creator": run_as if person else email("raj.t"),
            "all_purpose_clusters": [f"1015-{uid(on_cluster)[:6]}"] if on_cluster else [],
            # Serverless usage policy: ID only, because names come from the account API.
            "usage_policy_id": None
            if on_cluster or i % 5 == 4
            else uid("policy-etl" if i % 3 == 0 else "policy-analytics" if i % 3 == 1 else "policy-dq"),
        }
    )
    fail = FAIL_AGO.get(i)
    if fail is not None:
        runs.append(
            {
                "job_id": job_id,
                "run_id": job_id * 10 + 1,
                "job_name": name,
                "start_time": at(-fail),
                "result": "FAILED",
                "message": MESSAGES[i % 4],
            }
        )
        runs.append(
            {
                "job_id": job_id,
                "run_id": job_id * 10 + 2,
                "job_name": name,
                "start_time": at(-fail - 1),
                "result": "SUCCESS",
                "message": "",
            }
        )
    else:
        runs.append(
            {
                "job_id": job_id,
                "run_id": job_id * 10 + 1,
                "job_name": name,
                "start_time": at(-0.9),
                "result": "SUCCESS",
                "message": "",
            }
        )
        runs.append(
            {
                "job_id": job_id,
                "run_id": job_id * 10 + 2,
                "job_name": name,
                "start_time": at(-1.9),
                "result": "SUCCESS",
                "message": "",
            }
        )
pipelines = [
    {
        "pipeline_id": uid("p1"),
        "usage_policy_id": uid("policy-etl"),
        "name": "cases_bronze_silver",
        "state": "IDLE",
        "health": "HEALTHY",
        "continuous": False,
        "run_as": uid("sp-ingest"),
        "last_update_time": at(-0.6),
    },
    {
        "pipeline_id": uid("p2"),
        "usage_policy_id": uid("policy-etl"),
        "name": "events_stream",
        "state": "RUNNING",
        "health": "HEALTHY",
        "continuous": True,
        "run_as": uid("sp-ingest"),
        "last_update_time": at(-14),
    },
    {
        "pipeline_id": uid("p3"),
        "usage_policy_id": uid("policy-analytics"),
        "name": "finance_gold",
        "state": "IDLE",
        "health": "HEALTHY",
        "continuous": False,
        "run_as": uid("sp-dashboards"),
        "last_update_time": at(-0.5),
    },
    {
        "pipeline_id": uid("p4"),
        "usage_policy_id": uid("policy-dq"),
        "name": "reference_sync",
        "state": "IDLE",
        "health": "HEALTHY",
        "continuous": False,
        "run_as": uid("sp-dq-checks"),
        "last_update_time": at(-1.1),
    },
    {
        "pipeline_id": uid("p5"),
        "usage_policy_id": None,
        "name": "address_clean",
        "state": "IDLE",
        "health": "HEALTHY",
        "continuous": False,
        "run_as": email("dev.k"),
        "last_update_time": at(-2),
    },
]

# Secrets
scopes = [
    {
        "name": "agency_a_ingest",
        "backend": "DATABRICKS",
        "keys": 9,
        "acl": [{"principal": "admins", "permission": "MANAGE"}, {"principal": "etl-runners", "permission": "READ"}],
    },
    {
        "name": "agency_a_api_keys",
        "backend": "DATABRICKS",
        "keys": 6,
        "acl": [{"principal": "admins", "permission": "MANAGE"}, {"principal": "data-eng", "permission": "WRITE"}],
    },
    {"name": "shared_vault", "backend": "AZURE_KEYVAULT", "keys": 5, "acl": [{"principal": "admins", "permission": "MANAGE"}]},
    {"name": "sandbox_tmp", "backend": "DATABRICKS", "keys": 3, "acl": [{"principal": "users", "permission": "MANAGE"}]},
]
T = [  # owner, comment, created (days ago), expires (days from now or None), last used (days ago or None)
    ("ben.t", "dbt runs", 355, 26, 3),
    ("ben.t", "local CLI", 620, 200, 140),
    ("ben.t", "old laptop", 645, None, 210),
    ("aisha.r", "notebook CLI", 278, 60, 10),
    ("aisha.r", "VS Code", 73, 300, 2),
    ("chen.w", "BI tool", 253, 120, 40),
    ("dev.k", "old script", 593, 400, 95),
    ("dev.k", "test", 496, 90, 120),
    ("lina.b", "test", 286, None, 130),
    ("raj.t", "Terraform", 197, 200, 200),
    ("raj.t", "CI pipeline", 14, 365, 1),
    ("mei.c", "VS Code", 128, 300, 5),
    (ME, "CLI", 25, 26, 1),
    ("omar.g", "export", 157, 90, 60),
    ("omar.g", "Power Query", 227, 180, 100),
    ("hana.l", "Power BI", 100, 45, 92),
    ("guo.t", "Airflow", 74, 365, 20),
]
tokens = [
    {
        "token_id": uid(f"tok{i}")[:12],
        "owner": email(o),
        "comment": c,
        "creation_time": at(-cr),
        "expiry_time": None if ex is None else at(ex),
        "last_used_day": None if lu is None else at(-lu),
    }
    for i, (o, c, cr, ex, lu) in enumerate(T)
]

# Settings
settings = {
    "metastore": {
        "name": "agency-metastore",
        "region": "ap-southeast-1",
        "cloud": "aws",
        "privilege_model_version": "1.0",
        "default_catalog": "agency_a_prod",
    },
    "max_token_lifetime_days": 90,
    # Machine values for the Security checks.
    "flags": {
        "restrict_workspace_admins": False,
        "disable_legacy_dbfs": True,
        "disable_legacy_access": True,
        "ip_access_lists_enabled": True,
    },
    "items": [
        {
            "area": "Security",
            "key": "restrict_workspace_admins",
            "label": "Restrict workspace admins",
            "value": "Off",
            "level": "warn",
            "meaning": "Off: admins can make tokens for any service principal and change job owner and run as",
        },
        {
            "area": "Security",
            "key": "compliance_security_profile",
            "label": "Compliance security profile",
            "value": "Off",
            "level": "neutral",
            "meaning": "Extra controls for regulated data",
        },
        {
            "area": "Security",
            "key": "enhanced_security_monitoring",
            "label": "Enhanced security monitoring",
            "value": "On",
            "level": "good",
            "meaning": "Extra host monitoring on compute",
        },
        {
            "area": "Security",
            "key": "automatic_cluster_update",
            "label": "Automatic cluster update",
            "value": "Off",
            "level": "warn",
            "meaning": "Clusters get updates on a schedule",
        },
        {
            "area": "Security",
            "key": "tokens_enabled",
            "label": "Personal access tokens",
            "value": "On",
            "level": "neutral",
            "meaning": "Users can make personal access tokens",
        },
        {
            "area": "Security",
            "key": "web_terminal",
            "label": "Web terminal",
            "value": "On",
            "level": "neutral",
            "meaning": "Users can open a shell on a cluster",
        },
        {
            "area": "Security",
            "key": "databricks_personnel_access",
            "label": "Databricks personnel access",
            "value": "Off",
            "level": "good",
            "meaning": "Databricks staff cannot sign in to this workspace",
        },
        {
            "area": "Legacy",
            "key": "disable_legacy_dbfs",
            "label": "Legacy DBFS access",
            "value": "Disabled",
            "level": "good",
            "meaning": "DBFS root and mounts",
        },
        {
            "area": "Legacy",
            "key": "disable_legacy_access",
            "label": "Legacy features access",
            "value": "Disabled",
            "level": "good",
            "meaning": "Hive metastore and no-isolation clusters",
        },
        {
            "area": "Data out",
            "key": "sql_results_download",
            "label": "SQL results download",
            "value": "Allowed",
            "level": "warn",
            "meaning": "Download from the SQL editor and dashboards",
        },
        {
            "area": "Data out",
            "key": "enable_results_downloading",
            "label": "Notebook results download",
            "value": "Allowed (default)",
            "level": "warn",
            "meaning": "Download of notebook results",
        },
        {
            "area": "Data out",
            "key": "enable_export_notebook",
            "label": "Notebook and file export",
            "value": "Blocked",
            "level": "neutral",
            "meaning": "Export of notebooks and files",
        },
        {
            "area": "Data out",
            "key": "enable_notebook_table_clipboard",
            "label": "Results table clipboard",
            "value": "Allowed (default)",
            "level": "neutral",
            "meaning": "Copy of table results to the clipboard",
        },
        {
            "area": "Data out",
            "key": "mlflow_artifact_download",
            "label": "MLflow run artifacts download",
            "value": "Allowed (default)",
            "level": "neutral",
            "meaning": "Download of MLflow run artifacts in the UI",
        },
        {
            "area": "Data in",
            "key": "upload_data_ui",
            "label": "Upload data using the UI",
            "value": "Allowed (default)",
            "level": "neutral",
            "meaning": "Upload of files to tables and volumes in the UI",
        },
        {
            "area": "Git folders",
            "key": "git_url_allow_list",
            "label": "Git URL allow list",
            "value": "On",
            "level": "good",
            "meaning": "Users can use only the allowed Git URLs",
        },
        {
            "area": "Git folders",
            "key": "git_allowed_urls",
            "label": "Allowed Git URLs",
            "value": "https://github.com/agency-a/, https://dev.azure.com/agency-a/",
            "level": "neutral",
            "meaning": "URL prefixes in the allow list",
        },
        {
            "area": "Git folders",
            "key": "git_allow_list_permission",
            "label": "Allow list permission",
            "value": "Clone, commit and push to allowed URLs only",
            "level": "good",
            "meaning": "What the allow list controls",
        },
        {
            "area": "Git folders",
            "key": "repos_ipynb_output",
            "label": "IPYNB output in commits",
            "value": "Allowed",
            "level": "warn",
            "meaning": "Users can commit notebook output (.ipynb) to Git",
        },
        {
            "area": "Apps",
            "key": "enforce_git_app_deployments",
            "label": "Only allow app deployments from Git",
            "value": "Off",
            "level": "neutral",
            "meaning": "On: apps deploy from Git only",
        },
        {
            "area": "Apps",
            "key": "apps_user_api_scopes",
            "label": "OAuth scopes for apps",
            "value": "All APIs",
            "level": "warn",
            "meaning": "Scopes that apps can ask for when they act for a user",
        },
        {
            "area": "Network",
            "key": "ip_access_lists",
            "label": "IP access lists",
            "value": "On",
            "level": "good",
            "meaning": "2 lists set up",
        },
    ],
    "git_allowed_urls": ["https://github.com/agency-a/", "https://dev.azure.com/agency-a/"],
    "ip_access_lists": [
        {"name": "agency-office", "type": "ALLOW", "addresses": 3, "enabled": True},
        {"name": "blocked-hosts", "type": "BLOCK", "addresses": 1, "enabled": True},
    ],
    "global_init_scripts": [{"name": "install-certs.sh", "enabled": True, "created_by": email("raj.t")}],
}

me = {
    "user_name": email(ME),
    "display_name": "Alex Tan",
    "first_name": "Alex",
    "groups": ["admins", "data-eng"],
    "entitlements": ["allow-cluster-create", "databricks-sql-access", "workspace-access"],
    "roles": {"workspace_admin": True, "metastore_admin": False, "can_create_catalogs": True},
    "catalogs_owned": 2,
    "tokens": [{"comment": "CLI", "expiry_time": at(26)}],
    "notes": [],
}

# Unity Catalog
WS_IDS = {
    "agency-a-prod": 3141592653589793,
    "agency-a-dev": 2718281828459045,
    "agency-a-analytics": 1618033988749894,
    "agency-b-prod": 1414213562373095,
}
PRIVS = {
    "all": ["ALL_PRIVILEGES"],
    "write": ["CREATE_TABLE", "MODIFY", "SELECT", "USE_CATALOG", "USE_SCHEMA"],
    "read": ["SELECT", "USE_CATALOG", "USE_SCHEMA"],
    "browse": ["BROWSE"],
}
# name, type, owner, bindings (None: open), access of each principal (own comes from the owner)
NAMED = [
    (
        "agency_a_prod",
        "Managed",
        "data-platform",
        {"agency-a-prod": "rw", "agency-a-analytics": "ro"},
        {
            "admins": "all",
            "data-eng": "write",
            "analysts": "read",
            "bi-team": "read",
            "ml-team": "read",
            "users": "browse",
            "sp-ingest": "write",
            "sp-dashboards": "read",
        },
    ),
    (
        "agency_a_dev",
        "Managed",
        "data-eng",
        {"agency-a-dev": "rw"},
        {"admins": "all", "data-platform": "read", "ml-team": "read", "sp-ingest": "write"},
    ),
    (
        "agency_a_sandbox",
        "Managed",
        email("alex.t"),
        None,
        {"admins": "all", "data-platform": "read", "data-eng": "write", "analysts": "read", "ml-team": "read", "users": "write"},
    ),
    ("archive_2024", "Managed", email("mei.c"), None, {"admins": "all", "users": "read"}),
    ("crm_federated", "Foreign", "data-platform", None, {"admins": "all", "data-eng": "read", "analysts": "read"}),
    (
        "finance_ops",
        "Managed",
        "finance-team",
        {"agency-a-prod": "rw"},
        {"admins": "browse", "data-platform": "read", "bi-team": "read", "sp-dashboards": "read"},
    ),
    ("gis_data", "Managed", "data-platform", None, {"admins": "all", "analysts": "read"}),
    ("hr_restricted", "Managed", email("raj.t"), {"agency-a-prod": "ro"}, {"admins": "browse"}),
    (
        "ml_features",
        "Managed",
        "ml-team",
        {"agency-a-prod": "rw", "agency-a-dev": "rw"},
        {"admins": "all", "data-platform": "read", "data-eng": "read", "sp-ingest": "write"},
    ),
    ("partner_share", "Delta Sharing", "data-platform", None, {"admins": "browse", "analysts": "read", "bi-team": "read"}),
    (
        "procurement",
        "Managed",
        "finance-team",
        {"agency-a-prod": "rw", "agency-a-analytics": "ro"},
        {"admins": "all", "bi-team": "read"},
    ),
    (
        "shared_reference",
        "Managed",
        "data-platform",
        None,
        {
            "admins": "all",
            "data-eng": "read",
            "analysts": "read",
            "bi-team": "read",
            "finance-team": "read",
            "ml-team": "read",
            "users": "read",
        },
    ),
]
for i in range(1, 35):
    bound = {"agency-a-dev": "rw"} if i % 4 == 0 else ({"agency-b-prod": "rw"} if i == 7 else None)
    NAMED.append(
        (
            f"project_{i:02d}",
            "Managed",
            "data-eng" if i % 3 else "data-platform",
            bound,
            {"admins": "all", "data-eng": "write" if i % 2 else "read", "analysts": "read" if i % 5 == 0 else None},
        )
    )
uc_catalogs = []
for name, ctype, owner, bind, access in NAMED:
    grants = [{"principal": "users" if p == "users" else p, "privileges": PRIVS[lv]} for p, lv in access.items() if lv]
    uc_catalogs.append(
        {
            "name": name,
            "type": ctype,
            "owner": owner,
            "isolation": "ISOLATED" if bind else "OPEN",
            "browse_only": False,
            "comment": None,
            "storage_root": f"s3://agency-a-uc/{name}" if ctype == "Managed" else None,
            "created_by": email("raj.t"),
            "created_time": at(-200 + len(name)),
            "schemas": 6 if name == "agency_a_prod" else len(name) % 5 + 1,
            "bindings": [{"workspace_id": WS_IDS[w], "mode": m} for w, m in bind.items()] if bind else None,
            "grants": grants,
        }
    )
uc_catalogs.sort(key=lambda c: c["name"])

MODELS_UC = [
    ("agency_a_prod.ml.case_classifier", "data-science", [("champion", 7)]),
    ("agency_a_prod.ml.case_assistant", "data-platform", [("champion", 3)]),
    ("agency_a_prod.ml.policy_qa", "policy-team", [("champion", 2)]),
    ("ml_features.models.forecast", "finance-team", []),
    ("ml_features.models.churn", "ml-team", [("champion", 4), ("challenger", 5)]),
    ("ml_features.models.anomaly", "ml-team", []),
    ("agency_a_dev.ml.sentiment", email("raj.t"), []),
    ("agency_a_dev.ml.case_classifier", "data-science", []),
    ("agency_a_dev.ml.ner_tagger", "data-science", []),
    ("agency_a_dev.ml.doc_router", "data-science", []),
    ("agency_a_sandbox.alex.test_model", email("alex.t"), []),
    ("agency_a_sandbox.alex.rag_eval", email("alex.t"), []),
    ("finance_ops.ml.budget_forecast", "finance-team", [("champion", 6)]),
    ("procurement.ml.vendor_risk", "finance-team", [("champion", 2)]),
]
VERSIONS_UC = {
    "agency_a_prod.ml.case_classifier": list(range(1, 8)),
    "agency_a_prod.ml.case_assistant": [1, 2, 3],
    "agency_a_prod.ml.policy_qa": [1, 2],
    "ml_features.models.forecast": [1, 2],
    "ml_features.models.churn": [2, 4, 5],
    "ml_features.models.anomaly": [1],
    "agency_a_dev.ml.sentiment": [1],
    "agency_a_dev.ml.case_classifier": list(range(1, 10)),
    "agency_a_dev.ml.ner_tagger": [1, 2, 3, 4],
    "agency_a_dev.ml.doc_router": [1, 2],
    "agency_a_sandbox.alex.test_model": [1],
    "agency_a_sandbox.alex.rag_eval": [1, 3],
    "finance_ops.ml.budget_forecast": list(range(1, 7)),
    "procurement.ml.vendor_risk": [1, 2],
}
uc_models = []
for full, owner, aliases in MODELS_UC:
    c, sch, n = full.split(".")
    uc_models.append(
        {
            "full_name": full,
            "catalog": c,
            "schema": sch,
            "name": n,
            "owner": owner,
            "comment": None,
            "aliases": [{"alias": a, "version": v} for a, v in aliases],
            "created_by": email("raj.t"),
            "created_time": at(-120),
            "updated_time": at(-len(full) % 40),
        }
    )

SECRETS_UC = [
    ("agency_a_prod.ai.azure_openai_key", "data-platform", 77),
    ("agency_a_prod.ai.anthropic_key", "data-platform", 46),
    ("agency_a_prod.ai.search_api_key", email("raj.t"), None),
    ("agency_a_prod.ai.jira_token", email("raj.t"), -14),
    ("agency_a_prod.ingest.sftp_login", "data-eng", 31),
    ("agency_a_prod.ingest.partner_api_key", "data-eng", None),
    ("agency_a_dev.ai.test_key", email("raj.t"), None),
    ("finance_ops.erp.service_login", "finance-team", 51),
    ("ml_features.genai.vendor_api_key", "ml-team", 167),
    ("procurement.ingest.vendor_portal_token", "finance-team", None),
    ("gis_data.ingest.map_api_key", "data-platform", 258),
    ("shared_reference.ingest.stats_token", "data-platform", 108),
] + [(f"project_{i:02d}.ingest.api_key", "data-eng", 120 + i * 9) for i in range(1, 11)]
uc_secrets = []
for full, owner, days in SECRETS_UC:
    c, sch, n = full.split(".")
    uc_secrets.append(
        {
            "full_name": full,
            "catalog": c,
            "schema": sch,
            "name": n,
            "owner": owner,
            "comment": None,
            "expire_time": at(days) if days is not None else None,
            "created_by": email("raj.t"),
            "created_time": at(-150),
            "updated_time": at(-30),
        }
    )


def svc(full, owner, extra, days=-40):
    c, sch, n = full.split(".")
    return {
        "full_name": full,
        "catalog": c,
        "schema": sch,
        "name": n,
        "owner": owner,
        "comment": None,
        "created_by": email("alex.t"),
        "created_time": at(days),
        "updated_time": at(days + 5),
        **extra,
    }


def rl(requests, key="endpoint"):
    return {"key": key, "period": "minute", "requests": requests, "tokens": None, "principal": None}


uc_gateway = {
    "providers": [
        svc(
            "agency_a_prod.ai.azure_openai",
            "data-platform",
            {
                "provider": "azure_openai",
                "base_url": "https://agency-a.openai.azure.example",
                "key_kind": "secret",
                "key_ref": "agency_a_prod.ai.azure_openai_key",
                "allow_all_targets": False,
                "targets": ["gpt-5", "gpt-5-mini", "text-embedding-3-large"],
                "forward_headers": False,
            },
            -106,
        ),
        svc(
            "agency_a_prod.ai.anthropic",
            "data-platform",
            {
                "provider": "anthropic",
                "base_url": None,
                "key_kind": "secret",
                "key_ref": "agency_a_prod.ai.anthropic_key",
                "allow_all_targets": True,
                "targets": [],
                "forward_headers": False,
            },
            -72,
        ),
        svc(
            "ml_features.genai.bedrock",
            "ml-team",
            {
                "provider": "amazon_bedrock",
                "base_url": None,
                "key_kind": "credential",
                "key_ref": "bedrock_access",
                "allow_all_targets": False,
                "targets": ["titan-embed", "llama"],
                "forward_headers": False,
            },
        ),
        svc(
            "agency_a_dev.ai.local_llm",
            email("raj.t"),
            {
                "provider": "custom",
                "base_url": "https://llm.agency-a.example/v1",
                "key_kind": "inline",
                "key_ref": None,
                "allow_all_targets": False,
                "targets": ["test"],
                "forward_headers": True,
            },
        ),
    ],
    "models": [
        svc(
            "agency_a_prod.ai.gpt_agency",
            "data-platform",
            {
                "destinations": [{"name": "agency_a_prod.ai.azure_openai/gpt-5", "type": "EXTERNAL_MODEL", "traffic": 100}],
                "fallback": ["agency_a_prod.ai.claude_agency"],
                "rate_limits": [rl(600), rl(60, "user")],
                "inference_table": "agency_a_prod.ai.gpt_agency_payload",
                "api_types": ["chat", "responses"],
            },
            -42,
        ),
        svc(
            "agency_a_prod.ai.claude_agency",
            "data-platform",
            {
                "destinations": [{"name": "agency_a_prod.ai.anthropic/claude-sonnet", "type": "EXTERNAL_MODEL", "traffic": 100}],
                "fallback": [],
                "rate_limits": [rl(300)],
                "inference_table": "agency_a_prod.ai.claude_agency_payload",
                "api_types": ["chat"],
            },
            -42,
        ),
        svc(
            "ml_features.genai.embed",
            "ml-team",
            {
                "destinations": [{"name": "ml_features.genai.bedrock/titan-embed", "type": "EXTERNAL_MODEL", "traffic": 100}],
                "fallback": [],
                "rate_limits": [],
                "inference_table": None,
                "api_types": ["embeddings"],
            },
        ),
        svc(
            "ml_features.genai.summarise",
            "ml-team",
            {
                "destinations": [{"name": "ml_features.genai.bedrock/llama", "type": "EXTERNAL_MODEL", "traffic": 100}],
                "fallback": ["agency_a_prod.ai.gpt_agency"],
                "rate_limits": [rl(100)],
                "inference_table": None,
                "api_types": ["chat"],
            },
        ),
        svc(
            "agency_a_dev.ai.test_model",
            email("raj.t"),
            {
                "destinations": [{"name": "agency_a_dev.ai.local_llm/test", "type": "EXTERNAL_MODEL", "traffic": 100}],
                "fallback": [],
                "rate_limits": [],
                "inference_table": None,
                "api_types": ["chat"],
            },
        ),
    ],
    "mcp": [
        svc(
            "agency_a_prod.ai.case_tools",
            "data-platform",
            {
                "connection": "case_api",
                "tools": ["search_cases", "get_case", "list_documents", "add_note"],
                "rate_limits": [rl(60, "user")],
            },
            -35,
        ),
        svc("agency_a_dev.ai.jira_tools", email("raj.t"), {"connection": "jira", "tools": [], "rate_limits": []}),
    ],
}

uc_metastore = {
    "external_locations": [
        {"name": n, "url": u, "credential": c, "isolation": iso, "read_only": ro, "owner": "data-platform", "comment": None}
        for n, u, c, iso, ro in [
            ("archive", "s3://agency-a-archive", "uc_ref_role", "OPEN", True),
            ("dev_root", "s3://agency-a-uc/dev", "uc_dev_role", "ISOLATED", False),
            ("landing_raw", "s3://agency-a-landing/raw", "uc_landing_role", "ISOLATED", False),
            ("ml_scratch", "s3://agency-a-ml/scratch", "uc_dev_role", "OPEN", False),
            ("prod_root", "s3://agency-a-uc/prod", "uc_prod_role", "ISOLATED", False),
            ("shared_ref", "s3://agency-a-ref", "uc_ref_role", "OPEN", False),
        ]
    ],
    "storage_credentials": [
        {"name": n, "identity": "AWS IAM role", "isolation": iso, "read_only": False, "owner": "data-platform", "comment": None}
        for n, iso in [
            ("uc_dev_role", "ISOLATED"),
            ("uc_landing_role", "ISOLATED"),
            ("uc_prod_role", "ISOLATED"),
            ("uc_ref_role", "OPEN"),
        ]
    ],
    "service_credentials": [
        {"name": "bedrock_access", "identity": "AWS IAM role", "isolation": "ISOLATED", "owner": "ml-team", "comment": None},
        {"name": "sqs_events", "identity": "AWS IAM role", "isolation": "ISOLATED", "owner": "data-platform", "comment": None},
    ],
    "connections": [
        {
            "name": "case_api",
            "type": "HTTP",
            "url": "https://case-api.agency-a.example/mcp",
            "owner": "data-platform",
            "comment": None,
        },
        {"name": "crm_mysql", "type": "MYSQL", "url": None, "owner": "data-platform", "comment": None},
        {"name": "erp_sqlserver", "type": "SQLSERVER", "url": None, "owner": "data-platform", "comment": None},
        {"name": "jira", "type": "HTTP", "url": "https://jira.agency-a.example", "owner": email("raj.t"), "comment": None},
        {"name": "snowflake_fin", "type": "SNOWFLAKE", "url": None, "owner": "finance-team", "comment": None},
    ],
    "shares": [
        {"name": "agency_b_ref", "objects": 4, "owner": "data-platform", "comment": None},
        {"name": "audit_extract", "objects": 1, "owner": email("mei.c"), "comment": None},
        {"name": "public_stats", "objects": 3, "owner": "data-platform", "comment": None},
    ],
    "recipients": [
        {"name": "agency-b", "type": "DATABRICKS", "ip_access_list": False, "owner": "data-platform", "comment": None},
        {"name": "open-data-portal", "type": "TOKEN", "ip_access_list": False, "owner": "data-platform", "comment": None},
    ],
}

uc = {
    "read_as": email(ME),
    "workspace_id": WS_IDS["agency-a-prod"],
    "catalogs": uc_catalogs,
    "models": uc_models,
    "secrets": uc_secrets,
    "gateway": uc_gateway,
    "metastore": uc_metastore,
    "notes": {},
}

# Reads on select: one catalog in full, and some asset details.
SILVER = [
    "case_events",
    "case_parties",
    "case_documents",
    "case_status_history",
    "case_notes",
    "case_links",
    "officer_assignments",
    "officer_teams",
    "agency_units",
    "addresses_clean",
    "contacts_clean",
    "appointments",
    "appointment_slots",
    "payments",
    "payment_methods",
    "refunds",
    "fees",
    "fee_waivers",
    "inspections",
    "inspection_findings",
    "permits",
    "permit_conditions",
    "applications",
    "application_steps",
    "complaints",
    "complaint_categories",
    "feedback",
    "surveys",
    "survey_answers",
    "sla_targets",
    "sla_breaches",
    "calendar",
    "holidays",
    "postal_codes",
    "districts",
    "property_units",
    "property_owners",
    "vendors",
    "vendor_contracts",
    "audit_trail",
]


def assets(schema, kind, sub, names):
    return [{"schema": schema, "name": n, "kind": kind, "sub": sub} for n in names]


prod_assets = (
    assets("00_landing", "volume", "managed", ["raw_files", "partner_drops", "scans"])
    + assets("01_bronze", "table", "managed", [f"{n}_raw" for n in SILVER[: 44 - 2]][:44])
    + assets("01_bronze", "table", "external", ["legacy_cases", "legacy_parties"])
    + assets("01_bronze", "table", "streaming", [f"{n}_stream" for n in SILVER[:12]])
    + assets("01_bronze", "volume", "managed", ["checkpoints"])
    + assets("02_silver", "table", "managed", SILVER)
    + assets("02_silver", "table", "streaming", ["events_stream", "documents_stream", "status_stream", "payments_stream"])
    + assets("02_silver", "view", "standard", ["open_cases", "case_owner_view", "payments_view", "inspections_view"])
    + assets("02_silver", "view", "materialized", ["daily_case_counts", "officer_load"])
    + assets("03_gold", "table", "managed", [f"fact_{n}" for n in SILVER[:22]])
    + assets("03_gold", "view", "standard", [f"rpt_{n}" for n in SILVER[:12]])
    + assets("03_gold", "view", "materialized", ["kpi_daily", "kpi_weekly", "kpi_monthly", "sla_summary"])
    + assets("03_gold", "view", "metric", ["case_metrics", "payment_metrics"])
    + assets("03_gold", "function", "SQL", ["fiscal_year", "mask_phone", "mask_id_number", "sla_days", "to_sgt", "working_days"])
    + assets(
        "ml",
        "table",
        "managed",
        [
            "features_case",
            "features_officer",
            "training_set",
            "scoring_input",
            "scoring_output",
            "labels",
            "drift_stats",
            "eval_results",
        ],
    )
    + assets("ml", "function", "Python", ["score_case"])
    + assets("ai", "table", "managed", ["case_chunks"])
    + assets("ai", "table", "streaming", ["agent_feedback"])
    + assets("ai", "volume", "managed", ["source_docs"])
    + assets("ai", "function", "Python", ["chunk_text"])
    + assets("ai", "function", "SQL", ["mask_email"])
)
uc_detail = {
    "catalogs": {
        "agency_a_prod": {
            "catalog": "agency_a_prod",
            "schemas": [
                {"name": n, "owner": o, "comment": None}
                for n, o in [
                    ("00_landing", "data-eng"),
                    ("01_bronze", "data-eng"),
                    ("02_silver", "data-eng"),
                    ("03_gold", "data-platform"),
                    ("ai", "data-platform"),
                    ("ml", "ml-team"),
                ]
            ],
            "assets": sorted(prod_assets, key=lambda a: (a["schema"], a["kind"], a["name"])),
            "notes": {},
        }
    },
    "assets": {
        "agency_a_prod.02_silver.case_events": {
            "kind": "table",
            "sub": "managed",
            "full_name": "agency_a_prod.02_silver.case_events",
            "format": "DELTA",
            "owner": "data-eng",
            "columns": 23,
            "masked_columns": 2,
            "row_filter": None,
            "pipeline_id": pipelines[0]["pipeline_id"] if pipelines and "pipeline_id" in pipelines[0] else None,
            "storage": "managed",
            "comment": "One row for each case event, cleaned from bronze.",
            "created_by": "sp-ingest",
            "created_time": at(-226),
            "updated_by": "sp-ingest",
            "updated_time": at(-0.3),
        },
        "agency_a_prod.ai.chunk_text": {
            "kind": "function",
            "sub": "Python",
            "full_name": "agency_a_prod.ai.chunk_text",
            "parameters": [{"name": "text", "type": "STRING"}, {"name": "size", "type": "INT"}],
            "returns": "ARRAY<STRING>",
            "deterministic": True,
            "security": "DEFINER",
            "data_access": "NO_SQL",
            "owner": "data-platform",
            "comment": "Splits text into chunks for the case assistant.",
            "created_by": email("alex.t"),
            "created_time": at(-43),
            "updated_time": at(-43),
        },
        "_table": {
            "kind": "table",
            "sub": "managed",
            "full_name": "",
            "format": "DELTA",
            "owner": "data-eng",
            "columns": 12,
            "masked_columns": 0,
            "row_filter": None,
            "pipeline_id": None,
            "storage": "managed",
            "comment": None,
            "created_by": email("raj.t"),
            "created_time": at(-90),
            "updated_by": email("raj.t"),
            "updated_time": at(-2),
        },
        "_view": {
            "kind": "view",
            "sub": "standard",
            "full_name": "",
            "format": None,
            "owner": "data-platform",
            "columns": 8,
            "masked_columns": 0,
            "row_filter": None,
            "pipeline_id": None,
            "storage": "managed",
            "comment": None,
            "created_by": email("raj.t"),
            "created_time": at(-60),
            "updated_by": email("raj.t"),
            "updated_time": at(-5),
        },
        "_function": {
            "kind": "function",
            "sub": "SQL",
            "full_name": "",
            "parameters": [{"name": "value", "type": "STRING"}],
            "returns": "STRING",
            "deterministic": True,
            "security": "DEFINER",
            "data_access": "CONTAINS_SQL",
            "owner": "data-platform",
            "comment": None,
            "created_by": email("raj.t"),
            "created_time": at(-70),
            "updated_time": at(-70),
        },
        "_volume": {
            "kind": "volume",
            "sub": "managed",
            "full_name": "",
            "storage": "s3://agency-a-uc/volumes/sample",
            "owner": "data-eng",
            "comment": None,
            "created_by": email("raj.t"),
            "created_time": at(-80),
            "updated_time": at(-1),
        },
    },
    "versions": {
        **{
            name: [
                {
                    "version": v,
                    "status": "READY",
                    "created_by": "sp-train" if v > len(vs) // 2 else email("raj.t"),
                    "created_time": at(-117 + v * 14),
                    "run_id": uid(f"{name}{v}")[:8],
                    "comment": None,
                }
                for v in sorted(vs, reverse=True)
            ]
            for name, vs in VERSIONS_UC.items()
        },
        "_default": [
            {
                "version": 1,
                "status": "READY",
                "created_by": email("raj.t"),
                "created_time": at(-30),
                "run_id": "0a1b2c3d",
                "comment": None,
            }
        ],
    },
}


# AI and apps. No key, prompt or space content.
def acl(*pairs):
    out = []
    for principal, level in pairs:
        kind = (
            "group"
            if "@" not in principal and not principal.startswith("app-")
            else ("service_principal" if principal.startswith("app-") else "user")
        )
        out.append({"principal": principal, "type": kind, "level": level, "inherited": False})
    return out


def gateway(usage=False, inference=False, guardrails=False, rate_limits=0):
    return {"usage": usage, "inference": inference, "guardrails": guardrails, "rate_limits": rate_limits}


def endpoint(
    name, kind, serves, provider=None, ready="READY", key=None, gw=None, perms=(), creator="raj.t", days=-40, task="llm/v1/chat"
):
    return {
        "name": name,
        "id": "ep-" + name,
        "kind": kind,
        "provider": provider,
        "serves": serves,
        "task": task,
        "ready": ready,
        "update": "NOT_UPDATING",
        "key": key,
        "gateway": gw or gateway(),
        "creator": email(creator),
        "created_time": at(days),
        "permissions": acl(*perms),
    }


ai = {
    "endpoints": [
        endpoint(
            "agency-a-chat",
            "external",
            "gpt-5",
            "openai",
            key="secret",
            perms=[("users", "CAN_QUERY"), ("data-eng", "CAN_MANAGE")],
            days=-41,
        ),
        endpoint(
            "agency-a-claims-model",
            "custom",
            "agency_a_prod.ml.claims v4",
            perms=[("data-eng", "CAN_MANAGE"), ("claims-team", "CAN_QUERY")],
            creator="mei.c",
            task=None,
        ),
        endpoint(
            "agency-a-embed",
            "external",
            "text-embedding-3-large",
            "azure_openai",
            key="secret",
            perms=[("ml-team", "CAN_MANAGE")],
            task="llm/v1/embeddings",
        ),
        endpoint(
            "agency-a-fraud-score",
            "custom",
            "agency_a_prod.ml.fraud v7",
            ready="NOT_READY",
            gw=gateway(usage=True, inference=True),
            perms=[("data-eng", "CAN_MANAGE")],
            task=None,
        ),
        endpoint(
            "agency-a-legacy-llm",
            "external",
            "claude-sonnet",
            "anthropic",
            key="plain",
            perms=[("ml-team", "CAN_MANAGE"), ("analysts", "CAN_QUERY")],
            creator="alex.t",
            days=-120,
        ),
        endpoint(
            "agency-a-rag-agent",
            "agent",
            "agency_a_prod.ai.rag_agent v3",
            perms=[("users", "CAN_QUERY"), ("ml-team", "CAN_MANAGE")],
            task="agent/v1/responses",
        ),
        endpoint(
            "agency-a-summarise",
            "foundation",
            "system.ai.llama_4_maverick",
            gw=gateway(usage=True, rate_limits=1),
            perms=[("analysts", "CAN_QUERY")],
        ),
        endpoint(
            "ka-agency-a-triage",
            "agent",
            "Knowledge assistant",
            perms=[("support-team", "CAN_QUERY")],
            task="agent/v1/responses",
            days=-12,
        ),
    ],
    "apps": [
        {
            "name": "agency-a-chatbot",
            "app_state": "RUNNING",
            "compute_state": "ACTIVE",
            "size": "MEDIUM",
            "creator": email("raj.t"),
            "service_principal": "app-7c21 agency-a-chatbot",
            "user_scopes": ["sql", "model-serving"],
            "resources": [
                {"kind": "sql_warehouse", "name": "sql-warehouse", "target": "a1b2c3d4e5f60718", "permission": "CAN_USE"},
                {"kind": "serving_endpoint", "name": "chat", "target": "agency-a-chat", "permission": "CAN_QUERY"},
                {"kind": "secret", "name": "api", "target": "agency-a / chatbot-key", "permission": "READ"},
            ],
            "created_time": at(-30),
            "updated_time": at(-3),
            "updater": email("raj.t"),
            "permissions": acl(("users", "CAN_USE"), ("raj.t@agency-a.example", "CAN_MANAGE")),
        },
        {
            "name": "agency-a-report-ui",
            "app_state": "UNAVAILABLE",
            "compute_state": "STOPPED",
            "size": "MEDIUM",
            "creator": email("mei.c"),
            "service_principal": "app-19ab agency-a-report-ui",
            "user_scopes": [],
            "resources": [
                {"kind": "sql_warehouse", "name": "sql-warehouse", "target": "a1b2c3d4e5f60718", "permission": "CAN_USE"}
            ],
            "created_time": at(-75),
            "updated_time": at(-60),
            "updater": email("mei.c"),
            "permissions": acl(("analysts", "CAN_USE"), ("mei.c@agency-a.example", "CAN_MANAGE")),
        },
        {
            "name": "bricksight",
            "app_state": "RUNNING",
            "compute_state": "ACTIVE",
            "size": "MEDIUM",
            "creator": email("alex.t"),
            "service_principal": "app-2f05 bricksight",
            "user_scopes": ["catalog.catalogs", "catalog.schemas", "catalog.tables", "catalog.connections", "ai-gateway", "sql"],
            "resources": [],
            "created_time": at(-5),
            "updated_time": at(-1),
            "updater": email("alex.t"),
            "permissions": acl(("admins", "CAN_MANAGE")),
        },
    ],
    "genie": [
        {"id": "01f0a1", "title": "Agency A claims questions", "warehouse_id": "a1b2c3d4e5f60718", "updated_time": at(-6)},
        {"id": "01f0a2", "title": "Agency A finance KPIs", "warehouse_id": "a1b2c3d4e5f60718", "updated_time": at(-21)},
    ],
    "vector": {
        "endpoints": [
            {
                "name": "agency-a-vs",
                "type": "STANDARD",
                "state": "ONLINE",
                "indexes": 2,
                "creator": email("raj.t"),
                "created_time": at(-50),
            },
            {
                "name": "agency-a-vs-test",
                "type": "STANDARD",
                "state": "ONLINE",
                "indexes": 0,
                "creator": email("mei.c"),
                "created_time": at(-9),
            },
        ],
        "indexes": [
            {
                "name": "agency_a_prod.ai.policy_chunks_index",
                "endpoint": "agency-a-vs",
                "type": "DELTA_SYNC",
                "primary_key": "chunk_id",
                "creator": email("raj.t"),
            },
            {
                "name": "agency_a_prod.ai.faq_index",
                "endpoint": "agency-a-vs",
                "type": "DELTA_SYNC",
                "primary_key": "id",
                "creator": email("raj.t"),
            },
        ],
        "indexes_as": "user",
    },
    "agents": {
        "knowledge": [
            {
                "name": "Agency A triage",
                "state": "ACTIVE",
                "endpoint": "ka-agency-a-triage",
                "creator": email("raj.t"),
                "created_time": at(-12),
            }
        ],
        "supervisors": [
            {"name": "Agency A service desk", "endpoint": "mas-agency-a-desk", "creator": email("raj.t"), "created_time": at(-8)}
        ],
    },
    "lakebase": {
        "instances": [],
        "projects": [
            {
                "name": "agency-a-app-db",
                "id": "projects/agency-a-app-db",
                "pg_version": 17,
                "owner": email("raj.t"),
                "last_active_time": at(-1),
                "created_time": at(-40),
            },
            {
                "name": "agency-a-sandbox-db",
                "id": "projects/agency-a-sandbox-db",
                "pg_version": 17,
                "owner": email("mei.c"),
                "last_active_time": at(-33),
                "created_time": at(-35),
            },
        ],
    },
    "notes": {},
}

# Zero Trust: audit events of the last 30 days. IP addresses are documentation ranges (RFC 5737).
zt_events = []


def zt(rule, days, who, ip, action, detail=None):
    zt_events.append(
        {"rule": rule, "event_time": at(days), "user": email(who) if who else None, "ip": ip, "action": action, "detail": detail}
    )


for k in range(3):
    zt("ZT01", -0.2 - k * 0.0007, "farah.p", "203.0.113.24", "login", "Status 401")
zt("ZT01", -9, "omar.g", "198.51.100.7", "samlLogin", "Status 403")
zt("ZT02", -1.4, "hana.l", "203.0.113.88", "samlLogin")
zt("ZT02", -5.6, "lina.b", "198.51.100.42", "oidcBrowserLogin")
zt("ZT03", -0.9, "raj.t", "192.0.2.15", "generateDbToken", "Expires 2027-01-12")
zt("ZT03", -3.2, "dev.k", "192.0.2.31", "generateDbToken", "No expiry")
zt("ZT03", -12, "mei.c", "192.0.2.15", "generateDbToken", "Expires 2026-12-01")
zt("ZT04", -2.1, ME, "192.0.2.10", "addPrincipalToGroup", email("tan.k"))
for k, name in enumerate(["prod.sales", "prod", "dev.sandbox", "prod.finance", "archive_2024"]):
    zt("ZT05", -0.5 - k * 1.3, "mei.c" if k % 2 else ME, "192.0.2.10", "updatePermissions", name)
zt("ZT06", -16, "kumar.n", "192.0.2.77", "downloadQueryResult", "csv")
zt("ZT07", -18, "etl-runner", "203.0.113.200", "tokenLogin")
zt_events[-1]["user"] = "etl-runner-sp"
zt_events.sort(key=lambda e: (e["rule"], -e["event_time"]))

# Logins in the last 90 days: every active user except 3.
no_login = {"uma.p", "xin.m", "bella.c"}
zt_logins = [
    {"user": u["user_name"], "last_login_time": at(-(i % 20) - 0.3)}
    for i, u in enumerate(users)
    if u["active"] and u["user_name"].split("@")[0] not in no_login
]
zero_trust = {
    "workspace_id": str(WS_IDS["agency-a-prod"]),
    "rules": None,
    "events": zt_events,
    "logins": zt_logins,
    "alerts": [
        {
            "rule": "ZT01",
            "name": "ZT01 Failed logins",
            "state": "TRIGGERED",
            "paused": False,
            "schedule": "0 0/15 * * * ?",
            "run_as": email(ME),
            "owner": email(ME),
            "sends_to": ["Security operations"],
        },
        {
            "rule": "ZT04",
            "name": "ZT04 Admin rights given",
            "state": "TRIGGERED",
            "paused": False,
            "schedule": "0 0/15 * * * ?",
            "run_as": email(ME),
            "owner": email(ME),
            "sends_to": ["Security team"],
        },
        {
            "rule": "ZT08",
            "name": "ZT08 IP access list changed",
            "state": "OK",
            "paused": False,
            "schedule": "0 0 * * * ?",
            "run_as": email(ME),
            "owner": email(ME),
            "sends_to": ["Security team", email("aisha.r")],
        },
    ],
    "notes": {},
}

# Cost: this month and last month, list price in USD. Tag key "agency" first.
COST_KEYS = ["agency", "project", "cost_centre"]
cost_rows = []


def cost(month, product, agency, project, kind, item, owner, amount):
    cost_rows.append(
        {
            "month": month,
            "product": product,
            "tags": {"agency": agency, "project": project, "cost_centre": None},
            "kind": kind,
            "item": item,
            "owner": owner,
            "cost": amount,
        }
    )


for month, f in (("2026-10", 1.0), ("2026-09", 1.27)):
    cost(month, "JOBS", "Agency A", "permits", "Job", "permits_daily_load", "etl-sp", round(310 * f, 2))
    cost(month, "JOBS", "Agency A", "housing", "Job", "housing_refresh", "etl-sp", round(134 * f, 2))
    cost(month, "SQL", "Agency A", "bi", "SQL warehouse", "BI Warehouse", email("raj.t"), round(76 * f, 2))
    cost(month, "SQL", "Agency B", "reports", "SQL warehouse", "Reports Warehouse", email("lina.b"), round(198 * f, 2))
    cost(month, "ALL_PURPOSE", "Agency B", "analytics", "Cluster", "analytics-shared", email("lina.b"), round(112 * f, 2))
    cost(month, "MODEL_SERVING", "Agency C", "assistant", "Serving endpoint", "agency-c-assistant", "ml-sp", round(35 * f, 2))
    cost(month, "APPS", "Agency C", "portal", "App", "agency-c-portal", email("hana.l"), round(62 * f, 2))
    cost(month, "JOBS", "Agency C", "intake", "Job", "intake_pipeline", "etl-sp", round(90 * f, 2))
    cost(month, "JOBS", None, None, "Job", "nightly_refresh", "etl-sp", round(96 * f, 2))
    cost(month, "ALL_PURPOSE", None, None, "Cluster", "adhoc-analysis", email("kumar.n"), round(54 * f, 2))
    cost(month, "SQL", None, None, "SQL warehouse", "Starter Warehouse", email("dev.k"), round(41 * f, 2))
    cost(
        month, "INTERACTIVE", None, None, "Notebook", "/Users/omar.g@agency-a.example/scratch", email("omar.g"), round(19 * f, 2)
    )
    cost(month, "APPS", None, None, "App", "report-builder", email("mei.c"), round(8 * f, 2))
    cost(month, "MODEL_SERVING", None, None, "Serving endpoint", "score_model", "ml-sp", round(5 * f, 2))
cost_section = {
    "workspace_id": str(WS_IDS["agency-a-prod"]),
    "tag_keys": COST_KEYS,
    "months": ["2026-10", "2026-09"],
    "currency": "USD",
    "rows": cost_rows,
    "notes": {},
}

data = {
    "base_time": BASE_TIME,
    "workspace_name": "agency-a-prod",
    "other_workspaces": ["agency-a-dev", "agency-b-prod"],
    "calls": {
        "me": 8,
        "identity": 22,
        "compute": 9,
        "jobs": 31,
        "secrets": 12,
        "ai": 24,
        "settings": 16,
        "uc": 72,
        "zerotrust": 5,
        "cost": 2,
    },
    "workspace_ids": {str(v): k for k, v in WS_IDS.items()},
    # Notification destinations for "Send alert". Names and types only, never the address.
    "destinations": [
        {"id": "dest-secops", "name": "Security operations", "type": "EMAIL"},
        {"id": "dest-security", "name": "Security team", "type": "EMAIL"},
        {"id": "dest-platform", "name": "Platform team", "type": "SLACK"},
    ],
    "sections": {
        "me": me,
        "identity": {"service_principals": service_principals, "groups": groups_out, "users": users},
        "compute": {"runtimes": RUNTIMES, "clusters": clusters, "warehouses": warehouses, "serverless": serverless},
        "jobs": {"jobs": jobs, "runs": runs, "pipelines": pipelines},
        "secrets": {"scopes": scopes, "tokens": tokens},
        "ai": ai,
        "settings": settings,
        "uc": uc,
        "zerotrust": zero_trust,
        "cost": cost_section,
    },
    "uc_detail": uc_detail,
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
