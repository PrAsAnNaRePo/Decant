import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from decant_shared.models import Base, EvalTriggers, Project, User
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import scheduler
from app.evals import grading
from app.evals.judge import JudgeError

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
PROJECT = uuid.uuid4()


class Result:
    def __init__(self, column_names, result_rows):
        self.column_names = column_names
        self.result_rows = result_rows


class FakeClient:
    def __init__(self, results):
        self.results = list(results)
        self.queries = []
        self.inserts = []

    async def query(self, query, parameters=None):
        self.queries.append((query, parameters))
        return self.results.pop(0)

    async def insert(self, table, data, column_names):
        self.inserts.append((table, data, column_names))


class FakeJudge:
    model_id = "fake-judge"

    def __init__(self, scores):
        self.scores = scores
        self.calls = []

    async def grade(self, triggers, traces):
        self.calls.append((triggers, traces))
        return self.scores


def trigger_set(judge_input="input_output"):
    return EvalTriggers(
        project_id=PROJECT, version=3, judge_input=judge_input,
        triggers=["invents a price", "wrong language"],
    )


def batch_result(ids, age=timedelta(minutes=5)):
    return Result(["id", "created_at", "endpoint"], [(i, NOW - age, "chat.completions") for i in ids])


def payload_results(ids):
    """trace_payloads rows + blobs: each trace has one user message and one response."""
    payloads, blobs = [], []
    for n, trace_id in enumerate(ids):
        config, message, response = bytes([0, n]) * 8, bytes([1, n]) * 8, bytes([2, n]) * 8
        payloads.append((trace_id, config, [message], response))
        blobs.append((config, json.dumps({"model": "m"})))
        blobs.append((message, json.dumps({"role": "user", "content": f"q{n}"})))
        blobs.append((response, json.dumps({"role": "assistant", "content": f"a{n}"})))
    return [
        Result(["id", "config_hash", "message_hashes", "response_hash"], payloads),
        Result(["hash", "content"], blobs),
    ]


def run(client, judge, ts=None):
    return asyncio.run(
        grading.grade_project(client, judge, PROJECT, ts or trigger_set(), NOW - timedelta(days=1), NOW)
    )


def test_not_due_does_nothing():
    client = FakeClient([batch_result(["a" * 32] * 10)])
    judge = FakeJudge([])

    assert run(client, judge) == 0
    assert judge.calls == []
    assert client.inserts == []
    query, params = client.queries[0]
    assert "status < 400" in query and "NOT IN (SELECT trace_id FROM trace_evals" in query
    assert params["limit"] == grading.BATCH_SIZE


def test_force_grades_before_due_and_skips_empty():
    ids = ["a" * 32]
    client = FakeClient([batch_result(ids), *payload_results(ids)])
    judge = FakeJudge([[0.0, 0.0]])
    assert asyncio.run(
        grading.grade_project(client, judge, PROJECT, trigger_set(), NOW - timedelta(days=1), NOW, force=True)
    ) == 1

    empty = FakeClient([batch_result([])])
    assert asyncio.run(
        grading.grade_project(empty, FakeJudge([]), PROJECT, trigger_set(), NOW - timedelta(days=1), NOW, force=True)
    ) == 0


def test_due_by_age_grades_and_labels():
    ids = ["a" * 32, "b" * 32]
    client = FakeClient([batch_result(ids, age=timedelta(hours=2)), *payload_results(ids)])
    judge = FakeJudge([[0.9, 0.1], [0.2, 0.3]])

    assert run(client, judge) == 2

    triggers, traces = judge.calls[0]
    assert len(triggers) == 2 and triggers[0]["type"] == "noul"
    assert "invents a price" in triggers[0]["instructions"]
    assert traces[0] == [
        {"role": "user", "content": "q0"},
        {"role": "assistant", "content": "a0"},
    ]
    table, rows, columns = client.inserts[0]
    assert table == "trace_evals" and columns == grading.EVAL_COLUMNS
    by_id = {row[0]: dict(zip(columns, row)) for row in rows}
    assert by_id[ids[0]]["label"] == "bad"
    assert by_id[ids[1]]["label"] == "good"
    assert by_id[ids[0]]["scores"] == [0.9, 0.1]
    assert by_id[ids[0]]["trigger_version"] == 3
    assert by_id[ids[0]]["judge_model"] == "fake-judge"
    assert by_id[ids[0]]["project_id"] == str(PROJECT)


def test_due_by_count(monkeypatch):
    monkeypatch.setattr(grading, "BATCH_SIZE", 2)
    ids = ["a" * 32, "b" * 32]
    client = FakeClient([batch_result(ids), *payload_results(ids)])

    assert run(client, FakeJudge([[0.0, 0.0], [0.0, 0.0]])) == 2


class SizedJudge(FakeJudge):
    async def grade(self, triggers, traces):
        self.calls.append((triggers, traces))
        return [[0.0] * len(triggers) for _ in traces]


def test_chunks_judge_calls_and_saves_each(monkeypatch):
    monkeypatch.setattr(grading.settings, "judge_batch_size", 2)
    ids = ["a" * 32, "b" * 32, "c" * 32]
    client = FakeClient([batch_result(ids, age=timedelta(hours=2)), *payload_results(ids)])
    judge = SizedJudge([])

    assert run(client, judge) == 3
    assert [len(traces) for _, traces in judge.calls] == [2, 1]
    assert [len(rows) for _, rows, _ in client.inserts] == [2, 1]


def test_output_only_state():
    ids = ["a" * 32]
    client = FakeClient([batch_result(ids, age=timedelta(hours=2)), *payload_results(ids)])
    judge = FakeJudge([[0.0, 0.0]])

    run(client, judge, trigger_set("output"))

    assert judge.calls[0][1] == [[{"role": "assistant", "content": "a0"}]]


def test_bad_judge_output_writes_nothing():
    ids = ["a" * 32]
    client = FakeClient([batch_result(ids, age=timedelta(hours=2)), *payload_results(ids)])

    with pytest.raises(JudgeError):
        run(client, FakeJudge([[0.9]]))  # one score, two questions
    assert client.inserts == []


def test_long_input_keeps_system_and_latest_turns():
    system = {"role": "system", "content": "S" * 20_000}
    old = {"role": "user", "content": "x" * 100_000}
    last = {"role": "user", "content": "LAST"}
    reply = {"role": "assistant", "content": "r" * 50_000}

    state = grading.build_state("input_output", [system, old, last], [reply])

    assert state[0] == {"role": "system", "content": "S" * grading.MAX_SYSTEM_CHARS}
    assert state[-2] == last
    assert sum(len(m["content"]) for m in state[1:-1]) == grading.MAX_INPUT_CHARS
    assert state[-1] == {"role": "assistant", "content": "r" * grading.MAX_OUTPUT_CHARS}


def test_projects_with_triggers_skips_archived():
    async def go():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session = async_sessionmaker(engine, expire_on_commit=False)()
        user = User(email="a@x.io", name="A", password_hash="x")
        session.add(user)
        await session.flush()
        live = Project(owner_id=user.id, name="Live", slug="live")
        archived = Project(owner_id=user.id, name="Old", slug="old", archived_at=NOW)
        bare = Project(owner_id=user.id, name="Bare", slug="bare")
        session.add_all([live, archived, bare])
        await session.flush()
        for project in (live, archived):
            for version in (1, 2):
                session.add(EvalTriggers(
                    project_id=project.id, version=version, judge_input="output",
                    triggers=["x y z"], created_by=user.id,
                ))
        await session.commit()

        found = await scheduler.projects_with_triggers(session)
        await session.close()
        await engine.dispose()
        return found, live.id

    found, live_id = asyncio.run(go())
    assert [project_id for project_id, _ in found] == [live_id]
