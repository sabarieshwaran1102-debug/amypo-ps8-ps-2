import { useState } from 'react'
import { Database, Download, FileJson, FileSpreadsheet, Package, Sparkles } from 'lucide-react'
import {
  fetchExportCSVBlob,
  fetchExportJSON,
  fetchExportLMS,
  fetchRuns,
  useApi,
} from '../api'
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
  const runsApi = useApi(() => fetchRuns({ page: 1, pageSize: 50 }))
  const [runId, setRunId] = useState('')
  const [approvedOnly, setApprovedOnly] = useState(false)
  const [loadingFmt, setLoadingFmt] = useState<'json' | 'csv' | 'lms' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const persistedRuns = runsApi.data?.items ?? []

  const handleBackendExport = async (fmt: 'json' | 'csv' | 'lms', explicitRunId?: string) => {
    const trimmed = (explicitRunId ?? runId).trim()
    if (!trimmed) {
      setError('Select or enter a persisted backend generation run ID.')
      return
    }
    setError(null)
    setLoadingFmt(fmt)
    try {
      const suffix = approvedOnly ? '-approved' : ''
      if (fmt === 'json') {
        const rows = await fetchExportJSON(trimmed, approvedOnly)
        downloadTextFile(
          `run-${trimmed}${suffix}.json`,
          JSON.stringify(rows, null, 2),
          'application/json',
        )
        toast.success('JSON exported', `${rows.length} variation(s) exported from run ${trimmed.slice(0, 8)}.`)
      } else if (fmt === 'csv') {
        const blob = await fetchExportCSVBlob(trimmed, approvedOnly)
        downloadBlob(`run-${trimmed}${suffix}.csv`, blob)
        toast.success('CSV exported', `Downloaded run-${trimmed}${suffix}.csv.`)
      } else {
        const pkg = await fetchExportLMS(trimmed, approvedOnly)
        downloadTextFile(
          `run-${trimmed}${suffix}-lms.json`,
          JSON.stringify(pkg, null, 2),
          'application/json',
        )
        toast.success('LMS package exported', `${pkg.item_count} item(s) exported in ${pkg.format} format.`)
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
    const qs = a.questions ?? []
    if (fmt === 'json') {
      downloadTextFile(
        `amypo-assessment-${a.id.slice(0, 8)}.json`,
        JSON.stringify(a, null, 2),
        'application/json',
      )
    } else {
      const header = 'number,question_type,question,answer_key,difficulty,topic'
      const lines = qs.map((q) =>
        [
          q.number ?? q.position ?? 0,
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
        description="Export persisted backend generation runs in JSON, CSV, or LMS-compatible packages with full provenance, verification, and approval metadata."
      />

      {/* Direct backend run export */}
      <GlassCard className="p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#45D6E8]/24 bg-[#45D6E8]/10 text-[#45D6E8]">
              <Database className="h-4.5 w-4.5" />
            </span>
            <div className="min-w-0">
              <h2 className="text-[16px] font-semibold text-[#F3F6FC]">
                Export Persisted Backend Run
              </h2>
              <p className="mt-0.5 text-[12.5px] text-[#9AAAC0]">
                Calls <code className="text-[#45D6E8]/90">/api/v1/runs/{'{run_id}'}/export/json|csv|lms</code>.
              </p>
            </div>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#9AAAC0]/18 bg-[#0B1220]/50 px-3 py-1.5 text-[12px] text-[#D7E1EE]">
            <input
              type="checkbox"
              checked={approvedOnly}
              onChange={(e) => setApprovedOnly(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#54D6A0]"
            />
            Approved questions only
          </label>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          <select
            className="amypo-select text-[12.5px]"
            value={runId}
            onChange={(e) => {
              setRunId(e.target.value)
              if (error) setError(null)
            }}
            aria-label="Choose persisted run"
          >
            <option value="">Select a persisted run…</option>
            {persistedRuns.map((r) => (
              <option key={r.id} value={r.id}>
                {r.id.slice(0, 8)} · {r.domain} · {r.accepted_count}/{r.requested_count} ({r.question_type})
              </option>
            ))}
          </select>

          <input
            type="text"
            className="amypo-input font-mono text-[13px]"
            placeholder="Or paste persisted run UUID…"
            value={runId}
            onChange={(e) => {
              setRunId(e.target.value)
              if (error) setError(null)
            }}
            aria-label="Backend generation run ID"
          />
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={loadingFmt !== null}
            onClick={() => handleBackendExport('json')}
            className="btn-primary"
          >
            {loadingFmt === 'json' ? <Spinner className="h-4 w-4" /> : <FileJson className="h-4 w-4" />}
            Export JSON
          </button>
          <button
            type="button"
            disabled={loadingFmt !== null}
            onClick={() => handleBackendExport('csv')}
            className="btn-secondary"
          >
            {loadingFmt === 'csv' ? <Spinner className="h-4 w-4" /> : <FileSpreadsheet className="h-4 w-4" />}
            Export CSV
          </button>
          <button
            type="button"
            disabled={loadingFmt !== null}
            onClick={() => handleBackendExport('lms')}
            className="btn-secondary"
          >
            {loadingFmt === 'lms' ? <Spinner className="h-4 w-4" /> : <Package className="h-4 w-4 text-[#9B8CFF]" />}
            Export LMS Package
          </button>
        </div>

        {error && (
          <div className="mt-4">
            <ErrorState title="Backend export failed" message={error} />
          </div>
        )}
      </GlassCard>

      <InfoCallout tone="cyan" title="Export Metadata">
        Backend exports include <code>question</code>, <code>answer_key</code>, <code>difficulty</code>, <code>domain</code>, <code>topic</code>, <code>question_type</code>, <code>learning_objective</code>, <code>run_id</code>, <code>candidate_id</code>, <code>verification_status</code>, <code>approval_status</code>, and <code>source_references</code>.
      </InfoCallout>

      {/* Persisted runs quick list */}
      <GlassCard className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
          <div>
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
              Recent Persisted Runs
            </h2>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Database-backed runs ready for direct export.
            </p>
          </div>
          <StatusPill tone="cyan">{persistedRuns.length}</StatusPill>
        </div>

        {persistedRuns.length === 0 ? (
          <EmptyState
            icon={<Download className="h-5 w-5" />}
            title="No persisted runs yet"
            description="Generate variations to create persisted runs with provenance and verification records."
            action={
              <button type="button" onClick={() => onNavigate('generate')} className="btn-primary">
                <Sparkles className="h-4 w-4" />
                Open Generate
              </button>
            }
          />
        ) : (
          <div className="divide-y divide-[#9AAAC0]/12">
            {persistedRuns.slice(0, 12).map((run) => (
              <div
                key={run.id}
                className="flex flex-col gap-3 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <DomainBadge domain={run.domain} />
                    <StatusPill tone="neutral">{run.question_type}</StatusPill>
                    <StatusPill tone={run.verification_status === 'completed' ? 'mint' : 'neutral'}>
                      {run.verification_status === 'not_verified' ? 'unverified' : run.verification_status}
                    </StatusPill>
                    <span className="font-mono text-[11px] text-[#6C7F99]">
                      {run.id.slice(0, 8)} · {formatRelativeTime(run.created_at)}
                    </span>
                  </div>
                  <p className="mt-1 truncate text-[13px] font-medium text-[#F3F6FC]">
                    {run.seed_question}
                  </p>
                  <p className="mt-0.5 text-[11.5px] text-[#9AAAC0]">
                    {run.accepted_count}/{run.requested_count} accepted · {run.approved_count ?? 0} approved · dup {(run.duplicate_rate * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="flex shrink-0 flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleBackendExport('json', run.id)}
                    className="btn-secondary px-2.5 py-1 text-[12px]"
                  >
                    JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => handleBackendExport('csv', run.id)}
                    className="btn-secondary px-2.5 py-1 text-[12px]"
                  >
                    CSV
                  </button>
                  <button
                    type="button"
                    onClick={() => handleBackendExport('lms', run.id)}
                    className="btn-secondary px-2.5 py-1 text-[12px]"
                  >
                    LMS
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </GlassCard>

      {/* Legacy session runs if present */}
      {sessionRuns.length > 0 && (
        <GlassCard className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Browser Session Cache</h2>
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">Local browser copies captured during this session.</p>
            </div>
            <StatusPill tone="neutral">{sessionRuns.length}</StatusPill>
          </div>
          <div className="divide-y divide-[#9AAAC0]/12">
            {sessionRuns.slice(0, 5).map((run) => (
              <div key={run.id} className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                <span className="truncate text-[12.5px] text-[#F3F6FC]">{run.seed_question}</span>
                <div className="flex gap-1.5">
                  <button type="button" onClick={() => exportSessionRun(run, 'json')} className="btn-secondary px-2.5 py-1 text-[11.5px]">JSON</button>
                  <button type="button" onClick={() => exportSessionRun(run, 'csv')} className="btn-secondary px-2.5 py-1 text-[11.5px]">CSV</button>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      )}

      {sessionAssessments.length > 0 && (
        <GlassCard className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Session Assessments</h2>
            <StatusPill tone="violet">{sessionAssessments.length}</StatusPill>
          </div>
          <div className="divide-y divide-[#9AAAC0]/12">
            {sessionAssessments.slice(0, 5).map((rec) => (
              <div key={rec.id} className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                <span className="truncate text-[12.5px] text-[#F3F6FC]">{rec.assessment.topic}</span>
                <div className="flex gap-1.5">
                  <button type="button" onClick={() => exportSessionAssessment(rec, 'json')} className="btn-secondary px-2.5 py-1 text-[11.5px]">JSON</button>
                  <button type="button" onClick={() => exportSessionAssessment(rec, 'csv')} className="btn-secondary px-2.5 py-1 text-[11.5px]">CSV</button>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      )}
    </div>
  )
}
