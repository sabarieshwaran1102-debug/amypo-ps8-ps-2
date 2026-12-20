"""
SQLAlchemy ORM models for persistent storage.
Tables: generation_runs, question_variations, review_items.
"""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    String,
    Float,
    Integer,
    DateTime,
    Text,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from apps.api.database import Base


class UserDB(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="instructor")  # admin | instructor | reviewer
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class GenerationRunDB(Base):
    __tablename__ = "generation_runs"
    __table_args__ = (
        Index("ix_generation_runs_created_at", "created_at"),
        Index("ix_generation_runs_domain", "domain"),
        Index("ix_generation_runs_status", "status"),
        Index("ix_generation_runs_owner_id", "owner_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    seed_question = Column(Text, nullable=False)
    domain = Column(String(100), nullable=False)
    topic = Column(String(255), nullable=True)
    subtopic = Column(String(255), nullable=True)
    learning_objective = Column(Text, nullable=True)
    question_type = Column(String(50), nullable=True, default="quantitative")
    target_difficulty = Column(Float, nullable=True)
    status = Column(String(40), nullable=False, default="completed")
    requested_count = Column(Integer, nullable=False)
    generated_count = Column(Integer, nullable=True, default=0)
    accepted_count = Column(Integer, nullable=False)
    rejected_count = Column(Integer, nullable=True, default=0)
    duplicate_count = Column(Integer, nullable=False)
    duplicate_rate = Column(Float, nullable=False)
    generation_time_seconds = Column(Float, nullable=False)
    verification_status = Column(String(40), nullable=False, default="not_verified")
    error_detail = Column(Text, nullable=True)
    owner_id = Column(String(36), nullable=True)
    job_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    variations = relationship(
        "QuestionVariationDB", back_populates="run", cascade="all, delete-orphan"
    )


class QuestionVariationDB(Base):
    __tablename__ = "question_variations"
    __table_args__ = (
        Index("ix_question_variations_run_id", "run_id"),
        Index("ix_question_variations_domain", "domain"),
        Index("ix_question_variations_approval_status", "approval_status"),
        Index("ix_question_variations_verification_status", "verification_status"),
        Index("ix_question_variations_is_accepted", "is_accepted"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    run_id = Column(String(36), ForeignKey("generation_runs.id"), nullable=False)
    candidate_id = Column(String(255), nullable=True, index=True)
    question = Column(Text, nullable=False)
    answer_key = Column(Text, nullable=False)
    difficulty = Column(Float, nullable=False)
    domain = Column(String(100), nullable=True)
    topic = Column(String(255), nullable=True)
    question_type = Column(String(50), nullable=True, default="quantitative")
    seed_question = Column(Text, nullable=True)
    learning_objective = Column(Text, nullable=True)
    is_accepted = Column(Integer, nullable=False, default=1)
    approval_status = Column(String(30), nullable=False, default="pending")
    verification_status = Column(String(40), nullable=False, default="not_verified")
    verification_run_id = Column(String(36), nullable=True)
    duplicate_score = Column(Float, nullable=True)
    validation_summary_json = Column(Text, nullable=True)
    rejection_reasons_json = Column(Text, nullable=True)
    owner_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    run = relationship("GenerationRunDB", back_populates="variations")


class ReviewItemDB(Base):
    __tablename__ = "review_items"
    __table_args__ = (
        Index("ix_review_items_status", "status"),
        Index("ix_review_items_created_at", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    question_text = Column(Text, nullable=False)
    answer_key = Column(Text, nullable=False)
    difficulty = Column(Float, nullable=False)
    domain = Column(String(100), nullable=True)
    question_type = Column(String(50), nullable=True, default="quantitative")
    # Validation scores (stored as floats)
    difficulty_score = Column(Float, nullable=True)
    objective_score = Column(Float, nullable=True)
    bloom_score = Column(Float, nullable=True)
    duplicate_score = Column(Float, nullable=True)
    # Review metadata
    reason = Column(String(500), nullable=False)
    confidence_score = Column(Float, nullable=False)
    status = Column(String(50), default="pending")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class VerificationRunDB(Base):
    __tablename__ = "verification_runs"
    __table_args__ = (Index("ix_verification_runs_created_at", "created_at"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    domain = Column(String(100), nullable=True)
    reliability_score = Column(Float, nullable=False)
    reliability_status = Column(String(50), nullable=False)
    metrics_json = Column(Text, nullable=True)
    limitations_json = Column(Text, nullable=True)
    owner_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    claims = relationship("VerificationClaimDB", back_populates="run", cascade="all, delete-orphan")


class GenerationIntegrationDB(Base):
    """Durable link between one generated candidate, its evidence and PS2."""

    __tablename__ = "generation_integrations"
    __table_args__ = (
        UniqueConstraint(
            "generation_run_id", "candidate_id",
            name="uq_generation_integrations_run_candidate",
        ),
        Index("ix_generation_integrations_run_id", "generation_run_id"),
        Index("ix_generation_integrations_verification_id", "verification_run_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    # The stable internal run UUID is intentionally a logical link. Stage 3
    # creates it before the legacy GenerationRunDB row is saved, so a hard FK
    # would reject valid one-candidate persistence calls.
    generation_run_id = Column(String(255), nullable=False)
    candidate_id = Column(String(255), nullable=False)
    question = Column(Text, nullable=False)
    answer_key = Column(Text, nullable=False)
    domain = Column(String(100), nullable=False)
    learning_objective = Column(Text, nullable=True)
    retrieval_query = Column(Text, nullable=True)
    provenance_status = Column(String(50), nullable=False, default="not_configured")
    retrieval_error = Column(Text, nullable=True)
    verification_status = Column(String(50), nullable=False, default="not_verified")
    verification_run_id = Column(
        String(36), ForeignKey("verification_runs.id", ondelete="SET NULL"), nullable=True
    )
    verification_error = Column(Text, nullable=True)
    semantic_nli_status = Column(String(30), nullable=False, default="disabled")
    semantic_nli_json = Column(Text, nullable=True)
    evaluation_metrics_json = Column(Text, nullable=True)
    owner_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    evidence = relationship(
        "GenerationEvidenceDB", back_populates="integration",
        cascade="all, delete-orphan", order_by="GenerationEvidenceDB.position"
    )


class CandidateVerificationHistoryDB(Base):
    """Append-only history of every verification attempt for a candidate."""

    __tablename__ = "candidate_verification_history"
    __table_args__ = (
        Index("ix_cand_verif_hist_run_cand", "generation_run_id", "candidate_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    generation_run_id = Column(String(255), nullable=False)
    candidate_id = Column(String(255), nullable=False)
    verification_run_id = Column(
        String(36), ForeignKey("verification_runs.id", ondelete="SET NULL"), nullable=True
    )
    status = Column(String(50), nullable=False)
    evidence_count = Column(Integer, nullable=False, default=0)
    reliability_score = Column(Float, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class GenerationEvidenceDB(Base):
    """One ordered, lossless retrieved passage for an integration record."""

    __tablename__ = "generation_evidence"
    __table_args__ = (
        UniqueConstraint(
            "integration_id", "position",
            name="uq_generation_evidence_integration_position",
        ),
        Index("ix_generation_evidence_integration_id", "integration_id"),
        Index("ix_generation_evidence_chunk_id", "chunk_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    integration_id = Column(
        String(36), ForeignKey("generation_integrations.id", ondelete="CASCADE"), nullable=False
    )
    position = Column(Integer, nullable=False)
    chunk_id = Column(String(255), nullable=True)
    document_id = Column(String(255), nullable=True)
    source_path = Column(Text, nullable=True)
    title = Column(Text, nullable=True)
    domain = Column(String(100), nullable=True)
    page = Column(String(100), nullable=True)
    section = Column(Text, nullable=True)
    heading_hierarchy_json = Column(Text, nullable=True)
    similarity_score = Column(Float, nullable=True)
    passage_text = Column(Text, nullable=False)
    # Retains every original Chroma/retriever field, including fields added in
    # future indexer versions that do not yet have a dedicated column.
    record_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    integration = relationship("GenerationIntegrationDB", back_populates="evidence")


class VerificationClaimDB(Base):
    __tablename__ = "verification_claims"
    __table_args__ = (Index("ix_verification_claims_run_id", "run_id"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    run_id = Column(String(36), ForeignKey("verification_runs.id", ondelete="CASCADE"), nullable=False)
    claim = Column(Text, nullable=False)
    status = Column(String(50), nullable=False)
    score = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    evidence_json = Column(Text, nullable=True)
    verification_method = Column(String(50), nullable=False, default="deterministic")
    supporting_evidence_json = Column(Text, nullable=True)
    contradicting_evidence_json = Column(Text, nullable=True)
    source_title = Column(Text, nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    review_status = Column(String(30), nullable=False, default="pending")
    reviewer_decision = Column(String(30), nullable=True)
    reviewer_notes = Column(Text, nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    run = relationship("VerificationRunDB", back_populates="claims")


class VerificationReviewHistoryDB(Base):
    __tablename__ = "verification_review_history"
    __table_args__ = (Index("ix_verification_review_history_claim_id", "claim_id"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    claim_id = Column(String(36), ForeignKey("verification_claims.id", ondelete="CASCADE"), nullable=False)
    decision = Column(String(30), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class GenerationJobDB(Base):
    """Persistent lifecycle tracking for background generation runs."""

    __tablename__ = "generation_jobs"
    __table_args__ = (
        Index("ix_generation_jobs_status", "status"),
        Index("ix_generation_jobs_owner_id", "owner_id"),
        Index("ix_generation_jobs_created_at", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id = Column(String(36), nullable=True)
    run_id = Column(String(36), nullable=True)
    domain = Column(String(100), nullable=False)
    topic = Column(String(255), nullable=True)
    subtopic = Column(String(255), nullable=True)
    learning_objective = Column(Text, nullable=True)
    seed_question = Column(Text, nullable=False)
    question_type = Column(String(50), nullable=False, default="quantitative")
    requested_count = Column(Integer, nullable=False)
    target_difficulty = Column(Float, nullable=True)
    auto_verify = Column(Boolean, nullable=False, default=False)
    semantic_consistency = Column(Boolean, nullable=False, default=False)
    status = Column(String(30), nullable=False, default="QUEUED")
    progress_pct = Column(Float, nullable=False, default=0.0)
    stage_message = Column(Text, nullable=True)
    generated_count = Column(Integer, nullable=False, default=0)
    accepted_count = Column(Integer, nullable=False, default=0)
    rejected_count = Column(Integer, nullable=False, default=0)
    verified_count = Column(Integer, nullable=False, default=0)
    cancel_requested = Column(Boolean, nullable=False, default=False)
    error_detail = Column(Text, nullable=True)
    result_summary_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class AssessmentDB(Base):
    """Persistent assessment linked to original generated candidates where applicable."""

    __tablename__ = "assessments"
    __table_args__ = (
        Index("ix_assessments_domain", "domain"),
        Index("ix_assessments_created_at", "created_at"),
        Index("ix_assessments_owner_id", "owner_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title = Column(String(255), nullable=False)
    domain = Column(String(100), nullable=False)
    topic = Column(String(255), nullable=False, default="Core Principles")
    learning_objective = Column(Text, nullable=True)
    bloom_level = Column(String(50), nullable=False, default="Apply")
    total_questions = Column(Integer, nullable=False, default=0)
    difficulty_distribution_json = Column(Text, nullable=True)
    difficulty_counts_json = Column(Text, nullable=True)
    question_types_json = Column(Text, nullable=True)
    verification_status = Column(String(40), nullable=False, default="not_verified")
    approval_status = Column(String(30), nullable=False, default="draft")
    owner_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    questions = relationship(
        "AssessmentQuestionDB",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="AssessmentQuestionDB.position",
    )


class AssessmentQuestionDB(Base):
    __tablename__ = "assessment_questions"
    __table_args__ = (
        Index("ix_assessment_questions_assessment_id", "assessment_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    assessment_id = Column(
        String(36), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False
    )
    position = Column(Integer, nullable=False, default=0)
    source_run_id = Column(String(36), nullable=True)
    source_candidate_id = Column(String(255), nullable=True)
    source_variation_id = Column(String(36), nullable=True)
    question_type = Column(String(50), nullable=False, default="quantitative")
    question = Column(Text, nullable=False)
    answer_key = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True)
    difficulty = Column(Float, nullable=False, default=0.5)
    domain = Column(String(100), nullable=False)
    learning_objective = Column(Text, nullable=True)
    explanation = Column(Text, nullable=True)
    rubric_json = Column(Text, nullable=True)
    acceptable_answers_json = Column(Text, nullable=True)
    verification_status = Column(String(40), nullable=False, default="not_verified")
    approval_status = Column(String(30), nullable=False, default="pending")

    assessment = relationship("AssessmentDB", back_populates="questions")


class CodingExecutionResultDB(Base):
    """Persisted isolated coding-question execution results linked to a candidate."""

    __tablename__ = "coding_execution_results"
    __table_args__ = (
        Index("ix_coding_exec_candidate_id", "candidate_id"),
        Index("ix_coding_exec_run_id", "run_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    run_id = Column(String(36), nullable=True)
    candidate_id = Column(String(255), nullable=True)
    variation_id = Column(String(36), nullable=True)
    code = Column(Text, nullable=False)
    function_signature = Column(String(255), nullable=True)
    status = Column(String(40), nullable=False)
    sandbox_backend = Column(String(40), nullable=False)
    static_check_passed = Column(Boolean, nullable=False, default=False)
    static_issues_json = Column(Text, nullable=True)
    test_results_json = Column(Text, nullable=True)
    passed_count = Column(Integer, nullable=False, default=0)
    total_count = Column(Integer, nullable=False, default=0)
    stdout = Column(Text, nullable=True)
    stderr = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    timed_out = Column(Boolean, nullable=False, default=False)
    duration_ms = Column(Float, nullable=False, default=0.0)
    limitations_json = Column(Text, nullable=True)
    owner_id = Column(String(36), nullable=True)
    executed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class CandidateRepairDB(Base):
    __tablename__ = "candidate_repairs"
    __table_args__ = (Index("ix_candidate_repairs_candidate_id", "candidate_id"), Index("ix_candidate_repairs_job_id", "generation_job_id"))

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    candidate_id = Column(String(36), nullable=False)
    generation_job_id = Column(String(36), nullable=True)
    original_question = Column(Text, nullable=False)
    original_answer = Column(Text, nullable=False)
    failed_validation = Column(String(100), nullable=False)
    failure_explanation = Column(Text, nullable=False)
    affected_dimension = Column(String(100), nullable=True)
    repair_strategy = Column(String(200), nullable=False)
    repaired_question = Column(Text, nullable=True)
    repaired_answer = Column(Text, nullable=True)
    attempt_number = Column(Integer, nullable=False)
    validation_result_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
