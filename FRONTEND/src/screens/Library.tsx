import { useCallback, useEffect, useState } from 'react'
import {
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { fetchLibraryQuestions, fetchRuns } from '../api'
import type {
  CandidateRecord,
  RunSummary,
  Screen,
  SessionAssessmentRecord,
  SessionGenerationRun,
} from '../api'
import {
  CopyButton,
  DomainBadge,
  EmptyState,
  ErrorState,
  GlassCard,
  InfoCallout,
  Modal,
  PageHeader,
  Skeleton,
  StatusPill,
  formatRelativeTime,
} from '../components/ui'

function diffTone(val: number): 'mint' | 'amber' | 'rose' {
  if (val < 0.36) return 'mint'
  if (val <= 0.65) return 'amber'
  return 'rose'
}

export function Library({
  onNavigate,
  sessionRuns,
  sessionAssessments,
  onClearSession,
  onSendToVerify,
}: {
  onNavigate: (s: Screen) => void
  sessionRuns: SessionGenerationRun[]
  sessionAssessments: SessionAssessmentRecord[]
  onClearSession: () => void
  onSendToVerify: (payload: { question: string; answer: string; domain: string }) => void
}) {
  const [view, setView] = useState<'questions' | 'runs'>('questions')
  const [query, setQuery] = useState('')
  const [domainFilter, setDomainFilter] = useState('')
  const [difficultyBand, setDifficultyBand] = useState<'' | 'easy' | 'medium' | 'hard'>('')
  const [verificationFilter, setVerificationFilter] = useState('')
  const [approvalFilter, setApprovalFilter] = useState('')
  const [includeRejected, setIncludeRejected] = useState(false)
  const [runFilter, setRunFilter] = useState('')
  const [sortBy, setSortBy] = useState('created_at')
  const [page, setPage] = useState(1)

  const [questions, setQuestions] = useState<CandidateRecord[]>([])
  const [qTotal, setQTotal] = useState(0)
  const [qPages, setQPages] = useState(1)
  const [runs, setRuns] = useState<RunSummary[]>([])
  const [rTotal, setRTotal] = useState(0)
  const [rPages, setRPages] = useState(1)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activeItem, setActiveItem] = useState<CandidateRecord | null>(null)

  const PAGE_SIZE = 20

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      if (view === 'questions') {
        const res = await fetchLibraryQuestions({
          page,
          pageSize: PAGE_SIZE,
          search: query || undefined,
          domain: domainFilter || undefined,
          difficultyBand: difficultyBand || undefined,
          verificationStatus: verificationFilter || undefined,
          approvalStatus: approvalFilter || undefined,
          includeRejected,
          runId: runFilter || undefined,
          sortBy,
          sortOrder: sortBy === 'difficulty' ? 'asc' : 'desc',
        })
        setQuestions(res.items)
        setQTotal(res.total)
        setQPages(Math.max(1, res.pages))
      } else {
        const res = await fetchRuns({
          page,
          pageSize: PAGE_SIZE,
          domain: domainFilter || undefined,
          search: query || undefined,
          verificationStatus: verificationFilter || undefined,
          sortBy,
          sortOrder: 'desc',
        })
        setRuns(res.items)
        setRTotal(res.total)
        setRPages(Math.max(1, res.pages))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load library.')
    } finally {
      setLoading(false)
    }
  }, [view, page, query, domainFilter, difficultyBand, verificationFilter, approvalFilter, includeRejected, runFilter, sortBy])

  useEffect(() => {
    loadData()
  }, [loadData])

  const hasSessionCache = sessionRuns.length > 0 || sessionAssessments.length > 0

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Question Library"
        description="Searchable database-backed repository of persisted generation runs, questions, verification statuses, approvals, and RAG source provenance."
        actions={
          <div className="flex flex-wrap gap-2">
            {hasSessionCache && (
              <button type="button" onClick={onClearSession} className="btn-secondary">
                <Trash2 className="h-3.5 w-3.5 text-[#EC7B87]" />
                Clear local cache
              </button>
            )}
            <button type="button" onClick={() => onNavigate('generate')} className="btn-primary">
              <Sparkles className="h-4 w-4" />
              Generate questions
            </button>
          </div>
        }
      />

      <InfoCallout tone="cyan" title="Database-Backed Persistence">
        Records below are loaded directly from SQLite via{' '}
        <code>/api/v1/questions</code> and <code>/api/v1/runs</code>, remaining intact across browser reloads and sessions.
      </InfoCallout>

      {error && <ErrorState title="Could not load library" message={error} onRetry={loadData} />}

      {/* View toggle + filters */}
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => { setView('questions'); setPage(1) }}
              className={`rounded-lg border px-3 py-1.5 text-[12px] font-medium ${
                view === 'questions'
                  ? 'border-[#45D6E8]/35 bg-[#45D6E8]/12 text-[#F3F6FC]'
                  : 'border-[#9AAAC0]/14 bg-[#172438]/40 text-[#9AAAC0]'
              }`}
            >
              Questions ({qTotal})
            </button>
            <button
              type="button"
              onClick={() => { setView('runs'); setPage(1) }}
              className={`rounded-lg border px-3 py-1.5 text-[12px] font-medium ${
                view === 'runs'
                  ? 'border-[#45D6E8]/35 bg-[#45D6E8]/12 text-[#F3F6FC]'
                  : 'border-[#9AAAC0]/14 bg-[#172438]/40 text-[#9AAAC0]'
              }`}
            >
              Generation Runs ({rTotal})
            </button>
            {runFilter && (
              <button
                type="button"
                onClick={() => { setRunFilter(''); setPage(1) }}
                className="rounded-lg border border-[#9B8CFF]/35 bg-[#9B8CFF]/12 px-2.5 py-1.5 text-[11.5px] text-[#D2CBFF]"
              >
                Run {runFilter.slice(0, 8)} ×
              </button>
            )}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 z-10 h-3.5 w-3.5 -translate-y-1/2 text-[#6C7F99]" />
            <input
              type="search"
              className="amypo-input py-1.5 pl-9 text-[12.5px]"
              value={query}
              onChange={(e) => { setQuery(e.target.value); setPage(1) }}
              placeholder={view === 'questions' ? 'Search questions, answers, topic…' : 'Search seed or run ID…'}
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            className="amypo-select w-44 py-1.5 text-[12px]"
            value={domainFilter}
            onChange={(e) => { setDomainFilter(e.target.value); setPage(1) }}
            aria-label="Filter by domain"
          >
            <option value="">All domains</option>
            {['Physics', 'Computer Science', 'Mathematics', 'Electrical Engineering', 'Chemistry'].map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>

          {view === 'questions' && (
            <>
              <select
                className="amypo-select w-36 py-1.5 text-[12px]"
                value={difficultyBand}
                onChange={(e) => { setDifficultyBand(e.target.value as '' | 'easy' | 'medium' | 'hard'); setPage(1) }}
                aria-label="Filter by difficulty"
              >
                <option value="">All difficulties</option>
                <option value="easy">Easy (&lt; 0.36)</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard (&gt; 0.65)</option>
              </select>
              <select
                className="amypo-select w-36 py-1.5 text-[12px]"
                value={approvalFilter}
                onChange={(e) => { setApprovalFilter(e.target.value); setPage(1) }}
                aria-label="Filter by approval status"
              >
                <option value="">All approvals</option>
                <option value="pending">Pending</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 text-[12px] text-[#9AAAC0]">
                <input
                  type="checkbox"
                  checked={includeRejected}
                  onChange={(e) => { setIncludeRejected(e.target.checked); setPage(1) }}
                  className="h-3.5 w-3.5 accent-[#EC7B87]"
                />
                Include rejected
              </label>
            </>
          )}

          <select
            className="amypo-select w-40 py-1.5 text-[12px]"
            value={verificationFilter}
            onChange={(e) => { setVerificationFilter(e.target.value); setPage(1) }}
            aria-label="Filter by verification status"
          >
            <option value="">All verification</option>
            <option value="completed">Verified</option>
            <option value="missing_evidence">Missing evidence</option>
            <option value="not_verified">Not verified</option>
          </select>

          <select
            className="amypo-select w-36 py-1.5 text-[12px]"
            value={sortBy}
            onChange={(e) => { setSortBy(e.target.value); setPage(1) }}
            aria-label="Sort results"
          >
            <option value="created_at">Newest first</option>
            <option value="difficulty">Difficulty</option>
            <option value="domain">Domain</option>
          </select>
        </div>
      </div>

      <GlassCard className="overflow-hidden">
        {loading ? (
          <div className="space-y-3 p-5">
            {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-14 w-full" />)}
          </div>
        ) : view === 'questions' ? (
          questions.length === 0 ? (
            <EmptyState
              icon={<BookOpen className="h-5 w-5" />}
              title="No matching questions found"
              description="Adjust filters or generate new variations to populate the database."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[12.5px]">
                <thead className="border-b border-[#9AAAC0]/14 bg-[#0B1220]/45 text-[11px] uppercase tracking-wider text-[#6C7F99]">
                  <tr>
                    <th className="px-4 py-3">Domain</th>
                    <th className="px-4 py-3">Question</th>
                    <th className="hidden px-4 py-3 lg:table-cell">Status</th>
                    <th className="hidden px-4 py-3 md:table-cell">Verification</th>
                    <th className="px-4 py-3 text-right">Difficulty</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#9AAAC0]/10">
                  {questions.map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => setActiveItem(row)}
                      className="cursor-pointer transition-colors hover:bg-white/[0.025]"
                    >
                      <td className="px-4 py-3 align-top">
                        <DomainBadge domain={row.domain ?? 'General'} />
                      </td>
                      <td className="max-w-lg px-4 py-3 align-top text-[#F3F6FC]">
                        <p className="line-clamp-2">{row.question}</p>
                        <p className="mt-1 font-mono text-[10.5px] text-[#6C7F99]">
                          Run {row.run_id.slice(0, 8)} · {row.question_type} · Ev: {row.evidence_count}
                        </p>
                      </td>
                      <td className="hidden px-4 py-3 align-top lg:table-cell">
                        <StatusPill tone={row.approval_status === 'approved' ? 'mint' : row.is_accepted ? 'neutral' : 'rose'}>
                          {row.is_accepted ? row.approval_status : 'rejected'}
                        </StatusPill>
                      </td>
                      <td className="hidden px-4 py-3 align-top md:table-cell">
                        <StatusPill tone={row.verification_status === 'completed' ? 'mint' : row.verification_status === 'missing_evidence' ? 'amber' : 'neutral'}>
                          {row.verification_status === 'not_verified' ? 'unverified' : row.verification_status}
                        </StatusPill>
                      </td>
                      <td className="px-4 py-3 text-right align-top">
                        <StatusPill tone={diffTone(row.difficulty)}>{row.difficulty.toFixed(2)}</StatusPill>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : runs.length === 0 ? (
          <EmptyState icon={<BookOpen className="h-5 w-5" />} title="No generation runs found" description="Create a generation run to view history." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12.5px]">
              <thead className="border-b border-[#9AAAC0]/14 bg-[#0B1220]/45 text-[11px] uppercase tracking-wider text-[#6C7F99]">
                <tr>
                  <th className="px-4 py-3">Domain</th>
                  <th className="px-4 py-3">Seed Question</th>
                  <th className="px-4 py-3">Accepted</th>
                  <th className="hidden px-4 py-3 md:table-cell">Dup Rate</th>
                  <th className="hidden px-4 py-3 lg:table-cell">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#9AAAC0]/10">
                {runs.map((run) => (
                  <tr
                    key={run.id}
                    onClick={() => { setRunFilter(run.id); setView('questions'); setPage(1) }}
                    className="cursor-pointer transition-colors hover:bg-white/[0.025]"
                  >
                    <td className="px-4 py-3 align-top"><DomainBadge domain={run.domain} /></td>
                    <td className="max-w-lg px-4 py-3 align-top text-[#F3F6FC]">
                      <p className="line-clamp-2">{run.seed_question}</p>
                      <p className="mt-1 font-mono text-[10.5px] text-[#6C7F99]">
                        {run.id.slice(0, 8)} · {run.question_type} · {run.status}
                      </p>
                    </td>
                    <td className="px-4 py-3 align-top font-mono tabular-nums text-[#54D6A0]">
                      {run.accepted_count}/{run.requested_count}
                    </td>
                    <td className="hidden px-4 py-3 align-top font-mono tabular-nums text-[#9AAAC0] md:table-cell">
                      {(run.duplicate_rate * 100).toFixed(1)}%
                    </td>
                    <td className="hidden px-4 py-3 align-top text-[#9AAAC0] lg:table-cell">
                      {formatRelativeTime(run.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {(view === 'questions' ? qPages : rPages) > 1 && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#9AAAC0]/14 px-4 py-3 text-[12px] text-[#9AAAC0]">
            <span className="tabular-nums">
              Page {page} of {view === 'questions' ? qPages : rPages} ({view === 'questions' ? qTotal : rTotal} total)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="btn-secondary px-2.5 py-1 text-[12px]"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={page >= (view === 'questions' ? qPages : rPages)}
                onClick={() => setPage((p) => p + 1)}
                className="btn-secondary px-2.5 py-1 text-[12px]"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </GlassCard>

      <Modal
        open={Boolean(activeItem)}
        onClose={() => setActiveItem(null)}
        title="Question Lineage & Provenance"
        subtitle={activeItem ? `Run ${activeItem.run_id.slice(0, 8)} · ${activeItem.domain ?? 'General'}` : undefined}
      >
        {activeItem && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <DomainBadge domain={activeItem.domain ?? 'General'} />
              <StatusPill tone="neutral">{activeItem.question_type}</StatusPill>
              <StatusPill tone={diffTone(activeItem.difficulty)}>
                Difficulty {activeItem.difficulty.toFixed(2)}
              </StatusPill>
              <StatusPill tone={activeItem.verification_status === 'completed' ? 'mint' : 'neutral'}>
                {activeItem.verification_status}
              </StatusPill>
            </div>

            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">Question</h3>
              <p className="mt-1.5 whitespace-pre-wrap text-[14px] leading-relaxed text-[#F3F6FC]">
                {activeItem.question}
              </p>
            </div>

            <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/65 p-3.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">Answer Key</h3>
              <p className="mt-1.5 whitespace-pre-wrap text-[13px] leading-relaxed text-[#D7E1EE]">
                {activeItem.answer_key}
              </p>
            </div>

            <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/45 p-3.5 text-[12px]">
              <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">Lineage</h3>
              <div className="grid grid-cols-1 gap-1.5 font-mono text-[11px] text-[#9AAAC0] sm:grid-cols-2">
                <span>run_id: {activeItem.run_id}</span>
                <span>candidate_id: {activeItem.candidate_id ?? '—'}</span>
                <span>provenance: {activeItem.provenance_status}</span>
                <span>verification_run_id: {activeItem.verification_run_id ?? '—'}</span>
              </div>
              {activeItem.seed_question && (
                <p className="mt-2 text-[11.5px] text-[#C9D6E8]">
                  <strong>Seed:</strong> {activeItem.seed_question}
                </p>
              )}
            </div>

            {activeItem.retrieved_evidence.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
                  Retrieved RAG Evidence ({activeItem.retrieved_evidence.length})
                </h3>
                {activeItem.retrieved_evidence.slice(0, 3).map((ev, i) => {
                  const meta = (ev.metadata ?? {}) as Record<string, unknown>
                  return (
                    <div key={i} className="rounded-lg border border-[#45D6E8]/18 bg-[#0B1220]/55 p-3 text-[12px]">
                      <p className="font-mono text-[10.5px] text-[#45D6E8]">
                        {String(meta.source ?? meta.source_path ?? 'unknown source')}
                        {meta.page ? ` · p.${String(meta.page)}` : ''}
                        {meta.section ? ` · ${String(meta.section)}` : ''}
                      </p>
                      <p className="mt-1 line-clamp-3 text-[#C9D6E8]">
                        {String(meta.text ?? ev.text ?? '')}
                      </p>
                    </div>
                  )
                })}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#9AAAC0]/14 pt-3">
              <CopyButton text={`${activeItem.question}\n\nAnswer:\n${activeItem.answer_key}`} label="Copy Q&A" />
              <button
                type="button"
                onClick={() => {
                  onSendToVerify({
                    question: activeItem.question,
                    answer: activeItem.answer_key,
                    domain: activeItem.domain ?? 'General',
                  })
                  setActiveItem(null)
                }}
                className="btn-secondary"
              >
                <ShieldCheck className="h-3.5 w-3.5 text-[#B4A8FF]" />
                Verify in PS2
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
