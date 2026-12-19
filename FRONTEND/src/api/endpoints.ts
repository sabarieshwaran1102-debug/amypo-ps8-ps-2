import { get, post, patch, getBlob } from './client'
import type {
  AuthStatusResponse,
  AuthTokenResponse,
  AuthUser,
  DomainListResponse,
  GenerationRequest,
  GenerationResponse,
  GenerationQuestionType,
  GenerationJob,
  RunListResponse,
  RunSummary,
  CandidateListResponse,
  CandidateRecord,
  RunVerifyResponse,
  DashboardStatsResponse,
  HealthResponse,
  VerificationHealthResponse,
  ReviewListResponse,
  AssessmentRequest,
  AssessmentResponse,
  AssessmentListResponse,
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

// ── Health & Auth ─────────────────────────────────────────────────────────────
export const fetchHealth = () => get<HealthResponse>(`${BASE}/health`)

export const fetchVerificationHealth = () =>
  get<VerificationHealthResponse>(`${BASE}/verification/health`)

export const fetchAuthStatus = () => get<AuthStatusResponse>(`${BASE}/auth/status`)
export const fetchAuthMe = () =>
  get<{ authenticated: boolean; auth_enabled: boolean; user: AuthUser | null }>(`${BASE}/auth/me`)
export const loginUser = (username_or_email: string, password: string) =>
  post<AuthTokenResponse>(`${BASE}/auth/login`, { username_or_email, password })
export const registerUser = (payload: {
  email: string
  username: string
  password: string
  role?: string
}) => post<AuthTokenResponse>(`${BASE}/auth/register`, payload)

// ── Domains ───────────────────────────────────────────────────────────────────
export const fetchDomains = () => get<DomainListResponse>(`${BASE}/domains`)

// ── Dashboard (100% database-driven) ──────────────────────────────────────────
export const fetchDashboardStats = () => get<DashboardStatsResponse>(`${BASE}/dashboard/stats`)

// ── Generate (PS8) ────────────────────────────────────────────────────────────
export const generate = (
  req: GenerationRequest,
  options?: {
    questionType?: GenerationQuestionType
    topic?: string
    subtopic?: string
    learningObjective?: string
    autoVerify?: boolean
    semanticConsistency?: boolean
    includeRunMetadata?: boolean
    signal?: AbortSignal
  },
) => {
  const params = new URLSearchParams()
  if (options?.questionType) params.set('question_type', options.questionType)
  if (options?.topic?.trim()) params.set('topic', options.topic.trim())
  if (options?.subtopic?.trim()) params.set('subtopic', options.subtopic.trim())
  if (options?.learningObjective?.trim()) {
    params.set('learning_objective', options.learningObjective.trim())
  }
  if (options?.autoVerify) params.set('auto_verify', 'true')
  if (options?.semanticConsistency) params.set('semantic_consistency', 'true')
  if (options?.includeRunMetadata ?? true) params.set('include_run_metadata', 'true')
  const qs = params.toString() ? `?${params.toString()}` : ''
  return post<GenerationResponse>(
    `${BASE}/generate${qs}`,
    {
      seed_question: req.seed_question,
      domain: req.domain,
      count: req.count,
      ...(req.target_difficulty !== undefined && req.target_difficulty !== null
        ? { target_difficulty: req.target_difficulty }
        : {}),
    },
    options?.signal,
  )
}

// ── Background Generation Jobs ────────────────────────────────────────────────
export const createGenerationJob = (payload: {
  seed_question: string
  domain: string
  count: number
  target_difficulty?: number | null
  question_type?: GenerationQuestionType
  topic?: string
  subtopic?: string
  learning_objective?: string
  auto_verify?: boolean
  semantic_consistency?: boolean
}) => post<GenerationJob>(`${BASE}/generation-jobs`, payload)

export const fetchGenerationJobs = (limit = 20) =>
  get<{ items: GenerationJob[] }>(`${BASE}/generation-jobs?limit=${limit}`)

export const fetchGenerationJob = (jobId: string, signal?: AbortSignal) =>
  get<GenerationJob>(`${BASE}/generation-jobs/${encodeURIComponent(jobId)}`, signal)

export const cancelGenerationJob = (jobId: string) =>
  post<GenerationJob>(`${BASE}/generation-jobs/${encodeURIComponent(jobId)}/cancel`, {})

// ── Persistent Runs & Candidates ──────────────────────────────────────────────
export const fetchRuns = (params?: {
  page?: number
  pageSize?: number
  domain?: string
  status?: string
  questionType?: string
  verificationStatus?: string
  search?: string
  sortBy?: string
  sortOrder?: 'asc' | 'desc'
}) => {
  const sp = new URLSearchParams()
  if (params?.page) sp.set('page', String(params.page))
  if (params?.pageSize) sp.set('page_size', String(params.pageSize))
  if (params?.domain) sp.set('domain', params.domain)
  if (params?.status) sp.set('status', params.status)
  if (params?.questionType) sp.set('question_type', params.questionType)
  if (params?.verificationStatus) sp.set('verification_status', params.verificationStatus)
  if (params?.search?.trim()) sp.set('search', params.search.trim())
  if (params?.sortBy) sp.set('sort_by', params.sortBy)
  if (params?.sortOrder) sp.set('sort_order', params.sortOrder)
  const qs = sp.toString() ? `?${sp.toString()}` : ''
  return get<RunListResponse>(`${BASE}/runs${qs}`)
}

export const fetchRunDetail = (runId: string) =>
  get<RunSummary>(`${BASE}/runs/${encodeURIComponent(runId)}`)

export const fetchRunCandidates = (
  runId: string,
  params?: {
    state?: 'all' | 'accepted' | 'rejected' | 'pending'
    approvalStatus?: string
    verificationStatus?: string
    search?: string
    sortBy?: string
    sortOrder?: 'asc' | 'desc'
    page?: number
    pageSize?: number
  },
) => {
  const sp = new URLSearchParams()
  if (params?.state) sp.set('state', params.state)
  if (params?.approvalStatus) sp.set('approval_status', params.approvalStatus)
  if (params?.verificationStatus) sp.set('verification_status', params.verificationStatus)
  if (params?.search?.trim()) sp.set('search', params.search.trim())
  if (params?.sortBy) sp.set('sort_by', params.sortBy)
  if (params?.sortOrder) sp.set('sort_order', params.sortOrder)
  if (params?.page) sp.set('page', String(params.page))
  if (params?.pageSize) sp.set('page_size', String(params.pageSize))
  const qs = sp.toString() ? `?${sp.toString()}` : ''
  return get<CandidateListResponse>(`${BASE}/runs/${encodeURIComponent(runId)}/candidates${qs}`)
}

export const updateCandidateApproval = (
  runId: string,
  candidateId: string,
  approval_status: 'pending' | 'approved' | 'rejected',
) =>
  patch<CandidateRecord>(
    `${BASE}/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(candidateId)}`,
    { approval_status },
  )

export const bulkApproveCandidates = (
  runId: string,
  payload?: { candidate_ids?: string[]; only_verified?: boolean },
) =>
  post<{ run_id: string; approved_count: number; matched_count: number }>(
    `${BASE}/runs/${encodeURIComponent(runId)}/candidates/bulk-approve`,
    payload ?? {},
  )

export const regenerateCandidate = (runId: string, candidateId: string) =>
  post<CandidateRecord>(
    `${BASE}/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(candidateId)}/regenerate`,
    {},
  )

export const verifyRunCandidates = (
  runId: string,
  payload?: {
    candidate_ids?: string[]
    only_accepted?: boolean
    semantic_consistency?: boolean
    force_rerun?: boolean
  },
) => post<RunVerifyResponse>(`${BASE}/runs/${encodeURIComponent(runId)}/verify`, payload ?? {})

export const fetchCandidateVerificationHistory = (runId: string, candidateId: string) =>
  get<{ run_id: string; candidate_id: string; history: Array<Record<string, unknown>> }>(
    `${BASE}/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(candidateId)}/verification-history`,
  )

// ── Persistent Question Library ───────────────────────────────────────────────
export const fetchLibraryQuestions = (params?: {
  page?: number
  pageSize?: number
  search?: string
  domain?: string
  topic?: string
  questionType?: string
  difficultyBand?: 'easy' | 'medium' | 'hard'
  verificationStatus?: string
  approvalStatus?: string
  includeRejected?: boolean
  runId?: string
  sortBy?: string
  sortOrder?: 'asc' | 'desc'
}) => {
  const sp = new URLSearchParams()
  if (params?.page) sp.set('page', String(params.page))
  if (params?.pageSize) sp.set('page_size', String(params.pageSize))
  if (params?.search?.trim()) sp.set('search', params.search.trim())
  if (params?.domain) sp.set('domain', params.domain)
  if (params?.topic?.trim()) sp.set('topic', params.topic.trim())
  if (params?.questionType) sp.set('question_type', params.questionType)
  if (params?.difficultyBand) sp.set('difficulty_band', params.difficultyBand)
  if (params?.verificationStatus) sp.set('verification_status', params.verificationStatus)
  if (params?.approvalStatus) sp.set('approval_status', params.approvalStatus)
  if (params?.includeRejected) sp.set('include_rejected', 'true')
  if (params?.runId) sp.set('run_id', params.runId)
  if (params?.sortBy) sp.set('sort_by', params.sortBy)
  if (params?.sortOrder) sp.set('sort_order', params.sortOrder)
  const qs = sp.toString() ? `?${sp.toString()}` : ''
  return get<CandidateListResponse>(`${BASE}/questions${qs}`)
}

// ── Reviews (PS8) ─────────────────────────────────────────────────────────────
export const fetchReviews = (status?: string) =>
  get<ReviewListResponse>(`${BASE}/reviews${status ? `?status=${encodeURIComponent(status)}` : ''}`)

export const updateReview = (id: string, status: 'pending' | 'approved' | 'rejected') =>
  patch<{ id: string; status: string }>(
    `${BASE}/reviews/${encodeURIComponent(id)}?status=${encodeURIComponent(status)}`,
  )

// ── Export (by persistent backend run ID) ─────────────────────────────────────
export const fetchExportJSON = (runId: string, approvedOnly = false) =>
  get<ExportRow[]>(
    `${BASE}/runs/${encodeURIComponent(runId)}/export/json${approvedOnly ? '?approved_only=true' : ''}`,
  )

export const fetchExportCSVBlob = (runId: string, approvedOnly = false) =>
  getBlob(
    `${BASE}/runs/${encodeURIComponent(runId)}/export/csv${approvedOnly ? '?approved_only=true' : ''}`,
  )

export const fetchExportLMS = (runId: string, approvedOnly = false) =>
  get<{
    format: string
    run_id: string
    approved_only: boolean
    item_count: number
    items: Array<Record<string, unknown>>
  }>(
    `${BASE}/runs/${encodeURIComponent(runId)}/export/lms${approvedOnly ? '?approved_only=true' : ''}`,
  )

// ── Assessments (persistent) ──────────────────────────────────────────────────
export const buildAssessment = (req: AssessmentRequest) =>
  post<AssessmentResponse>(`${BASE}/assessment`, req)

export const fetchAssessments = (page = 1, pageSize = 20, domain?: string) => {
  const sp = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  if (domain) sp.set('domain', domain)
  return get<AssessmentListResponse>(`${BASE}/assessments?${sp.toString()}`)
}

export const fetchAssessmentById = (assessmentId: string) =>
  get<AssessmentResponse>(`${BASE}/assessments/${encodeURIComponent(assessmentId)}`)

export const updateAssessment = (
  assessmentId: string,
  payload: { title?: string; approval_status?: string; question_order?: string[] },
) => patch<AssessmentResponse>(`${BASE}/assessments/${encodeURIComponent(assessmentId)}`, payload)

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
