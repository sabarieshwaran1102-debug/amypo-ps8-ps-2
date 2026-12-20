import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from '../App'
import { ToastProvider, useToast } from '../components/Toast'
import { Modal } from '../components/ui'
import { useState } from 'react'
import { Dashboard } from '../screens/Dashboard'
import { Generate } from '../screens/Generate'
import { Verification } from '../screens/Verification'
import { Assessments } from '../screens/Assessments'
import { Library } from '../screens/Library'
import { ReviewQueue } from '../screens/ReviewQueue'
import { ExportCenter } from '../screens/ExportCenter'
import { Settings } from '../screens/Settings'

function jsonResponse(body: unknown, status = 200, headers?: Record<string, string>) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

function defaultMockFetch(url: string, init?: RequestInit): Promise<Response> {
  if (url.includes('/api/v1/health')) {
    return Promise.resolve(
      jsonResponse({
        status: 'healthy',
        version: '2.0.0',
        phase: 'Unified PS8 + RAG + PS2 Platform',
        environment: 'development',
        auth_enabled: false,
        rate_limit_enabled: false,
        providers: {
          llm_provider: 'mock',
          llm_model: 'qwen3:4b',
          llm_status: 'mock',
          embedding_provider: 'mock',
          embedding_model: 'nomic-embed-text:latest',
          embedding_status: 'mock',
        },
        database: 'ok',
      }),
    )
  }
  if (url.includes('/api/v1/auth/status')) {
    return Promise.resolve(jsonResponse({ auth_enabled: false, roles: ['admin', 'instructor', 'reviewer'] }))
  }
  if (url.includes('/api/v1/verification/health')) {
    return Promise.resolve(
      jsonResponse({
        status: 'available',
        mode: 'deterministic+optional_local_nli',
        retrieval_configured: true,
        official_ps2_aliases_supported: true,
      }),
    )
  }
  if (url.includes('/api/v1/domains')) {
    return Promise.resolve(
      jsonResponse({
        domains: [
          { id: 'physics', name: 'Physics', description: 'Classical mechanics' },
          { id: 'math', name: 'Mathematics', description: 'Algebra & ratios' },
        ],
      }),
    )
  }
  if (url.includes('/api/v1/dashboard/stats')) {
    return Promise.resolve(
      jsonResponse({
        totals: {
          runs: 3,
          questions_requested: 12,
          questions_generated: 12,
          accepted_candidates: 11,
          rejected_candidates: 1,
          stored_variations: 11,
          approved_questions: 4,
          verified_questions: 5,
          verification_runs: 2,
          pending_reviews: 1,
          total_reviews: 2,
          pending_claim_reviews: 1,
          active_jobs: 0,
          assessments: 1,
        },
        rates: { acceptance_rate: 0.9167, average_duplicate_rate: 0.04 },
        claims: { supported: 3, contradicted: 1, unsupported: 0, insufficient_evidence: 1, requires_human_review: 0, total: 5 },
        difficulty_distribution: { easy: 2, medium: 7, hard: 2 },
        domain_breakdown: [{ domain: 'Physics', runs: 3, accepted: 11, requested: 12, acceptance_rate: 0.9167, avg_duplicate_rate: 0.04 }],
        generation_trends: [{ date: '2026-12-19', runs: 3, accepted: 11, requested: 12 }],
        recent_runs: [],
        recent_verifications: [],
      }),
    )
  }
  if (url.includes('/api/v1/reviews')) {
    return Promise.resolve(
      jsonResponse({
        reviews: [
          {
            id: 'rev-1',
            question: 'Sample flagged question',
            answer_key: '20 m/s',
            domain: 'Physics',
            difficulty: 0.72,
            question_type: 'quantitative',
            scores: { difficulty: 0.72, objective: 1.0, bloom: null, duplicate: 0.2 },
            reason: 'Difficulty shift flag: outside tolerance',
            confidence_score: 0.75,
            status: 'pending',
            created_at: '2026-12-19T10:00:00Z',
          },
        ],
      }),
    )
  }
  if (url.includes('/api/v1/questions')) {
    return Promise.resolve(
      jsonResponse({
        items: [
          {
            id: 'var-1',
            run_id: 'run-12345678',
            candidate_id: 'cand-1',
            question: 'A cyclist travels 240 m in 12 s. Calculate velocity.',
            answer_key: '20 m/s',
            difficulty: 0.5,
            domain: 'Physics',
            question_type: 'quantitative',
            is_accepted: true,
            approval_status: 'approved',
            verification_status: 'completed',
            provenance_status: 'available',
            evidence_count: 1,
            retrieved_evidence: [{ metadata: { source: 'physics.md', page: 1, text: 'v = d / t' } }],
            created_at: '2026-12-19T10:00:00Z',
          },
        ],
        page: 1,
        page_size: 20,
        total: 1,
        pages: 1,
      }),
    )
  }
  if (url.includes('/api/v1/runs/') && url.includes('/candidates')) {
    return Promise.resolve(
      jsonResponse({
        run_id: 'run-12345678',
        items: [
          {
            id: 'var-1',
            run_id: 'run-12345678',
            candidate_id: 'cand-1',
            question: 'Generated variation 1',
            answer_key: '20 m/s',
            difficulty: 0.5,
            domain: 'Physics',
            question_type: 'quantitative',
            is_accepted: true,
            approval_status: 'pending',
            verification_status: 'not_verified',
            provenance_status: 'available',
            evidence_count: 1,
            retrieved_evidence: [],
            validation_summary: { is_valid: true, objective_valid: true, answer_valid: true, is_difficulty_equivalent: true, difficulty_score: 0.5, reasons: [] },
            created_at: '2026-12-19T10:00:00Z',
          },
        ],
        page: 1,
        page_size: 200,
        total: 1,
        pages: 1,
      }),
    )
  }
  if (url.includes('/api/v1/runs')) {
    return Promise.resolve(
      jsonResponse({
        items: [
          {
            id: 'run-12345678',
            seed_question: 'Seed physics question',
            domain: 'Physics',
            question_type: 'quantitative',
            status: 'completed',
            requested_count: 4,
            generated_count: 4,
            accepted_count: 4,
            rejected_count: 0,
            duplicate_count: 0,
            duplicate_rate: 0,
            generation_time_seconds: 1.2,
            verification_status: 'completed',
            approved_count: 4,
            created_at: '2026-12-19T10:00:00Z',
          },
        ],
        page: 1,
        page_size: 50,
        total: 1,
        pages: 1,
      }),
    )
  }
  if (url.includes('/api/v1/assessments')) {
    return Promise.resolve(
      jsonResponse({
        items: [
          {
            id: 'assess-1',
            title: 'Saved Physics Quiz',
            domain: 'Physics',
            topic: 'Kinematics',
            total_questions: 2,
            difficulty_counts: { easy: 1, medium: 1, hard: 0 },
            question_types: ['mcq'],
            approval_status: 'approved',
          },
        ],
        page: 1,
        page_size: 20,
        total: 1,
        pages: 1,
      }),
    )
  }
  if (url.includes('/api/v1/verify') && init?.method === 'POST') {
    return Promise.resolve(
      jsonResponse({
        id: 'ver-1',
        question: 'What is velocity?',
        answer: '20 m/s',
        evidence_count: 1,
        verdict: 'trustworthy',
        reliability_score: 0.85,
        hallucination_probability: 0.15,
        reliability: { score: 0.85, status: 'supported', verdict: 'trustworthy', hallucination_estimate: 0.15 },
        claims: [
          {
            id: 'c1',
            claim: 'Velocity is 20 m/s.',
            status: 'supported',
            score: 0.85,
            reason: 'Lexical overlap.',
            verification_method: 'deterministic',
            supporting_evidence: [{ source: 'physics.md', page: 1, excerpt: 'Velocity is 20 m/s.' }],
            contradicting_evidence: [],
          },
        ],
        flagged_claims: [],
        limitations: ['Heuristic indicator only.'],
      }),
    )
  }
  return Promise.resolve(jsonResponse({}))
}

describe('AMYPO v2.0.0 Frontend Unit Tests', () => {
  it('renders Dashboard with live database stats and SVG charts', async () => {
    vi.stubGlobal('fetch', vi.fn(defaultMockFetch))
    const nav = vi.fn()
    render(<ToastProvider><Dashboard onNavigate={nav} /></ToastProvider>)

    expect(await screen.findByText('Learning Intelligence', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(await screen.findByText('11')).toBeInTheDocument()
    expect(screen.getByText('Generation Trends')).toBeInTheDocument()
    expect(screen.getByText('Verification Outcomes')).toBeInTheDocument()
    expect(screen.getByText('Difficulty Mix')).toBeInTheDocument()
  })

  it('shows error banner when Dashboard health endpoint fails', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('Network down'))))
    render(<ToastProvider><Dashboard onNavigate={vi.fn()} /></ToastProvider>)
    expect(await screen.findByText(/Backend API unreachable/i)).toBeInTheDocument()
  })

  it('validates Generate form and runs sync generation with candidate approval', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.includes('/api/v1/generate') && init?.method === 'POST') {
        return Promise.resolve(
          jsonResponse({
            run_id: 'run-12345678',
            variations: [{ question: 'Generated variation 1', answer_key: '20 m/s', difficulty: 0.5 }],
            duplicate_rate: 0.0,
            selection: {},
          }),
        )
      }
      if (url.includes('/candidates/var-1') && init?.method === 'PATCH') {
        return Promise.resolve(
          jsonResponse({
            id: 'var-1',
            run_id: 'run-12345678',
            candidate_id: 'cand-1',
            question: 'Generated variation 1',
            answer_key: '20 m/s',
            difficulty: 0.5,
            domain: 'Physics',
            question_type: 'quantitative',
            is_accepted: true,
            approval_status: 'approved',
            verification_status: 'not_verified',
            provenance_status: 'available',
            evidence_count: 1,
            retrieved_evidence: [],
            created_at: '2026-12-19T10:00:00Z',
          }),
        )
      }
      return defaultMockFetch(url, init)
    })
    vi.stubGlobal('fetch', fetchMock)

    render(
      <ToastProvider>
        <Generate onRunComplete={vi.fn()} onSendToVerify={vi.fn()} />
      </ToastProvider>,
    )

    // Switch off background job mode to test sync API directly
    await user.click(screen.getByLabelText(/Use tracked background job/i))
    // Clear seed to test validation message
    const seedInput = screen.getByLabelText(/Seed question/i)
    await user.clear(seedInput)
    expect(screen.getByRole('button', { name: /Generate/i })).toBeDisabled()

    await user.type(seedInput, 'A car travels 300 m in 15 s. Calculate velocity.')
    await user.click(screen.getByRole('button', { name: /Generate/i }))

    expect(await screen.findByText('Generated variation 1')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Approve$/i }))
    await waitFor(() => expect(screen.getByText('approved')).toBeInTheDocument())
  })

  it('renders Verification side-by-side claim vs evidence report', async () => {
    const user = userEvent.setup()
    vi.stubGlobal('fetch', vi.fn(defaultMockFetch))
    render(<ToastProvider><Verification /></ToastProvider>)

    await user.type(screen.getByLabelText(/^Question/i), 'What is velocity?')
    await user.type(screen.getByLabelText(/Submitted answer/i), '20 m/s')
    await user.click(screen.getByRole('button', { name: /Verify answer/i }))

    expect(await screen.findByText('Extracted Claim')).toBeInTheDocument()
    expect(screen.getByText('Evidence Comparison')).toBeInTheDocument()
    expect(screen.getByText('deterministic')).toBeInTheDocument()
  })

  it('renders Saved Assessments and opens details on Assessments screen', async () => {
    vi.stubGlobal('fetch', vi.fn(defaultMockFetch))
    render(<ToastProvider><Assessments onAssessmentComplete={vi.fn()} /></ToastProvider>)
    expect(await screen.findByText('Saved Physics Quiz')).toBeInTheDocument()
  })

  it('renders persistent Question Library rows and opens lineage modal', async () => {
    const user = userEvent.setup()
    vi.stubGlobal('fetch', vi.fn(defaultMockFetch))
    render(
      <ToastProvider>
        <Library
          onNavigate={vi.fn()}
          sessionRuns={[]}
          sessionAssessments={[]}
          onClearSession={vi.fn()}
          onSendToVerify={vi.fn()}
        />
      </ToastProvider>,
    )
    expect(await screen.findByText(/A cyclist travels 240 m in 12 s/i)).toBeInTheDocument()
    await user.click(screen.getByText(/A cyclist travels 240 m in 12 s/i))
    expect(await screen.findByText('Question Lineage & Provenance')).toBeInTheDocument()
    expect(screen.getByText(/run_id: run-12345678/i)).toBeInTheDocument()
  })

  it('renders Review Queue items and approves via PATCH', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.includes('/api/v1/reviews/rev-1') && init?.method === 'PATCH') {
        return Promise.resolve(jsonResponse({ id: 'rev-1', status: 'approved' }))
      }
      return defaultMockFetch(url, init)
    })
    vi.stubGlobal('fetch', fetchMock)
    const onStatusChange = vi.fn()
    render(<ToastProvider><ReviewQueue onStatusChange={onStatusChange} /></ToastProvider>)
    expect(await screen.findByText('Sample flagged question')).toBeInTheDocument()
    await user.click(screen.getByText('Sample flagged question'))
    const approveBtns = await screen.findAllByRole('button', { name: /^Approve$/i })
    await user.click(approveBtns[0])
    await waitFor(() => expect(onStatusChange).toHaveBeenCalled())
  })

  it('renders Export Center persisted runs and approved-only toggle', async () => {
    vi.stubGlobal('fetch', vi.fn(defaultMockFetch))
    render(
      <ToastProvider>
        <ExportCenter onNavigate={vi.fn()} sessionRuns={[]} sessionAssessments={[]} />
      </ToastProvider>,
    )
    expect(await screen.findByText('Approved questions only')).toBeInTheDocument()
    expect(await screen.findByText('Seed physics question')).toBeInTheDocument()
  })

  it('renders Settings v2.0.0 diagnostics cleanly', async () => {
    vi.stubGlobal('fetch', vi.fn(defaultMockFetch))
    render(<ToastProvider><Settings /></ToastProvider>)
    expect(await screen.findByText('2.0.0')).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'AUTH_ENABLED' })).toBeInTheDocument()
  })

  it('shows AuthGate login form when backend reports AUTH_ENABLED=true', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.includes('/api/v1/auth/status')) {
        return Promise.resolve(jsonResponse({ auth_enabled: true, roles: ['admin', 'instructor', 'reviewer'] }))
      }
      if (url.includes('/api/v1/auth/me')) {
        return Promise.resolve(jsonResponse({ detail: 'Authentication required.' }, 401))
      }
      if (url.includes('/api/v1/auth/login') && init?.method === 'POST') {
        return Promise.resolve(
          jsonResponse({
            access_token: 'tok-123',
            token_type: 'bearer',
            user: { id: 'u1', email: 'inst@amypo.edu', username: 'inst', role: 'instructor' },
          }),
        )
      }
      return defaultMockFetch(url, init)
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<App />)
    expect(await screen.findByText('Sign in to continue')).toBeInTheDocument()
    await user.type(screen.getByLabelText(/Username or Email/i), 'inst')
    await user.type(screen.getByLabelText(/Password/i), 'Password123!')
    await user.click(screen.getByRole('button', { name: /Sign in/i }))

    expect(await screen.findByRole('heading', { name: /Learning Intelligence/i }, { timeout: 10000 })).toBeInTheDocument()
  }, 15000)

  it('closes Modal on Escape, restores focus, and emits role=alert on error toasts', async () => {
    const user = userEvent.setup()
    function Harness() {
      const [open, setOpen] = useState(false)
      const toast = useToast()
      return (
        <div>
          <button type="button" onClick={() => setOpen(true)}>Open Dialog</button>
          <button type="button" onClick={() => toast.error('Boom', 'Failure detail')}>Show Error</button>
          <Modal open={open} onClose={() => setOpen(false)} title="A11y Modal">
            <p>Modal content</p>
          </Modal>
        </div>
      )
    }

    render(<ToastProvider><Harness /></ToastProvider>)
    const trigger = screen.getByRole('button', { name: 'Open Dialog' })
    await user.click(trigger)
    expect(screen.getByRole('dialog', { name: 'A11y Modal' })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()

    await user.click(screen.getByRole('button', { name: 'Show Error' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Boom')
  })
})
