import asyncio
import json

from decant_shared.models import Dataset, Project

from app.datasets import services
from app.datasets.services import export_filename, export_lines, get_dataset
from tests.test_evals import setup
from tests.test_grading import FakeClient, Result, payload_results

PROJECT = "p1"


def chunk_results(ids, present):
    """traces rows (id, endpoint) for `present` ids, then their payloads and blobs."""
    return [
        Result(["id", "endpoint"], [(i, "chat.completions") for i in present]),
        *payload_results(present),
    ]


async def collect(lines):
    return [line async for line in lines]


def test_export_lines_in_order_chunked_and_skipping_missing(monkeypatch):
    monkeypatch.setattr(services, "EXPORT_CHUNK", 2)
    ids = ["a" * 32, "b" * 32, "c" * 32]
    # "b" has no trace row any more: it is skipped, the rest still export.
    client = FakeClient([*chunk_results(ids[:2], ["a" * 32]), *chunk_results(ids[2:], ["c" * 32])])

    lines = asyncio.run(collect(export_lines(client, PROJECT, ids)))

    assert len(lines) == 2 and all(line.endswith("\n") for line in lines)
    rows = [json.loads(line) for line in lines]
    assert list(rows[0]) == ["messages"]  # nothing else on the line: fine-tuning services reject extra keys
    assert rows[0]["messages"] == [
        {"role": "user", "content": "q0"},
        {"role": "assistant", "content": "a0"},
    ]
    assert client.queries[0][1]["ids"] == ids[:2] and client.queries[3][1]["ids"] == ids[2:]


def test_export_lines_empty_split_makes_no_queries():
    client = FakeClient([])
    assert asyncio.run(collect(export_lines(client, PROJECT, []))) == []
    assert client.queries == []


def test_dataset_lookup_is_scoped_to_project_and_filename_is_safe():
    async def run():
        engine, session, owner, _, project = await setup()
        other = Project(owner_id=owner.id, name="Other", slug="other")
        session.add(other)
        await session.flush()
        dataset = Dataset(project_id=project.id, name='v1 "final"/../x', created_by=owner.id)
        session.add(dataset)
        await session.commit()

        assert (await get_dataset(session, project.id, dataset.id)) is dataset
        assert await get_dataset(session, other.id, dataset.id) is None  # another project's id in the URL
        assert export_filename(dataset, "train") == "v1-final-x-train.jsonl"
        await session.close()
        await engine.dispose()

    asyncio.run(run())
