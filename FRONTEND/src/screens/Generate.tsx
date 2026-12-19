import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Square,
  X,
} from 'lucide-react'
import {
  bulkApproveCandidates,
  cancelGenerationJob,
  createGenerationJob,
  fetchDomains,
  fetchGenerationJob,
  fetchRunCandidates,
  generate,
  regenerateCandidate,
  updateCandidateApproval,
  useApi,
  verifyRunCandidates,
} from '../api'
import type {
  CandidateRecord,
  GenerationJob,
  GenerationQuestionType,
  GenerationResponse,
} from '../api'
import {
  CopyButton,
  DomainBadge,
  EmptyState,
  ErrorState,
  GlassCard,
  InfoCallout,
  PageHeader,
  Skeleton,
  Spinner,
  StatusPill,
} from '../components/ui'
import { useToast } from '../components/Toast'
import { downloadTextFile, variationsToCsv } from '../store/sessionStore'

const QUESTION_TYPES: { id: GenerationQuestionType; label: string; hint: string }[] = [
  { id: 'quantitative', label: 'Quantitative', hint: 'Numeric problems' },
  { id: 'mcq', label: 'MCQ', hint: 'Multiple choice' },
  { id: 'fill_blank', label: 'Fill Blank', hint: 'Short recall' },
  { id: 'coding', label: 'Coding', hint: 'Programming tasks' },
  { id: 'descriptive', label: 'Descriptive', hint: 'Open written' },
]

function difficultyLabel(value: number): { label: string; tone: 'mint' | 'amber' | 'rose' } {
  if (value < 0.36) return { label: 'Easy', tone: 'mint' }
  if (value <= 0.65) return { label: 'Medium', tone: 'amber' }
  return { label: 'Hard', tone: 'rose' }
}

const TERMINAL_JOB_STATES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])

export function Generate({
  onRunComplete,
  onSendToVerify,
}: {
  onRunComplete: (params: {
    seed_question: string
    domain: string
    requested_count: number
    target_difficulty: number
    question_type: GenerationQuestionType
    response: GenerationResponse
  }) => void
  onSendToVerify: (payload: { question: string; answer: string; domain: string }) => void
}) {
  const toast = useToast()
  const { data: domainsData, loading: domainsLoading } = useApi(fetchDomains)
  const domains = domainsData?.domains ?? []

  const [seed, setSeed] = useState(
    'A car travels 300 m in 15 seconds at constant speed. Calculate its velocity.',
  )
  const [domain, setDomain] = useState('Physics')
  const [topic, setTopic] = useState('')
  const [subtopic, setSubtopic] = useState('')
  const [learningObjective, setLearningObjective] = useState('')
  const [count, setCount] = useState(6)
  const [targetDifficulty, setTargetDifficulty] = useState(0.5)
  const [useTargetDifficulty, setUseTargetDifficulty] = useState(true)
  const [questionType, setQuestionType] = useState<GenerationQuestionType>('quantitative')
  const [autoVerify, setAutoVerify] = useState(false)
  const [useBackgroundJob, setUseBackgroundJob] = useState(true)

  const [loading, setLoading] = useState(false)
  const [verifyingRun, setVerifyingRun] = useState(false)
  const [activeJob, setActiveJob] = useState<GenerationJob | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)

  const [runId, setRunId] = useState<string | null>(null)
  const [dupRate, setDupRate] = useState<number>(0)
  const [requestedMeta, setRequestedMeta] = useState<number>(6)
  const [metaDomain, setMetaDomain] = useState('Physics')
  const [metaType, setMetaType] = useState<GenerationQuestionType>('quantitative')
  const [candidates, setCandidates] = useState<CandidateRecord[]>([])
  const [candidateTab, setCandidateTab] = useState<'accepted' | 'pending' | 'rejected'>('accepted')
  const [filterText, setFilterText] = useState('')
  const [sortBy, setSortBy] = useState<'order' | 'difficulty' | 'duplicate'>('order')
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [busyCandidateId, setBusyCandidateId] = useState<string | null>(null)

  const pollTimerRef = useRef<number | null>(null)

  const clearPollTimer = () => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }

  useEffect(() => () => clearPollTimer(), [])

  const loadCandidatesForRun = async (targetRunId: string) => {
    const res = await fetchRunCandidates(targetRunId, { state: 'all', pageSize: 200 })
    setCandidates(res.items)
    const firstAccepted = res.items.filter((c) => c.is_accepted).slice(0, 2).map((c) => c.id)
    setExpanded(new Set(firstAccepted))
    return res.items
  }

  const pollJobUntilDone = (jobId: string, reqDomain: string, reqCount: number, reqType: GenerationQuestionType, reqSeed: string) => {
    const tick = async () => {
      try {
        const job = await fetchGenerationJob(jobId)
        setActiveJob(job)
        if (TERMINAL_JOB_STATES.has(job.status)) {
          clearPollTimer()
          setLoading(false)
          if (job.run_id) {
            setRunId(job.run_id)
            setMetaDomain(job.domain)
            setMetaType(reqType)
            setRequestedMeta(job.requested_count)
            const summary = job.result_summary as { duplicate_rate?: number } | undefined
            setDupRate(Number(summary?.duplicate_rate ?? 0))
            const loaded = await loadCandidatesForRun(job.run_id)
            const accepted = loaded.filter((c) => c.is_accepted)
            onRunComplete({
              seed_question: reqSeed,
              domain: reqDomain,
              requested_count: reqCount,
              target_difficulty: targetDifficulty,
              question_type: reqType,
              response: {
                run_id: job.run_id,
                variations: accepted.map((c) => ({
                  question: c.question,
                  answer_key: c.answer_key,
                  difficulty: c.difficulty,
                })),
                duplicate_rate: Number(summary?.duplicate_rate ?? 0),
              },
            })
          }
          if (job.status === 'FAILED') {
            setError(job.error_detail || job.stage_message || 'Generation job failed.')
            toast.error('Generation failed', job.stage_message || 'Job failed.')
          } else if (job.status === 'CANCELLED') {
            toast.info('Generation cancelled', job.stage_message || 'Job stopped.')
          } else {
            toast.success(
              `Run ${job.status.toLowerCase()}`,
              `${job.accepted_count}/${job.requested_count} accepted · persisted to database`,
            )
          }
          return
        }
        pollTimerRef.current = window.setTimeout(tick, 600)
      } catch (err) {
        clearPollTimer()
        setLoading(false)
        setError(err instanceof Error ? err.message : 'Lost connection while polling job status.')
      }
    }
    tick()
  }

  const handleCancelJob = async () => {
    if (!activeJob) return
    try {
      const updated = await cancelGenerationJob(activeJob.id)
      setActiveJob(updated)
      toast.info('Cancellation requested', 'Stopping after current validation step.')
    } catch (err) {
      toast.error('Cancel failed', err instanceof Error ? err.message : 'Could not cancel job.')
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!seed.trim()) {
      setValidationError('Enter a seed question before generating variations.')
      return
    }
    if (count < 1 || count > 60) {
      setValidationError('Question count must be between 1 and 60.')
      return
    }
    clearPollTimer()
    setValidationError(null)
    setError(null)
    setLoading(true)
    setCandidates([])
    setRunId(null)
    setActiveJob(null)
    setCandidateTab('accepted')

    const trimmedSeed = seed.trim()
    try {
      if (useBackgroundJob) {
        const job = await createGenerationJob({
          seed_question: trimmedSeed,
          domain,
          count,
          target_difficulty: useTargetDifficulty ? targetDifficulty : null,
          question_type: questionType,
          topic: topic.trim() || undefined,
          subtopic: subtopic.trim() || undefined,
          learning_objective: learningObjective.trim() || undefined,
          auto_verify: autoVerify,
        })
        setActiveJob(job)
        pollJobUntilDone(job.id, domain, count, questionType, trimmedSeed)
        return
      }

      const res = await generate(
        {
          seed_question: trimmedSeed,
          domain,
          count,
          target_difficulty: useTargetDifficulty ? targetDifficulty : null,
        },
        {
          questionType,
          topic: topic.trim() || undefined,
          subtopic: subtopic.trim() || undefined,
          learningObjective: learningObjective.trim() || undefined,
          autoVerify,
          includeRunMetadata: true,
        },
      )
      setMetaDomain(domain)
      setRequestedMeta(count)
      setMetaType(questionType)
      setDupRate(res.duplicate_rate)
      if (res.run_id) {
        setRunId(res.run_id)
        await loadCandidatesForRun(res.run_id)
      }
      onRunComplete({
        seed_question: trimmedSeed,
        domain,
        requested_count: count,
        target_difficulty: targetDifficulty,
        question_type: questionType,
        response: res,
      })
      toast.success(
        `Generated ${res.variations.length} variation${res.variations.length === 1 ? '' : 's'}`,
        res.run_id ? `Persisted run ${res.run_id.slice(0, 8)}` : `Duplicate rate ${(res.duplicate_rate * 100).toFixed(1)}%`,
      )
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Generation request failed.'
      setError(msg)
      toast.error('Generation failed', msg)
    } finally {
      if (!useBackgroundJob) setLoading(false)
    }
  }

  const handleVerifyRun = async () => {
    if (!runId) return
    setVerifyingRun(true)
    try {
      const res = await verifyRunCandidates(runId, { only_accepted: true, force_rerun: false })
      await loadCandidatesForRun(runId)
      toast.success(
        'PS2 candidate verification complete',
        `${res.verified_count} verified · ${res.counts.completed ?? 0} grounded · ${res.counts.missing_evidence ?? 0} missing evidence`,
      )
    } catch (err) {
      toast.error('Verification failed', err instanceof Error ? err.message : 'Could not verify run.')
    } finally {
      setVerifyingRun(false)
    }
  }

  const handleBulkApprove = async () => {
    if (!runId) return
    try {
      const res = await bulkApproveCandidates(runId, { only_verified: false })
      await loadCandidatesForRun(runId)
      toast.success('Bulk approval updated', `${res.approved_count} accepted candidates approved.`)
    } catch (err) {
      toast.error('Bulk approve failed', err instanceof Error ? err.message : 'Error updating approvals.')
    }
  }

  const handleCandidateApproval = async (
    candidate: CandidateRecord,
    status: 'approved' | 'rejected' | 'pending',
  ) => {
    if (!runId) return
    setBusyCandidateId(candidate.id)
    try {
      const updated = await updateCandidateApproval(runId, candidate.id, status)
      setCandidates((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
      toast.info(`Marked ${status}`, `Candidate status persisted.`)
    } catch (err) {
      toast.error('Update failed', err instanceof Error ? err.message : 'Could not update status.')
    } finally {
      setBusyCandidateId(null)
    }
  }

  const handleRegenerateCandidate = async (candidate: CandidateRecord) => {
    if (!runId) return
    setBusyCandidateId(candidate.id)
    try {
      const updated = await regenerateCandidate(runId, candidate.id)
      setCandidates((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
      toast.success('Candidate regenerated', 'Replacement saved under the same generation run.')
    } catch (err) {
      toast.error('Regeneration failed', err instanceof Error ? err.message : 'Could not regenerate.')
    } finally {
      setBusyCandidateId(null)
    }
  }

  const acceptedList = useMemo(() => candidates.filter((c) => c.is_accepted), [candidates])
  const pendingList = useMemo(
    () => candidates.filter((c) => c.is_accepted && c.approval_status === 'pending'),
    [candidates],
  )
  const rejectedList = useMemo(() => candidates.filter((c) => !c.is_accepted), [candidates])

  const visibleCandidates = useMemo(() => {
    const base =
      candidateTab === 'accepted'
        ? acceptedList
        : candidateTab === 'pending'
          ? pendingList
          : rejectedList
    const q = filterText.trim().toLowerCase()
    const filtered = base.filter(
      (c) =>
        !q ||
        c.question.toLowerCase().includes(q) ||
        c.answer_key.toLowerCase().includes(q),
    )
    if (sortBy === 'difficulty') {
      return [...filtered].sort((a, b) => a.difficulty - b.difficulty)
    }
    if (sortBy === 'duplicate') {
      return [...filtered].sort((a, b) => (b.duplicate_score ?? 0) - (a.duplicate_score ?? 0))
    }
    return filtered
  }, [candidateTab, acceptedList, pendingList, rejectedList, filterText, sortBy])

  const toggleExpand = (id: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const diffMeta = difficultyLabel(targetDifficulty)

  const handleExportJson = () => {
    if (!acceptedList.length) return
    downloadTextFile(
      `amypo-run-${(runId ?? 'export').slice(0, 8)}.json`,
      JSON.stringify(
        acceptedList.map((c) => ({
          question: c.question,
          answer_key: c.answer_key,
          difficulty: c.difficulty,
          domain: c.domain ?? metaDomain,
          question_type: c.question_type,
          run_id: c.run_id,
          candidate_id: c.candidate_id,
          approval_status: c.approval_status,
          verification_status: c.verification_status,
        })),
        null,
        2,
      ),
      'application/json',
    )
    toast.info('Exported JSON', `${acceptedList.length} accepted variations downloaded.`)
  }

  const handleExportCsv = () => {
    if (!acceptedList.length) return
    downloadTextFile(
      `amypo-run-${(runId ?? 'export').slice(0, 8)}.csv`,
      variationsToCsv(
        acceptedList.map((c) => ({
          question: c.question,
          answer_key: c.answer_key,
          difficulty: c.difficulty,
          domain: c.domain ?? metaDomain,
          question_type: c.question_type,
        })),
      ),
      'text/csv',
    )
    toast.info('Exported CSV', `${acceptedList.length} accepted variations downloaded.`)
  }

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Authoring · PS8"
        title="Question Generation"
        description="Generate persisted, validated variations with optional background job tracking, candidate approval, regeneration, and exact-evidence PS2 verification."
        actions={
          <div className="flex items-center gap-2">
            {runId && (
              <StatusPill tone="neutral">
                Run {runId.slice(0, 8)}
              </StatusPill>
            )}
            <StatusPill tone={loading ? 'cyan' : runId ? 'mint' : 'neutral'} dot>
              {activeJob && loading ? activeJob.status : loading ? 'Generating' : runId ? 'Persisted' : 'Ready'}
            </StatusPill>
          </div>
        }
      />

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        {/* Form */}
        <GlassCard className="p-5 xl:col-span-5">
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div className="border-b border-[#9AAAC0]/14 pb-3">
              <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Assignment Configuration</h2>
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                Connected to <code className="text-[#45D6E8]">/api/v1/generation-jobs</code> &amp; <code className="text-[#45D6E8]">/api/v1/generate</code>.
              </p>
            </div>

            <div>
              <label htmlFor="seed-question" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                Seed question
              </label>
              <textarea
                id="seed-question"
                rows={3}
                className="amypo-textarea resize-y"
                value={seed}
                onChange={(e) => {
                  setSeed(e.target.value)
                  if (validationError) setValidationError(null)
                }}
                disabled={loading}
              />
              {validationError && <p className="mt-1 text-[12px] text-[#EC7B87]">{validationError}</p>}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="gen-domain" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                  Domain
                </label>
                <select
                  id="gen-domain"
                  className="amypo-select"
                  value={domain}
                  onChange={(e) => setDomain(e.target.value)}
                  disabled={loading || domainsLoading}
                >
                  {(domains.length > 0
                    ? domains.map((d) => d.name)
                    : ['Physics', 'Computer Science', 'Mathematics', 'Electrical Engineering', 'Chemistry']
                  ).map((name) => (
                    <option key={name} value={name}>{name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="gen-topic" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                  Topic (optional)
                </label>
                <input
                  id="gen-topic"
                  className="amypo-input"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Kinematics"
                  disabled={loading}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="gen-subtopic" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                  Subtopic (optional)
                </label>
                <input
                  id="gen-subtopic"
                  className="amypo-input"
                  value={subtopic}
                  onChange={(e) => setSubtopic(e.target.value)}
                  placeholder="e.g. Constant speed"
                  disabled={loading}
                />
              </div>
              <div>
                <label htmlFor="gen-objective" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                  Learning objective
                </label>
                <input
                  id="gen-objective"
                  className="amypo-input"
                  value={learningObjective}
                  onChange={(e) => setLearningObjective(e.target.value)}
                  placeholder="Optional override"
                  disabled={loading}
                />
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="gen-count" className="text-[12.5px] font-medium text-[#F3F6FC]">
                  Variation count
                </label>
                <span className="font-mono text-[12.5px] font-semibold tabular-nums text-[#45D6E8]">{count}</span>
              </div>
              <input
                id="gen-count"
                type="range"
                min={1}
                max={60}
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
                className="amypo-range"
                disabled={loading}
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="gen-difficulty" className="flex items-center gap-2 text-[12.5px] font-medium text-[#F3F6FC]">
                  Target difficulty
                  <input
                    type="checkbox"
                    checked={useTargetDifficulty}
                    onChange={(e) => setUseTargetDifficulty(e.target.checked)}
                    disabled={loading}
                    className="h-3.5 w-3.5 accent-[#45D6E8]"
                  />
                </label>
                {useTargetDifficulty ? (
                  <div className="flex items-center gap-2">
                    <StatusPill tone={diffMeta.tone}>{diffMeta.label}</StatusPill>
                    <span className="font-mono text-[12px] tabular-nums">{targetDifficulty.toFixed(2)}</span>
                  </div>
                ) : (
                  <span className="text-[11px] text-[#6C7F99]">Auto</span>
                )}
              </div>
              <input
                id="gen-difficulty"
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={targetDifficulty}
                onChange={(e) => setTargetDifficulty(Number(e.target.value))}
                className="amypo-range"
                disabled={loading || !useTargetDifficulty}
              />
            </div>

            <fieldset>
              <legend className="mb-1.5 text-[12.5px] font-medium text-[#F3F6FC]">Question format</legend>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {QUESTION_TYPES.map((qt) => {
                  const selected = questionType === qt.id
                  return (
                    <button
                      key={qt.id}
                      type="button"
                      onClick={() => setQuestionType(qt.id)}
                      disabled={loading}
                      aria-pressed={selected}
                      className={`rounded-xl border px-2.5 py-2 text-left transition-colors ${
                        selected
                          ? 'border-[#45D6E8]/40 bg-[#45D6E8]/10 text-[#F3F6FC]'
                          : 'border-[#9AAAC0]/14 bg-[#0B1220]/45 text-[#9AAAC0] hover:text-[#F3F6FC]'
                      }`}
                    >
                      <span className="block text-[12px] font-medium">{qt.label}</span>
                      <span className="block text-[10px] text-[#6C7F99]">{qt.hint}</span>
                    </button>
                  )
                })}
              </div>
            </fieldset>

            <div className="space-y-2 rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/45 p-3">
              <label className="flex cursor-pointer items-center gap-2.5 text-[12px] text-[#D7E1EE]">
                <input
                  type="checkbox"
                  checked={autoVerify}
                  onChange={(e) => setAutoVerify(e.target.checked)}
                  disabled={loading}
                  className="h-3.5 w-3.5 accent-[#9B8CFF]"
                />
                <span>Automatically run PS2 verification using each candidate&apos;s RAG evidence</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2.5 text-[12px] text-[#9AAAC0]">
                <input
                  type="checkbox"
                  checked={useBackgroundJob}
                  onChange={(e) => setUseBackgroundJob(e.target.checked)}
                  disabled={loading}
                  className="h-3.5 w-3.5 accent-[#45D6E8]"
                />
                <span>Use tracked background job (live stage progress &amp; cancellation)</span>
              </label>
            </div>

            <button
              type="submit"
              disabled={loading || !seed.trim()}
              className="btn-primary w-full py-2.5 text-[13.5px]"
            >
              {loading ? (
                <>
                  <Spinner className="h-4 w-4" />
                  {activeJob ? `${activeJob.status} (${activeJob.progress_pct.toFixed(0)}%)` : 'Generating…'}
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Generate {count} variation{count === 1 ? '' : 's'}
                </>
              )}
            </button>

            <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-[11px] text-[#9AAAC0]">
              {['Objective', 'Difficulty', 'SymPy/SI Units', 'Duplicate Gate'].map((label) => (
                <span key={label} className="inline-flex items-center gap-1">
                  <CheckCircle2 className="h-3 w-3 text-[#54D6A0]" />
                  {label}
                </span>
              ))}
            </div>
          </form>
        </GlassCard>

        {/* Results pane */}
        <div className="space-y-4 xl:col-span-7">
          {error && <ErrorState title="Generation failed" message={error} />}

          {loading && (
            <GlassCard className="space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <Spinner className="h-5 w-5 text-[#45D6E8]" />
                  <div>
                    <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                      {activeJob ? `Job status: ${activeJob.status}` : 'Synthesizing & validating variations'}
                    </h2>
                    <p className="text-[12px] text-[#9AAAC0]">
                      {activeJob?.stage_message || 'Running planner, RAG retrieval, quality gates, and duplicate checks.'}
                    </p>
                  </div>
                </div>
                {activeJob && !TERMINAL_JOB_STATES.has(activeJob.status) && (
                  <button type="button" onClick={handleCancelJob} className="btn-secondary text-[12px]">
                    <Square className="h-3 w-3 text-[#EC7B87]" /> Cancel job
                  </button>
                )}
              </div>
              {activeJob && (
                <div className="space-y-2">
                  <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.06]">
                    <div
                      className="h-full rounded-full bg-[#45D6E8] transition-all duration-300"
                      style={{ width: `${Math.max(4, Math.min(100, activeJob.progress_pct))}%` }}
                    />
                  </div>
                  <div className="flex flex-wrap gap-4 font-mono text-[11px] text-[#9AAAC0]">
                    <span>Progress: {activeJob.progress_pct.toFixed(0)}%</span>
                    <span>Generated: {activeJob.generated_count}</span>
                    <span>Accepted: {activeJob.accepted_count}/{activeJob.requested_count}</span>
                    <span>Rejected: {activeJob.rejected_count}</span>
                    {activeJob.auto_verify && <span>Verified: {activeJob.verified_count}</span>}
                  </div>
                </div>
              )}
              <div className="space-y-2.5">
                {[0, 1, 2].map((i) => <Skeleton key={i} className="h-16 w-full" />)}
              </div>
            </GlassCard>
          )}

          {!loading && !runId && (
            <GlassCard className="p-4">
              <EmptyState
                icon={<Sparkles className="h-5 w-5" />}
                title="Ready to generate persisted variations"
                description="Configure your seed question, domain, format, and verification mode. Both accepted and rejected candidates are stored separately under the persisted run ID."
              />
            </GlassCard>
          )}

          {!loading && runId && (
            <>
              <GlassCard className="space-y-4 p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <DomainBadge domain={metaDomain} />
                      <StatusPill tone="neutral">{metaType}</StatusPill>
                      <StatusPill tone="cyan">Run {runId.slice(0, 8)}</StatusPill>
                    </div>
                    <h2 className="mt-2 text-[17px] font-semibold text-[#F3F6FC]">
                      {acceptedList.length} accepted · {rejectedList.length} rejected
                    </h2>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleVerifyRun}
                      disabled={verifyingRun || acceptedList.length === 0}
                      className="btn-secondary text-[12px]"
                    >
                      {verifyingRun ? <Spinner className="h-3.5 w-3.5" /> : <ShieldCheck className="h-3.5 w-3.5 text-[#9B8CFF]" />}
                      Verify Run (PS2)
                    </button>
                    <button
                      type="button"
                      onClick={handleBulkApprove}
                      disabled={acceptedList.length === 0}
                      className="btn-secondary text-[12px]"
                    >
                      <Check className="h-3.5 w-3.5 text-[#54D6A0]" />
                      Approve All
                    </button>
                    <button type="button" onClick={handleExportJson} className="btn-secondary text-[12px]">
                      <Download className="h-3.5 w-3.5" /> JSON
                    </button>
                    <button type="button" onClick={handleExportCsv} className="btn-secondary text-[12px]">
                      <Download className="h-3.5 w-3.5" /> CSV
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase text-[#6C7F99]">Accepted</p>
                    <p className="mt-0.5 tabular-nums text-[19px] font-semibold text-[#54D6A0]">{acceptedList.length}</p>
                  </div>
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase text-[#6C7F99]">Requested</p>
                    <p className="mt-0.5 tabular-nums text-[19px] font-semibold text-[#F3F6FC]">{requestedMeta}</p>
                  </div>
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase text-[#6C7F99]">Rejected</p>
                    <p className="mt-0.5 tabular-nums text-[19px] font-semibold text-[#EC7B87]">{rejectedList.length}</p>
                  </div>
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase text-[#6C7F99]">Duplicate Rate</p>
                    <p className={`mt-0.5 tabular-nums text-[19px] font-semibold ${dupRate < 0.1 ? 'text-[#54D6A0]' : 'text-[#E9B85C]'}`}>
                      {(dupRate * 100).toFixed(1)}%
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#9AAAC0]/12 pt-3">
                  <div className="flex flex-wrap gap-1.5">
                    {([
                      ['accepted', `Accepted (${acceptedList.length})`],
                      ['pending', `Pending Approval (${pendingList.length})`],
                      ['rejected', `Rejected (${rejectedList.length})`],
                    ] as const).map(([id, label]) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setCandidateTab(id)}
                        className={`rounded-lg border px-2.5 py-1 text-[12px] font-medium transition-colors ${
                          candidateTab === id
                            ? 'border-[#45D6E8]/40 bg-[#45D6E8]/12 text-[#F3F6FC]'
                            : 'border-[#9AAAC0]/14 bg-[#0B1220]/40 text-[#9AAAC0]'
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      type="search"
                      className="amypo-input w-40 py-1 text-[12px]"
                      placeholder="Filter…"
                      value={filterText}
                      onChange={(e) => setFilterText(e.target.value)}
                    />
                    <select
                      className="amypo-select w-36 py-1 text-[12px]"
                      value={sortBy}
                      onChange={(e) => setSortBy(e.target.value as 'order' | 'difficulty' | 'duplicate')}
                      aria-label="Sort candidates"
                    >
                      <option value="order">Default order</option>
                      <option value="difficulty">Difficulty</option>
                      <option value="duplicate">Dup score</option>
                    </select>
                  </div>
                </div>
              </GlassCard>

              <InfoCallout tone="violet">
                Rejected candidates are isolated in the <strong>Rejected</strong> tab with validation reasons and can never be approved or exported without regeneration.
              </InfoCallout>

              {visibleCandidates.length === 0 ? (
                <GlassCard className="p-6 text-center text-xs text-[#9AAAC0]">
                  No candidates match this tab/filter.
                </GlassCard>
              ) : (
                <div className="space-y-3">
                  {visibleCandidates.map((cand, idx) => {
                    const diff = difficultyLabel(cand.difficulty)
                    const isOpen = expanded.has(cand.id)
                    const busy = busyCandidateId === cand.id
                    return (
                      <article key={cand.id} className="glass-panel p-4 sm:p-5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusPill tone={cand.is_accepted ? 'cyan' : 'rose'}>
                              {cand.is_accepted ? `#${idx + 1}` : 'Rejected'}
                            </StatusPill>
                            <StatusPill tone={diff.tone}>
                              {diff.label} · {cand.difficulty.toFixed(2)}
                            </StatusPill>
                            <StatusPill
                              tone={
                                cand.approval_status === 'approved'
                                  ? 'mint'
                                  : cand.approval_status === 'rejected'
                                    ? 'rose'
                                    : 'neutral'
                              }
                            >
                              {cand.approval_status}
                            </StatusPill>
                            <StatusPill
                              tone={
                                cand.verification_status === 'completed'
                                  ? 'mint'
                                  : cand.verification_status === 'missing_evidence'
                                    ? 'amber'
                                    : 'neutral'
                              }
                            >
                              {cand.verification_status === 'not_verified' ? 'unverified' : cand.verification_status}
                            </StatusPill>
                            {cand.verification_summary && (
                              <span className="font-mono text-[11px] text-[#B4A8FF]">
                                rel {cand.verification_summary.reliability_score.toFixed(2)}
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-1">
                            <CopyButton text={`${cand.question}\n\nAnswer:\n${cand.answer_key}`} label="Copy" />
                            {cand.is_accepted && (
                              <>
                                <button
                                  type="button"
                                  disabled={busy || cand.approval_status === 'approved'}
                                  onClick={() => handleCandidateApproval(cand, 'approved')}
                                  className="btn-ghost px-2 py-1 text-[11.5px] text-[#54D6A0]"
                                >
                                  <Check className="h-3.5 w-3.5" /> Approve
                                </button>
                                <button
                                  type="button"
                                  disabled={busy || cand.approval_status === 'rejected'}
                                  onClick={() => handleCandidateApproval(cand, 'rejected')}
                                  className="btn-ghost px-2 py-1 text-[11.5px] text-[#EC7B87]"
                                >
                                  <X className="h-3.5 w-3.5" /> Reject
                                </button>
                              </>
                            )}
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleRegenerateCandidate(cand)}
                              className="btn-ghost px-2 py-1 text-[11.5px] text-[#45D6E8]"
                            >
                              <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} /> Regen
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                onSendToVerify({
                                  question: cand.question,
                                  answer: cand.answer_key,
                                  domain: cand.domain ?? metaDomain,
                                })
                              }
                              className="btn-ghost px-2 py-1 text-[11.5px] text-[#B4A8FF]"
                            >
                              <ShieldCheck className="h-3.5 w-3.5" /> Verify
                            </button>
                          </div>
                        </div>

                        <p className="mt-3 whitespace-pre-wrap text-[14px] leading-relaxed text-[#F3F6FC]">
                          {cand.question}
                        </p>

                        {cand.rejection_reasons && cand.rejection_reasons.length > 0 && (
                          <div className="mt-2.5 rounded-lg border border-[#EC7B87]/25 bg-[#EC7B87]/10 px-3 py-2 text-[12px] text-[#F5B4BC]">
                            Rejection reasons: {cand.rejection_reasons.join('; ')}
                          </div>
                        )}

                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#9AAAC0]/12 pt-2.5 text-[11.5px]">
                          <button
                            type="button"
                            onClick={() => toggleExpand(cand.id)}
                            aria-expanded={isOpen}
                            className="inline-flex items-center gap-1 font-medium text-[#45D6E8]"
                          >
                            {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                            {isOpen ? 'Hide answer & provenance' : 'Show answer & provenance'}
                          </button>
                          <div className="flex flex-wrap gap-3 font-mono text-[11px] text-[#9AAAC0]">
                            <span>Evidence: {cand.evidence_count}</span>
                            {typeof cand.duplicate_score === 'number' && (
                              <span>Dup sim: {cand.duplicate_score.toFixed(2)}</span>
                            )}
                          </div>
                        </div>

                        {isOpen && (
                          <div className="mt-3 space-y-2.5">
                            <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/70 p-3.5">
                              <p className="mb-1 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
                                Answer Key
                              </p>
                              <p className="whitespace-pre-wrap text-[13px] text-[#D7E1EE]">{cand.answer_key}</p>
                            </div>
                            {cand.validation_summary && (
                              <div className="flex flex-wrap gap-2 text-[11px] text-[#9AAAC0]">
                                <StatusPill tone={cand.validation_summary.objective_valid ? 'mint' : 'rose'}>
                                  Objective: {cand.validation_summary.objective_valid ? 'pass' : 'fail'}
                                </StatusPill>
                                <StatusPill tone={cand.validation_summary.answer_valid ? 'mint' : 'rose'}>
                                  Answer: {cand.validation_summary.answer_valid ? 'pass' : 'fail'}
                                </StatusPill>
                                <StatusPill tone={cand.validation_summary.is_difficulty_equivalent ? 'mint' : 'amber'}>
                                  Difficulty eq: {cand.validation_summary.is_difficulty_equivalent ? 'pass' : 'shift'}
                                </StatusPill>
                              </div>
                            )}
                          </div>
                        )}
                      </article>
                    )
                  })}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
