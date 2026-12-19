import { useMemo, useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { fetchDomains, generate, useApi } from '../api'
import type {
  GenerationQuestionType,
  GenerationResponse,
  VariationOutput,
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
  if (value <= 0.4) return { label: 'Easy', tone: 'mint' }
  if (value <= 0.7) return { label: 'Medium', tone: 'amber' }
  return { label: 'Hard', tone: 'rose' }
}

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
  const [count, setCount] = useState(10)
  const [targetDifficulty, setTargetDifficulty] = useState(0.5)
  const [useTargetDifficulty, setUseTargetDifficulty] = useState(true)
  const [questionType, setQuestionType] = useState<GenerationQuestionType>('quantitative')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)
  const [result, setResult] = useState<GenerationResponse | null>(null)
  const [metaDomain, setMetaDomain] = useState('Physics')
  const [metaRequested, setMetaRequested] = useState(10)
  const [metaType, setMetaType] = useState<GenerationQuestionType>('quantitative')
  const [expanded, setExpanded] = useState<Set<number>>(new Set([0]))
  const [showSelection, setShowSelection] = useState(false)
  const [filterText, setFilterText] = useState('')

  const diffMeta = difficultyLabel(targetDifficulty)

  const filteredVariations = useMemo(() => {
    if (!result) return []
    const q = filterText.trim().toLowerCase()
    return result.variations
      .map((variation, index) => ({ variation, index }))
      .filter(
        ({ variation }) =>
          !q ||
          variation.question.toLowerCase().includes(q) ||
          variation.answer_key.toLowerCase().includes(q),
      )
  }, [result, filterText])

  const toggleExpand = (idx: number) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(idx)) next.delete(idx)
      else next.add(idx)
      return next
    })
  }

  const expandAll = () => {
    if (!result) return
    if (expanded.size === result.variations.length) {
      setExpanded(new Set())
    } else {
      setExpanded(new Set(result.variations.map((_, i) => i)))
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
    setValidationError(null)
    setError(null)
    setLoading(true)
    setResult(null)

    try {
      const res = await generate(
        {
          seed_question: seed.trim(),
          domain,
          count,
          target_difficulty: useTargetDifficulty ? targetDifficulty : null,
        },
        questionType,
      )
      setResult(res)
      setMetaDomain(domain)
      setMetaRequested(count)
      setMetaType(questionType)
      setExpanded(new Set(res.variations.slice(0, 2).map((_, i) => i)))
      onRunComplete({
        seed_question: seed.trim(),
        domain,
        requested_count: count,
        target_difficulty: targetDifficulty,
        question_type: questionType,
        response: res,
      })
      toast.success(
        `Generated ${res.variations.length} variation${res.variations.length === 1 ? '' : 's'}`,
        `Duplicate rate ${(res.duplicate_rate * 100).toFixed(1)}% · saved to session library`,
      )
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Generation request failed.'
      setError(message)
      toast.error('Generation failed', message)
    } finally {
      setLoading(false)
    }
  }

  const handleExportJson = () => {
    if (!result) return
    downloadTextFile(
      `amypo-variations-${metaDomain.toLowerCase().replace(/\s+/g, '-')}.json`,
      JSON.stringify(
        result.variations.map((v) => ({
          ...v,
          domain: metaDomain,
          question_type: metaType,
        })),
        null,
        2,
      ),
      'application/json',
    )
    toast.info('Exported JSON', `${result.variations.length} variations downloaded.`)
  }

  const handleExportCsv = () => {
    if (!result) return
    downloadTextFile(
      `amypo-variations-${metaDomain.toLowerCase().replace(/\s+/g, '-')}.csv`,
      variationsToCsv(
        result.variations.map((v) => ({
          ...v,
          domain: metaDomain,
          question_type: metaType,
        })),
      ),
      'text/csv',
    )
    toast.info('Exported CSV', `${result.variations.length} variations downloaded.`)
  }

  const hasSelectionMetadata =
    result?.selection && Object.keys(result.selection).length > 0

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Authoring"
        title="Question Generation"
        description="Generate pedagogically aligned variations from a seed question with automated difficulty, objective, and duplicate checks via POST /api/v1/generate."
        actions={
          <StatusPill tone={loading ? 'cyan' : result ? 'mint' : 'neutral'} dot>
            {loading ? 'Generating' : result ? 'Complete' : 'Ready'}
          </StatusPill>
        }
      />

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        {/* Configuration form */}
        <GlassCard className="p-5 xl:col-span-5">
          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            <div className="border-b border-[#9AAAC0]/14 pb-3.5">
              <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                Generation Parameters
              </h2>
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                Every control maps directly to the FastAPI generation contract.
              </p>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label
                  htmlFor="seed-question"
                  className="text-[12.5px] font-medium text-[#F3F6FC]"
                >
                  Seed question
                </label>
                <span className="text-[11px] text-[#6C7F99]">Required</span>
              </div>
              <textarea
                id="seed-question"
                rows={4}
                className="amypo-textarea resize-y"
                value={seed}
                onChange={(e) => {
                  setSeed(e.target.value)
                  if (validationError) setValidationError(null)
                }}
                placeholder="Enter the original academic question to iterate upon…"
                disabled={loading}
              />
              {validationError && (
                <p className="mt-1.5 text-[12px] text-[#EC7B87]">{validationError}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="gen-domain"
                className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]"
              >
                Academic domain
              </label>
              <select
                id="gen-domain"
                className="amypo-select"
                value={domain}
                onChange={(e) => setDomain(e.target.value)}
                disabled={loading || domainsLoading}
              >
                {domains.length > 0
                  ? domains.map((d) => (
                      <option key={d.id} value={d.name}>
                        {d.name} — {d.description}
                      </option>
                    ))
                  : [
                      'Physics',
                      'Computer Science',
                      'Mathematics',
                      'Electrical Engineering',
                      'Chemistry',
                    ].map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
              </select>
            </div>

            <div>
              <div className="mb-2 flex items-center justify-between">
                <label
                  htmlFor="gen-count"
                  className="text-[12.5px] font-medium text-[#F3F6FC]"
                >
                  Variation count
                </label>
                <span className="font-mono text-[12.5px] font-semibold tabular-nums text-[#45D6E8]">
                  {count}
                </span>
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
              <div className="mt-1.5 flex justify-between font-mono text-[10.5px] text-[#6C7F99]">
                <span>1</span>
                <span>30</span>
                <span>60 max</span>
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center justify-between">
                <label
                  htmlFor="gen-difficulty"
                  className="flex items-center gap-2 text-[12.5px] font-medium text-[#F3F6FC]"
                >
                  Target difficulty
                  <input
                    type="checkbox"
                    checked={useTargetDifficulty}
                    onChange={(e) => setUseTargetDifficulty(e.target.checked)}
                    disabled={loading}
                    aria-label="Send target difficulty"
                    className="h-3.5 w-3.5 accent-[#45D6E8]"
                  />
                </label>
                {useTargetDifficulty ? (
                  <div className="flex items-center gap-2">
                    <StatusPill tone={diffMeta.tone}>{diffMeta.label}</StatusPill>
                    <span className="font-mono text-[12px] tabular-nums text-[#F3F6FC]">
                      {targetDifficulty.toFixed(2)}
                    </span>
                  </div>
                ) : (
                  <span className="text-[11.5px] text-[#6C7F99]">Auto (from seed)</span>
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
              <div className="mt-1.5 flex justify-between text-[10.5px] text-[#6C7F99]">
                <span>0.00 Easy</span>
                <span>0.50 Medium</span>
                <span>1.00 Hard</span>
              </div>
            </div>

            <fieldset>
              <legend className="mb-2 text-[12.5px] font-medium text-[#F3F6FC]">
                Question format{' '}
                <span className="font-normal text-[#6C7F99]">(query parameter)</span>
              </legend>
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
                      className={`rounded-xl border px-3 py-2.5 text-left transition-colors ${
                        selected
                          ? 'border-[#45D6E8]/40 bg-[#45D6E8]/10 text-[#F3F6FC]'
                          : 'border-[#9AAAC0]/14 bg-[#0B1220]/45 text-[#9AAAC0] hover:border-[#9AAAC0]/28 hover:text-[#F3F6FC]'
                      }`}
                    >
                      <span className="block text-[12.5px] font-medium">{qt.label}</span>
                      <span className="block text-[10.5px] text-[#6C7F99]">{qt.hint}</span>
                    </button>
                  )
                })}
              </div>
            </fieldset>

            <button
              type="submit"
              disabled={loading || !seed.trim()}
              className="btn-primary w-full py-2.5 text-[13.5px]"
            >
              {loading ? (
                <>
                  <Spinner className="h-4 w-4" />
                  Running generation pipeline…
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Generate {count} variation{count === 1 ? '' : 's'}
                </>
              )}
            </button>

            <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1.5 pt-1 text-[11.5px] text-[#9AAAC0]">
              {['Objective check', 'Bloom level', 'Answer validation', 'Duplicate filter'].map(
                (label) => (
                  <span key={label} className="inline-flex items-center gap-1">
                    <CheckCircle2 className="h-3 w-3 text-[#54D6A0]" />
                    {label}
                  </span>
                ),
              )}
            </div>
          </form>
        </GlassCard>

        {/* Results pane */}
        <div className="space-y-4 xl:col-span-7">
          {error && (
            <ErrorState
              title="Generation failed"
              message={error}
            />
          )}

          {loading && (
            <GlassCard className="p-6">
              <div className="mb-5 flex items-center gap-3">
                <Spinner className="h-5 w-5 text-[#45D6E8]" />
                <div>
                  <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                    Synthesizing &amp; validating variations
                  </h2>
                  <p className="text-[12.5px] text-[#9AAAC0]">
                    Running planner, RAG retrieval, quality gates, and duplicate checks. Large runs can take longer with a local model.
                  </p>
                </div>
              </div>
              <div className="space-y-3">
                {[0, 1, 2, 3].map((i) => (
                  <div key={i} className="glass-panel-soft space-y-2.5 p-4">
                    <Skeleton className="h-4 w-28" />
                    <Skeleton className="h-4 w-full" />
                    <Skeleton className="h-4 w-4/5" />
                  </div>
                ))}
              </div>
            </GlassCard>
          )}

          {!loading && !result && (
            <GlassCard className="p-4">
              <EmptyState
                icon={<Sparkles className="h-5 w-5" />}
                title="Ready to generate variations"
                description="Configure your seed question, domain, count, and target difficulty on the left, then start a generation run to inspect accepted variations and answer keys."
              />
            </GlassCard>
          )}

          {!loading && result && (
            <>
              <GlassCard className="p-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <DomainBadge domain={metaDomain} />
                      <StatusPill tone="neutral">{metaType}</StatusPill>
                    </div>
                    <h2 className="mt-2 text-[17px] font-semibold text-[#F3F6FC]">
                      {result.variations.length} variation{result.variations.length === 1 ? '' : 's'} accepted
                    </h2>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={handleExportJson}
                      className="btn-secondary"
                    >
                      <Download className="h-3.5 w-3.5" />
                      JSON
                    </button>
                    <button
                      type="button"
                      onClick={handleExportCsv}
                      className="btn-secondary"
                    >
                      <Download className="h-3.5 w-3.5" />
                      CSV
                    </button>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">
                      Accepted
                    </p>
                    <p className="mt-1 tabular-nums text-[19px] font-semibold text-[#F3F6FC]">
                      {result.variations.length}
                    </p>
                  </div>
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">
                      Requested
                    </p>
                    <p className="mt-1 tabular-nums text-[19px] font-semibold text-[#F3F6FC]">
                      {metaRequested}
                    </p>
                  </div>
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">
                      Duplicate Rate
                    </p>
                    <p
                      className={`mt-1 tabular-nums text-[19px] font-semibold ${
                        result.duplicate_rate < 0.1 ? 'text-[#54D6A0]' : 'text-[#E9B85C]'
                      }`}
                    >
                      {(result.duplicate_rate * 100).toFixed(1)}%
                    </p>
                  </div>
                  <div className="glass-panel-soft p-3">
                    <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">
                      Fill Ratio
                    </p>
                    <p className="mt-1 tabular-nums text-[19px] font-semibold text-[#45D6E8]">
                      {metaRequested > 0
                        ? `${Math.round((result.variations.length / metaRequested) * 100)}%`
                        : '—'}
                    </p>
                  </div>
                </div>

                {hasSelectionMetadata && (
                  <div className="mt-4 border-t border-[#9AAAC0]/12 pt-3">
                    <button
                      type="button"
                      onClick={() => setShowSelection((v) => !v)}
                      className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#9AAAC0] transition-colors hover:text-[#F3F6FC]"
                    >
                      {showSelection ? (
                        <ChevronUp className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" />
                      )}
                      Selection metadata
                    </button>
                    {showSelection && (
                      <pre className="mt-2.5 max-h-56 overflow-auto rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/75 p-3 font-mono text-[11.5px] leading-relaxed text-[#C9D6E8]">
                        {JSON.stringify(result.selection, null, 2)}
                      </pre>
                    )}
                  </div>
                )}
              </GlassCard>

              <InfoCallout tone="violet">
                Generated variations are not automatically verified by the public PS2 endpoint. Use <strong>Verify</strong> on any card to send it to the evidence-grounded Verification workspace.
              </InfoCallout>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <input
                  type="search"
                  className="amypo-input max-w-xs"
                  placeholder="Filter generated variations…"
                  value={filterText}
                  onChange={(e) => setFilterText(e.target.value)}
                />
                <button
                  type="button"
                  onClick={expandAll}
                  className="btn-ghost self-start sm:self-center"
                >
                  {expanded.size === result.variations.length
                    ? 'Collapse all answers'
                    : 'Expand all answers'}
                </button>
              </div>

              <div className="space-y-3">
                {filteredVariations.map(({ variation, index }) => (
                  <VariationCard
                    key={index}
                    index={index}
                    variation={variation}
                    domain={metaDomain}
                    open={expanded.has(index)}
                    onToggle={() => toggleExpand(index)}
                    onVerify={() =>
                      onSendToVerify({
                        question: variation.question,
                        answer: variation.answer_key,
                        domain: metaDomain,
                      })
                    }
                  />
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function VariationCard({
  index,
  variation,
  domain,
  open,
  onToggle,
  onVerify,
}: {
  index: number
  variation: VariationOutput
  domain: string
  open: boolean
  onToggle: () => void
  onVerify: () => void
}) {
  const diff = difficultyLabel(variation.difficulty)

  return (
    <article className="glass-panel p-4 transition-colors hover:border-[#9AAAC0]/24 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <StatusPill tone="cyan">
            Variation {String(index + 1).padStart(2, '0')}
          </StatusPill>
          <DomainBadge domain={domain} />
          <StatusPill tone={diff.tone}>
            {diff.label} · {variation.difficulty.toFixed(2)}
          </StatusPill>
        </div>
        <div className="flex items-center gap-1">
          <CopyButton
            text={`${variation.question}\n\nAnswer:\n${variation.answer_key}`}
            label="Copy"
          />
          <button
            type="button"
            onClick={onVerify}
            className="btn-ghost px-2 py-1 text-[11.5px] text-[#B4A8FF] hover:text-[#D3CCFF]"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            Verify
          </button>
        </div>
      </div>

      <p className="mt-3 text-[14px] leading-relaxed text-[#F3F6FC]">
        {variation.question}
      </p>

      <div className="mt-3.5 flex items-center justify-between gap-3 border-t border-[#9AAAC0]/12 pt-3">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          className="inline-flex items-center gap-1.5 text-[12.5px] font-medium text-[#45D6E8] transition-colors hover:text-[#86E7F3]"
        >
          {open ? (
            <>
              <ChevronUp className="h-3.5 w-3.5" /> Hide answer key
            </>
          ) : (
            <>
              <ChevronDown className="h-3.5 w-3.5" /> Show answer key
            </>
          )}
        </button>

        <div className="flex items-center gap-2">
          <span className="text-[11px] text-[#6C7F99]">Difficulty</span>
          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[#9AAAC0]/14">
            <div
              className="h-full rounded-full bg-gradient-to-r from-[#54D6A0] via-[#E9B85C] to-[#EC7B87]"
              style={{ width: `${Math.max(4, Math.min(100, variation.difficulty * 100))}%` }}
            />
          </div>
        </div>
      </div>

      {open && (
        <div className="mt-3 rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/70 p-3.5">
          <p className="mb-1 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            Answer Key
          </p>
          <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-[#D7E1EE]">
            {variation.answer_key}
          </p>
        </div>
      )}
    </article>
  )
}
