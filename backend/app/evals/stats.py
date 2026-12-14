"""Eval numbers for the Evals pages, read from trace_evals in ClickHouse."""

from datetime import datetime

from decant_shared.models import EvalTriggers

from app.evals.grading import UNGRADED_WHERE
from app.evals.models import EvalStats, RuleStat
from app.evals.services import FIRE_THRESHOLD
from app.traces.services import QueryClient, rows_as_dicts, utc_datetime


async def eval_counts(client: QueryClient, project_ids: list[str]) -> dict[str, tuple[int, int]]:
    """project_id -> (graded, bad)."""
    if not project_ids:
        return {}
    result = await client.query(
        "SELECT project_id, count() AS graded, countIf(label = 'bad') AS bad "
        "FROM trace_evals FINAL WHERE project_id IN {ids:Array(String)} GROUP BY project_id",
        parameters={"ids": project_ids},
    )
    return {row["project_id"]: (int(row["graded"]), int(row["bad"])) for row in rows_as_dicts(result)}


async def project_eval_stats(
    client: QueryClient,
    project_id: str,
    trigger_set: EvalTriggers | None,
    since: datetime | None,
) -> EvalStats:
    result = await client.query(
        "SELECT trigger_version, count() AS graded, countIf(label = 'bad') AS bad, "
        "sumForEach(arrayMap(s -> toUInt64(s >= {threshold:Float32}), scores)) AS fired "
        "FROM trace_evals FINAL WHERE project_id = {project_id:String} GROUP BY trigger_version",
        parameters={"project_id": project_id, "threshold": FIRE_THRESHOLD},
    )
    by_version = {int(row["trigger_version"]): row for row in rows_as_dicts(result)}
    graded = sum(int(row["graded"]) for row in by_version.values())
    bad = sum(int(row["bad"]) for row in by_version.values())

    waiting = 0
    if since is not None:
        result = await client.query(
            "SELECT count() AS n FROM traces FINAL " + UNGRADED_WHERE,
            parameters={"project_id": project_id, "since": utc_datetime(since)},
        )
        waiting = int(rows_as_dicts(result)[0]["n"])

    current = by_version.get(trigger_set.version) if trigger_set else None
    fired = list(current["fired"]) if current else []
    triggers = trigger_set.triggers if trigger_set else []
    return EvalStats(
        graded=graded,
        good=graded - bad,
        bad=bad,
        waiting=waiting,
        rules_version=trigger_set.version if trigger_set else None,
        rules_graded=int(current["graded"]) if current else 0,
        rules=[
            RuleStat(trigger=trigger, fired=int(fired[i]) if i < len(fired) else 0)
            for i, trigger in enumerate(triggers)
        ],
    )
