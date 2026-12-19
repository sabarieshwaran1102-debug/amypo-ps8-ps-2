import {
  Cpu,
  Database,
  RefreshCw,
  Server,
  ShieldCheck,
} from 'lucide-react'
import { fetchHealth, fetchVerificationHealth, useApi } from '../api'
import {
  ErrorState,
  GlassCard,
  InfoCallout,
  PageHeader,
  Skeleton,
  StatusPill,
} from '../components/ui'

function providerTone(status?: string): 'mint' | 'amber' | 'rose' | 'neutral' {
  if (status === 'available') return 'mint'
  if (status === 'mock') return 'amber'
  if (status === 'unavailable') return 'rose'
  return 'neutral'
}

function providerLabel(status?: string): string {
  if (status === 'available') return 'Online'
  if (status === 'mock') return 'Mock mode'
  if (status === 'unavailable') return 'Offline'
  return 'Unknown'
}

export function Settings({ onRefreshGlobal }: { onRefreshGlobal?: () => void }) {
  const health = useApi(fetchHealth)
  const vHealth = useApi(fetchVerificationHealth)

  const handleRefresh = () => {
    health.reload()
    vHealth.reload()
    onRefreshGlobal?.()
  }

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Settings & System Health"
        description="Read-only runtime diagnostics reported by the FastAPI backend. Configuration is managed server-side via environment variables (.env)."
        actions={
          <button type="button" onClick={handleRefresh} className="btn-secondary">
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh diagnostics
          </button>
        }
      />

      {health.error && (
        <ErrorState
          title="Health endpoint unreachable"
          message={health.error}
          onRetry={handleRefresh}
        />
      )}

      {/* Provider cards */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <GlassCard className="p-5">
          <div className="flex items-start justify-between gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#45D6E8]/24 bg-[#45D6E8]/10 text-[#45D6E8]">
              <Cpu className="h-5 w-5" />
            </span>
            {health.loading ? (
              <Skeleton className="h-5 w-20 rounded-full" />
            ) : (
              <StatusPill tone={providerTone(health.data?.providers.llm_status)} dot>
                {providerLabel(health.data?.providers.llm_status)}
              </StatusPill>
            )}
          </div>
          <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            LLM Provider
          </p>
          <h2 className="mt-1 text-[17px] font-semibold text-[#F3F6FC]">
            {health.loading ? 'Checking…' : health.data?.providers.llm_provider ?? '—'}
          </h2>
          <p className="mt-1 inline-block rounded-md border border-[#9AAAC0]/14 bg-[#0B1220]/60 px-2 py-0.5 font-mono text-[12px] text-[#C9D6E8]">
            {health.data?.providers.llm_model ?? '—'}
          </p>
        </GlassCard>

        <GlassCard className="p-5">
          <div className="flex items-start justify-between gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#9B8CFF]/24 bg-[#9B8CFF]/10 text-[#B4A8FF]">
              <Server className="h-5 w-5" />
            </span>
            {health.loading ? (
              <Skeleton className="h-5 w-20 rounded-full" />
            ) : (
              <StatusPill tone={providerTone(health.data?.providers.embedding_status)} dot>
                {providerLabel(health.data?.providers.embedding_status)}
              </StatusPill>
            )}
          </div>
          <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            Embedding Provider
          </p>
          <h2 className="mt-1 text-[17px] font-semibold text-[#F3F6FC]">
            {health.loading ? 'Checking…' : health.data?.providers.embedding_provider ?? '—'}
          </h2>
          <p className="mt-1 inline-block rounded-md border border-[#9AAAC0]/14 bg-[#0B1220]/60 px-2 py-0.5 font-mono text-[12px] text-[#C9D6E8]">
            {health.data?.providers.embedding_model ?? '—'}
          </p>
        </GlassCard>

        <GlassCard className="p-5">
          <div className="flex items-start justify-between gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#54D6A0]/24 bg-[#54D6A0]/10 text-[#54D6A0]">
              <Database className="h-5 w-5" />
            </span>
            <StatusPill tone={health.data?.database === 'ok' ? 'mint' : 'rose'} dot>
              {health.data?.database === 'ok' ? 'Connected' : health.loading ? 'Checking' : 'Error'}
            </StatusPill>
          </div>
          <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            Persistence Layer
          </p>
          <h2 className="mt-1 text-[17px] font-semibold text-[#F3F6FC]">
            SQLite Database (WAL)
          </h2>
          <p className="mt-1 text-[12.5px] text-[#9AAAC0]">
            Persists generation runs, accepted/rejected candidates, RAG evidence, background jobs, assessments, verification reports, claim history, and repairs.
          </p>
        </GlassCard>

        <GlassCard className="p-5">
          <div className="flex items-start justify-between gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#45D6E8]/24 bg-[#45D6E8]/10 text-[#45D6E8]">
              <ShieldCheck className="h-5 w-5" />
            </span>
            <StatusPill tone={vHealth.data?.status === 'available' ? 'mint' : 'neutral'} dot>
              {vHealth.data?.status ?? (vHealth.loading ? 'Checking' : 'Unavailable')}
            </StatusPill>
          </div>
          <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
            Verification Subsystem (PS2)
          </p>
          <h2 className="mt-1 text-[17px] font-semibold text-[#F3F6FC]">
            {vHealth.data ? `Mode: ${vHealth.data.mode}` : '—'}
          </h2>
          <p className="mt-1 text-[12.5px] text-[#9AAAC0]">
            Official PS2 aliases supported:{' '}
            <strong className="text-[#F3F6FC]">
              {vHealth.data?.official_ps2_aliases_supported ? 'Yes (response_text / source_context)' : 'Checking…'}
            </strong>
          </p>
        </GlassCard>
      </div>

      {/* Read-only runtime config table */}
      <GlassCard className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-[#9AAAC0]/14 px-5 py-4">
          <div>
            <h2 className="text-[15px] font-semibold text-[#F3F6FC]">Runtime Metadata</h2>
            <p className="mt-0.5 text-[12px] text-[#9AAAC0]">
              Live values returned by <code>GET /api/v1/health</code>.
            </p>
          </div>
          <StatusPill tone="neutral">Read only</StatusPill>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-[#9AAAC0]/12 bg-[#0B1220]/45 text-[11px] uppercase tracking-wider text-[#6C7F99]">
              <tr>
                <th className="px-5 py-3">Key</th>
                <th className="px-5 py-3">Value</th>
                <th className="px-5 py-3">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#9AAAC0]/10">
              {[
                ['API_VERSION', health.data?.version ?? '—', 'FastAPI service version'],
                ['ENVIRONMENT', health.data?.environment ?? '—', 'Active runtime environment'],
                ['RELEASE_PHASE', health.data?.phase ?? '—', 'Platform release descriptor'],
                ['AUTH_ENABLED', health.data ? String(health.data.auth_enabled ?? false) : '—', 'Optional bcrypt+HS256 RBAC enforcement'],
                ['RATE_LIMIT_ENABLED', health.data ? String(health.data.rate_limit_enabled ?? false) : '—', 'Per-client sliding-window rate limiter'],
                ['LLM_PROVIDER', health.data?.providers.llm_provider ?? '—', 'Active language model backend'],
                ['LLM_MODEL', health.data?.providers.llm_model ?? '—', 'Configured generation model identifier'],
                ['EMBEDDING_PROVIDER', health.data?.providers.embedding_provider ?? '—', 'Active embedding backend'],
                ['EMBEDDING_MODEL', health.data?.providers.embedding_model ?? '—', 'Configured embedding model identifier'],
                ['DATABASE_STATUS', health.data?.database ?? '—', 'Live SQLite connectivity probe'],
              ].map(([key, value, desc]) => (
                <tr key={key}>
                  <td className="px-5 py-3 font-mono text-[12px] text-[#45D6E8]/90">{key}</td>
                  <td className="px-5 py-3 font-mono text-[12px] text-[#F3F6FC]">{value}</td>
                  <td className="px-5 py-3 text-[#9AAAC0]">{desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassCard>

      <InfoCallout tone="violet" title="Remaining Architectural Notes">
        <ul className="mt-1 list-disc space-y-1 pl-4 text-[12.5px]">
          <li><code>mock</code> provider mode is strictly for deterministic testing and offline demos — set <code>LLM_PROVIDER=ollama</code> for local open-weight model inference.</li>
          <li><code>AUTH_ENABLED</code> defaults to <code>false</code> for backward compatibility with unauthenticated PS8/PS2 evaluations; enable it in multi-user deployments with a strong <code>SECRET_KEY</code>.</li>
          <li>Generated coding questions are validated structurally/syntactically; untrusted user code is never executed directly on the host machine.</li>
          <li>All verification reliability scores and NLI outputs are uncalibrated heuristic indicators, not statistically calibrated truth probabilities.</li>
        </ul>
      </InfoCallout>
    </div>
  )
}
