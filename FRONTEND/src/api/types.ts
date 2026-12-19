// ─── API contract types (mirror packages/schemas/models.py) ──────────────────

export interface DomainInfo {
  id: string
  name: string
  description: string
}

export interface DomainListResponse {
  domains: DomainInfo[]
}

// ── Generation ───────────────────────────────────────────────────────────────

export interface GenerationRequest {
  seed_question: string
  domain: string
  count: number
  target_difficulty?: number | null
  question_type?: string
}

export interface VariationOutput {
  question: string
  answer_key: string
  difficulty: number
}

export interface GenerationResponse {
  variations: VariationOutput[]
  duplicate_rate: number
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

// ── Review queue ─────────────────────────────────────────────────────────────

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

// ── Generation run / DB ───────────────────────────────────────────────────────

export interface GenerationRunDB {
  id: string
  seed_question: string
  domain: string
  requested_count: number
  accepted_count: number
  duplicate_count: number
  duplicate_rate: number
  generation_time_seconds: number
  created_at: string
}

// ── Assessment ────────────────────────────────────────────────────────────────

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

export interface VerificationClaim { id: string; claim: string; status: string; score: number; reason: string; evidence: unknown; review?: unknown }
export interface VerificationResponse { id?: string; question: string; answer: string; claims: VerificationClaim[]; flagged_claims?: VerificationClaim[]; reliability: { score: number; confidence: number; hallucination_estimate: number; verdict: string }; evidence_count: number }
export interface EvaluationResponse { id?: string; metrics: Record<string, number | null>; report: VerificationResponse; explanations?: Record<string, unknown> }
export interface VerificationHistoryResponse { items: VerificationResponse[]; page: number; page_size: number; total: number; pages: number }
export interface VerificationReview { id: string; run_id: string; claim: string; status: string; score: number; reason: string }
