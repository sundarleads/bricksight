"""Compute section: all-purpose clusters, SQL warehouses, serverless access (spec FR-09)."""

from __future__ import annotations

from typing import Any

from ..client import get_client
from ..config import get_settings
from ..progress import ReadContext
from ..safe import as_text, reason_for
from .common import acl_rows

ALL_PURPOSE = {"UI", "API"}
SERVERLESS_OBJECTS = (
    ("interactive", "Default interactive compute", "Notebooks, Databricks Connect"),
    ("automated", "Default automated compute", "Jobs, Lakeflow pipelines"),
)


def read_compute(ctx: ReadContext, _email: str | None) -> dict[str, Any]:
    w = get_client()
    settings = get_settings()
    ctx.plan(4)
    versions = ctx.call(w.clusters.spark_versions).versions or []
    runtimes = {v.key: v.name for v in versions if v.key}
    clusters = [c for c in ctx.call(w.clusters.list) if as_text(c.cluster_source) in ALL_PURPOSE]
    policies = {p.policy_id: p.name for p in ctx.call(w.cluster_policies.list)}
    warehouses = ctx.call(w.warehouses.list)

    # Who can use each cluster and warehouse: one call each, in parallel.
    ctx.plan(len(clusters) + len(warehouses))

    def cluster_perms(c: Any) -> list[dict[str, Any]] | None:
        try:
            return acl_rows(ctx.call(w.clusters.get_permissions, c.cluster_id).access_control_list)
        except Exception:  # noqa: BLE001 - permissions of one cluster are optional
            return None

    def warehouse_perms(wh: Any) -> list[dict[str, Any]] | None:
        try:
            return acl_rows(ctx.call(w.warehouses.get_permissions, wh.id).access_control_list)
        except Exception:  # noqa: BLE001
            return None

    c_perms = ctx.map(cluster_perms, clusters)
    w_perms = ctx.map(warehouse_perms, warehouses)

    # Serverless access. The IDs come from the bundle.
    ids = {"interactive": settings.serverless_interactive_id, "automated": settings.serverless_automated_id}
    objects = []
    for key, name, used_for in SERVERLESS_OBJECTS:
        if not ids[key]:
            continue
        ctx.plan(1)
        try:
            acl = ctx.call(w.permissions.get, "serverless-compute", ids[key]).access_control_list
            objects.append(
                {"key": key, "name": name, "id": ids[key], "used_for": used_for, "permissions": acl_rows(acl), "reason": None}
            )
        except Exception as err:  # noqa: BLE001
            objects.append(
                {"key": key, "name": name, "id": ids[key], "used_for": used_for, "permissions": [], "reason": reason_for(err)}
            )

    return {
        "runtimes": runtimes,
        "clusters": [
            {
                "cluster_id": c.cluster_id,
                "cluster_name": c.cluster_name,
                "state": as_text(c.state),
                "cluster_source": as_text(c.cluster_source),
                "data_security_mode": as_text(c.data_security_mode),
                "single_user_name": c.single_user_name,
                "spark_version": c.spark_version,
                "docker_image": c.docker_image.url if c.docker_image else None,
                "creator": c.creator_user_name,
                "autotermination_minutes": c.autotermination_minutes or 0,
                "policy_name": policies.get(c.policy_id) if c.policy_id else None,
                "permissions": perms,
            }
            for c, perms in zip(clusters, c_perms, strict=True)
        ],
        "warehouses": [
            {
                "id": wh.id,
                "name": wh.name,
                "state": as_text(wh.state),
                "warehouse_type": as_text(wh.warehouse_type),
                "serverless": bool(wh.enable_serverless_compute),
                "cluster_size": wh.cluster_size,
                "min_num_clusters": wh.min_num_clusters,
                "max_num_clusters": wh.max_num_clusters,
                "auto_stop_mins": wh.auto_stop_mins,
                "creator": wh.creator_name,
                "permissions": perms,
            }
            for wh, perms in zip(warehouses, w_perms, strict=True)
        ],
        "serverless": {"configured": bool(ids["interactive"] and ids["automated"]), "objects": objects},
    }
