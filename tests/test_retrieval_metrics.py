"""Focused tests for ML6-inspired retrieval metrics and benchmark plumbing."""

import json
import math

import pytest

from apps.verification.retrieval_benchmark import (
    load_retrieval_benchmark,
    run_retrieval_benchmark,
)
from apps.verification.retrieval_metrics import (
    evaluate_query,
    hit_rate_at_k,
    mean_reciprocal_rank_at_k,
    ndcg_at_k,
)


def test_hit_rate_at_k_with_and_without_relevant_results():
    assert hit_rate_at_k(["a", "relevant", "c"], ["relevant"], 2) == 1.0
    assert hit_rate_at_k(["a", "b", "c"], ["relevant"], 3) == 0.0


def test_mrr_uses_first_relevant_rank_within_k():
    assert mean_reciprocal_rank_at_k(["a", "b", "relevant"], ["relevant"], 3) == pytest.approx(1 / 3)
    assert mean_reciprocal_rank_at_k(["a", "b", "relevant"], ["relevant"], 2) == 0.0


def test_ndcg_uses_graded_gain_and_ideal_ranking():
    labels = {"best": 3, "second": 2, "irrelevant": 0}
    actual = ndcg_at_k(["irrelevant", "second", "best"], labels, 3)
    observed = (0.0 / math.log2(2)) + (3.0 / math.log2(3)) + (7.0 / math.log2(4))
    ideal = (7.0 / math.log2(2)) + (3.0 / math.log2(3))
    assert actual == pytest.approx(observed / ideal)
    assert ndcg_at_k(["best", "second"], labels, 2) == pytest.approx(1.0)


def test_empty_results_and_empty_relevance_score_zero():
    assert hit_rate_at_k([], ["a"], 3) == 0.0
    assert mean_reciprocal_rank_at_k([], ["a"], 3) == 0.0
    assert ndcg_at_k([], {"a": 3}, 3) == 0.0
    assert hit_rate_at_k(["a"], [], 3) == 0.0
    assert mean_reciprocal_rank_at_k(["a"], [], 3) == 0.0
    assert ndcg_at_k(["a"], {}, 3) == 0.0


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_invalid_k_values_are_rejected(k):
    with pytest.raises(ValueError):
        hit_rate_at_k(["a"], ["a"], k)


def test_duplicate_retrieved_ids_are_rejected_for_rank_metrics():
    with pytest.raises(ValueError, match="Duplicate retrieved IDs"):
        hit_rate_at_k(["a", "a"], ["a"], 2)
    with pytest.raises(ValueError, match="Duplicate retrieved IDs"):
        mean_reciprocal_rank_at_k(["a", "a"], ["a"], 2)
    with pytest.raises(ValueError, match="Duplicate retrieved IDs"):
        ndcg_at_k(["a", "a"], {"a": 3}, 2)


def test_missing_relevance_labels_are_explicitly_zero_or_rejected():
    assert ndcg_at_k(["unlabelled", "relevant"], {"relevant": 3}, 2) == pytest.approx(
        (7.0 / math.log2(3)) / (7.0 / math.log2(2))
    )
    with pytest.raises(ValueError, match="Missing relevance labels"):
        ndcg_at_k(
            ["unlabelled", "relevant"],
            {"relevant": 3},
            2,
            missing_label_policy="error",
        )


def test_evaluate_query_returns_actual_values_for_each_k():
    report = evaluate_query(
        ["non-relevant", "relevant"],
        ["relevant"],
        {"relevant": 2},
        [1, 2],
    )
    assert report["1"] == {"hit_rate": 0.0, "mrr": 0.0, "ndcg": 0.0}
    assert report["2"]["hit_rate"] == 1.0
    assert report["2"]["mrr"] == pytest.approx(0.5)
    assert report["2"]["ndcg"] == pytest.approx(
        (3.0 / math.log2(3)) / (3.0 / math.log2(2))
    )


class DeterministicRetriever:
    def __init__(self, results_by_query):
        self.results_by_query = results_by_query
        self.calls = []

    def retrieve(self, query, top_k, domain=None):
        self.calls.append((query, top_k, domain))
        return self.results_by_query[query][:top_k]


def _write_benchmark(tmp_path, queries):
    path = tmp_path / "retrieval-benchmark.json"
    path.write_text(json.dumps({"version": 1, "queries": queries}), encoding="utf-8")
    return path


def test_runner_aggregates_per_domain_and_preserves_domain_filter(tmp_path):
    queries = [
        {
            "id": "physics-1",
            "query": "physics query",
            "domain": "Physics",
            "relevant_ids": ["p1"],
            "relevance": {"p1": 3},
        },
        {
            "id": "physics-2",
            "query": "second physics query",
            "domain": "Physics",
            "relevant_ids": ["p2"],
            "relevance": {"p2": 3},
        },
        {
            "id": "chemistry-1",
            "query": "chemistry query",
            "domain": "Chemistry",
            "relevant_ids": ["c1"],
            "relevance": {"c1": 3},
        },
    ]
    retriever = DeterministicRetriever(
        {
            "physics query": [{"id": "p1", "metadata": {"domain": "Physics"}}],
            "second physics query": [{"id": "x"}, {"id": "p2"}],
            "chemistry query": [{"id": "c1"}],
        }
    )

    report = run_retrieval_benchmark(
        _write_benchmark(tmp_path, queries),
        retriever=retriever,
        k_values=(1, 2),
    )

    assert report["status"] == "complete"
    assert report["query_count"] == 3
    assert report["aggregate"]["1"]["hit_rate"] == pytest.approx(2 / 3)
    assert report["per_domain"]["Physics"]["query_count"] == 2
    assert report["per_domain"]["Physics"]["metrics"]["2"]["mrr"] == pytest.approx(0.75)
    assert report["results"][1]["unlabeled_retrieved_ids"] == ["x"]
    assert [call[2] for call in retriever.calls] == ["Physics", "Physics", "Chemistry"]


def test_runner_reports_unavailable_default_retrieval(monkeypatch, tmp_path):
    from apps.verification import retrieval_benchmark

    def unavailable():
        raise retrieval_benchmark.RetrievalBenchmarkUnavailable("Chroma unavailable")

    monkeypatch.setattr(retrieval_benchmark, "_default_retriever", unavailable)
    path = _write_benchmark(
        tmp_path,
        [
            {
                "id": "q1",
                "query": "q",
                "domain": "Physics",
                "relevant_ids": ["p1"],
                "relevance": {"p1": 3},
            }
        ],
    )
    report = run_retrieval_benchmark(path)
    assert report["status"] == "unavailable"
    assert report["available"] is False
    assert report["results"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"version": 1, "queries": []},
        {"version": 1, "queries": [{"id": "q1"}]},
        {
            "version": 1,
            "queries": [
                {
                    "id": "q1",
                    "query": "q",
                    "domain": "Physics",
                    "relevant_ids": ["p1"],
                    "relevance": {},
                }
            ],
        },
    ],
)
def test_malformed_benchmark_data_is_rejected(tmp_path, payload):
    path = tmp_path / "malformed.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_retrieval_benchmark(path)


def test_repository_benchmark_dataset_loads_with_five_domain_queries():
    queries = load_retrieval_benchmark("data/retrieval_benchmark.json")
    assert len(queries) == 5
    assert {query["domain"] for query in queries} == {
        "Physics",
        "Electrical Engineering",
        "Chemistry",
        "Computer Science",
        "Mathematics",
    }
