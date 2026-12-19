import { get, post, patch, getBlob } from './client'
import type {
  DomainListResponse,
  GenerationRequest,
  GenerationResponse,
  HealthResponse,
  ReviewListResponse,
  AssessmentRequest,
  AssessmentResponse,
  ExportRow,
  VerificationResponse, EvaluationResponse, VerificationHistoryResponse, VerificationReview,
} from './types'

const BASE = '/api/v1'

// ── Health ────────────────────────────────────────────────────────────────────
export const fetchHealth = () => get<HealthResponse>(`${BASE}/health`)

// ── Domains ───────────────────────────────────────────────────────────────────
export const fetchDomains = () => get<DomainListResponse>(`${BASE}/domains`)

// ── Generate ──────────────────────────────────────────────────────────────────
export const generate = (req: GenerationRequest) =>
  post<GenerationResponse>(`${BASE}/generate`, req)

// ── Reviews ───────────────────────────────────────────────────────────────────
export const fetchReviews = (status?: string) =>
  get<ReviewListResponse>(`${BASE}/reviews${status ? `?status=${status}` : ''}`)

export const updateReview = (id: string, status: 'pending' | 'approved' | 'rejected') =>
  patch<{ id: string; status: string }>(`${BASE}/reviews/${id}?status=${status}`)

// ── Export ────────────────────────────────────────────────────────────────────
export const fetchExportJSON = (runId: string) =>
  get<ExportRow[]>(`${BASE}/runs/${runId}/export/json`)

export const fetchExportCSVBlob = (runId: string) =>
  getBlob(`${BASE}/runs/${runId}/export/csv`)

// ── Assessment ────────────────────────────────────────────────────────────────
export const buildAssessment = (req: AssessmentRequest) =>
  post<AssessmentResponse>(`${BASE}/assessment`, req)

export const verifyAnswer = (req: { question: string; answer: string; domain?: string; evidence?: unknown[] }) =>
  post<VerificationResponse>(`${BASE}/verify`, req)

export const evaluateAnswer = (req: Record<string, unknown>) =>
  post<EvaluationResponse>(`${BASE}/evaluate`, req)

export const fetchVerificationHistory = (page = 1, pageSize = 20) =>
  get<VerificationHistoryResponse>(`${BASE}/verification/history?page=${page}&page_size=${pageSize}`)

export const fetchVerificationReviews = () => get<{ reviews: VerificationReview[] }>(`${BASE}/verification/reviews`)

export const reviewVerificationClaim = (id: string, decision: 'approved' | 'rejected' | 'corrected', notes?: string) =>
  patch(`${BASE}/verification/reviews/${id}`, { decision, notes })

export const saveRepair = (req: Record<string, unknown>) => post(`${BASE}/repairs`, req)
export const fetchRepairs = (candidateId: string) => get<{ repairs: unknown[] }>(`${BASE}/repairs/${candidateId}`)

// ── Dashboard stats (derived from DB via health + a small extras call) ────────
// The backend exposes no dedicated stats endpoint, so we derive from what's
// available.  We re-use the reviews endpoint for pending count.
export async function fetchDashboardStats() {
  const [health, reviews] = await Promise.all([
    fetchHealth(),
    fetchReviews('pending'),
  ])
  const pending = reviews.reviews.length
  return { health, pending }
}
