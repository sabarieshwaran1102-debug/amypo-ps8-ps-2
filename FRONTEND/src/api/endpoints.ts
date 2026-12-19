import { get, post, patch, getBlob } from './client'
import type {
  DomainListResponse,
  GenerationRequest,
  GenerationResponse,
  GenerationQuestionType,
  HealthResponse,
  VerificationHealthResponse,
  ReviewListResponse,
  AssessmentRequest,
  AssessmentResponse,
  ExportRow,
  VerificationRequest,
  VerificationResponse,
  EvaluationRequest,
  EvaluationResponse,
  ConsistencyRequest,
  ConsistencyResponse,
  VerificationHistoryResponse,
  VerificationReview,
  VerificationReviewDecisionResponse,
  VerificationReviewHistoryEntry,
} from './types'

const BASE = '/api/v1'

// ── Health ────────────────────────────────────────────────────────────────────
export const fetchHealth = () => get<HealthResponse>(`${BASE}/health`)

export const fetchVerificationHealth = () =>
  get<VerificationHealthResponse>(`${BASE}/verification/health`)

// ── Domains ───────────────────────────────────────────────────────────────────
export const fetchDomains = () => get<DomainListResponse>(`${BASE}/domains`)

// ── Generate ──────────────────────────────────────────────────────────────────
// NOTE: `question_type` is a query parameter in apps/api/routes.py, not a body field.
export const generate = (req: GenerationRequest, questionType?: GenerationQuestionType) => {
  const qs = questionType ? `?question_type=${encodeURIComponent(questionType)}` : ''
  return post<GenerationResponse>(`${BASE}/generate${qs}`, {
    seed_question: req.seed_question,
    domain: req.domain,
    count: req.count,
    ...(req.target_difficulty !== undefined && req.target_difficulty !== null
      ? { target_difficulty: req.target_difficulty }
      : {}),
  })
}

// ── Reviews (PS8) ─────────────────────────────────────────────────────────────
export const fetchReviews = (status?: string) =>
  get<ReviewListResponse>(`${BASE}/reviews${status ? `?status=${encodeURIComponent(status)}` : ''}`)

export const updateReview = (id: string, status: 'pending' | 'approved' | 'rejected') =>
  patch<{ id: string; status: string }>(
    `${BASE}/reviews/${encodeURIComponent(id)}?status=${encodeURIComponent(status)}`,
  )

// ── Export (by backend run ID) ────────────────────────────────────────────────
export const fetchExportJSON = (runId: string) =>
  get<ExportRow[]>(`${BASE}/runs/${encodeURIComponent(runId)}/export/json`)

export const fetchExportCSVBlob = (runId: string) =>
  getBlob(`${BASE}/runs/${encodeURIComponent(runId)}/export/csv`)

// ── Assessment ────────────────────────────────────────────────────────────────
export const buildAssessment = (req: AssessmentRequest) =>
  post<AssessmentResponse>(`${BASE}/assessment`, req)

// ── Verification & Evaluation (PS2) ───────────────────────────────────────────
export const verifyAnswer = (req: VerificationRequest, signal?: AbortSignal) =>
  post<VerificationResponse>(`${BASE}/verify`, req, signal)

export const evaluateAnswer = (req: EvaluationRequest, signal?: AbortSignal) =>
  post<EvaluationResponse>(`${BASE}/evaluate`, req, signal)

export const checkConsistency = (req: ConsistencyRequest, signal?: AbortSignal) =>
  post<ConsistencyResponse>(`${BASE}/verification/consistency`, req, signal)

export const fetchVerificationHistory = (page = 1, pageSize = 20) =>
  get<VerificationHistoryResponse>(
    `${BASE}/verification/history?page=${page}&page_size=${pageSize}`,
  )

export const fetchVerificationById = (verificationId: string) =>
  get<VerificationResponse>(`${BASE}/verification/${encodeURIComponent(verificationId)}`)

// Lists pending claim reviews (registered before /verification/{verification_id}).
export const fetchVerificationReviews = () =>
  get<{ reviews: VerificationReview[] }>(`${BASE}/verification/reviews`)

export const reviewVerificationClaim = (
  claimId: string,
  decision: 'approved' | 'rejected' | 'corrected',
  notes?: string,
) =>
  patch<VerificationReviewDecisionResponse>(
    `${BASE}/verification/reviews/${encodeURIComponent(claimId)}`,
    { decision, notes: notes?.trim() ? notes.trim() : null },
  )

export const fetchVerificationReviewHistory = (claimId: string) =>
  get<{ history: VerificationReviewHistoryEntry[] }>(
    `${BASE}/verification/reviews/${encodeURIComponent(claimId)}/history`,
  )

// ── Repairs ───────────────────────────────────────────────────────────────────
export const saveRepair = (req: Record<string, unknown>) => post(`${BASE}/repairs`, req)
export const fetchRepairs = (candidateId: string) =>
  get<{ repairs: unknown[] }>(`${BASE}/repairs/${encodeURIComponent(candidateId)}`)

// ── Dashboard helper (composed from real endpoints only) ──────────────────────
export async function fetchDashboardStats() {
  const [health, reviews] = await Promise.all([fetchHealth(), fetchReviews('pending')])
  return { health, pending: reviews.reviews.length }
}
