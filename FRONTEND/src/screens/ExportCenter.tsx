import { useState } from 'react'
import { Database, Download, FileJson, FileSpreadsheet, Sparkles } from 'lucide-react'
import { fetchExportCSVBlob, fetchExportJSON } from '../api'
import type {
  Screen,
  SessionAssessmentRecord,
  SessionGenerationRun,
} from '../api'
import {
  DomainBadge,
  EmptyState,
  ErrorState,
  GlassCard,
  InfoCallout,
  PageHeader,
  Spinner,
  StatusPill,
  formatRelativeTime,
} from '../components/ui'
import { useToast } from '../components/Toast'
import {
  downloadBlob,
  downloadTextFile,
  escapeCsvCell,
  variationsToCsv,
} from '../store/sessionStore'

export function ExportCenter({
  onNavigate,
  sessionRuns,
  sessionAssessments,
}: {
  onNavigate: (s: Screen) => void
  sessionRuns: SessionGenerationRun[]
  sessionAssessments: SessionAssessmentRecord[]
}) {
  const toast = useToast()
  const [runId, setRunId] = useState('')
  const [loadingFmt, setLoadingFmt] = useState<'json' | 'csv' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleBackendExport = async (fmt: 'json' | 'csv') => {
    const trimmed = runId.trim()
    if (!trimmed) {
      setError('Enter a persisted backend generation run ID.')
      return
    }
    setError(null)
    setLoadingFmt(fmt)
    try {
      if (fmt === 'json') {
        const rows = await fetchExportJSON(trimmed)
        downloadTextFile(
          `run-${trimmed}.json`,
          JSON.stringify(rows, null, 2),
          'application/json',
        )
        toast.success('JSON exported', `${rows.length} variation(s) from run ${trimmed.slice(0, 8)}.`)
      } else {
        const blob = await fetchExportCSVBlob(trimmed)
        downloadBlob(`run-${trimmed}.csv`, blob)
        toast.success('CSV exported', `Downloaded run-${trimmed}.csv.`)
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Export request failed.'
      setError(msg)
      toast.error('Export failed', msg)
    } finally {
      setLoadingFmt(null)
    }
  }

  const exportSessionRun = (run: SessionGenerationRun, fmt: 'json' | 'csv') => {
    const rows = run.variations.map((v) => ({
      question: v.question,
      answer_key: v.answer_key,
      difficulty: v.difficulty,
      domain: run.domain,
      question_type: run.question_type,
    }))
    if (fmt === 'json') {
      downloadTextFile(
        `amypo-${run.domain.toLowerCase().replace(/\s+/g, '-')}-${run.id}.json`,
        JSON.stringify(rows, null, 2),
        'application/json',
      )
    } else {
      downloadTextFile(
        `amypo-${run.domain.toLowerCase().replace(/\s+/g, '-')}-${run.id}.csv`,
        variationsToCsv(rows),
        'text/csv',
      )
    }
    toast.info(`Downloaded ${fmt.toUpperCase()}`, `${rows.length} variation(s) exported.`)
  }

  const exportSessionAssessment = (record: SessionAssessmentRecord, fmt: 'json' | 'csv') => {
    const a = record.assessment
    if (fmt === 'json') {
      downloadTextFile(
        `amypo-assessment-${a.id.slice(0, 8)}.json`,
        JSON.stringify(a, null, 2),
        'application/json',
      )
    } else {
      const header = 'number,question_type,question,answer_key,difficulty,topic'
      const lines = a.questions.map((q) =>
        [
          q.number,
          escapeCsvCell(q.question_type),
          escapeCsvCell(q.question),
          escapeCsvCell(q.answer_key),
          q.difficulty,
          escapeCsvCell(q.topic ?? a.topic),
        ].join(','),
      )
      downloadTextFile(
        `amypo-assessment-${a.id.slice(0, 8)}.csv`,
        [header, ...lines].join('\n'),
        'text/csv',
      )
    }
    toast.info(`Downloaded ${fmt.toUpperCase()}`, `${a.total_questions} question(s) exported.`)
  }

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Export Center"
        description="Download accepted variation runs directly from the FastAPI export endpoints or export generated runs and assessments from this session."
      />

      {/* Direct backend run export */}
      <GlassCard className="p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#45D6E8]/24 bg-[#45D6E8]/10 text-[#45D6E8]">
            <Database className="h-4.5 w-4.5" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-[16px] font-semibold text-[#F3F6FC]">
              Export Persisted Backend Run
            </h2>
            <p className="mt-0.5 text-[12.5px] text-[#9AAAC0]">
              Calls <code className="text-[#45D6E8]/90">GET /api/v1/runs/{'{run_id}'}/export/json</code> or <code className="text-[#45D6E8]/90">.../csv</code>.
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            className="amypo-input flex-1 font-mono text-[13px]"
            placeholder="Paste persisted generation run UUID…"
            value={runId}
            onChange={(e) => {
              setRunId(e.target.value)
              if (error) setError(null)
            }}
            aria-label="Backend generation run ID"
          />
          <div className="flex gap-2">
            <button
              type="button"
              disabled={loadingFmt !== null}
              onClick={() => handleBackendExport('json')}
              className="btn-primary"
            >
              {loadingFmt === 'json' ? (
                <Spinner className="h-4 w-4" />
              ) : (
                <FileJson className="h-4 w-4" />
              )}
              JSON
            </button>
            <button
              type="button"
              disabled={loadingFmt !== null}
              onClick={() => handleBackendExport('csv')}
              className="btn-secondary"
            >
              {loadingFmt === 'csv' ? (
                <Spinner className="h-4 w-4" />
              ) : (
                <FileSpreadsheet className="h-4 w-4" />
              )}
              CSV
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-4">
            <ErrorState title="Backend export failed" message={error} />
          </div>
        )}
      </GlassCard>

      <InfoCallout tone="cyan" title="Schema & Endpoint Note">
        Exported records include <code>question</code>, <code>answer_key</code>, <code>difficulty</code>, <code>domain</code>, and <code>question_type</code>. Because <code>POST /api/v1/generate</code> does not return the database <code>run_id</code> and no list-runs endpoint exists, use the session export cards below for runs created in this browser.
      </InfoCallout>

      {/* Session runs */}
      <GlassCard className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
          <div>
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
              Session Generation Runs
            </h2>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Runs captured in this browser session ready for immediate JSON/CSV export.
            </p>
          </div>
          <StatusPill tone="neutral">{sessionRuns.length}</StatusPill>
        </div>

        {sessionRuns.length === 0 ? (
          <EmptyState
            icon={<Download className="h-5 w-5" />}
            title="No session runs available"
            description="Generate a set of variations to download them directly as JSON or CSV from this panel."
            action={
              <button
                type="button"
                onClick={() => onNavigate('generate')}
                className="btn-primary"
              >
                <Sparkles className="h-4 w-4" />
                Open Generate
              </button>
            }
          />
        ) : (
          <div className="divide-y divide-[#9AAAC0]/12">
            {sessionRuns.map((run) => (
              <div
                key={run.id}
                className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <DomainBadge domain={run.domain} />
                    <StatusPill tone="neutral">{run.question_type}</StatusPill>
                    <span className="font-mono text-[11px] text-[#6C7F99]">
                      {formatRelativeTime(run.created_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 truncate text-[13.5px] font-medium text-[#F3F6FC]">
                    {run.seed_question}
                  </p>
                  <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                    {run.variations.length} variation(s) · dup rate{' '}
                    {(run.duplicate_rate * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    type="button"
                    onClick={() => exportSessionRun(run, 'json')}
                    className="btn-secondary px-3 py-1.5 text-[12px]"
                  >
                    <FileJson className="h-3.5 w-3.5" /> JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => exportSessionRun(run, 'csv')}
                    className="btn-secondary px-3 py-1.5 text-[12px]"
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5" /> CSV
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </GlassCard>

      {/* Session assessments */}
      {sessionAssessments.length > 0 && (
        <GlassCard className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                Session Assessments
              </h2>
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                Assessments constructed in this browser session.
              </p>
            </div>
            <StatusPill tone="violet">{sessionAssessments.length}</StatusPill>
          </div>
          <div className="divide-y divide-[#9AAAC0]/12">
            {sessionAssessments.map((rec) => (
              <div
                key={rec.id}
                className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <DomainBadge domain={rec.assessment.domain} />
                    <span className="font-mono text-[11px] text-[#6C7F99]">
                      {formatRelativeTime(rec.created_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[13.5px] font-medium text-[#F3F6FC]">
                    {rec.assessment.topic}
                  </p>
                  <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                    {rec.assessment.total_questions} questions ·{' '}
                    {rec.assessment.question_types.join(', ')}
                  </p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    type="button"
                    onClick={() => exportSessionAssessment(rec, 'json')}
                    className="btn-secondary px-3 py-1.5 text-[12px]"
                  >
                    <FileJson className="h-3.5 w-3.5" /> JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => exportSessionAssessment(rec, 'csv')}
                    className="btn-secondary px-3 py-1.5 text-[12px]"
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5" /> CSV
                  </button>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      )}
    </div>
  )
}
