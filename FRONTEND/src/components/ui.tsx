import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Check,
  Copy,
  Info,
  Loader2,
  RefreshCw,
  X,
} from 'lucide-react'

export type Tone = 'cyan' | 'violet' | 'mint' | 'amber' | 'rose' | 'neutral'

const TONE_CLASSES: Record<Tone, string> = {
  cyan: 'bg-[#45D6E8]/12 text-[#45D6E8] border-[#45D6E8]/26',
  violet: 'bg-[#9B8CFF]/12 text-[#B4A8FF] border-[#9B8CFF]/28',
  mint: 'bg-[#54D6A0]/12 text-[#54D6A0] border-[#54D6A0]/26',
  amber: 'bg-[#E9B85C]/12 text-[#E9B85C] border-[#E9B85C]/26',
  rose: 'bg-[#EC7B87]/12 text-[#EC7B87] border-[#EC7B87]/28',
  neutral: 'bg-[#9AAAC0]/10 text-[#9AAAC0] border-[#9AAAC0]/20',
}

export function StatusPill({
  children,
  tone = 'neutral',
  dot = false,
  className = '',
}: {
  children: React.ReactNode
  tone?: Tone
  dot?: boolean
  className?: string
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${TONE_CLASSES[tone]} ${className}`}
    >
      {dot && (
        <span
          className="h-1.5 w-1.5 rounded-full bg-current"
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  )
}

const DOMAIN_META: Record<string, { short: string; tone: Tone }> = {
  Physics: { short: 'PHY', tone: 'cyan' },
  'Computer Science': { short: 'CS', tone: 'violet' },
  Mathematics: { short: 'MATH', tone: 'mint' },
  'Electrical Engineering': { short: 'EE', tone: 'amber' },
  Chemistry: { short: 'CHEM', tone: 'rose' },
}

export function DomainBadge({ domain }: { domain: string | null | undefined }) {
  const safe = domain?.trim() || 'General'
  const meta = DOMAIN_META[safe] ?? {
    short: safe.slice(0, 4).toUpperCase(),
    tone: 'neutral' as Tone,
  }
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider ${TONE_CLASSES[meta.tone]}`}
    >
      {meta.short}
    </span>
  )
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string
  title: string
  description?: string
  actions?: React.ReactNode
}) {
  return (
    <header className="mb-7 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#45D6E8]/85">
            {eyebrow}
          </p>
        )}
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-[#F3F6FC] sm:text-[28px]">
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 max-w-2xl text-[13.5px] leading-relaxed text-[#9AAAC0]">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2.5">{actions}</div>
      )}
    </header>
  )
}

export function GlassCard({
  children,
  className = '',
}: {
  children: React.ReactNode
  className?: string
}) {
  return <div className={`glass-panel ${className}`}>{children}</div>
}

export function MetricCard({
  label,
  value,
  sublabel,
  icon,
  tone = 'cyan',
  loading = false,
  footer,
}: {
  label: string
  value: React.ReactNode
  sublabel?: React.ReactNode
  icon: React.ReactNode
  tone?: Tone
  loading?: boolean
  footer?: React.ReactNode
}) {
  const iconTone: Record<Tone, string> = {
    cyan: 'text-[#45D6E8] bg-[#45D6E8]/10 border-[#45D6E8]/20',
    violet: 'text-[#B4A8FF] bg-[#9B8CFF]/10 border-[#9B8CFF]/20',
    mint: 'text-[#54D6A0] bg-[#54D6A0]/10 border-[#54D6A0]/20',
    amber: 'text-[#E9B85C] bg-[#E9B85C]/10 border-[#E9B85C]/20',
    rose: 'text-[#EC7B87] bg-[#EC7B87]/10 border-[#EC7B87]/20',
    neutral: 'text-[#9AAAC0] bg-[#9AAAC0]/10 border-[#9AAAC0]/20',
  }

  return (
    <div className="glass-panel flex h-full flex-col justify-between p-5 transition-colors hover:border-[#9AAAC0]/24">
      <div className="flex items-start justify-between gap-3">
        <span className="text-[12.5px] font-medium text-[#9AAAC0]">{label}</span>
        <span
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${iconTone[tone]}`}
        >
          {icon}
        </span>
      </div>
      <div className="mt-4">
        {loading ? (
          <>
            <Skeleton className="h-7 w-24" />
            <Skeleton className="mt-2.5 h-3.5 w-32" />
          </>
        ) : (
          <>
            <div className="tabular-nums text-[22px] font-semibold tracking-[-0.02em] text-[#F3F6FC]">
              {value}
            </div>
            {sublabel && (
              <div className="mt-1.5 text-[12px] text-[#9AAAC0]">{sublabel}</div>
            )}
          </>
        )}
      </div>
      {footer && <div className="mt-3.5 border-t border-[#9AAAC0]/12 pt-3">{footer}</div>}
    </div>
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`skeleton-shimmer ${className}`} aria-hidden="true" />
}

export function Spinner({ className = 'h-4 w-4' }: { className?: string }) {
  return <Loader2 className={`animate-spin ${className}`} aria-hidden="true" />
}

export function ErrorState({
  title = 'Unable to load data',
  message,
  onRetry,
}: {
  title?: string
  message: string
  onRetry?: () => void
}) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-3 rounded-xl border border-[#EC7B87]/30 bg-[#EC7B87]/8 p-4 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#EC7B87]" />
        <div>
          <p className="text-[13px] font-semibold text-[#F3F6FC]">{title}</p>
          <p className="mt-0.5 text-[12.5px] leading-relaxed text-[#E7B5BC]">
            {message}
          </p>
        </div>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary shrink-0 self-start sm:self-center">
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  )
}

export function InfoCallout({
  title,
  children,
  tone = 'cyan',
}: {
  title?: string
  children: React.ReactNode
  tone?: 'cyan' | 'violet' | 'amber'
}) {
  const styles = {
    cyan: {
      wrap: 'border-[#45D6E8]/22 bg-[#45D6E8]/7 text-[#C9ECF2]',
      icon: <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#45D6E8]" />,
    },
    violet: {
      wrap: 'border-[#9B8CFF]/24 bg-[#9B8CFF]/7 text-[#DDD8FF]',
      icon: <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#B4A8FF]" />,
    },
    amber: {
      wrap: 'border-[#E9B85C]/26 bg-[#E9B85C]/8 text-[#F3DCAB]',
      icon: <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#E9B85C]" />,
    },
  }[tone]

  return (
    <div className={`flex items-start gap-3 rounded-xl border px-3.5 py-3 text-[12.5px] leading-relaxed ${styles.wrap}`}>
      {styles.icon}
      <div className="min-w-0 flex-1">
        {title && <p className="mb-0.5 font-semibold text-[#F3F6FC]">{title}</p>}
        <div>{children}</div>
      </div>
    </div>
  )
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[#45D6E8]/20 bg-[#45D6E8]/8 text-[#45D6E8]">
        {icon}
      </div>
      <h3 className="text-[15px] font-semibold text-[#F3F6FC]">{title}</h3>
      <p className="mt-1.5 max-w-md text-[13px] leading-relaxed text-[#9AAAC0]">
        {description}
      </p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function ScoreBar({
  label,
  value,
  tone = 'cyan',
}: {
  label: string
  value: number | null | undefined
  tone?: 'cyan' | 'violet' | 'mint' | 'amber' | 'rose'
}) {
  const fill = {
    cyan: 'bg-[#45D6E8]',
    violet: 'bg-[#9B8CFF]',
    mint: 'bg-[#54D6A0]',
    amber: 'bg-[#E9B85C]',
    rose: 'bg-[#EC7B87]',
  }[tone]

  const clamped = value != null ? Math.max(0, Math.min(1, value)) : 0

  return (
    <div className="flex items-center gap-3">
      <span className="w-24 shrink-0 text-[12px] text-[#9AAAC0]">{label}</span>
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[#9AAAC0]/14">
        <div
          className={`h-full rounded-full transition-all duration-300 ${fill}`}
          style={{ width: `${clamped * 100}%` }}
        />
      </div>
      <span className="w-10 shrink-0 text-right font-mono text-[11.5px] tabular-nums text-[#F3F6FC]">
        {value != null ? value.toFixed(2) : '—'}
      </span>
    </div>
  )
}

export function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      // Ignore clipboard failure
    }
  }

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="btn-ghost px-2 py-1 text-[11.5px]"
      aria-label={copied ? 'Copied' : label}
    >
      {copied ? (
        <>
          <Check className="h-3.5 w-3.5 text-[#54D6A0]" />
          <span className="text-[#54D6A0]">Copied</span>
        </>
      ) : (
        <>
          <Copy className="h-3.5 w-3.5" />
          <span>{label}</span>
        </>
      )}
    </button>
  )
}

export function Modal({
  open,
  onClose,
  title,
  subtitle,
  children,
  maxWidth = 'max-w-2xl',
}: {
  open: boolean
  onClose: () => void
  title: string
  subtitle?: string
  children: React.ReactNode
  maxWidth?: string
}) {
  useEffect(() => {
    if (!open) return
    const previousFocus = document.activeElement as HTMLElement | null
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      if (previousFocus && typeof previousFocus.focus === 'function') {
        previousFocus.focus()
      }
    }
  }, [open, onClose])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#060B15]/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div
        className={`glass-panel-strong flex max-h-[88vh] w-full flex-col overflow-hidden ${maxWidth}`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[#9AAAC0]/14 px-5 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-[#F3F6FC]">{title}</h2>
            {subtitle && (
              <p className="mt-0.5 text-[12px] text-[#9AAAC0]">{subtitle}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-lg p-1.5 text-[#9AAAC0] transition-colors hover:bg-white/5 hover:text-[#F3F6FC]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
      </div>
    </div>
  )
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  const diffSec = Math.round((Date.now() - date.getTime()) / 1000)
  if (diffSec < 60) return 'just now'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/** Normalize legacy Python-list repr strings stored in review_items.reason. */
export function formatReviewReason(raw: string | null | undefined): string {
  if (!raw) return 'Flagged for review'
  let text = raw.trim()
  const listMatch = text.match(/^(.*?:\s*)\[(.*)\]$/)
  if (listMatch) {
    const prefix = listMatch[1].trim()
    const inner = listMatch[2]
    const parts = Array.from(inner.matchAll(/'((?:\\.|[^'])*)'|"((?:\\.|[^"])*)"/g))
      .map((m) => (m[1] ?? m[2] ?? '').replace(/\\'/g, "'").replace(/\\"/g, '"').trim())
      .filter(Boolean)
    if (parts.length > 0) {
      const joined = parts.join('; ')
      text = joined.toLowerCase().startsWith(prefix.toLowerCase()) ? joined : `${prefix} ${joined}`
    }
  }
  return text.replace(/^(Difficulty shift flag:\s*){2,}/i, 'Difficulty shift flag: ')
}

/** Parse MCQ options from either array format or backend pipe-delimited string. */
export function parseMcqOptions(options: unknown): string[] {
  if (Array.isArray(options)) {
    return options.map((o) => String(o).trim()).filter(Boolean)
  }
  if (typeof options === 'string') {
    const trimmed = options.trim()
    if (!trimmed) return []
    const sep = trimmed.includes('|') ? '|' : '\n'
    return trimmed
      .split(sep)
      .map((o) => o.trim())
      .filter(Boolean)
  }
  return []
}
