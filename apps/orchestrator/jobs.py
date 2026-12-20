"""
Bounded background generation job runner using ThreadPoolExecutor(max_workers=2).

No external broker (Celery/Redis) is introduced. Every job persists genuine
lifecycle transitions (QUEUED, RUNNING, VALIDATING, VERIFYING, COMPLETED,
PARTIAL, FAILED, CANCELLED) and real candidate progress into SQLite.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
from threading import Event, Lock
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from apps.api.database import SessionLocal
from apps.api.models import GenerationJobDB
from apps.api.repository import (
    GenerationIntegrationRepository,
    GenerationJobRepository,
    GenerationRepository,
)
from apps.orchestrator.candidate_verification import CandidateVerificationService
from packages.schemas.models import GenerationIntegrationRecord, GenerationRequest

logger = logging.getLogger("amypo.orchestrator.jobs")

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="amypo-job")
_CANCEL_LOCK = Lock()
_CANCEL_EVENTS: dict[str, Event] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def register_cancel_event(job_id: str) -> Event:
    with _CANCEL_LOCK:
        evt = Event()
        _CANCEL_EVENTS[job_id] = evt
        return evt


def signal_cancel(job_id: str) -> None:
    with _CANCEL_LOCK:
        evt = _CANCEL_EVENTS.get(job_id)
        if evt is not None:
            evt.set()


def clear_cancel_event(job_id: str) -> None:
    with _CANCEL_LOCK:
        _CANCEL_EVENTS.pop(job_id, None)


def _update_job(db: Session, job_id: str, **fields: Any) -> Optional[GenerationJobDB]:
    try:
        job = db.query(GenerationJobDB).filter(GenerationJobDB.id == job_id).first()
        if job is None:
            return None
        for k, v in fields.items():
            setattr(job, k, v)
        job.updated_at = _now()
        db.commit()
        db.refresh(job)
        return job
    except Exception:
        db.rollback()
        logger.exception("Failed to update job %s fields=%s", job_id, list(fields.keys()))
        return None


def recover_orphaned_jobs(
    session_factory: Optional[Callable[[], Session]] = None,
) -> int:
    """Mark non-terminal jobs left behind by a prior server restart as FAILED."""
    factory = session_factory or SessionLocal
    db = factory()
    try:
        stale_states = ("QUEUED", "RUNNING", "VALIDATING", "VERIFYING")
        rows = (
            db.query(GenerationJobDB)
            .filter(GenerationJobDB.status.in_(stale_states))
            .all()
        )
        now = _now()
        for row in rows:
            row.status = "FAILED"
            row.stage_message = "Interrupted by server restart."
            row.error_detail = "Server restarted while job was in progress."
            row.updated_at = now
            row.completed_at = now
        if rows:
            db.commit()
            logger.warning("Recovered %d orphaned background generation job(s).", len(rows))
        return len(rows)
    except Exception:
        db.rollback()
        logger.exception("Failed to recover orphaned background jobs.")
        return 0
    finally:
        db.close()


def submit_generation_job(
    job_id: str,
    orchestrator_factory: Callable[[], Any],
    *,
    session_factory: Optional[Callable[[], Session]] = None,
) -> None:
    """Schedule a persisted GenerationJobDB row on the bounded thread pool."""
    cancel_event = register_cancel_event(job_id)
    resolved_factory = session_factory or SessionLocal
    _EXECUTOR.submit(_run_generation_job, job_id, orchestrator_factory, resolved_factory, cancel_event)


def _run_generation_job(
    job_id: str,
    orchestrator_factory: Callable[[], Any],
    session_factory: Callable[[], Session],
    cancel_event: Event,
) -> None:
    db = session_factory()
    try:
        job = db.query(GenerationJobDB).filter(GenerationJobDB.id == job_id).first()
        if job is None:
            return
        if job.cancel_requested or cancel_event.is_set() or job.status == "CANCELLED":
            _update_job(
                db, job_id,
                status="CANCELLED",
                stage_message="Job cancelled before execution.",
                completed_at=_now(),
            )
            return

        _update_job(
            db, job_id,
            status="RUNNING",
            started_at=_now(),
            progress_pct=5.0,
            stage_message="Analyzing seed question and retrieving RAG context.",
        )

        orchestrator = orchestrator_factory()
        req = GenerationRequest(
            seed_question=job.seed_question,
            domain=job.domain,
            count=job.requested_count,
            target_difficulty=job.target_difficulty,
        )

        def is_cancelled() -> bool:
            if cancel_event.is_set():
                return True
            row = db.query(GenerationJobDB.cancel_requested).filter(GenerationJobDB.id == job_id).first()
            return bool(row and row[0])

        def on_progress(info: dict[str, Any]) -> None:
            accepted = int(info.get("accepted_count", 0))
            requested = max(1, int(info.get("requested_count", job.requested_count)))
            gen_cap = 75.0 if job.auto_verify else 95.0
            pct = min(gen_cap, 5.0 + (accepted / requested) * (gen_cap - 5.0))
            _update_job(
                db, job_id,
                status=str(info.get("stage") or "VALIDATING"),
                progress_pct=round(pct, 1),
                generated_count=int(info.get("generated_count", 0)),
                accepted_count=accepted,
                rejected_count=int(info.get("rejected_count", 0)),
                stage_message=(
                    f"Attempt {info.get('attempt')}/{info.get('max_attempts')}: "
                    f"{accepted}/{requested} accepted, {info.get('rejected_count', 0)} rejected."
                ),
            )

        response, metrics, review_items = orchestrator.orchestrate_generation(
            req,
            question_type=job.question_type,
            cancel_check=is_cancelled,
            progress_callback=on_progress,
        )

        was_cancelled = bool((response.selection or {}).get("cancelled")) or is_cancelled()
        analysis = getattr(orchestrator, "last_analysis", None)
        repo = GenerationRepository(db)
        run = repo.save_run(
            request=req,
            response=response,
            metrics=metrics,
            reviews=review_items,
            question_type=job.question_type,
            integration_records=getattr(orchestrator, "last_integration_records", None),
            topic=job.topic or (analysis.topic if analysis else None),
            subtopic=job.subtopic or (analysis.subtopic if analysis else None),
            learning_objective=job.learning_objective or (analysis.learning_objective if analysis else None),
            run_status=("cancelled" if was_cancelled else None),
            owner_id=job.owner_id,
            job_id=job_id,
            accepted_candidates_meta=getattr(orchestrator, "last_selected_candidate_map", None),
            rejected_candidates=getattr(orchestrator, "last_rejected_variations", None),
        )

        verified_count = 0
        verification_summary = None
        if job.auto_verify and not was_cancelled and metrics.accepted_count > 0:
            _update_job(
                db, job_id,
                run_id=run.id,
                status="VERIFYING",
                progress_pct=78.0,
                generated_count=metrics.generated_count,
                accepted_count=metrics.accepted_count,
                rejected_count=metrics.rejected_count,
                stage_message=f"Verifying accepted candidates via PS2 (0/{metrics.accepted_count}).",
            )
            integ_repo = GenerationIntegrationRepository(db)
            verifier = CandidateVerificationService(persistence_repository=integ_repo)
            accepted_ids = {
                m.get("candidate_id")
                for m in (getattr(orchestrator, "last_selected_candidate_map", None) or [])
                if m.get("candidate_id")
            }
            all_records = integ_repo.list_for_run(run.id)
            target_records = [
                r for r in all_records
                if not accepted_ids or r["candidate_id"] in accepted_ids
            ]
            ver_counts = {"completed": 0, "missing_evidence": 0, "verification_failed": 0}
            total_targets = max(1, len(target_records))
            for idx, stored in enumerate(target_records, start=1):
                if is_cancelled():
                    was_cancelled = True
                    break
                rec = GenerationIntegrationRecord.model_validate(stored)
                result = verifier.verify_candidate(
                    rec,
                    semantic_consistency=bool(job.semantic_consistency),
                )
                ver_counts[result.status] = ver_counts.get(result.status, 0) + 1
                verified_count += 1
                _update_job(
                    db, job_id,
                    verified_count=verified_count,
                    progress_pct=round(78.0 + (idx / total_targets) * 20.0, 1),
                    stage_message=f"Verified {idx}/{total_targets} accepted candidates via PS2.",
                )
            verification_summary = {"verified_count": verified_count, "counts": ver_counts}

        if was_cancelled:
            final_status = "CANCELLED"
            msg = f"Cancelled after accepting {metrics.accepted_count}/{job.requested_count} candidates."
        elif metrics.accepted_count == 0:
            final_status = "FAILED"
            msg = "No valid candidates met quality requirements."
        elif metrics.accepted_count < job.requested_count:
            final_status = "PARTIAL"
            msg = f"Completed partially: {metrics.accepted_count}/{job.requested_count} accepted."
        else:
            final_status = "COMPLETED"
            msg = f"Completed: {metrics.accepted_count}/{job.requested_count} accepted."

        summary = {
            "run_id": run.id,
            "requested_count": metrics.requested_count,
            "generated_count": metrics.generated_count,
            "accepted_count": metrics.accepted_count,
            "rejected_count": metrics.rejected_count,
            "duplicate_rate": metrics.duplicate_rate,
            "generation_time_seconds": metrics.generation_time_seconds,
            "verification_summary": verification_summary,
        }
        _update_job(
            db, job_id,
            run_id=run.id,
            status=final_status,
            progress_pct=100.0 if final_status in {"COMPLETED", "PARTIAL"} else job.progress_pct,
            stage_message=msg,
            generated_count=metrics.generated_count,
            accepted_count=metrics.accepted_count,
            rejected_count=metrics.rejected_count,
            verified_count=verified_count,
            result_summary_json=json.dumps(summary, ensure_ascii=False),
            completed_at=_now(),
        )
    except Exception as exc:
        logger.exception("Generation job %s failed", job_id)
        _update_job(
            db, job_id,
            status="FAILED",
            stage_message="Generation job encountered an error.",
            error_detail=f"{type(exc).__name__}: {exc}",
            completed_at=_now(),
        )
    finally:
        clear_cancel_event(job_id)
        db.close()
