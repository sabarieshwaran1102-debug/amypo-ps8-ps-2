import { useEffect, useState } from 'react'
import {
  BookOpen,
  ClipboardCheck,
  Download,
  FileStack,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Settings,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import type { HealthResponse, Screen } from '../api'
import { StatusPill } from './ui'

interface NavItem {
  id: Screen
  label: string
  group: 'core' | 'quality' | 'manage'
  icon: React.ComponentType<{ className?: string }>
}

const NAV_ITEMS: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', group: 'core', icon: LayoutDashboard },
  { id: 'generate', label: 'Generate', group: 'core', icon: Sparkles },
  { id: 'assessments', label: 'Assessment Builder', group: 'core', icon: FileStack },
  { id: 'review', label: 'Review Queue', group: 'quality', icon: ClipboardCheck },
  { id: 'verification', label: 'Verification', group: 'quality', icon: ShieldCheck },
  { id: 'library', label: 'Question Library', group: 'manage', icon: BookOpen },
  { id: 'export', label: 'Export Center', group: 'manage', icon: Download },
  { id: 'settings', label: 'Settings', group: 'manage', icon: Settings },
]

const GROUP_LABELS: Record<NavItem['group'], string> = {
  core: 'Authoring',
  quality: 'Quality & Integrity',
  manage: 'Workspace',
}

export const SCREEN_META: Record<Screen, { title: string; section: string }> = {
  dashboard: { title: 'Dashboard', section: 'Overview' },
  generate: { title: 'Question Generation', section: 'Authoring' },
  assessments: { title: 'Assessment Builder', section: 'Authoring' },
  review: { title: 'Review Queue', section: 'Quality & Integrity' },
  verification: { title: 'Verification', section: 'Quality & Integrity' },
  library: { title: 'Question Library', section: 'Workspace' },
  export: { title: 'Export Center', section: 'Workspace' },
  settings: { title: 'Settings & Health', section: 'Workspace' },
}

function BrandMark() {
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#45D6E8]/30 bg-gradient-to-br from-[#45D6E8]/20 to-[#9B8CFF]/16 text-[#45D6E8] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
          <path
            d="M12 3.5L4.5 19.5H8L12 10.6L16 19.5H19.5L12 3.5Z"
            fill="currentColor"
          />
          <circle cx="12" cy="17.2" r="1.9" fill="#9B8CFF" />
        </svg>
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="text-[15px] font-semibold tracking-[0.06em] text-[#F3F6FC]">
            AMYPO
          </span>
        </div>
        <p className="truncate text-[10.5px] font-medium tracking-[0.04em] text-[#9AAAC0]">
          Learning Intelligence
        </p>
      </div>
    </div>
  )
}

function SidebarContent({
  screen,
  onNavigate,
  pendingReviews,
  health,
  healthError,
}: {
  screen: Screen
  onNavigate: (s: Screen) => void
  pendingReviews: number
  health: HealthResponse | null
  healthError: string | null
}) {
  const groups: NavItem['group'][] = ['core', 'quality', 'manage']
  const llmStatus = health?.providers.llm_status
  const dotColor = healthError
    ? 'bg-[#EC7B87]'
    : llmStatus === 'available'
      ? 'bg-[#54D6A0]'
      : llmStatus === 'mock'
        ? 'bg-[#E9B85C]'
        : 'bg-[#6C7F99]'

  const statusText = healthError
    ? 'Backend offline'
    : llmStatus === 'available'
      ? 'Model online'
      : llmStatus === 'mock'
        ? 'Mock provider'
        : health
          ? 'Model offline'
          : 'Connecting…'

  return (
    <div className="flex h-full flex-col px-3.5 py-5">
      <div className="px-2 pb-6">
        <BrandMark />
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto pr-0.5" aria-label="Main navigation">
        {groups.map((group) => (
          <div key={group}>
            <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
              {GROUP_LABELS[group]}
            </p>
            <div className="space-y-0.5">
              {NAV_ITEMS.filter((item) => item.group === group).map((item) => {
                const Icon = item.icon
                const active = screen === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => onNavigate(item.id)}
                    aria-current={active ? 'page' : undefined}
                    className={`group relative flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium transition-colors ${
                      active
                        ? 'bg-[#45D6E8]/10 text-[#F3F6FC]'
                        : 'text-[#9AAAC0] hover:bg-white/[0.04] hover:text-[#F3F6FC]'
                    }`}
                  >
                    {active && (
                      <span
                        className="absolute left-0 top-1.5 bottom-1.5 w-[2px] rounded-full bg-[#45D6E8]"
                        aria-hidden="true"
                      />
                    )}
                    <Icon
                      className={`h-4 w-4 shrink-0 transition-colors ${
                        active
                          ? 'text-[#45D6E8]'
                          : 'text-[#6C7F99] group-hover:text-[#9AAAC0]'
                      }`}
                    />
                    <span className="truncate">{item.label}</span>
                    {item.id === 'review' && pendingReviews > 0 && (
                      <span className="ml-auto inline-flex min-w-[20px] items-center justify-center rounded-full border border-[#E9B85C]/30 bg-[#E9B85C]/12 px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums text-[#E9B85C]">
                        {pendingReviews}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="mt-4 space-y-2.5 border-t border-[#9AAAC0]/12 pt-4">
        <button
          type="button"
          onClick={() => onNavigate('settings')}
          className="flex w-full items-center gap-2.5 rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/55 px-3 py-2.5 text-left transition-colors hover:border-[#9AAAC0]/28"
        >
          <span className={`h-2 w-2 shrink-0 rounded-full ${dotColor}`} aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12px] font-medium text-[#F3F6FC]">
              {health?.providers.llm_model ?? 'AMIGO API'}
            </p>
            <p className="truncate text-[10.5px] text-[#9AAAC0]">{statusText}</p>
          </div>
          {health?.version && (
            <span className="font-mono text-[10px] text-[#6C7F99]">v{health.version}</span>
          )}
        </button>
      </div>
    </div>
  )
}

export function Shell({
  screen,
  onNavigate,
  pendingReviews,
  health,
  healthError,
  onRefreshStatus,
  children,
}: {
  screen: Screen
  onNavigate: (s: Screen) => void
  pendingReviews: number
  health: HealthResponse | null
  healthError: string | null
  onRefreshStatus: () => void
  children: React.ReactNode
}) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const meta = SCREEN_META[screen]

  useEffect(() => {
    if (!mobileOpen) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = prev
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [mobileOpen])

  const handleNav = (target: Screen) => {
    onNavigate(target)
    setMobileOpen(false)
  }

  return (
    <div className="min-h-screen">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>

      {/* Desktop fixed sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[var(--sidebar-w)] border-r border-[#9AAAC0]/14 bg-[#0D1626]/88 backdrop-blur-xl lg:block">
        <SidebarContent
          screen={screen}
          onNavigate={handleNav}
          pendingReviews={pendingReviews}
          health={health}
          healthError={healthError}
        />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-[#060B15]/75 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex w-[272px] max-w-[85vw] flex-col border-r border-[#9AAAC0]/18 bg-[#0D1626]/98 shadow-2xl">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close menu"
              className="absolute right-2.5 top-3.5 flex h-10 w-10 items-center justify-center rounded-lg text-[#9AAAC0] hover:bg-white/5 hover:text-[#F3F6FC]"
            >
              <X className="h-4 w-4" />
            </button>
            <SidebarContent
              screen={screen}
              onNavigate={handleNav}
              pendingReviews={pendingReviews}
              health={health}
              healthError={healthError}
            />
          </aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex min-h-screen flex-col lg:pl-[var(--sidebar-w)]">
        {/* Sticky top navigation bar */}
        <header className="sticky top-0 z-20 flex h-[var(--topbar-h)] items-center justify-between gap-4 border-b border-[#9AAAC0]/14 bg-[#0B1220]/76 px-4 backdrop-blur-xl sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-lg border border-[#9AAAC0]/18 bg-[#172438]/60 text-[#F3F6FC] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex min-w-0 items-center gap-2 text-[13px]">
              <span className="hidden text-[#6C7F99] sm:inline">{meta.section}</span>
              <span className="hidden text-[#6C7F99]/60 sm:inline">/</span>
              <span className="truncate font-medium text-[#F3F6FC]">{meta.title}</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {healthError ? (
              <StatusPill tone="rose" dot>
                API Offline
              </StatusPill>
            ) : health ? (
              <StatusPill
                tone={
                  health.database === 'ok'
                    ? health.providers.llm_status === 'available'
                      ? 'mint'
                      : 'amber'
                    : 'rose'
                }
                dot
                className="hidden sm:inline-flex"
              >
                {health.providers.llm_status === 'available'
                  ? 'Live Model'
                  : health.providers.llm_status === 'mock'
                    ? 'Mock Mode'
                    : 'LLM Offline'}
              </StatusPill>
            ) : null}

            <button
              type="button"
              onClick={onRefreshStatus}
              title="Refresh system status"
              aria-label="Refresh system status"
              className="flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-lg border border-[#9AAAC0]/16 bg-[#172438]/55 text-[#9AAAC0] transition-colors hover:border-[#9AAAC0]/30 hover:text-[#F3F6FC] sm:h-9 sm:w-9"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8"
        >
          {children}
        </main>
      </div>
    </div>
  )
}
