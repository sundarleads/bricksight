"""Jobs section: jobs with run-as and cluster use, runs of 30 days, pipelines (spec FR-10)."""

from __future__ import annotations

import contextlib
import time
from typing import Any

from ..client import get_client
from ..progress import ReadContext
from ..safe import as_text

RUN_DAYS = 30
DAY_MS = 86_400_000


def read_jobs(ctx: ReadContext, _email: str | None) -> dict[str, Any]:
    w = get_client()
    ctx.plan(4)
    sp_ids = {sp.application_id for sp in ctx.call(w.service_principals.list, attributes="applicationId")}
    jobs = ctx.call(w.jobs.list)

    # jobs.list does not give run_as_user_name or the tasks, so read each job. jobs.get reads all task pages.
    ctx.plan(len(jobs))
    details = ctx.map(lambda j: ctx.call(w.jobs.get, j.job_id), jobs)

    def job_row(full: Any) -> dict[str, Any]:
        s = full.settings
        run_as = full.run_as_user_name or full.creator_user_name
        clusters = sorted({t.existing_cluster_id for t in (s.tasks or []) if t.existing_cluster_id})
        schedule = None
        if s.schedule and s.schedule.quartz_cron_expression:
            schedule = f"{s.schedule.quartz_cron_expression} ({s.schedule.timezone_id or 'UTC'})"
        elif s.trigger:
            schedule = "Trigger"
        elif s.continuous:
            schedule = "Continuous"
        return {
            "job_id": full.job_id,
            "name": s.name or f"Job {full.job_id}",
            "run_as": run_as,
            "run_as_type": "service_principal" if run_as in sp_ids else "user",
            "schedule": schedule,
            "paused": bool(s.schedule and as_text(s.schedule.pause_status) == "PAUSED"),
            "creator": full.creator_user_name,
            "all_purpose_clusters": clusters,
            # Serverless usage policy: ID only, because policy names come from the account API.
            "usage_policy_id": full.effective_usage_policy_id or full.effective_budget_policy_id,
        }

    since = int(time.time() * 1000) - RUN_DAYS * DAY_MS
    runs = ctx.call(w.jobs.list_runs, completed_only=True, start_time_from=since)
    names = {j.job_id: (j.settings.name if j.settings else None) for j in jobs}

    pipelines = ctx.call(w.pipelines.list_pipelines)
    ctx.plan(len(pipelines))

    def pipeline_row(pl: Any) -> dict[str, Any]:
        continuous, policy = None, None
        with contextlib.suppress(Exception):  # The mode and policy are optional.
            full = ctx.call(w.pipelines.get, pl.pipeline_id)
            spec = full.spec
            continuous = bool(spec and spec.continuous)
            policy = (spec.usage_policy_id if spec else None) or full.effective_budget_policy_id
        last = (pl.latest_updates or [None])[0]
        return {
            "pipeline_id": pl.pipeline_id,
            "name": pl.name,
            "state": as_text(pl.state),
            "health": as_text(pl.health),
            "continuous": continuous,
            "run_as": pl.run_as_user_name,
            "last_update_state": as_text(last.state) if last else None,
            "last_update_time": _ms(last.creation_time) if last else None,
            "usage_policy_id": policy,
        }

    return {
        "jobs": [job_row(d) for d in details],
        "runs": [
            {
                "job_id": r.job_id,
                "run_id": r.run_id,
                "job_name": names.get(r.job_id) or r.run_name,
                "start_time": r.start_time,
                "result": as_text(r.state.result_state) if r.state else None,
                "message": (r.state.state_message or "") if r.state else "",
            }
            for r in runs
        ],
        "pipelines": ctx.map(pipeline_row, pipelines),
    }


def _ms(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    from datetime import datetime

    return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
