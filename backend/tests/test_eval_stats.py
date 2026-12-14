import asyncio

from tests.test_grading import NOW, PROJECT, FakeClient, Result, trigger_set

from app.evals.stats import eval_counts, project_eval_stats


def test_stats_sum_versions_and_count_rules_for_current_version():
    client = FakeClient([
        Result(
            ["trigger_version", "graded", "bad", "fired"],
            [(2, 40, 10, [7, 1, 3]), (3, 20, 6, [5, 2])],  # v2 had three rules, v3 (current) has two
        ),
        Result(["n"], [(12,)]),
    ])
    stats = asyncio.run(project_eval_stats(client, str(PROJECT), trigger_set(), NOW))

    assert (stats.graded, stats.good, stats.bad, stats.waiting) == (60, 44, 16, 12)
    assert (stats.rules_version, stats.rules_graded) == (3, 20)
    assert [(r.trigger, r.fired) for r in stats.rules] == [("invents a price", 5), ("wrong language", 2)]
    assert client.queries[0][1]["threshold"] == 0.5


def test_stats_before_current_version_graded_anything():
    client = FakeClient([Result(["trigger_version", "graded", "bad", "fired"], [(2, 5, 1, [1, 0])]), Result(["n"], [(3,)])])
    stats = asyncio.run(project_eval_stats(client, str(PROJECT), trigger_set(), NOW))
    assert stats.rules_graded == 0
    assert [r.fired for r in stats.rules] == [0, 0]


def test_stats_without_rules_skip_waiting_query():
    client = FakeClient([Result(["trigger_version", "graded", "bad", "fired"], [])])
    stats = asyncio.run(project_eval_stats(client, str(PROJECT), None, None))
    assert (stats.graded, stats.waiting, stats.rules_version, stats.rules) == (0, 0, None, [])
    assert len(client.queries) == 1


def test_eval_counts_skips_query_without_projects():
    client = FakeClient([])
    assert asyncio.run(eval_counts(client, [])) == {}
    assert client.queries == []
