/**
 * Lightweight, dependency-free SVG chart components for database-driven metrics.
 * All values come directly from real backend aggregates — never fabricated.
 */

export interface BarDatum {
  label: string
  value: number
  secondary?: number
  color?: string
}

export function HorizontalBarChart({
  data,
  emptyLabel = 'No data available yet.',
  formatValue = (v: number) => String(v),
}: {
  data: BarDatum[]
  emptyLabel?: string
  formatValue?: (v: number) => string
}) {
  if (!data.length || data.every((d) => d.value === 0)) {
    return (
      <div className="flex h-36 items-center justify-center text-xs text-[var(--text-muted)]">
        {emptyLabel}
      </div>
    )
  }
  const maxVal = Math.max(...data.map((d) => d.value), 1)
  return (
    <div className="space-y-3">
      {data.map((item) => {
        const pct = Math.max(0, Math.min(100, (item.value / maxVal) * 100))
        return (
          <div key={item.label} className="space-y-1">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="truncate text-[var(--text-secondary)]">{item.label}</span>
              <span className="shrink-0 font-mono tabular-nums text-[var(--text-primary)]">
                {formatValue(item.value)}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.06]">
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{
                  width: `${pct}%`,
                  background: item.color ?? 'var(--cyan)',
                }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function TrendColumnChart({
  data,
  emptyLabel = 'No historical trend records yet.',
}: {
  data: Array<{ date: string; accepted: number; requested: number; runs: number }>
  emptyLabel?: string
}) {
  if (!data.length) {
    return (
      <div className="flex h-44 items-center justify-center text-xs text-[var(--text-muted)]">
        {emptyLabel}
      </div>
    )
  }
  const maxVal = Math.max(...data.map((d) => Math.max(d.accepted, d.requested)), 1)
  return (
    <div className="flex h-44 flex-col justify-end gap-2">
      <div className="flex flex-1 items-end gap-1.5 sm:gap-2">
        {data.map((d) => {
          const reqH = Math.max(4, (d.requested / maxVal) * 100)
          const accH = Math.max(d.accepted > 0 ? 4 : 0, (d.accepted / maxVal) * 100)
          return (
            <div
              key={d.date}
              className="group relative flex h-full flex-1 flex-col items-center justify-end"
              title={`${d.date}: ${d.runs} run(s), ${d.accepted}/${d.requested} accepted`}
            >
              <div className="relative flex h-full w-full max-w-[32px] items-end justify-center gap-0.5">
                <div
                  className="w-1/2 rounded-t bg-white/15 transition-all"
                  style={{ height: `${reqH}%` }}
                />
                <div
                  className="w-1/2 rounded-t bg-[var(--cyan)]/85 transition-all group-hover:bg-[var(--cyan)]"
                  style={{ height: `${accH}%` }}
                />
              </div>
              <span className="mt-1.5 hidden text-[10px] font-mono text-[var(--text-muted)] sm:block">
                {d.date.slice(5)}
              </span>
            </div>
          )
        })}
      </div>
      <div className="flex items-center gap-4 border-t border-[var(--border)] pt-2 text-[11px] text-[var(--text-muted)]">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2 w-2 rounded-sm bg-white/20" />
          Requested
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2 w-2 rounded-sm bg-[var(--cyan)]" />
          Accepted
        </span>
      </div>
    </div>
  )
}

export function DonutBreakdown({
  segments,
  centerLabel,
  centerValue,
}: {
  segments: Array<{ label: string; value: number; color: string }>
  centerLabel: string
  centerValue: string | number
}) {
  const total = segments.reduce((acc, s) => acc + s.value, 0)
  const radius = 38
  const circumference = 2 * Math.PI * radius
  let cumulative = 0

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-28 w-28 shrink-0">
        <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90" aria-label={centerLabel}>
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke="rgba(255,255,255,0.06)"
            strokeWidth="12"
          />
          {total > 0 &&
            segments
              .filter((s) => s.value > 0)
              .map((seg) => {
                const dash = (seg.value / total) * circumference
                const offset = -cumulative
                cumulative += dash
                return (
                  <circle
                    key={seg.label}
                    cx="50"
                    cy="50"
                    r={radius}
                    fill="none"
                    stroke={seg.color}
                    strokeWidth="12"
                    strokeDasharray={`${dash} ${circumference}`}
                    strokeDashoffset={offset}
                  />
                )
              })}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
            {centerValue}
          </span>
          <span className="text-[10px] text-[var(--text-muted)]">{centerLabel}</span>
        </div>
      </div>
      <div className="w-full space-y-1.5">
        {segments.map((seg) => (
          <div key={seg.label} className="flex items-center justify-between gap-2 text-xs">
            <span className="inline-flex min-w-0 items-center gap-2 text-[var(--text-secondary)]">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: seg.color }}
              />
              <span className="truncate">{seg.label}</span>
            </span>
            <span className="shrink-0 font-mono tabular-nums text-[var(--text-primary)]">
              {seg.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
