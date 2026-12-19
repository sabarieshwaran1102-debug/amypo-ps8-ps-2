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
}

// ── Health ───────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: string
  version: string
  phase: string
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
  domain: string
  topic?: string
  total_questions?: number
  difficulty_distribution?: { easy: number; medium: number; hard: number }
  question_types?: string[]
  learning_objective?: string | null
  bloom_level?: string
}

export interface AssessmentQuestion {
  number: number
  question_type: string
  question: string
  answer_key: string
  difficulty: number
  topic: string
  options?: string | string[]
  explanation?: string
  acceptable_answers?: string | string[]
  rubric?: string | Array<Record<string, unknown>>
  total_marks?: number
  word_limit?: number
  [key: string]: unknown
}

export interface AssessmentResponse {
  id: string
  domain: string
  topic: string
  total_questions: number
  difficulty_counts: { easy: number; medium: number; hard: number }
  question_types: string[]
  questions: AssessmentQuestion[]
}

// ── Export ────────────────────────────────────────────────────────────────────

export interface ExportRow {
  question: string
  answer_key: string
  difficulty: number
  domain: string
  question_type: string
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
  question: string
  answer: string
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
  page?: string | number | null
  section?: string | null
  chunk_id?: string | null
}

export interface VerificationClaim {
  id: string
  claim: string
  status: string
  score: number
  reason: string
  atomic?: Record<string, unknown>
  contradictions?: Array<Record<string, unknown>>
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
  evidence_count: number
  reliability: VerificationReliability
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

// ── Session-local persisted records (browser-only, clearly labeled) ──────────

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
