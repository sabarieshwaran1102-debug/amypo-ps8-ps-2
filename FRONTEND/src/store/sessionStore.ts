import type {
  AssessmentResponse,
  GenerationQuestionType,
  GenerationResponse,
  SessionAssessmentRecord,
  SessionGenerationRun,
} from '../api'

const RUNS_KEY = 'amypo_session_runs_v1'
const ASSESSMENTS_KEY = 'amypo_session_assessments_v1'
const MAX_RECORDS = 25

function safeRead<T>(key: string): T[] {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function safeWrite<T>(key: string, items: T[]) {
  try {
    localStorage.setItem(key, JSON.stringify(items.slice(0, MAX_RECORDS)))
  } catch {
    // Ignore storage quota errors gracefully
  }
}

export function loadSessionRuns(): SessionGenerationRun[] {
  return safeRead<SessionGenerationRun>(RUNS_KEY)
}

export function saveSessionRun(params: {
  seed_question: string
  domain: string
  requested_count: number
  target_difficulty: number
  question_type: GenerationQuestionType
  response: GenerationResponse
}): SessionGenerationRun {
  const record: SessionGenerationRun = {
    id: `session-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    created_at: new Date().toISOString(),
    seed_question: params.seed_question,
    domain: params.domain,
    requested_count: params.requested_count,
    target_difficulty: params.target_difficulty,
    question_type: params.question_type,
    duplicate_rate: params.response.duplicate_rate,
    selection: params.response.selection,
    variations: params.response.variations,
  }
  const existing = loadSessionRuns()
  safeWrite(RUNS_KEY, [record, ...existing])
  return record
}

export function clearSessionRuns() {
  try {
    localStorage.removeItem(RUNS_KEY)
  } catch {
    // Ignore
  }
}

export function loadSessionAssessments(): SessionAssessmentRecord[] {
  return safeRead<SessionAssessmentRecord>(ASSESSMENTS_KEY)
}

export function saveSessionAssessment(assessment: AssessmentResponse): SessionAssessmentRecord {
  const record: SessionAssessmentRecord = {
    id: assessment.id || `assess-${Date.now()}`,
    created_at: new Date().toISOString(),
    assessment,
  }
  const existing = loadSessionAssessments()
  safeWrite(ASSESSMENTS_KEY, [record, ...existing.filter((r) => r.id !== record.id)])
  return record
}

export function clearSessionAssessments() {
  try {
    localStorage.removeItem(ASSESSMENTS_KEY)
  } catch {
    // Ignore
  }
}

// ── File download helpers ────────────────────────────────────────────────────

export function downloadTextFile(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType })
  downloadBlob(filename, blob)
}

export function downloadBlob(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export function escapeCsvCell(value: unknown): string {
  const str = String(value ?? '')
  return `"${str.replace(/"/g, '""')}"`
}

export function variationsToCsv(
  rows: Array<{
    question: string
    answer_key: string
    difficulty: number
    domain?: string
    question_type?: string
  }>,
): string {
  const header = 'question,answer_key,difficulty,domain,question_type'
  const lines = rows.map((r) =>
    [
      escapeCsvCell(r.question),
      escapeCsvCell(r.answer_key),
      r.difficulty,
      escapeCsvCell(r.domain ?? ''),
      escapeCsvCell(r.question_type ?? 'quantitative'),
    ].join(','),
  )
  return [header, ...lines].join('\n')
}
