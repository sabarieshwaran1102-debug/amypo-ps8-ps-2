import {
  Activity,
  ArrowRight,
  ClipboardCheck,
  Database,
  FileStack,
  Server,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import {
  fetchDomains,
  fetchHealth,
  fetchReviews,
  fetchVerificationHealth,
  fetchVerificationHistory,
  useApi,
} from '../api'
import type { Screen, SessionGenerationRun } from '../api'
import {
  DomainBadge,
  EmptyState,
  ErrorState,
  GlassCard,
  InfoCallout,
  MetricCard,
  PageHeader,
  Skeleton,
  StatusPill,
  formatRelativeTime,
} from '../components/ui'

export function Dashboard({
  onNavigate,
  sessionRuns,
}: {
  onNavigate: (s: Screen) => void
  sessionRuns: SessionGenerationRun[]
}) {
  const health = useApi(fetchHealth)
  const vHealth = useApi(fetchVerificationHealth)
  const domains = useApi(fetchDomains)
  const reviews = useApi(fetchReviews)
  const vHistory = useApi(() => fetchVerificationHistory(1, 5))

  const allReviews = reviews.data?.reviews ?? []
  const pendingCount = allReviews.filter((r) => r.status === 'pending').length
  const approvedCount = allReviews.filter((r) => r.status === 'approved').length
  const rejectedCount = allReviews.filter((r) => r.status === 'rejected').length

  const llmStatus = health.data?.providers.llm_status
  const llmTone =
    llmStatus === 'available'
      ? 'mint'
      : llmStatus === 'mock'
        ? 'amber'
        : health.error
          ? 'rose'
          : 'neutral'

  const sessionVariationsTotal = sessionRuns.reduce(
    (sum, r) => sum + r.variations.length,
    0,
  )

  const recentVerifications = vHistory.data?.items ?? []
  const domainList = domains.data?.domains ?? []

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Overview"
        title="Learning Intelligence"
        description="Live operational snapshot across question generation, academic domains, human review queues, and evidence verification."
        actions={
          <>
            <button
              type="button"
              onClick={() => onNavigate('verification')}
              className="btn-secondary"
            >
              <ShieldCheck className="h-4 w-4 text-[#9B8CFF]" />
              Verify Answer
            </button>
            <button
              type="button"
              onClick={() => onNavigate('generate')}
              className="btn-primary"
            >
              <Sparkles className="h-4 w-4" />
              New Generation
            </button>
          </>
        }
      />

      {health.error && (
        <ErrorState
          title="Backend API unreachable"
          message={`${health.error}. Ensure the FastAPI server is running on port 8000.`}
          onRetry={health.reload}
        />
      )}

      {/* Primary KPI row — strictly derived from live endpoints */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="System Health"
          loading={health.loading}
          value={
            health.data
              ? health.data.status === 'healthy'
                ? 'Healthy'
                : health.data.status
              : 'Offline'
          }
          sublabel={
            health.data
              ? `Database: ${health.data.database === 'ok' ? 'Connected' : 'Error'} · API v${health.data.version}`
              : 'No response from /api/v1/health'
          }
          icon={<Server className="h-4 w-4" />}
          tone={health.data?.database === 'ok' ? 'mint' : 'rose'}
        />

        <MetricCard
          label="LLM Provider"
          loading={health.loading}
          value={
            health.data ? (
              <span className="text-[17px]">{health.data.providers.llm_model}</span>
            ) : (
              '—'
            )
          }
          sublabel={
            health.data ? (
              <div className="flex items-center gap-2">
                <StatusPill tone={llmTone} dot>
                  {llmStatus === 'available'
                    ? 'Online'
                    : llmStatus === 'mock'
                      ? 'Mock mode'
                      : 'Unavailable'}
                </StatusPill>
                <span className="text-[#6C7F99]">{health.data.providers.llm_provider}</span>
              </div>
            ) : (
              health.error ? 'Backend unreachable' : 'Checking provider'
            )
          }
          icon={<Sparkles className="h-4 w-4" />}
          tone={llmTone === 'rose' ? 'rose' : llmTone === 'amber' ? 'amber' : 'cyan'}
        />

        <MetricCard
          label="Review Queue"
          loading={reviews.loading}
          value={pendingCount}
          sublabel={
            reviews.error
              ? 'Failed to load reviews'
              : `${approvedCount} approved · ${rejectedCount} rejected`
          }
          icon={<ClipboardCheck className="h-4 w-4" />}
          tone={pendingCount > 0 ? 'amber' : 'mint'}
          footer={
            <button
              type="button"
              onClick={() => onNavigate('review')}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#45D6E8] transition-colors hover:text-[#7DE5F2]"
            >
              Open queue <ArrowRight className="h-3.5 w-3.5" />
            </button>
          }
        />

        <MetricCard
          label="Verification Runs"
          loading={vHistory.loading}
          value={vHistory.data?.total ?? 0}
          sublabel={
            vHealth.data
              ? `Mode: ${vHealth.data.mode} · Retrieval: ${vHealth.data.retrieval_configured ? 'Active' : 'Supplied only'}`
              : 'Persisted PS2 reports'
          }
          icon={<ShieldCheck className="h-4 w-4" />}
          tone="violet"
          footer={
            <button
              type="button"
              onClick={() => onNavigate('verification')}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#B4A8FF] transition-colors hover:text-[#D2CBFF]"
            >
              Inspect reports <ArrowRight className="h-3.5 w-3.5" />
            </button>
          }
        />
      </div>

      {/* Main workspace grid */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Recent Verification Activity */}
        <GlassCard className="flex flex-col xl:col-span-7">
          <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                Recent Verification Activity
              </h2>
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                Persisted reports from <code className="text-[#45D6E8]/90">/api/v1/verification/history</code>
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('verification')}
              className="btn-ghost shrink-0 whitespace-nowrap text-[12px]"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex-1">
            {vHistory.loading ? (
              <div className="space-y-3 p-5">
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-14 w-full" />
                ))}
              </div>
            ) : vHistory.error ? (
              <div className="p-5">
                <ErrorState message={vHistory.error} onRetry={vHistory.reload} />
              </div>
            ) : recentVerifications.length === 0 ? (
              <EmptyState
                icon={<ShieldCheck className="h-5 w-5" />}
                title="No verification runs yet"
                description="Verify a question and answer pair to see claim-level evidence grounding and reliability summaries here."
                action={
                  <button
                    type="button"
                    onClick={() => onNavigate('verification')}
                    className="btn-secondary"
                  >
                    Run first verification
                  </button>
                }
              />
            ) : (
              <div className="divide-y divide-[#9AAAC0]/12">
                {recentVerifications.map((item) => {
                  const status = item.reliability?.status
                  const tone =
                    status === 'supported'
                      ? 'mint'
                      : status === 'requires_human_review'
                        ? 'amber'
                        : 'neutral'
                  return (
                    <div
                      key={item.id ?? item.question}
                      className="flex flex-col gap-2 px-5 py-3.5 transition-colors hover:bg-white/[0.02] sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          {item.domain && <DomainBadge domain={item.domain} />}
                          <span className="truncate text-[13px] font-medium text-[#F3F6FC]">
                            {item.question}
                          </span>
                        </div>
                        <p className="mt-1 text-[12px] text-[#9AAAC0]">
                          <span className="tabular-nums">{item.claims.length}</span> claims ·{' '}
                          <span className="tabular-nums">{item.evidence_count}</span> matched evidence ·{' '}
                          {formatRelativeTime(item.created_at)}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2.5">
                        <span className="font-mono text-[12px] tabular-nums text-[#F3F6FC]">
                          {typeof item.reliability?.score === 'number'
                            ? item.reliability.score.toFixed(2)
                            : '—'}
                        </span>
                        <StatusPill tone={tone}>
                          {status === 'supported'
                            ? 'Supported'
                            : status === 'requires_human_review'
                              ? 'Review'
                              : status ?? 'Recorded'}
                        </StatusPill>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </GlassCard>

        {/* Session Generation Activity + Academic Domains */}
        <div className="flex flex-col gap-6 xl:col-span-5">
          <GlassCard>
            <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
              <div>
                <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                  Session Generation Activity
                </h2>
                <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                  Runs created in this browser ({sessionVariationsTotal} variations)
                </p>
              </div>
              <StatusPill tone="neutral">Local</StatusPill>
            </div>
            {sessionRuns.length === 0 ? (
              <div className="px-5 py-7 text-center">
                <Activity className="mx-auto mb-2.5 h-5 w-5 text-[#6C7F99]" />
                <p className="text-[13px] font-medium text-[#F3F6FC]">
                  No runs in this session yet
                </p>
                <p className="mt-1 text-[12px] leading-relaxed text-[#9AAAC0]">
                  The API does not expose a global list-runs endpoint. Runs generated in this browser are tracked here for quick preview and export.
                </p>
                <button
                  type="button"
                  onClick={() => onNavigate('generate')}
                  className="btn-secondary mt-4"
                >
                  <Sparkles className="h-3.5 w-3.5 text-[#45D6E8]" />
                  Generate variations
                </button>
              </div>
            ) : (
              <div className="divide-y divide-[#9AAAC0]/12">
                {sessionRuns.slice(0, 4).map((run) => (
                  <div key={run.id} className="px-5 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <DomainBadge domain={run.domain} />
                        <span className="truncate text-[13px] font-medium text-[#F3F6FC]">
                          {run.seed_question}
                        </span>
                      </div>
                      <span className="shrink-0 font-mono text-[11.5px] tabular-nums text-[#54D6A0]">
                        {run.variations.length}/{run.requested_count}
                      </span>
                    </div>
                    <p className="mt-1 text-[11.5px] text-[#9AAAC0]">
                      Dup rate {(run.duplicate_rate * 100).toFixed(1)}% · {run.question_type} ·{' '}
                      {formatRelativeTime(run.created_at)}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>

          <GlassCard>
            <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
              <div>
                <h2 className="text-[15px] font-semibold text-[#F3F6FC]">
                  Supported Domains
                </h2>
                <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                  Canonical domains from <code className="text-[#45D6E8]/90">/api/v1/domains</code>
                </p>
              </div>
              <span className="font-mono text-[12px] tabular-nums text-[#9AAAC0]">
                {domainList.length || '—'}
              </span>
            </div>
            {domains.loading ? (
              <div className="space-y-2.5 p-5">
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-9 w-full" />
                ))}
              </div>
            ) : domains.error ? (
              <div className="p-5">
                <ErrorState message={domains.error} onRetry={domains.reload} />
              </div>
            ) : (
              <div className="divide-y divide-[#9AAAC0]/12">
                {domainList.map((d) => (
                  <div
                    key={d.id}
                    className="flex items-center justify-between gap-3 px-5 py-2.5"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <DomainBadge domain={d.name} />
                      <div className="min-w-0">
                        <p className="truncate text-[13px] font-medium text-[#F3F6FC]">
                          {d.name}
                        </p>
                        <p className="truncate text-[11.5px] text-[#9AAAC0]">
                          {d.description}
                        </p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>
      </div>

      {/* Quick actions & honest scope note */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <button
          type="button"
          onClick={() => onNavigate('assessments')}
          className="glass-panel flex items-start gap-3.5 p-4 text-left transition-colors hover:border-[#45D6E8]/30"
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#45D6E8]/20 bg-[#45D6E8]/10 text-[#45D6E8]">
            <FileStack className="h-4 w-4" />
          </span>
          <div>
            <p className="text-[13.5px] font-semibold text-[#F3F6FC]">Build Assessment</p>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Compose balanced MCQ, fill-blank, coding, and descriptive sets.
            </p>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('review')}
          className="glass-panel flex items-start gap-3.5 p-4 text-left transition-colors hover:border-[#E9B85C]/30"
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#E9B85C]/22 bg-[#E9B85C]/10 text-[#E9B85C]">
            <ClipboardCheck className="h-4 w-4" />
          </span>
          <div>
            <p className="text-[13.5px] font-semibold text-[#F3F6FC]">Inspect Review Queue</p>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Approve or reject flagged variations with validation scores.
            </p>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('settings')}
          className="glass-panel flex items-start gap-3.5 p-4 text-left transition-colors hover:border-[#9B8CFF]/30"
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#9B8CFF]/22 bg-[#9B8CFF]/10 text-[#B4A8FF]">
            <Database className="h-4 w-4" />
          </span>
          <div>
            <p className="text-[13.5px] font-semibold text-[#F3F6FC]">Runtime Diagnostics</p>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Check embedding provider, database status, and API limits.
            </p>
          </div>
        </button>
      </div>

      <InfoCallout tone="cyan" title="Data Transparency">
        All dashboard counters reflect live responses from the FastAPI backend. Because the backend does not expose a global generation-run listing endpoint, total historical generation run counts are omitted rather than estimated.
      </InfoCallout>
    </div>
  )
}
