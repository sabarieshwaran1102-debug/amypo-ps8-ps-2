// ─── API contract types (mirror packages/schemas/models.py & apps/api/routes.py) ──

export type Screen =
  | 'dashboard'
  | 'generate'
  | 'assessments'
  | 'review'
  | 'verification'
  | 'library'
  | 'export'
  | 'settings'

export interface DomainInfo {
  id: string
  name: string
  description: string
}

export interface DomainListResponse {
  domains: DomainInfo[]
}

// ── Auth (optional env-gated backend auth) ────────────────────────────────────

export interface AuthUser {
  id: string
  email: string
  username: string
  role: 'admin' | 'instructor' | 'reviewer' | string
}

export interface AuthStatusResponse {
  auth_enabled: boolean
  roles: string[]
}

export interface AuthTokenResponse {
  access_token: string
  token_type: string
  user: AuthUser
}

// ── Generation ───────────────────────────────────────────────────────────────

export type GenerationQuestionType =
  | 'quantitative'
  | 'mcq'
  | 'fill_blank'
  | 'coding'
  | 'descriptive'

export interface GenerationRequest {
  seed_question: string
  domain: string
  count: number
  target_difficulty?: number | null
}

export interface VariationOutput {
  question: string
  answer_key: string
  difficulty: number
}

export interface GenerationResponse {
  variations: VariationOutput[]
  duplicate_rate: number
  selection?: Record<string, unknown>
  run_id?: string
  status?: string
  question_type?: string
  accepted_count?: number
  rejected_count?: number
  verification_status?: string
  verification_summary?: {
    run_id?: string
    verified_count?: number
    counts?: Record<string, number>
  } | null
  created_at?: string | null
}

// ── Persistent Runs, Candidates & Jobs ───────────────────────────────────────

export interface RunSummary {
  id: string
  seed_question: string
  domain: string
  topic?: string | null
  subtopic?: string | null
  learning_objective?: string | null
  question_type: string
  target_difficulty?: number | null
  status: string
  requested_count: number
  generated_count: number
  accepted_count: number
  rejected_count: number
  duplicate_count: number
  duplicate_rate: number
  generation_time_seconds: number
  verification_status: string
  error_detail?: string | null
  approved_count?: number
  pending_count?: number
  verified_count?: number
  stored_rejected_count?: number
  job_id?: string | null
  created_at: string | null
}

export interface RunListResponse {
  items: RunSummary[]
  page: number
  page_size: number
  total: number
  pages: number
}

export interface CandidateValidationSummary {
  is_valid: boolean
  objective_valid: boolean
  answer_valid: boolean
  is_difficulty_equivalent: boolean
  difficulty_score: number | null
  blooms_level?: string | null
  reasons: string[]
}

export interface CandidateVerificationSummary {
  verification_run_id: string
  reliability_score: number
  reliability_status: string
  claim_counts: Record<string, number>
  created_at?: string | null
}

export interface CandidateRecord {
  id: string
  run_id: string
  candidate_id: string | null
  question: string
  answer_key: string
  difficulty: number
  domain: string | null
  topic?: string | null
  question_type: string
  seed_question?: string | null
  learning_objective?: string | null
  is_accepted: boolean
  approval_status: 'pending' | 'approved' | 'rejected' | string
  verification_status: string
  verification_run_id?: string | null
  duplicate_score?: number | null
  validation_summary?: CandidateValidationSummary | null
  rejection_reasons?: string[]
  provenance_status: string
  retrieval_error?: string | null
  evidence_count: number
  retrieved_evidence: Array<Record<string, unknown>>
  verification_summary?: CandidateVerificationSummary | null
  created_at: string | null
}

export interface CandidateListResponse {
  run_id?: string
  items: CandidateRecord[]
  page: number
  page_size: number
  total: number
  pages: number
}

export interface GenerationJob {
  id: string
  run_id: string | null
  domain: string
  topic?: string | null
  subtopic?: string | null
  learning_objective?: string | null
  seed_question: string
  question_type: string
  requested_count: number
  target_difficulty?: number | null
  auto_verify: boolean
  semantic_consistency: boolean
  status: 'QUEUED' | 'RUNNING' | 'VALIDATING' | 'VERIFYING' | 'COMPLETED' | 'PARTIAL' | 'FAILED' | 'CANCELLED' | string
  progress_pct: number
  stage_message?: string | null
  generated_count: number
  accepted_count: number
  rejected_count: number
  verified_count: number
  cancel_requested: boolean
  error_detail?: string | null
  result_summary?: Record<string, unknown> | null
  created_at: string | null
  updated_at: string | null
  started_at?: string | null
  completed_at?: string | null
}

export interface RunVerifyResponse {
  run_id: string
  verified_count: number
  counts: Record<string, number>
  results: Array<{
    candidate_id: string
    status: string
    verification_run_id?: string | null
    evidence_count: number
    reliability_score?: number | null
    verdict?: string | null
    error?: string | null
    skipped?: boolean
  }>
}

// ── Dashboard Stats ──────────────────────────────────────────────────────────

export interface DashboardStatsResponse {
  totals: {
    runs: number
    questions_requested: number
    questions_generated: number
    accepted_candidates: number
    rejected_candidates: number
    stored_variations: number
    approved_questions: number
    verified_questions: number
    verification_runs: number
    pending_reviews: number
    total_reviews: number
    pending_claim_reviews: number
    active_jobs: number
    assessments: number
  }
  rates: {
    acceptance_rate: number
    average_duplicate_rate: number
  }
  claims: {
    supported: number
    contradicted: number
    unsupported: number
    insufficient_evidence: number
    requires_human_review: number
    total: number
  }
  difficulty_distribution: {
    easy: number
    medium: number
    hard: number
  }
  domain_breakdown: Array<{
    domain: string
    runs: number
    accepted: number
    requested: number
    acceptance_rate: number
    avg_duplicate_rate: number
  }>
  generation_trends: Array<{
    date: string
    runs: number
    accepted: number
    requested: number
  }>
  recent_runs: RunSummary[]
  recent_verifications: Array<{
    id: string
    question: string
    domain: string | null
    reliability_score: number
    reliability_status: string
    created_at: string | null
  }>
  providers?: {
    llm_provider: string
    llm_model: string
    embedding_provider: string
    embedding_model: string
  }
}

// ── Health ───────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: string
  version: string
  phase: string
  environment?: string
  auth_enabled?: boolean
  rate_limit_enabled?: boolean
  providers: {
    llm_provider: string
    llm_model: string
    llm_status: 'available' | 'unavailable' | 'mock'
    embedding_provider: string
    embedding_model: string
    embedding_status: 'available' | 'unavailable' | 'mock'
  }
  database: 'ok' | 'error'
}

export interface VerificationHealthResponse {
  status: string
  mode: string
  retrieval_configured: boolean
  official_ps2_aliases_supported?: boolean
}

// ── Review queue (PS8) ───────────────────────────────────────────────────────

export interface ReviewScores {
  difficulty: number | null
  objective: number | null
  bloom: number | null
  duplicate: number | null
}

export interface ReviewItem {
  id: string
  question: string
  answer_key: string
  domain: string | null
  difficulty: number
  question_type: string | null
  scores: ReviewScores
  reason: string
  confidence_score: number
  status: 'pending' | 'approved' | 'rejected'
  created_at: string | null
}

export interface ReviewListResponse {
  reviews: ReviewItem[]
}

// ── Assessment ────────────────────────────────────────────────────────────────

export type AssessmentQuestionType = 'mcq' | 'fill_blank' | 'coding' | 'descriptive'

export interface AssessmentRequest {
  title?: string
  domain: string
  topic?: string
  total_questions?: number
  difficulty_distribution?: { easy: number; medium: number; hard: number }
  question_types?: string[]
  learning_objective?: string | null
  bloom_level?: string
  source_variation_ids?: string[]
}

export interface AssessmentQuestion {
  id?: string
  number?: number
  position?: number
  source_run_id?: string | null
  source_candidate_id?: string | null
  source_variation_id?: string | null
  question_type: string
  type?: string
  question: string
  answer_key: string
  difficulty: number
  topic?: string
  domain?: string
  learning_objective?: string | null
  options?: string | string[] | null
  explanation?: string | null
  acceptable_answers?: string | string[] | null
  rubric?: string | Array<Record<string, unknown>> | null
  verification_status?: string
  approval_status?: string
  total_marks?: number
  word_limit?: number
  [key: string]: unknown
}

export interface AssessmentResponse {
  id: string
  title?: string
  domain: string
  topic: string
  learning_objective?: string | null
  bloom_level?: string
  total_questions: number
  difficulty_counts: { easy: number; medium: number; hard: number }
  difficulty_distribution?: Record<string, number>
  question_types: string[]
  verification_status?: string
  approval_status?: string
  duplicate_warnings?: number
  questions?: AssessmentQuestion[]
  created_at?: string | null
  updated_at?: string | null
}

export interface AssessmentListResponse {
  items: AssessmentResponse[]
  page: number
  page_size: number
  total: number
  pages: number
}

// ── Export ────────────────────────────────────────────────────────────────────

export interface ExportRow {
  question: string
  answer_key: string
  difficulty: number
  domain: string
  topic?: string
  question_type: string
  learning_objective?: string
  run_id?: string
  candidate_id?: string
  verification_status?: string
  approval_status?: string
  source_references?: string
}

// ── Verification & Evaluation (PS2) ───────────────────────────────────────────

export interface EvidenceInput {
  id?: string
  text: string
  metadata?: {
    source?: string
    page?: string | number
    section?: string
    chunk_id?: string
    title?: string
    [key: string]: unknown
  }
}

export interface VerificationRequest {
  question?: string
  answer?: string
  response_text?: string
  source_context?: string[]
  domain?: string
  evidence?: EvidenceInput[]
  samples?: string[]
  semantic_consistency?: boolean
  allow_deterministic_nli_fallback?: boolean
  top_k?: number
}

export interface EvaluationRequest {
  question: string
  answer: string
  reference_answer?: string
  evidence: EvidenceInput[]
  reference_evidence?: EvidenceInput[]
  domain?: string
}

export interface ConsistencyRequest {
  samples: string[]
  semantic?: boolean
  allow_deterministic_nli_fallback?: boolean
}

export interface VerificationClaimReview {
  status: 'pending' | 'approved' | 'rejected' | 'corrected' | string
  decision: string | null
  notes: string | null
  reviewed_at: string | null
}

export interface VerificationSourceStatus {
  valid: boolean
  status: string
  [key: string]: unknown
}

export interface VerificationCitationResult {
  valid?: boolean | null
  citations?: unknown[]
  missing?: unknown[]
  [key: string]: unknown
}

export interface VerificationSemanticOutcome {
  comparison_index: number
  source?: string | null
  page?: string | number | null
  section?: string | null
  label: string
  score: number | null
  provider?: string
  available?: boolean
  error?: string
}

export interface VerificationSemanticResult {
  claim: string
  label: string
  score: number | null
  samples_evaluated: number
  available_samples?: number
  aggregation?: string
  threshold?: number
  label_counts?: Record<string, number>
  outcomes?: VerificationSemanticOutcome[]
  limitations?: string[]
}

export interface VerificationClaimEvidence {
  source?: string | null
  title?: string | null
  page?: string | number | null
  section?: string | null
  chunk_id?: string | null
  excerpt?: string | null
  score?: number | null
  reason?: string | null
}

export interface VerificationClaim {
  id: string
  claim: string
  status: string
  score: number
  reason: string
  verification_method?: string
  verified_at?: string | null
  source_title?: string | null
  atomic?: Record<string, unknown>
  contradictions?: Array<Record<string, unknown>>
  supporting_evidence?: VerificationClaimEvidence[]
  contradicting_evidence?: VerificationClaimEvidence[]
  citation?: VerificationCitationResult
  source_status?: VerificationSourceStatus
  evidence?: VerificationClaimEvidence | null
  semantic_consistency?: VerificationSemanticResult
  review?: VerificationClaimReview
}

export interface ReliabilityComponents {
  support: number
  contradiction_free: number
  citation_validity: number
  independent_consistency: number
  uncertainty_free: number
  weighted_score: number
  weights?: Record<string, number>
  explanation?: string
}

export interface VerificationReliability {
  score: number
  status?: string
  confidence?: number
  hallucination_estimate?: number
  verdict?: string
  factual_consistency?: number
  contradiction_assessment?: number
  reason?: string
  components?: ReliabilityComponents
}

export interface VerificationResponse {
  id?: string
  question: string
  answer: string
  domain?: string | null
  claims: VerificationClaim[]
  flagged_claims?: VerificationClaim[]
  flagged_spans?: Array<{ text: string; reason: string; status: string }>
  evidence_count: number
  reliability: VerificationReliability
  reliability_score?: number
  hallucination_probability?: number
  verdict?: string
  score_calibration_note?: string
  verified_at?: string | null
  metrics?: Record<string, number | null> | null
  limitations?: string[]
  semantic_consistency?: {
    enabled: boolean
    samples_evaluated: number
    claim_results: Array<VerificationSemanticResult | undefined>
    limitations: string[]
  }
  created_at?: string | null
}

export interface EvaluationResponse {
  id?: string
  metrics: Record<string, number | null>
  report: VerificationResponse
  explanations?: Record<string, unknown>
  limitations?: string[]
  created_at?: string | null
}

export interface ConsistencyResponse {
  sample_count: number
  claim_agreement: number
  agreements: Array<{
    claim: string
    samples_present: number
    sample_count: number
    agreement: number
  }>
  disagreements: Array<{
    claim: string
    samples_present: number
    sample_count: number
    agreement: number
  }>
  limitations: string[]
  semantic_consistency?: {
    status: string
    sample_count: number
    invalid_sample_count?: number
    samples_evaluated: number
    aggregation?: { method: string; threshold: number }
    provider?: string
    label_counts?: Record<string, number>
    claim_results: VerificationSemanticResult[]
    limitations: string[]
  }
}

export interface VerificationHistoryResponse {
  items: VerificationResponse[]
  page: number
  page_size: number
  total: number
  pages: number
}

export interface VerificationReviewDecisionResponse {
  id: string
  status: string
  decision: string
  notes: string | null
  reviewed_at: string
}

export interface VerificationReviewHistoryEntry {
  id: string
  decision: string
  notes: string | null
  created_at: string
}

export interface VerificationReview {
  id: string
  run_id: string
  claim: string
  status: string
  score: number
  reason: string
}

// ── Session-local persisted records (legacy fallback only) ───────────────────

export interface SessionGenerationRun {
  id: string
  created_at: string
  seed_question: string
  domain: string
  requested_count: number
  target_difficulty: number
  question_type: GenerationQuestionType
  duplicate_rate: number
  selection?: Record<string, unknown>
  variations: VariationOutput[]
}

export interface SessionAssessmentRecord {
  id: string
  created_at: string
  assessment: AssessmentResponse
}
