import math
from typing import Any, Protocol

import httpx

from app.settings import settings

# Triggers describe a problem, so "yes" always means bad. The backend owns this wording
# so it can be tuned without redeploying the GPU code.
QUESTION = "Check the final assistant reply for this problem: {trigger}. Is the problem present?"


class JudgeError(Exception):
    pass


class Judge(Protocol):
    model_id: str  # stored in trace_evals.judge_model, e.g. "LiquidAI/d1-2B@<revision>"

    async def grade(
        self, triggers: list[dict[str, str]], traces: list[list[dict[str, str]]]
    ) -> list[list[float]]:
        """
        triggers: [{"type": "noul", "instructions": "<question>"}, ...], shared by every trace
        traces:   one message list per trace, [{"role": ..., "content": ...}, ...]
        returns:  one row per trace, one P(yes) per trigger, in the same order
        """
        ...


def judge_triggers(triggers: list[str]) -> list[dict[str, str]]:
    return [{"type": "noul", "instructions": QUESTION.format(trigger=t)} for t in triggers]


def check_scores(scores: Any, n_traces: int, n_triggers: int) -> list[list[float]]:
    """The judge is remote: never trust its shape or values."""
    if not isinstance(scores, list) or len(scores) != n_traces:
        raise JudgeError("judge returned the wrong number of rows")
    for row in scores:
        if not isinstance(row, list) or len(row) != n_triggers:
            raise JudgeError("judge returned the wrong number of scores")
        for score in row:
            if not isinstance(score, (int, float)) or math.isnan(score) or not 0 <= score <= 1:
                raise JudgeError(f"judge returned an invalid score: {score!r}")
    return scores


class HttpJudge:
    """The d1 judge behind HTTP (judge/server.py; contract in judge/README.md).

    POST {url}/grade {"triggers": [...], "traces": [...]} -> scores. GET {url}/health -> {"model": ...}.
    """

    def __init__(self, url: str, model_id: str, http: httpx.AsyncClient):
        self.url = url
        self.model_id = model_id
        self._http = http

    async def grade(
        self, triggers: list[dict[str, str]], traces: list[list[dict[str, str]]]
    ) -> list[list[float]]:
        try:
            response = await self._http.post(f"{self.url}/grade", json={"triggers": triggers, "traces": traces})
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise JudgeError(f"judge request failed: {exc!r}") from exc


async def load_judge() -> HttpJudge:
    """Connects to settings.judge_url and asks it which model it runs. Fails fast if it's down."""
    if not settings.judge_url:
        raise RuntimeError("JUDGE_URL is not set: start judge/server.py and point JUDGE_URL at it")
    url = settings.judge_url.rstrip("/")
    # A 500-trace batch can take minutes on a laptop; the connect timeout stays short.
    http = httpx.AsyncClient(timeout=httpx.Timeout(settings.judge_timeout_seconds, connect=5))
    try:
        response = await http.get(f"{url}/health")
        response.raise_for_status()
        model_id = response.json()["model"]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        await http.aclose()
        raise RuntimeError(f"judge at {url} is not reachable or not healthy: {exc!r}") from exc
    return HttpJudge(url, model_id, http)
