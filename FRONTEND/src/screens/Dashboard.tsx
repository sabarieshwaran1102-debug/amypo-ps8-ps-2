import {
  Activity,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Database,
  FileStack,
  Server,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import {
  fetchDashboardStats,
  fetchDomains,
  fetchHealth,
  fetchVerificationHealth,
  useApi,
} from '../api'
import type { Screen, SessionGenerationRun } from '../api'
import {
  DonutBreakdown,
  HorizontalBarChart,
  TrendColumnChart,
} from '../components/Charts'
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
}: {
  onNavigate: (s: Screen) => void
  sessionRuns?: SessionGenerationRun[]
}) {
  const health = useApi(fetchHealth)
  const vHealth = useApi(fetchVerificationHealth)
  const stats = useApi(fetchDashboardStats)
  const domains = useApi(fetchDomains)

  const totals = stats.data?.totals
  const rates = stats.data?.rates
  const claims = stats.data?.claims
  const diffDist = stats.data?.difficulty_distribution
  const domainBreakdown = stats.data?.domain_breakdown ?? []
  const trends = stats.data?.generation_trends ?? []
  const recentRuns = stats.data?.recent_runs ?? []
  const recentVerifications = stats.data?.recent_verifications ?? []
  const domainList = domains.data?.domains ?? []

  const llmStatus = health.data?.providers.llm_status
  const llmTone =
    llmStatus === 'available'
      ? 'mint'
      : llmStatus === 'mock'
        ? 'amber'
        : health.error
          ? 'rose'
          : 'neutral'

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Overview"
        title="Learning Intelligence"
        description="Database-backed telemetry across PS8 generation runs, RAG provenance, PS2 claim verification, and human review queues."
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

      {/* Primary KPI row — 100% live database aggregates */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Generation Runs"
          loading={stats.loading}
          value={totals?.runs ?? 0}
          sublabel={
            totals
              ? `${totals.accepted_candidates} accepted · ${totals.rejected_candidates} rejected · ${(rates ? rates.acceptance_rate * 100 : 0).toFixed(1)}% rate`
              : 'Persisted in SQLite'
          }
          icon={<Activity className="h-4 w-4" />}
          tone="cyan"
          footer={
            <button
              type="button"
              onClick={() => onNavigate('library')}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#45D6E8] transition-colors hover:text-[#7DE5F2]"
            >
              Open library <ArrowRight className="h-3.5 w-3.5" />
            </button>
          }
        />

        <MetricCard
          label="Stored Questions"
          loading={stats.loading}
          value={totals?.stored_variations ?? 0}
          sublabel={
            totals
              ? `${totals.approved_questions} approved · ${totals.verified_questions} verified · dup ${(rates ? rates.average_duplicate_rate * 100 : 0).toFixed(1)}%`
              : 'Accepted variations'
          }
          icon={<CheckCircle2 className="h-4 w-4" />}
          tone="mint"
          footer={
            <button
              type="button"
              onClick={() => onNavigate('export')}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#54D6A0] transition-colors hover:text-[#86E6BF]"
            >
              Export center <ArrowRight className="h-3.5 w-3.5" />
            </button>
          }
        />

        <MetricCard
          label="Review Queue"
          loading={stats.loading}
          value={totals?.pending_reviews ?? 0}
          sublabel={
            totals
              ? `${totals.total_reviews} total PS8 · ${totals.pending_claim_reviews} pending claims`
              : 'Awaiting human review'
          }
          icon={<ClipboardCheck className="h-4 w-4" />}
          tone={(totals?.pending_reviews ?? 0) > 0 ? 'amber' : 'mint'}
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
          loading={stats.loading}
          value={totals?.verification_runs ?? 0}
          sublabel={
            claims
              ? `${claims.supported} supported · ${claims.contradicted} contradicted · ${claims.unsupported} unsupported`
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

      {/* Provider & system status strip */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <GlassCard className="flex items-center justify-between gap-3 px-4 py-3.5">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#54D6A0]/20 bg-[#54D6A0]/10 text-[#54D6A0]">
              <Server className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">System Health</p>
              <p className="truncate text-[13px] font-medium text-[#F3F6FC]">
                {health.data ? `API v${health.data.version} · DB ${health.data.database}` : health.error ? 'Backend unreachable' : 'Checking…'}
              </p>
            </div>
          </div>
          <StatusPill tone={health.data?.database === 'ok' ? 'mint' : 'rose'} dot>
            {health.data ? health.data.status : 'Offline'}
          </StatusPill>
        </GlassCard>

        <GlassCard className="flex items-center justify-between gap-3 px-4 py-3.5">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#45D6E8]/20 bg-[#45D6E8]/10 text-[#45D6E8]">
              <Sparkles className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">Model Provider</p>
              <p className="truncate text-[13px] font-medium text-[#F3F6FC]">
                {health.data ? health.data.providers.llm_model : health.error ? 'Backend unreachable' : 'Checking…'}
              </p>
            </div>
          </div>
          <StatusPill tone={llmTone} dot>
            {llmStatus === 'available' ? 'Online' : llmStatus === 'mock' ? 'Mock mode' : 'Offline'}
          </StatusPill>
        </GlassCard>

        <GlassCard className="flex items-center justify-between gap-3 px-4 py-3.5">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#9B8CFF]/20 bg-[#9B8CFF]/10 text-[#B4A8FF]">
              <Database className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <p className="text-[11px] uppercase tracking-wider text-[#6C7F99]">RAG / Assessments</p>
              <p className="truncate text-[13px] font-medium text-[#F3F6FC]">
                {vHealth.data?.retrieval_configured ? 'ChromaDB wired' : 'Supplied evidence'} · {totals?.assessments ?? 0} saved
              </p>
            </div>
          </div>
          <StatusPill tone={(totals?.active_jobs ?? 0) > 0 ? 'cyan' : 'neutral'}>
            {totals?.active_jobs ?? 0} active jobs
          </StatusPill>
        </GlassCard>
      </div>

      {/* Charts row — derived strictly from backend aggregates */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <GlassCard className="p-5 xl:col-span-5">
          <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Generation Trends</h2>
          <p className="mb-4 mt-0.5 text-[12px] text-[#9AAAC0]">
            Requested vs. accepted variations across recent dates
          </p>
          {stats.loading ? (
            <Skeleton className="h-44 w-full" />
          ) : (
            <TrendColumnChart data={trends} emptyLabel="Run a generation job to populate daily trends." />
          )}
        </GlassCard>

        <GlassCard className="p-5 xl:col-span-4">
          <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Verification Outcomes</h2>
          <p className="mb-4 mt-0.5 text-[12px] text-[#9AAAC0]">
            Persisted claim classifications from PS2
          </p>
          {stats.loading ? (
            <Skeleton className="h-32 w-full" />
          ) : (
            <DonutBreakdown
              centerLabel="claims"
              centerValue={claims?.total ?? 0}
              segments={[
                { label: 'Supported', value: claims?.supported ?? 0, color: '#54D6A0' },
                { label: 'Insufficient evidence', value: claims?.insufficient_evidence ?? 0, color: '#E9B85C' },
                { label: 'Unsupported', value: claims?.unsupported ?? 0, color: '#9B8CFF' },
                { label: 'Contradicted', value: claims?.contradicted ?? 0, color: '#EC7B87' },
              ]}
            />
          )}
        </GlassCard>

        <GlassCard className="p-5 xl:col-span-3">
          <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Difficulty Mix</h2>
          <p className="mb-4 mt-0.5 text-[12px] text-[#9AAAC0]">
            Accepted question bands
          </p>
          {stats.loading ? (
            <Skeleton className="h-32 w-full" />
          ) : (
            <HorizontalBarChart
              data={[
                { label: 'Easy (< 0.36)', value: diffDist?.easy ?? 0, color: '#54D6A0' },
                { label: 'Medium (0.36–0.65)', value: diffDist?.medium ?? 0, color: '#45D6E8' },
                { label: 'Hard (> 0.65)', value: diffDist?.hard ?? 0, color: '#9B8CFF' },
              ]}
              emptyLabel="No stored variations yet."
            />
          )}
        </GlassCard>
      </div>

      {/* Main workspace tables */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Recent Generation Runs */}
        <GlassCard className="flex flex-col xl:col-span-7">
          <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Recent Generation Runs</h2>
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                Database-backed history from <code className="text-[#45D6E8]/90">/api/v1/runs</code>
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('library')}
              className="btn-ghost shrink-0 whitespace-nowrap text-[12px]"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          {stats.loading ? (
            <div className="space-y-3 p-5">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-14 w-full" />
              ))}
            </div>
          ) : stats.error ? (
            <div className="p-5">
              <ErrorState message={stats.error} onRetry={stats.reload} />
            </div>
          ) : recentRuns.length === 0 ? (
            <EmptyState
              icon={<Sparkles className="h-5 w-5" />}
              title="No persisted generation runs yet"
              description="Generate variations in the workspace to persist runs, provenance, and validation metrics."
              action={
                <button type="button" onClick={() => onNavigate('generate')} className="btn-secondary">
                  Generate questions
                </button>
              }
            />
          ) : (
            <div className="divide-y divide-[#9AAAC0]/12">
              {recentRuns.map((run) => (
                <div
                  key={run.id}
                  className="flex flex-col gap-2 px-5 py-3.5 transition-colors hover:bg-white/[0.02] sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <DomainBadge domain={run.domain} />
                      <span className="truncate text-[13px] font-medium text-[#F3F6FC]">
                        {run.seed_question}
                      </span>
                    </div>
                    <p className="mt-1 text-[12px] text-[#9AAAC0]">
                      <span className="font-mono tabular-nums">{run.accepted_count}/{run.requested_count}</span> accepted ·{' '}
                      dup {(run.duplicate_rate * 100).toFixed(1)}% · {run.question_type} ·{' '}
                      {formatRelativeTime(run.created_at)}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <StatusPill
                      tone={
                        run.verification_status === 'completed'
                          ? 'mint'
                          : run.verification_status === 'partial'
                            ? 'amber'
                            : 'neutral'
                      }
                    >
                      {run.verification_status === 'not_verified' ? 'Unverified' : run.verification_status}
                    </StatusPill>
                    <StatusPill
                      tone={
                        run.status === 'completed'
                          ? 'cyan'
                          : run.status === 'partial'
                            ? 'amber'
                            : run.status === 'failed'
                              ? 'rose'
                              : 'neutral'
                      }
                    >
                      {run.status}
                    </StatusPill>
                  </div>
                </div>
              ))}
            </div>
          )}
        </GlassCard>

        {/* Domain Breakdown + Recent Verifications */}
        <div className="flex flex-col gap-6 xl:col-span-5">
          <GlassCard className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Domain Performance</h2>
                <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                  Accepted variations across {domainList.length || 5} domains
                </p>
              </div>
              <span className="font-mono text-[11px] text-[#6C7F99]">acceptance</span>
            </div>
            {stats.loading ? (
              <Skeleton className="h-36 w-full" />
            ) : (
              <HorizontalBarChart
                data={domainBreakdown.map((d) => ({
                  label: `${d.domain} (${d.runs} runs)`,
                  value: d.accepted,
                  color: '#45D6E8',
                }))}
                formatValue={(v) => `${v} acc`}
                emptyLabel="No domain runs recorded yet."
              />
            )}
          </GlassCard>

          <GlassCard>
            <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
              <div>
                <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Recent Verifications</h2>
                <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
                  Latest PS2 reliability checks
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
            {recentVerifications.length === 0 ? (
              <div className="p-5 text-center text-xs text-[#9AAAC0]">
                No verification reports stored yet.
              </div>
            ) : (
              <div className="divide-y divide-[#9AAAC0]/12">
                {recentVerifications.slice(0, 4).map((vr) => (
                  <div key={vr.id} className="flex items-center justify-between gap-3 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[12.5px] font-medium text-[#F3F6FC]">
                        {vr.question}
                      </p>
                      <p className="mt-0.5 text-[11px] text-[#9AAAC0]">
                        {vr.domain ?? 'General'} · {formatRelativeTime(vr.created_at)}
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[12px] tabular-nums text-[#F3F6FC]">
                      {vr.reliability_score.toFixed(2)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>
      </div>

      {/* Quick actions */}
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
            <p className="text-[13.5px] font-semibold text-[#F3F6FC]">Assessment Builder</p>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Save and reopen assessments linked to persisted generation candidates.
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
            <p className="text-[13.5px] font-semibold text-[#F3F6FC]">Review Queue</p>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Inspect difficulty-shift flags and human-review claim queues.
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
              Check model provider, auth status, and backend configuration.
            </p>
          </div>
        </button>
      </div>

      <InfoCallout tone="cyan" title="Live Database Metrics">
        Every metric and chart on this dashboard is computed directly from SQLite via{' '}
        <code className="text-[#45D6E8]">/api/v1/dashboard/stats</code>. Reliability scores represent heuristic deterministic indicators rather than calibrated truth probabilities.
      </InfoCallout>
    </div>
  )
}
