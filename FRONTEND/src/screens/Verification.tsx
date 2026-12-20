import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  History,
  Plus,
  Scale,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import {
  checkConsistency,
  evaluateAnswer,
  fetchDomains,
  fetchVerificationHistory,
  fetchVerificationReviewHistory,
  reviewVerificationClaim,
  useApi,
  verifyAnswer,
} from '../api'
import type {
  ConsistencyResponse,
  EvaluationResponse,
  EvidenceInput,
  VerificationClaim,
  VerificationResponse,
  VerificationReviewHistoryEntry,
} from '../api'
import {
  DomainBadge,
  EmptyState,
  ErrorState,
  GlassCard,
  InfoCallout,
  Modal,
  PageHeader,
  ScoreBar,
  Skeleton,
  Spinner,
  StatusPill,
  formatRelativeTime,
} from '../components/ui'
import type { Tone } from '../components/ui'
import { useToast } from '../components/Toast'

type VerifyTab = 'verify' | 'evaluate' | 'consistency' | 'history'

interface DraftEvidence {
  id: string
  text: string
  source: string
  page: string
  section: string
}

function claimTone(status: string): Tone {
  switch (status) {
    case 'supported':
    case 'approved':
      return 'mint'
    case 'contradicted':
    case 'unsupported':
    case 'rejected':
      return 'rose'
    case 'insufficient_evidence':
    case 'requires_human_review':
    case 'corrected':
    case 'pending':
      return 'amber'
    default:
      return 'neutral'
  }
}

function newEvidence(): DraftEvidence {
  return {
    id: `ev-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    text: '',
    source: '',
    page: '',
    section: '',
  }
}

function serializeEvidence(rows: DraftEvidence[]): EvidenceInput[] {
  return rows
    .filter((r) => r.text.trim().length > 0)
    .map((r, idx) => ({
      id: r.id || `passage-${idx + 1}`,
      text: r.text.trim(),
      metadata: {
        ...(r.source.trim() ? { source: r.source.trim() } : {}),
        ...(r.page.trim() ? { page: r.page.trim() } : {}),
        ...(r.section.trim() ? { section: r.section.trim() } : {}),
      },
    }))
}

export function Verification({
  prefill,
  onClearPrefill,
}: {
  prefill?: { question: string; answer: string; domain?: string } | null
  onClearPrefill?: () => void
}) {
  const [tab, setTab] = useState<VerifyTab>('verify')

  useEffect(() => {
    if (prefill) {
      setTab('verify')
    }
  }, [prefill])

  const tabs: { id: VerifyTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'verify', label: 'Verify Answer', icon: ShieldCheck },
    { id: 'evaluate', label: 'Evaluate Metrics', icon: Scale },
    { id: 'consistency', label: 'Consistency', icon: AlertTriangle },
    { id: 'history', label: 'History & Reviews', icon: History },
  ]

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Quality & Integrity"
        title="Evidence Verification"
        description="Inspect atomic claims against supplied evidence passages, detect numeric and negation contradictions, check sample consistency, and review persisted PS2 records."
      />

      <InfoCallout tone="amber" title="Important Epistemic & Scope Notice">
        This workspace calls the public PS2 endpoints (<code>/api/v1/verify</code>, <code>/api/v1/evaluate</code>, <code>/api/v1/verification/consistency</code>), which are separate from internal PS8 candidate verification. All reliability and NLI indicators are <strong>heuristic and uncalibrated</strong> — they must not be interpreted as factual truth probabilities.
      </InfoCallout>

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Verification workflows"
        className="flex flex-wrap gap-2 border-b border-[#9AAAC0]/14 pb-3"
      >
        {tabs.map((t) => {
          const Icon = t.icon
          const active = tab === t.id
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-[13px] font-medium transition-colors ${
                active
                  ? 'border-[#45D6E8]/35 bg-[#45D6E8]/12 text-[#F3F6FC]'
                  : 'border-transparent text-[#9AAAC0] hover:bg-white/[0.04] hover:text-[#F3F6FC]'
              }`}
            >
              <Icon className={`h-4 w-4 ${active ? 'text-[#45D6E8]' : 'text-[#6C7F99]'}`} />
              {t.label}
            </button>
          )
        })}
      </div>

      {tab === 'verify' && (
        <VerifyPanel prefill={prefill} onClearPrefill={onClearPrefill} />
      )}
      {tab === 'evaluate' && <EvaluatePanel />}
      {tab === 'consistency' && <ConsistencyPanel />}
      {tab === 'history' && <HistoryAndReviewPanel />}
    </div>
  )
}

// ── Evidence editor ──────────────────────────────────────────────────────────

function EvidenceEditor({
  items,
  onChange,
  label = 'Evidence passages',
}: {
  items: DraftEvidence[]
  onChange: (next: DraftEvidence[]) => void
  label?: string
}) {
  const update = (id: string, field: keyof DraftEvidence, value: string) => {
    onChange(items.map((item) => (item.id === id ? { ...item, [field]: value } : item)))
  }

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-[12.5px] font-medium text-[#F3F6FC]">{label}</span>
        <button
          type="button"
          onClick={() => onChange([...items, newEvidence()])}
          className="btn-ghost px-2 py-1 text-[12px] text-[#45D6E8]"
        >
          <Plus className="h-3.5 w-3.5" />
          Add passage
        </button>
      </div>

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#9AAAC0]/22 bg-[#0B1220]/35 px-4 py-3 text-[12px] text-[#9AAAC0]">
          No passages supplied. Claims will be conservatively marked <code className="text-[#EC7B87]">unsupported</code> and flagged for human review.
        </div>
      ) : (
        <div className="space-y-2.5">
          {items.map((item, idx) => (
            <div
              key={item.id}
              className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/50 p-3 space-y-2"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] text-[#6C7F99]">
                  Passage {idx + 1}
                </span>
                <button
                  type="button"
                  onClick={() => onChange(items.filter((x) => x.id !== item.id))}
                  aria-label={`Remove passage ${idx + 1}`}
                  className="rounded-md p-1 text-[#6C7F99] hover:bg-white/5 hover:text-[#EC7B87]"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <textarea
                rows={2}
                className="amypo-textarea text-[12.5px]"
                value={item.text}
                onChange={(e) => update(item.id, 'text', e.target.value)}
                placeholder="Paste authoritative source text…"
              />
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <input
                  type="text"
                  className="amypo-input py-1.5 text-[12px] sm:col-span-2"
                  value={item.source}
                  onChange={(e) => update(item.id, 'source', e.target.value)}
                  placeholder="Source ID / file"
                />
                <input
                  type="text"
                  className="amypo-input py-1.5 text-[12px]"
                  value={item.page}
                  onChange={(e) => update(item.id, 'page', e.target.value)}
                  placeholder="Page (optional)"
                />
                <input
                  type="text"
                  className="amypo-input py-1.5 text-[12px]"
                  value={item.section}
                  onChange={(e) => update(item.id, 'section', e.target.value)}
                  placeholder="Section (optional)"
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ── Tab 1: Verify Answer ─────────────────────────────────────────────────────

function VerifyPanel({
  prefill,
  onClearPrefill,
}: {
  prefill?: { question: string; answer: string; domain?: string } | null
  onClearPrefill?: () => void
}) {
  const toast = useToast()
  const { data: domainsData } = useApi(fetchDomains)

  const [question, setQuestion] = useState(prefill?.question ?? '')
  const [answer, setAnswer] = useState(prefill?.answer ?? '')
  const [domain, setDomain] = useState(prefill?.domain ?? '')
  const [evidence, setEvidence] = useState<DraftEvidence[]>([])
  const [semanticConsistency, setSemanticConsistency] = useState(false)
  const [allowFallback, setAllowFallback] = useState(true)
  const [topK, setTopK] = useState(5)

  const [loading, setLoading] = useState(false)
  const [elapsedSec, setElapsedSec] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<VerificationResponse | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    if (!loading) {
      setElapsedSec(0)
      return
    }
    const timer = window.setInterval(() => setElapsedSec((s) => s + 1), 1000)
    return () => window.clearInterval(timer)
  }, [loading])

  useEffect(() => () => abortRef.current?.abort(), [])

  useEffect(() => {
    if (prefill) {
      setQuestion(prefill.question)
      setAnswer(prefill.answer)
      if (prefill.domain) setDomain(prefill.domain)
      onClearPrefill?.()
    }
  }, [prefill, onClearPrefill])

  const handleCancel = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setLoading(false)
    setError('Verification request canceled.')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!question.trim() || !answer.trim()) {
      setError('Both question and submitted answer are required.')
      return
    }
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setLoading(true)
    setElapsedSec(0)
    setError(null)
    try {
      const serialized = serializeEvidence(evidence)
      const res = await verifyAnswer(
        {
          question: question.trim(),
          answer: answer.trim(),
          ...(domain ? { domain } : {}),
          ...(serialized.length > 0 ? { evidence: serialized } : {}),
          semantic_consistency: semanticConsistency,
          allow_deterministic_nli_fallback: allowFallback,
          top_k: topK,
        },
        controller.signal,
      )
      setResult(res)
      toast.success('Verification complete', `${res.claims.length} claim(s) analyzed.`)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      const msg = err instanceof Error ? err.message : 'Verification request failed.'
      setError(msg)
      toast.error('Verification failed', msg)
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setLoading(false)
      }
    }
  }

  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
      <GlassCard className="p-5 xl:col-span-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="border-b border-[#9AAAC0]/14 pb-3">
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Verify Submitted Answer</h2>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Runs <code className="text-[#45D6E8]/90">POST /api/v1/verify</code> and persists the report.
            </p>
          </div>

          <div>
            <label htmlFor="v-q" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
              Question
            </label>
            <textarea
              id="v-q"
              rows={2}
              className="amypo-textarea"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Enter the question being answered…"
            />
          </div>

          <div>
            <label htmlFor="v-a" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
              Submitted answer
            </label>
            <textarea
              id="v-a"
              rows={4}
              className="amypo-textarea"
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              placeholder="Paste the answer text to inspect for claims and contradictions…"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="v-domain" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                Domain <span className="font-normal text-[#6C7F99]">(opt)</span>
              </label>
              <select
                id="v-domain"
                className="amypo-select"
                value={domain}
                onChange={(e) => setDomain(e.target.value)}
              >
                <option value="">Unspecified</option>
                {(domainsData?.domains ?? []).map((d) => (
                  <option key={d.id} value={d.name}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="v-topk" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                Top-K (1–20)
              </label>
              <input
                id="v-topk"
                type="number"
                min={1}
                max={20}
                className="amypo-input tabular-nums"
                value={topK}
                onChange={(e) => setTopK(Math.max(1, Math.min(20, Number(e.target.value))))}
              />
            </div>
          </div>

          <EvidenceEditor items={evidence} onChange={setEvidence} />

          <div className="space-y-2 rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/45 p-3">
            <label className="flex cursor-pointer items-center gap-2.5 text-[12.5px] text-[#F3F6FC]">
              <input
                type="checkbox"
                checked={semanticConsistency}
                onChange={(e) => setSemanticConsistency(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#9B8CFF]"
              />
              Enable optional semantic consistency (NLI)
            </label>
            {semanticConsistency && (
              <div className="space-y-2 pl-6">
                <label className="flex cursor-pointer items-center gap-2.5 text-[12px] text-[#9AAAC0]">
                  <input
                    type="checkbox"
                    checked={allowFallback}
                    onChange={(e) => setAllowFallback(e.target.checked)}
                    className="h-3.5 w-3.5 accent-[#9B8CFF]"
                  />
                  Allow deterministic NLI fallback when local model unavailable
                </label>
                <p className="text-[11.5px] leading-relaxed text-[#9AAAC0]">
                  First semantic check loads the local NLI model (cached in memory afterward), which can take 15–45s on cold start.
                </p>
              </div>
            )}
          </div>

          <div className="flex gap-2">
            <button type="submit" disabled={loading} className="btn-primary flex-1 py-2.5">
              {loading ? (
                <>
                  <Spinner className="h-4 w-4" />
                  {semanticConsistency
                    ? `Analyzing claims & NLI (${elapsedSec}s)…`
                    : `Analyzing claims (${elapsedSec}s)…`}
                </>
              ) : (
                <>
                  <ShieldCheck className="h-4 w-4" />
                  Verify answer
                </>
              )}
            </button>
            {loading && (
              <button
                type="button"
                onClick={handleCancel}
                className="btn-secondary shrink-0 px-3.5 py-2.5"
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </GlassCard>

      <div className="space-y-4 xl:col-span-7">
        {error && <ErrorState title="Verification failed" message={error} />}

        {!result && !loading && (
          <GlassCard className="p-4">
            <EmptyState
              icon={<ShieldCheck className="h-5 w-5" />}
              title="Ready for claim-level verification"
              description="Submit a question and answer, optionally with authoritative evidence passages, to inspect claim support, contradictions, citation checks, and heuristic reliability indicators."
            />
          </GlassCard>
        )}

        {loading && (
          <GlassCard className="space-y-3 p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[14px] font-semibold text-[#F3F6FC]">
                  {semanticConsistency
                    ? 'Running verification & local NLI model…'
                    : 'Running claim-level verification…'}
                </p>
                <p className="mt-0.5 text-[12.5px] text-[#9AAAC0]">
                  {semanticConsistency
                    ? `Elapsed: ${elapsedSec}s — first semantic NLI run initializes cached model weights without blocking the browser.`
                    : `Elapsed: ${elapsedSec}s — comparing atomic claims against supplied evidence.`}
                </p>
              </div>
              <Spinner className="h-5 w-5 shrink-0 text-[#45D6E8]" />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <Skeleton className="h-16" />
              <Skeleton className="h-16" />
              <Skeleton className="h-16" />
            </div>
            <Skeleton className="h-28 w-full" />
          </GlassCard>
        )}

        {result && !loading && <VerificationReportView report={result} />}
      </div>
    </div>
  )
}

function VerificationReportView({ report }: { report: VerificationResponse }) {
  const rel = report.reliability
  const verdictTone: Tone =
    rel.verdict === 'trustworthy' || rel.status === 'supported'
      ? 'mint'
      : rel.verdict === 'misleading' || rel.verdict === 'fabricated'
        ? 'rose'
        : 'amber'

  return (
    <div className="space-y-4">
      <GlassCard className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
              Heuristic Reliability Summary
            </p>
            <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
              <h2 className="text-[19px] font-semibold capitalize text-[#F3F6FC]">
                {(rel.verdict ?? rel.status ?? 'analyzed').replace(/_/g, ' ')}
              </h2>
              <StatusPill tone={verdictTone} dot>
                {rel.status ? rel.status.replace(/_/g, ' ') : 'evaluated'}
              </StatusPill>
            </div>
            {report.id && (
              <p className="mt-1 font-mono text-[11px] text-[#6C7F99]">
                Report ID: {report.id}
              </p>
            )}
          </div>
          <span className="font-mono text-[12px] text-[#9AAAC0]">
            {report.evidence_count} passage{report.evidence_count === 1 ? '' : 's'} supplied
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="glass-panel-soft p-3.5">
            <p className="text-[11px] text-[#9AAAC0]">Heuristic score</p>
            <p className="mt-1 tabular-nums text-[22px] font-semibold text-[#F3F6FC]">
              {rel.score.toFixed(2)}
            </p>
            <p className="text-[10.5px] text-[#6C7F99]">Not a probability</p>
          </div>
          <div className="glass-panel-soft p-3.5">
            <p className="text-[11px] text-[#9AAAC0]">Claims analyzed</p>
            <p className="mt-1 tabular-nums text-[22px] font-semibold text-[#45D6E8]">
              {report.claims.length}
            </p>
            <p className="text-[10.5px] text-[#6C7F99]">
              {report.flagged_claims?.length ?? 0} flagged
            </p>
          </div>
          <div className="glass-panel-soft p-3.5">
            <p className="text-[11px] text-[#9AAAC0]">Unsupported indicator</p>
            <p className="mt-1 tabular-nums text-[22px] font-semibold text-[#E9B85C]">
              {typeof rel.hallucination_estimate === 'number'
                ? rel.hallucination_estimate.toFixed(2)
                : '—'}
            </p>
            <p className="text-[10.5px] text-[#6C7F99]">1 − heuristic score</p>
          </div>
        </div>

        {rel.components && (
          <div className="mt-4 space-y-2 border-t border-[#9AAAC0]/12 pt-4">
            <p className="text-[11.5px] font-semibold text-[#9AAAC0]">
              Weighted Indicator Components (uncalibrated)
            </p>
            <ScoreBar label="Support" value={rel.components.support} tone="mint" />
            <ScoreBar label="No conflict" value={rel.components.contradiction_free} tone="cyan" />
            <ScoreBar label="Citations" value={rel.components.citation_validity} tone="violet" />
            <ScoreBar label="Certainty" value={rel.components.uncertainty_free} tone="amber" />
          </div>
        )}

        {report.limitations && report.limitations.length > 0 && (
          <div className="mt-4 rounded-xl border border-[#E9B85C]/24 bg-[#E9B85C]/6 p-3 text-[12px] text-[#F1DBA9]">
            <p className="font-semibold text-[#E9B85C]">Limitations</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-4">
              {report.limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </div>
        )}
      </GlassCard>

      <GlassCard className="p-5">
        <h3 className="mb-3.5 text-[14px] font-semibold text-[#F3F6FC]">
          Extracted Claims ({report.claims.length})
        </h3>
        {report.claims.length === 0 ? (
          <p className="text-[13px] text-[#9AAAC0]">No atomic claims were extracted.</p>
        ) : (
          <div className="space-y-3">
            {report.claims.map((claim) => (
              <ClaimCard key={claim.id} claim={claim} />
            ))}
          </div>
        )}
      </GlassCard>
    </div>
  )
}

function ClaimCard({ claim }: { claim: VerificationClaim }) {
  const tone = claimTone(claim.status)
  const hasContradictions = Array.isArray(claim.contradictions) && claim.contradictions.length > 0
  const supporting = claim.supporting_evidence ?? []
  const contradicting = claim.contradicting_evidence ?? []
  const method = claim.verification_method ?? 'deterministic'

  return (
    <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/55 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone={tone} dot>
            {claim.status.replace(/_/g, ' ')}
          </StatusPill>
          <StatusPill tone={method.includes('nli_model') ? 'violet' : method.includes('fallback') ? 'amber' : 'cyan'}>
            {method.replace(/\+/g, ' + ')}
          </StatusPill>
          {claim.source_status && (
            <StatusPill tone={claim.source_status.valid ? 'mint' : 'neutral'}>
              Source: {claim.source_status.status.replace(/_/g, ' ')}
            </StatusPill>
          )}
        </div>
        <span className="font-mono text-[11.5px] tabular-nums text-[#9AAAC0]">
          indicator {claim.score.toFixed(2)}
        </span>
      </div>

      {/* Side-by-side Claim vs Evidence comparison */}
      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-[#9AAAC0]/14 bg-[#172438]/35 p-3">
          <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            Extracted Claim
          </p>
          <p className="mt-1 text-[13px] leading-relaxed text-[#F3F6FC]">{claim.claim}</p>
          <p className="mt-1.5 text-[11.5px] text-[#9AAAC0]">{claim.reason}</p>
        </div>

        <div className="rounded-lg border border-[#9AAAC0]/14 bg-[#0B1220]/65 p-3">
          <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            Evidence Comparison
          </p>
          {supporting.length > 0 ? (
            <div className="mt-1 space-y-1.5">
              {supporting.map((ev, i) => (
                <div key={i} className="text-[12px] text-[#C9F0E0]">
                  <p className="font-mono text-[10.5px] text-[#54D6A0]">
                    {ev.title ?? ev.source ?? 'Supporting source'}
                    {ev.page != null ? ` · p.${String(ev.page)}` : ''}
                    {ev.section ? ` · ${ev.section}` : ''}
                  </p>
                  {ev.excerpt && <p className="mt-0.5 line-clamp-3 text-[#C9D6E8]">{ev.excerpt}</p>}
                </div>
              ))}
            </div>
          ) : claim.evidence && (claim.evidence.source || claim.evidence.excerpt) ? (
            <div className="mt-1 text-[12px]">
              <p className="font-mono text-[10.5px] text-[#45D6E8]">
                {claim.evidence.title ?? claim.evidence.source ?? 'Matched source'}
                {claim.evidence.page != null ? ` · p.${String(claim.evidence.page)}` : ''}
              </p>
              {claim.evidence.excerpt && (
                <p className="mt-0.5 line-clamp-3 text-[#C9D6E8]">{claim.evidence.excerpt}</p>
              )}
            </div>
          ) : (
            <p className="mt-1 text-[12px] text-[#9AAAC0]">
              No matching evidence excerpt attached for this claim.
            </p>
          )}
        </div>
      </div>

      {claim.evidence && (claim.evidence.source || claim.evidence.chunk_id) && (
        <div className="mt-2.5 flex flex-wrap gap-2 text-[11.5px] text-[#C9D6E8]">
          {claim.evidence.source && (
            <span className="rounded-md border border-[#9AAAC0]/16 bg-[#172438]/60 px-2 py-0.5 font-mono">
              {claim.evidence.source}
            </span>
          )}
          {claim.evidence.page != null && (
            <span className="rounded-md border border-[#9AAAC0]/16 bg-[#172438]/60 px-2 py-0.5">
              p. {String(claim.evidence.page)}
            </span>
          )}
          {claim.evidence.section && (
            <span className="rounded-md border border-[#9AAAC0]/16 bg-[#172438]/60 px-2 py-0.5">
              {claim.evidence.section}
            </span>
          )}
        </div>
      )}

      {(hasContradictions || contradicting.length > 0) && (
        <div className="mt-2.5 rounded-lg border border-[#EC7B87]/28 bg-[#EC7B87]/8 p-2.5 text-[12px] text-[#F1BAC1]">
          <p className="font-semibold text-[#EC7B87]">
            {Math.max(claim.contradictions?.length ?? 0, contradicting.length)} contradiction signal(s) detected
          </p>
          {contradicting.length > 0 ? (
            <ul className="mt-1.5 space-y-1.5">
              {contradicting.map((c, i) => (
                <li key={i} className="rounded border border-[#EC7B87]/20 bg-[#0B1220]/45 p-2 text-[11.5px]">
                  <p className="font-medium text-[#F5B4BC]">{c.reason ?? 'Contradicting value or statement'}</p>
                  {c.excerpt && <p className="mt-0.5 text-[#D7E1EE]">{c.excerpt}</p>}
                  {(c.source || c.page != null) && (
                    <p className="mt-0.5 font-mono text-[10.5px] text-[#9AAAC0]">
                      {c.source ?? 'Source'}{c.page != null ? ` · p.${String(c.page)}` : ''}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <pre className="mt-1 overflow-x-auto font-mono text-[11px] opacity-90">
              {JSON.stringify(claim.contradictions, null, 2)}
            </pre>
          )}
        </div>
      )}

      {claim.semantic_consistency && (
        <div className="mt-2.5 rounded-lg border border-[#9B8CFF]/24 bg-[#9B8CFF]/8 p-2.5 text-[12px]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium text-[#DDD8FF]">
              Semantic NLI label (uncalibrated):{' '}
              <strong>{claim.semantic_consistency.label}</strong>
            </span>
            <span className="font-mono text-[11px] text-[#B4A8FF]">
              score {claim.semantic_consistency.score ?? '—'} ·{' '}
              {claim.semantic_consistency.samples_evaluated} sample(s)
            </span>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Tab 2: Evaluate ──────────────────────────────────────────────────────────

function EvaluatePanel() {
  const toast = useToast()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [referenceAnswer, setReferenceAnswer] = useState('')
  const [evidence, setEvidence] = useState<DraftEvidence[]>([newEvidence()])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<EvaluationResponse | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!question.trim() || !answer.trim()) {
      setError('Question and answer are required.')
      return
    }
    setLoading(true)
    setError(null)
    try {
      const res = await evaluateAnswer({
        question: question.trim(),
        answer: answer.trim(),
        ...(referenceAnswer.trim() ? { reference_answer: referenceAnswer.trim() } : {}),
        evidence: serializeEvidence(evidence),
      })
      setResult(res)
      toast.success('Evaluation complete', 'Deterministic benchmark metrics computed.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evaluation failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
      <GlassCard className="p-5 xl:col-span-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="border-b border-[#9AAAC0]/14 pb-3">
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Evaluate Answer Metrics</h2>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Calls <code className="text-[#45D6E8]/90">POST /api/v1/evaluate</code>.
            </p>
          </div>
          <div>
            <label htmlFor="ev-q" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
              Question
            </label>
            <textarea
              id="ev-q"
              rows={2}
              className="amypo-textarea"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="ev-a" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
              Candidate answer
            </label>
            <textarea
              id="ev-a"
              rows={3}
              className="amypo-textarea"
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="ev-ref" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
              Reference answer <span className="font-normal text-[#6C7F99]">(optional)</span>
            </label>
            <textarea
              id="ev-ref"
              rows={2}
              className="amypo-textarea"
              value={referenceAnswer}
              onChange={(e) => setReferenceAnswer(e.target.value)}
            />
          </div>
          <EvidenceEditor items={evidence} onChange={setEvidence} />
          <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
            {loading ? <Spinner className="h-4 w-4" /> : <Scale className="h-4 w-4" />}
            {loading ? 'Evaluating…' : 'Compute metrics'}
          </button>
        </form>
      </GlassCard>

      <div className="space-y-4 xl:col-span-7">
        {error && <ErrorState title="Evaluation error" message={error} />}
        {!result ? (
          <GlassCard className="p-4">
            <EmptyState
              icon={<Scale className="h-5 w-5" />}
              title="No evaluation results yet"
              description="Submit a question, answer, optional reference answer, and evidence passages to inspect deterministic faithfulness, relevance, precision, recall, and correctness indicators."
            />
          </GlassCard>
        ) : (
          <>
            <GlassCard className="space-y-4 p-5">
              <div>
                <h2 className="text-[16px] font-semibold text-[#F3F6FC]">
                  Deterministic Benchmark Metrics
                </h2>
                <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                  Reproducible lexical indicators — not validated RAGAS probabilities.
                </p>
              </div>
              <div className="space-y-2.5">
                {Object.entries(result.metrics).map(([key, val]) => (
                  <ScoreBar
                    key={key}
                    label={key.replace(/_/g, ' ')}
                    value={val}
                    tone={val != null && val >= 0.7 ? 'mint' : val != null && val >= 0.4 ? 'amber' : 'cyan'}
                  />
                ))}
              </div>
            </GlassCard>
            <VerificationReportView report={result.report} />
          </>
        )}
      </div>
    </div>
  )
}

// ── Tab 3: Consistency ───────────────────────────────────────────────────────

function ConsistencyPanel() {
  const toast = useToast()
  const [samples, setSamples] = useState<string[]>(['', ''])
  const [semantic, setSemantic] = useState(false)
  const [allowFallback, setAllowFallback] = useState(true)
  const [loading, setLoading] = useState(false)
  const [elapsedSec, setElapsedSec] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ConsistencyResponse | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    if (!loading) {
      setElapsedSec(0)
      return
    }
    const timer = window.setInterval(() => setElapsedSec((s) => s + 1), 1000)
    return () => window.clearInterval(timer)
  }, [loading])

  useEffect(() => () => abortRef.current?.abort(), [])

  const handleCancel = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setLoading(false)
    setError('Consistency request canceled.')
  }

  const handleCheck = async (e: React.FormEvent) => {
    e.preventDefault()
    const clean = samples.map((s) => s.trim()).filter(Boolean)
    if (clean.length < 2) {
      setError('Provide at least two non-empty samples to compare.')
      return
    }
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setLoading(true)
    setElapsedSec(0)
    setError(null)
    try {
      const res = await checkConsistency(
        {
          samples: clean,
          semantic,
          allow_deterministic_nli_fallback: allowFallback,
        },
        controller.signal,
      )
      setResult(res)
      toast.success('Consistency checked', `${res.sample_count} samples compared.`)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setError(err instanceof Error ? err.message : 'Consistency check failed.')
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setLoading(false)
      }
    }
  }

  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
      <GlassCard className="p-5 xl:col-span-5">
        <form onSubmit={handleCheck} className="space-y-4">
          <div className="border-b border-[#9AAAC0]/14 pb-3">
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Compare Independent Samples</h2>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Calls <code className="text-[#45D6E8]/90">POST /api/v1/verification/consistency</code>.
            </p>
          </div>

          <div className="space-y-2.5">
            {samples.map((sample, idx) => (
              <div key={idx}>
                <div className="mb-1 flex items-center justify-between">
                  <label className="text-[12px] font-medium text-[#9AAAC0]">
                    Sample {idx + 1}
                  </label>
                  {samples.length > 2 && (
                    <button
                      type="button"
                      onClick={() => setSamples(samples.filter((_, i) => i !== idx))}
                      className="text-[11px] text-[#EC7B87] hover:underline"
                    >
                      Remove
                    </button>
                  )}
                </div>
                <textarea
                  rows={2}
                  className="amypo-textarea"
                  value={sample}
                  onChange={(e) =>
                    setSamples(samples.map((v, i) => (i === idx ? e.target.value : v)))
                  }
                  placeholder={`Independent response ${idx + 1}…`}
                />
              </div>
            ))}
          </div>

          {samples.length < 10 && (
            <button
              type="button"
              onClick={() => setSamples([...samples, ''])}
              className="btn-ghost w-full border border-dashed border-[#9AAAC0]/22"
            >
              <Plus className="h-3.5 w-3.5" /> Add sample ({samples.length}/10)
            </button>
          )}

          <div className="space-y-2 rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/45 p-3">
            <label className="flex cursor-pointer items-center gap-2.5 text-[12.5px] text-[#F3F6FC]">
              <input
                type="checkbox"
                checked={semantic}
                onChange={(e) => setSemantic(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#9B8CFF]"
              />
              Include semantic NLI comparison
            </label>
            {semantic && (
              <div className="space-y-2 pl-6">
                <label className="flex cursor-pointer items-center gap-2.5 text-[12px] text-[#9AAAC0]">
                  <input
                    type="checkbox"
                    checked={allowFallback}
                    onChange={(e) => setAllowFallback(e.target.checked)}
                    className="h-3.5 w-3.5 accent-[#9B8CFF]"
                  />
                  Allow deterministic fallback
                </label>
                <p className="text-[11.5px] leading-relaxed text-[#9AAAC0]">
                  First semantic run initializes the cached local NLI model (15–45s cold start).
                </p>
              </div>
            )}
          </div>

          <div className="flex gap-2">
            <button type="submit" disabled={loading} className="btn-primary flex-1 py-2.5">
              {loading ? (
                <>
                  <Spinner className="h-4 w-4" />
                  {semantic ? `Comparing & NLI (${elapsedSec}s)…` : `Comparing (${elapsedSec}s)…`}
                </>
              ) : (
                'Compare samples'
              )}
            </button>
            {loading && (
              <button
                type="button"
                onClick={handleCancel}
                className="btn-secondary shrink-0 px-3.5 py-2.5"
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </GlassCard>

      <div className="space-y-4 xl:col-span-7">
        {error && <ErrorState title="Consistency check failed" message={error} />}
        {!result ? (
          <GlassCard className="p-4">
            <EmptyState
              icon={<AlertTriangle className="h-5 w-5" />}
              title="Agreement is not factual truth"
              description="Enter 2–10 independent responses to inspect shared and diverging atomic claims. High agreement indicates consistency only, not evidence-grounded correctness."
            />
          </GlassCard>
        ) : (
          <GlassCard className="space-y-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[16px] font-semibold text-[#F3F6FC]">Consistency Analysis</h2>
              <StatusPill tone="violet">
                Claim agreement: {(result.claim_agreement * 100).toFixed(1)}%
              </StatusPill>
            </div>

            <div>
              <h3 className="mb-2 text-[12.5px] font-semibold text-[#54D6A0]">
                Shared Claims ({result.agreements.length})
              </h3>
              {result.agreements.length === 0 ? (
                <p className="text-[12.5px] text-[#9AAAC0]">No exact shared claims found.</p>
              ) : (
                <div className="space-y-2">
                  {result.agreements.map((a, i) => (
                    <div
                      key={i}
                      className="flex items-center justify-between gap-3 rounded-lg border border-[#54D6A0]/20 bg-[#54D6A0]/6 px-3 py-2 text-[12.5px]"
                    >
                      <span className="text-[#F3F6FC]">{a.claim}</span>
                      <span className="shrink-0 font-mono text-[11px] text-[#54D6A0]">
                        {a.samples_present}/{a.sample_count}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h3 className="mb-2 text-[12.5px] font-semibold text-[#E9B85C]">
                Disagreements ({result.disagreements.length})
              </h3>
              {result.disagreements.length === 0 ? (
                <p className="text-[12.5px] text-[#9AAAC0]">No diverging claims detected.</p>
              ) : (
                <div className="space-y-2">
                  {result.disagreements.map((d, i) => (
                    <div
                      key={i}
                      className="flex items-center justify-between gap-3 rounded-lg border border-[#E9B85C]/22 bg-[#E9B85C]/6 px-3 py-2 text-[12.5px]"
                    >
                      <span className="text-[#F3F6FC]">{d.claim}</span>
                      <span className="shrink-0 font-mono text-[11px] text-[#E9B85C]">
                        {d.samples_present}/{d.sample_count}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {result.semantic_consistency && (
              <div className="border-t border-[#9AAAC0]/14 pt-3">
                <p className="mb-2 text-[12.5px] font-semibold text-[#B4A8FF]">
                  Semantic Consistency ({result.semantic_consistency.status}) — Uncalibrated
                </p>
                <div className="space-y-2">
                  {result.semantic_consistency.claim_results.map((cr, i) => (
                    <div
                      key={i}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#9B8CFF]/20 bg-[#9B8CFF]/6 px-3 py-2 text-[12px]"
                    >
                      <span className="text-[#F3F6FC]">{cr.claim}</span>
                      <StatusPill tone="violet">
                        {cr.label} ({cr.score ?? '—'})
                      </StatusPill>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </GlassCard>
        )}
      </div>
    </div>
  )
}

// ── Tab 4: History & Claim Reviews ───────────────────────────────────────────

function HistoryAndReviewPanel() {
  const toast = useToast()
  const [page, setPage] = useState(1)
  const history = useApi(() => fetchVerificationHistory(page, 10), [page])
  const [expandedRun, setExpandedRun] = useState<string | null>(null)

  const [reviewClaim, setReviewClaim] = useState<VerificationClaim | null>(null)
  const [decision, setDecision] = useState<'approved' | 'rejected' | 'corrected'>('approved')
  const [notes, setNotes] = useState('')
  const [saving, setSaving] = useState(false)
  const [claimHistory, setClaimHistory] = useState<VerificationReviewHistoryEntry[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)

  const openClaimModal = async (claim: VerificationClaim) => {
    setReviewClaim(claim)
    setDecision(
      claim.review?.decision === 'rejected' || claim.review?.decision === 'corrected'
        ? claim.review.decision
        : 'approved',
    )
    setNotes(claim.review?.notes ?? '')
    setClaimHistory([])
    setHistoryLoading(true)
    try {
      const res = await fetchVerificationReviewHistory(claim.id)
      setClaimHistory(res.history)
    } catch {
      // Non-fatal
    } finally {
      setHistoryLoading(false)
    }
  }

  const submitReview = async () => {
    if (!reviewClaim) return
    setSaving(true)
    try {
      await reviewVerificationClaim(reviewClaim.id, decision, notes)
      toast.success('Claim review saved', `Marked as ${decision}.`)
      setReviewClaim(null)
      history.reload()
    } catch (err) {
      toast.error(
        'Failed to save review',
        err instanceof Error ? err.message : 'Unknown error',
      )
    } finally {
      setSaving(false)
    }
  }

  const items = history.data?.items ?? []

  return (
    <div className="space-y-4">
      <InfoCallout tone="cyan" title="Review Endpoints">
        Pending claim reviews are served by <code>GET /api/v1/verification/reviews</code>. Full run history and past decisions are loaded from <code>/api/v1/verification/history</code>, and updates persist via <code>PATCH /api/v1/verification/reviews/{'{claim_id}'}</code>.
      </InfoCallout>

      {history.error && (
        <ErrorState message={history.error} onRetry={history.reload} />
      )}

      {history.loading ? (
        <div className="space-y-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-20 w-full" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <GlassCard className="p-4">
          <EmptyState
            icon={<History className="h-5 w-5" />}
            title="No persisted verification runs"
            description="Run a verification from the Verify Answer tab to populate the database history and review individual claims."
          />
        </GlassCard>
      ) : (
        <div className="space-y-3">
          {items.map((run) => {
            const isOpen = expandedRun === run.id
            return (
              <GlassCard key={run.id} className="overflow-hidden">
                <button
                  type="button"
                  onClick={() => setExpandedRun(isOpen ? null : (run.id ?? null))}
                  className="flex w-full flex-col gap-2 px-5 py-4 text-left transition-colors hover:bg-white/[0.02] sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {run.domain && <DomainBadge domain={run.domain} />}
                      <StatusPill tone={claimTone(run.reliability?.status ?? '')}>
                        {(run.reliability?.status ?? 'recorded').replace(/_/g, ' ')}
                      </StatusPill>
                      <span className="font-mono text-[11px] text-[#6C7F99]">
                        {formatRelativeTime(run.created_at)}
                      </span>
                    </div>
                    <p className="mt-1.5 truncate text-[13.5px] font-medium text-[#F3F6FC]">
                      {run.question}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    <span className="font-mono text-[12px] tabular-nums text-[#9AAAC0]">
                      {run.claims.length} claims · score {run.reliability.score.toFixed(2)}
                    </span>
                    {isOpen ? (
                      <ChevronUp className="h-4 w-4 text-[#6C7F99]" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-[#6C7F99]" />
                    )}
                  </div>
                </button>

                {isOpen && (
                  <div className="space-y-3 border-t border-[#9AAAC0]/14 bg-[#0B1220]/35 px-5 py-4">
                    <div className="text-[12.5px] text-[#9AAAC0]">
                      <strong className="text-[#F3F6FC]">Answer:</strong>{' '}
                      <span className="whitespace-pre-wrap">{run.answer}</span>
                    </div>
                    <div className="space-y-2">
                      {run.claims.map((claim) => (
                        <div
                          key={claim.id}
                          className="flex flex-col gap-2.5 rounded-xl border border-[#9AAAC0]/14 bg-[#172438]/45 p-3.5 sm:flex-row sm:items-start sm:justify-between"
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <StatusPill tone={claimTone(claim.status)}>
                                {claim.status.replace(/_/g, ' ')}
                              </StatusPill>
                              <StatusPill tone={claimTone(claim.review?.status ?? 'pending')}>
                                Review: {claim.review?.status ?? 'pending'}
                              </StatusPill>
                            </div>
                            <p className="mt-2 text-[13px] text-[#F3F6FC]">{claim.claim}</p>
                            <p className="mt-1 text-[11.5px] text-[#9AAAC0]">{claim.reason}</p>
                          </div>
                          <button
                            type="button"
                            onClick={() => openClaimModal(claim)}
                            className="btn-secondary shrink-0 px-3 py-1.5 text-[12px]"
                          >
                            Review claim
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </GlassCard>
            )
          })}

          {history.data && history.data.pages > 1 && (
            <div className="flex items-center justify-between pt-2">
              <span className="text-[12px] text-[#9AAAC0]">
                Page {history.data.page} of {history.data.pages} ({history.data.total} total)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                  className="btn-secondary px-3 py-1.5 text-[12px]"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <button
                  type="button"
                  disabled={page >= history.data.pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="btn-secondary px-3 py-1.5 text-[12px]"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Claim Review Modal */}
      <Modal
        open={Boolean(reviewClaim)}
        onClose={() => setReviewClaim(null)}
        title="Review Verification Claim"
        subtitle={reviewClaim ? `Claim ID: ${reviewClaim.id}` : undefined}
      >
        {reviewClaim && (
          <div className="space-y-4">
            <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/60 p-3.5">
              <p className="text-[13px] leading-relaxed text-[#F3F6FC]">
                {reviewClaim.claim}
              </p>
              <p className="mt-1.5 text-[12px] text-[#9AAAC0]">{reviewClaim.reason}</p>
            </div>

            <div>
              <span className="mb-2 block text-[12.5px] font-medium text-[#F3F6FC]">
                Reviewer decision
              </span>
              <div className="grid grid-cols-3 gap-2">
                {(['approved', 'corrected', 'rejected'] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setDecision(opt)}
                    className={`rounded-lg border py-2 text-[12.5px] font-medium capitalize transition-colors ${
                      decision === opt
                        ? opt === 'approved'
                          ? 'border-[#54D6A0]/40 bg-[#54D6A0]/15 text-[#54D6A0]'
                          : opt === 'rejected'
                            ? 'border-[#EC7B87]/40 bg-[#EC7B87]/15 text-[#EC7B87]'
                            : 'border-[#E9B85C]/40 bg-[#E9B85C]/15 text-[#E9B85C]'
                        : 'border-[#9AAAC0]/16 text-[#9AAAC0]'
                    }`}
                  >
                    {opt}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label htmlFor="claim-notes" className="mb-1.5 block text-[12.5px] font-medium text-[#F3F6FC]">
                Reviewer notes <span className="font-normal text-[#6C7F99]">(optional)</span>
              </label>
              <textarea
                id="claim-notes"
                rows={3}
                className="amypo-textarea"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Document rationale or correction context…"
              />
            </div>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReviewClaim(null)}
                className="btn-secondary"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={submitReview}
                className="btn-primary"
              >
                {saving && <Spinner className="h-3.5 w-3.5" />}
                Save decision
              </button>
            </div>

            <div className="border-t border-[#9AAAC0]/14 pt-3">
              <h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wider text-[#6C7F99]">
                Decision History
              </h4>
              {historyLoading ? (
                <Skeleton className="h-10 w-full" />
              ) : claimHistory.length === 0 ? (
                <p className="text-[12px] text-[#9AAAC0]">No prior human decisions recorded.</p>
              ) : (
                <div className="space-y-1.5">
                  {claimHistory.map((h) => (
                    <div
                      key={h.id}
                      className="rounded-lg border border-[#9AAAC0]/12 bg-[#0B1220]/45 px-3 py-2 text-[12px]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <StatusPill tone={claimTone(h.decision)}>{h.decision}</StatusPill>
                        <span className="font-mono text-[10.5px] text-[#6C7F99]">
                          {formatRelativeTime(h.created_at)}
                        </span>
                      </div>
                      {h.notes && <p className="mt-1 text-[#C9D6E8]">{h.notes}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
