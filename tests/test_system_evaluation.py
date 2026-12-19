"""Tests for the fixed, mock-backed PS8-RAG-PS2 system evaluator."""

import json
import importlib.util
import os
from pathlib import Path
import sys
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.database import Base
from apps.api.repository import GenerationIntegrationRepository, GenerationRepository
from apps.verification.system_evaluation import (
    _retrieval_summary,
    load_system_evaluation_dataset,
    run_system_evaluation,
)
_E2E_HELPERS_PATH = Path(__file__).with_name("test_ps8_rag_ps2_e2e.py")
_E2E_HELPERS_SPEC = importlib.util.spec_from_file_location(
    "ps8_rag_ps2_e2e_helpers", _E2E_HELPERS_PATH
)
_E2E_HELPERS = importlib.util.module_from_spec(_E2E_HELPERS_SPEC)
sys.modules[_E2E_HELPERS_SPEC.name] = _E2E_HELPERS
_E2E_HELPERS_SPEC.loader.exec_module(_E2E_HELPERS)
DOMAIN_CASES = _E2E_HELPERS.DOMAIN_CASES
RecordingNLIProvider = _E2E_HELPERS.RecordingNLIProvider
_build_agent = _E2E_HELPERS._build_agent


DATASET = Path(__file__).parents[1] / "data" / "system_evaluation_v1.json"


def _run_full_dataset(tmp_path, nli_provider, *, run_kind):
    documents = {
        domain: [DOMAIN_CASES[domain] | {"domain": domain}]
        for domain in DOMAIN_CASES
    }
    agent = _build_agent(tmp_path, documents)
    engine = create_engine(f"sqlite:///{tmp_path / 'system-eval.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        return run_system_evaluation(
            DATASET,
            orchestrator=agent,
            generation_repository=GenerationRepository(session),
            integration_repository=GenerationIntegrationRepository(session),
            nli_provider=nli_provider,
            semantic_consistency=True,
            allow_deterministic_nli_fallback=False,
            seed=17,
            configuration={"run_kind": run_kind},
        )
    finally:
        session.close()
        engine.dispose()


def test_dataset_is_versioned_and_covers_all_five_domains():
    dataset = load_system_evaluation_dataset(DATASET)

    assert dataset["version"] == 1
    assert len(dataset["examples"]) == 5
    assert set(dataset["domains"]) == set(DOMAIN_CASES)
    assert all(example["expected_evidence"]["required_chunk_ids"] for example in dataset["examples"])


def test_dataset_rejects_missing_domain(tmp_path):
    payload = json.loads(DATASET.read_text(encoding="utf-8"))
    payload["examples"] = payload["examples"][:-1]
    path = tmp_path / "incomplete.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="must cover the five AMYPO domains"):
        load_system_evaluation_dataset(path)


def test_retrieval_exception_is_unavailable_but_successful_empty_is_zero():
    example = {
        "seed_content": "triangle angles",
        "expected_evidence": {
            "required_chunk_ids": ["triangle"],
            "relevance": {"triangle": 3},
            "reference_passages": [{"metadata": {"text": "triangle angles sum to 180"}}],
        },
    }

    failed = _retrieval_summary(example, [], (1,), "failed")
    empty = _retrieval_summary(example, [], (1,), "empty")

    assert failed["ranking_metrics"] is None
    assert failed["context_precision"]["score"] is None
    assert empty["ranking_metrics"]["1"]["hit_rate"] == 0.0
    assert empty["context_precision"]["score"] == 0.0
    assert empty["context_recall"]["score"] == 0.0


def test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence(tmp_path):
    nli = RecordingNLIProvider(label="entailment")
    report = _run_full_dataset(tmp_path, nli, run_kind="mock_provider_test")
    assert report["status"] == "complete"
    assert report["failed_example_count"] == 0
    assert report["skipped_example_count"] == 0
    assert report["summary"]["example_count"] == 5
    assert report["summary"]["workflow_success_rate"] == 1.0
    assert report["summary"]["acceptance_rate"] == 1.0
    assert report["summary"]["answer_key_correctness"]["value"] == 1.0
    assert report["summary"]["question_characteristics_compliance"]["value"] == 0.8
    for k in ("1", "3", "5"):
        for metric in ("hit_rate", "mrr", "ndcg"):
            assert report["summary"]["retrieval"]["ranking_metrics"][k][metric]["value"] == 1.0
    assert report["summary"]["ps2"]["supported_claim_rate"] == 1.0
    assert report["summary"]["ps2"]["source_validity_rate"] == 1.0
    assert report["summary"]["ps2"]["citation_validity_rate"] is None
    assert report["summary"]["nli"]["deterministic_agreement_rate"] == 1.0
    assert report["summary"]["provenance"]["persistence_success_rate"]["value"] == 1.0
    assert set(report["summary"]["per_domain"]) == set(DOMAIN_CASES)
    assert report["summary"]["per_domain"]["Physics"]["question_characteristics_compliance"]["value"] == 0.5
    assert report["summary"]["per_domain"]["Electrical Engineering"]["question_characteristics_compliance"]["value"] == 0.5
    assert report["configuration"]["providers"]["llm"] == "ControlledCandidateGenerator"
    assert report["configuration"]["nli_model"] is None
    assert all(row["verification_outcome_match"] for row in report["examples"])
    summary = report["summary"]

    def score(value):
        return value.get("value") if isinstance(value, dict) else value

    print("SYSTEM_EVALUATION_BASELINE=" + json.dumps({
        "status": report["status"],
        "configuration": report["configuration"],
        "overall": {
            "generation_success_rate": summary["generation_success_rate"],
            "workflow_success_rate": summary["workflow_success_rate"],
            "acceptance_rate": summary["acceptance_rate"],
            "answer_key_correctness": score(summary["answer_key_correctness"]),
            "answer_relevance_heuristic": score(summary["answer_relevance"]),
            "question_characteristics_compliance": score(summary["question_characteristics_compliance"]),
            "learning_objective_compliance": score(summary["learning_objective_compliance"]),
            "difficulty_compliance": score(summary["difficulty_compliance"]),
            "retrieval_at_1": {
                metric: score(summary["retrieval"]["ranking_metrics"]["1"][metric])
                for metric in ("hit_rate", "mrr", "ndcg")
            },
            "evidence_coverage": score(summary["retrieval"]["evidence_coverage"]),
            "context_precision": score(summary["retrieval"]["context_precision"]),
            "context_recall": score(summary["retrieval"]["context_recall"]),
            "ps2_supported_claim_rate": summary["ps2"]["supported_claim_rate"],
            "ps2_source_validity_rate": summary["ps2"]["source_validity_rate"],
            "ps2_citation_validity_rate": summary["ps2"]["citation_validity_rate"],
            "nli": summary["nli"],
            "provenance": {
                key: score(value)
                for key, value in summary["provenance"].items()
            },
            "performance_mean_ms": {
                key: value["mean_ms"]
                for key, value in summary["performance"].items()
            },
        },
        "per_domain": {
            domain: {
                "generation_success_rate": values["generation_success_rate"],
                "acceptance_rate": values["acceptance_rate"],
                "answer_key_correctness": score(values["answer_key_correctness"]),
                "answer_relevance_heuristic": score(values["answer_relevance"]),
                "question_characteristics_compliance": score(values["question_characteristics_compliance"]),
                "learning_objective_compliance": score(values["learning_objective_compliance"]),
                "difficulty_compliance": score(values["difficulty_compliance"]),
                "retrieval": {
                    "evidence_coverage": score(values["retrieval"]["evidence_coverage"]),
                    "context_precision": score(values["retrieval"]["context_precision"]),
                    "context_recall": score(values["retrieval"]["context_recall"]),
                    "ranking_at_1": {
                        metric: score(values["retrieval"]["ranking_metrics"]["1"][metric])
                        for metric in ("hit_rate", "mrr", "ndcg")
                    },
                },
                "ps2": {
                    "supported_claim_rate": values["ps2"]["supported_claim_rate"],
                    "contradicted_claim_rate": values["ps2"]["contradicted_claim_rate"],
                    "unsupported_claim_rate": values["ps2"]["unsupported_claim_rate"],
                    "source_validity_rate": values["ps2"]["source_validity_rate"],
                    "reliability_score": score(values["ps2"]["reliability_score"]),
                },
                "nli": {
                    key: values["nli"][key]
                    for key in ("availability_rate", "failure_rate", "deterministic_agreement_rate")
                },
                "provenance": {
                    key: score(value)
                    for key, value in values["provenance"].items()
                },
                "performance_mean_ms": {
                    key: value["mean_ms"]
                    for key, value in values["performance"].items()
                },
            }
            for domain, values in summary["per_domain"].items()
        },
    }, sort_keys=True))


@pytest.mark.skipif(
    os.getenv("AMYPO_SYSTEM_EVAL_LOCAL_NLI") != "1",
    reason="Set AMYPO_SYSTEM_EVAL_LOCAL_NLI=1 to run cached local NLI inference offline.",
)
def test_cached_local_nli_full_workflow(tmp_path):
    from apps.verification.nli_provider import TransformersNLIProvider

    provider = TransformersNLIProvider(
        model_name=os.getenv("AMYPO_NLI_MODEL", "cross-encoder/nli-deberta-v3-small"),
        local_files_only=True,
    )
    load_started = time.perf_counter()
    if not provider._load():
        pytest.fail(f"Cached local NLI model could not load offline: {provider._load_error}")
    first_load_ms = (time.perf_counter() - load_started) * 1000

    report = _run_full_dataset(
        tmp_path,
        provider,
        run_kind="mock_generation_rag_real_local_nli",
    )
    assert report["status"] == "complete"
    assert report["summary"]["nli"]["attempt_count"] > 0
    assert report["summary"]["nli"]["available_count"] == report["summary"]["nli"]["attempt_count"]
    print("LOCAL_NLI_BASELINE=" + json.dumps({
        "status": report["status"],
        "provider_mix": report["configuration"]["providers"],
        "model": provider.model_name,
        "local_files_only": provider.local_files_only,
        "first_load_ms": round(first_load_ms, 3),
        "model_commit_hash": getattr(provider._model.config, "_commit_hash", None),
        "id2label": {str(key): value for key, value in provider._model.config.id2label.items()},
        "environment": report["configuration"]["environment"],
        "nli_summary": report["summary"]["nli"],
        "nli_provider_call_latency": report["summary"]["performance"]["nli_provider_call_ms"],
        "per_domain_nli": {
            row["domain"]: [
                {
                    "claim": claim.get("claim"),
                    "label": claim.get("label"),
                    "score": claim.get("score"),
                    "outcomes": [
                        {key: outcome.get(key) for key in ("label", "score", "available", "error")}
                        for outcome in claim.get("outcomes", [])
                    ],
                }
                for claim in (row.get("nli_details") or {}).get("claim_results", [])
            ]
            for row in report["examples"]
        },
    }, sort_keys=True))


def test_failed_generation_is_reported_without_invented_metrics():
    class FailingOrchestrator:
        knowledge_provider = None

        def orchestrate_generation(self, _request):
            raise RuntimeError("mock generation failure")

    class UnusedRepository:
        def save_run(self, **_kwargs):
            raise AssertionError("should not persist a failed generation")

        def get(self, *_args):
            return None

    report = run_system_evaluation(
        DATASET,
        orchestrator=FailingOrchestrator(),
        generation_repository=UnusedRepository(),
        integration_repository=UnusedRepository(),
        seed=17,
    )

    assert report["status"] == "partial"
    assert report["failed_example_count"] == 5
    assert report["skipped_example_count"] == 0
    assert report["summary"]["generation_success_rate"] == 0.0
    assert report["summary"]["answer_key_correctness"]["value"] is None
    assert report["summary"]["nli"]["status"] == "disabled"
    assert all(row["error"] == "RuntimeError: mock generation failure" for row in report["examples"])
