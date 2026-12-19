import { useMemo, useState } from 'react'
import { BookOpen, ChevronLeft, ChevronRight, Search, ShieldCheck, Sparkles, Trash2 } from 'lucide-react'
import { fetchReviews, useApi } from '../api'
import type {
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
  formatReviewReason,
} from '../components/ui'

type SourceFilter = 'all' | 'review' | 'session_gen' | 'session_assessment'

interface LibraryRow {
  id: string
  source: 'review' | 'session_gen' | 'session_assessment'
  sourceLabel: string
  domain: string
  questionType: string
  question: string
  answerKey: string
  difficulty: number
  meta?: string
}

function diffTone(val: number): 'mint' | 'amber' | 'rose' {
  if (val <= 0.4) return 'mint'
  if (val <= 0.7) return 'amber'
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
  const reviews = useApi(fetchReviews)

  const [source, setSource] = useState<SourceFilter>('all')
  const [domainFilter, setDomainFilter] = useState<string>('all')
  const [query, setQuery] = useState('')
  const [activeRow, setActiveRow] = useState<LibraryRow | null>(null)
  const [page, setPage] = useState(1)
  const PAGE_SIZE = 25

  const allRows = useMemo<LibraryRow[]>(() => {
    const out: LibraryRow[] = []

    for (const r of reviews.data?.reviews ?? []) {
      out.push({
        id: `rev-${r.id}`,
        source: 'review',
        sourceLabel: `Review (${r.status})`,
        domain: r.domain ?? 'General',
        questionType: r.question_type ?? 'quantitative',
        question: r.question,
        answerKey: r.answer_key,
        difficulty: r.difficulty,
        meta: formatReviewReason(r.reason),
      })
    }

    for (const run of sessionRuns) {
      run.variations.forEach((v, idx) => {
        out.push({
          id: `${run.id}-${idx}`,
          source: 'session_gen',
          sourceLabel: 'Session Run',
          domain: run.domain,
          questionType: run.question_type,
          question: v.question,
          answerKey: v.answer_key,
          difficulty: v.difficulty,
          meta: `Seed: ${run.seed_question}`,
        })
      })
    }

    for (const record of sessionAssessments) {
      for (const q of record.assessment.questions) {
        out.push({
          id: `${record.id}-${q.number}`,
          source: 'session_assessment',
          sourceLabel: 'Session Assessment',
          domain: record.assessment.domain,
          questionType: q.question_type,
          question: q.question,
          answerKey: String(q.answer_key),
          difficulty: q.difficulty,
          meta: `Topic: ${record.assessment.topic}`,
        })
      }
    }

    return out
  }, [reviews.data, sessionRuns, sessionAssessments])

  const domains = useMemo(
    () => Array.from(new Set(allRows.map((r) => r.domain))).sort(),
    [allRows],
  )

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return allRows.filter((row) => {
      if (source !== 'all' && row.source !== source) return false
      if (domainFilter !== 'all' && row.domain !== domainFilter) return false
      if (
        q &&
        !row.question.toLowerCase().includes(q) &&
        !row.domain.toLowerCase().includes(q) &&
        !row.answerKey.toLowerCase().includes(q)
      ) {
        return false
      }
      return true
    })
  }, [allRows, source, domainFilter, query])

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pagedRows = useMemo(
    () => filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [filtered, safePage],
  )

  const hasSessionData = sessionRuns.length > 0 || sessionAssessments.length > 0

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Question Library"
        description="Unified view of real backend review items and questions generated during this browser session."
        actions={
          <div className="flex flex-wrap gap-2">
            {hasSessionData && (
              <button
                type="button"
                onClick={onClearSession}
                className="btn-secondary"
              >
                <Trash2 className="h-3.5 w-3.5 text-[#EC7B87]" />
                Clear session data
              </button>
            )}
            <button
              type="button"
              onClick={() => onNavigate('generate')}
              className="btn-primary"
            >
              <Sparkles className="h-4 w-4" />
              Generate questions
            </button>
          </div>
        }
      />

      <InfoCallout tone="cyan" title="Source Scope">
        No dedicated <code>GET /api/v1/questions</code> endpoint exists in the backend. This library displays persisted records from <code>GET /api/v1/reviews</code> alongside questions generated in this browser session (stored in <code>localStorage</code>).
      </InfoCallout>

      {reviews.error && (
        <ErrorState
          title="Could not load backend review items"
          message={reviews.error}
          onRetry={reviews.reload}
        />
      )}

      {/* Filters */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['all', 'All sources'],
              ['review', 'Backend Reviews'],
              ['session_gen', 'Session Runs'],
              ['session_assessment', 'Session Assessments'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setSource(id)
                setPage(1)
              }}
              className={`rounded-lg border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                source === id
                  ? 'border-[#45D6E8]/35 bg-[#45D6E8]/12 text-[#F3F6FC]'
                  : 'border-[#9AAAC0]/14 bg-[#172438]/40 text-[#9AAAC0] hover:text-[#F3F6FC]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-2 sm:flex-row">
          <select
            className="amypo-select w-full py-1.5 text-[12.5px] sm:w-44"
            value={domainFilter}
            onChange={(e) => {
              setDomainFilter(e.target.value)
              setPage(1)
            }}
            aria-label="Filter by domain"
          >
            <option value="all">All domains</option>
            {domains.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 z-10 h-3.5 w-3.5 -translate-y-1/2 text-[#6C7F99]" />
            <input
              type="search"
              className="amypo-input py-1.5 pl-9 text-[12.5px]"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value)
                setPage(1)
              }}
              placeholder="Search questions or answers…"
            />
          </div>
        </div>
      </div>

      <GlassCard className="overflow-hidden">
        {reviews.loading && allRows.length === 0 ? (
          <div className="space-y-3 p-5">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-14 w-full" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={<BookOpen className="h-5 w-5" />}
            title="No questions in library yet"
            description="Generate question variations or build an assessment to populate your session library, or wait for flagged items in the backend review queue."
            action={
              <button
                type="button"
                onClick={() => onNavigate('generate')}
                className="btn-primary"
              >
                <Sparkles className="h-4 w-4" />
                Go to Generate
              </button>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12.5px]">
              <thead className="border-b border-[#9AAAC0]/14 bg-[#0B1220]/45 text-[11px] uppercase tracking-wider text-[#6C7F99]">
                <tr>
                  <th className="px-4 py-3">Domain</th>
                  <th className="px-4 py-3">Question</th>
                  <th className="hidden px-4 py-3 lg:table-cell">Type</th>
                  <th className="hidden px-4 py-3 md:table-cell">Source</th>
                  <th className="px-4 py-3 text-right">Difficulty</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#9AAAC0]/10">
                {pagedRows.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => setActiveRow(row)}
                    className="cursor-pointer transition-colors hover:bg-white/[0.025]"
                  >
                    <td className="px-4 py-3 align-top">
                      <DomainBadge domain={row.domain} />
                    </td>
                    <td className="max-w-lg px-4 py-3 align-top text-[#F3F6FC]">
                      <p className="line-clamp-2">{row.question}</p>
                    </td>
                    <td className="hidden px-4 py-3 align-top lg:table-cell">
                      <StatusPill tone="neutral">{row.questionType}</StatusPill>
                    </td>
                    <td className="hidden px-4 py-3 align-top md:table-cell">
                      <StatusPill
                        tone={
                          row.source === 'review'
                            ? 'amber'
                            : row.source === 'session_gen'
                              ? 'cyan'
                              : 'violet'
                        }
                      >
                        {row.sourceLabel}
                      </StatusPill>
                    </td>
                    <td className="px-4 py-3 text-right align-top">
                      <StatusPill tone={diffTone(row.difficulty)}>
                        {row.difficulty.toFixed(2)}
                      </StatusPill>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {filtered.length > PAGE_SIZE && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#9AAAC0]/14 px-4 py-3 text-[12px] text-[#9AAAC0]">
            <span className="tabular-nums">
              Showing {(safePage - 1) * PAGE_SIZE + 1}–
              {Math.min(safePage * PAGE_SIZE, filtered.length)} of {filtered.length}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="btn-secondary px-2.5 py-1 text-[12px]"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <span className="font-mono text-[11.5px] tabular-nums text-[#F3F6FC]">
                {safePage} / {totalPages}
              </span>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="btn-secondary px-2.5 py-1 text-[12px]"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </GlassCard>

      <Modal
        open={Boolean(activeRow)}
        onClose={() => setActiveRow(null)}
        title="Question Details"
        subtitle={activeRow ? `${activeRow.domain} · ${activeRow.sourceLabel}` : undefined}
      >
        {activeRow && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <DomainBadge domain={activeRow.domain} />
              <StatusPill tone="neutral">{activeRow.questionType}</StatusPill>
              <StatusPill tone={diffTone(activeRow.difficulty)}>
                Difficulty {activeRow.difficulty.toFixed(2)}
              </StatusPill>
            </div>

            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
                Question
              </h3>
              <p className="mt-1.5 whitespace-pre-wrap text-[14px] leading-relaxed text-[#F3F6FC]">
                {activeRow.question}
              </p>
            </div>

            <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/65 p-3.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
                Answer Key
              </h3>
              <p className="mt-1.5 whitespace-pre-wrap text-[13px] leading-relaxed text-[#D7E1EE]">
                {activeRow.answerKey}
              </p>
            </div>

            {activeRow.meta && (
              <p className="text-[12px] text-[#9AAAC0]">{activeRow.meta}</p>
            )}

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#9AAAC0]/14 pt-3">
              <CopyButton
                text={`${activeRow.question}\n\nAnswer:\n${activeRow.answerKey}`}
                label="Copy Q&A"
              />
              <button
                type="button"
                onClick={() => {
                  onSendToVerify({
                    question: activeRow.question,
                    answer: activeRow.answerKey,
                    domain: activeRow.domain,
                  })
                  setActiveRow(null)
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
