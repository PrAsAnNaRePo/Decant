import asyncio
import json

import httpx
import pytest

from app.evals import judge as judge_module
from app.evals.judge import HttpJudge, JudgeError, load_judge


def fake_server(grade_status=200, grade_body=None):
    seen = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "model": "LiquidAI/d1-2B@abc"})
        return httpx.Response(grade_status, json=grade_body)

    return httpx.MockTransport(handle), seen


def test_load_judge_reads_model_and_grades(monkeypatch):
    transport, seen = fake_server(grade_body=[[0.9, 0.1]])
    real_client = httpx.AsyncClient
    monkeypatch.setattr(judge_module.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw))
    monkeypatch.setattr(judge_module.settings, "judge_url", "http://judge:8100/")

    async def run():
        judge = await load_judge()
        scores = await judge.grade([{"type": "noul", "instructions": "q"}] * 2, [[{"role": "user", "content": "hi"}]])
        return judge, scores

    judge, scores = asyncio.run(run())
    assert judge.model_id == "LiquidAI/d1-2B@abc"
    assert scores == [[0.9, 0.1]]
    assert str(seen[-1].url) == "http://judge:8100/grade"
    assert json.loads(seen[-1].content)["traces"] == [[{"role": "user", "content": "hi"}]]


@pytest.mark.parametrize("status", [422, 500])
def test_judge_http_error_is_judge_error(status):
    transport, _ = fake_server(grade_status=status, grade_body={"detail": "nope"})
    judge = HttpJudge("http://judge", "m", httpx.AsyncClient(transport=transport))
    with pytest.raises(JudgeError):
        asyncio.run(judge.grade([], []))
