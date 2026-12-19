import { useMemo, useState } from 'react'
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  RefreshCw,
  RotateCcw,
  Search,
  XCircle,
} from 'lucide-react'
import { fetchReviews, updateReview, useApi } from '../api'
import type { ReviewItem } from '../api'
import {
  DomainBadge,
  EmptyState,
  ErrorState,
  GlassCard,
  Modal,
  PageHeader,
  ScoreBar,
  Skeleton,
  Spinner,
  StatusPill,
  formatRelativeTime,
  formatReviewReason,
} from '../components/ui'
import { useToast } from '../components/Toast'

export function ReviewQueue({ onStatusChange }: { onStatusChange?: () => void }) {
  const toast = useToast()
  const { data, loading, error, reload } = useApi(fetchReviews)
  const reviews = data?.reviews ?? []

  const [filterStatus, setFilterStatus] = useState<'all' | 'pending' | 'approved' | 'rejected'>('all')
  const [query, setQuery] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const PAGE_SIZE = 25

  const counts = useMemo(
    () => ({
      all: reviews.length,
      pending: reviews.filter((r) => r.status === 'pending').length,
      approved: reviews.filter((r) => r.status === 'approved').length,
      rejected: reviews.filter((r) => r.status === 'rejected').length,
    }),
    [reviews],
  )

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return reviews.filter((item) => {
      if (filterStatus !== 'all' && item.status !== filterStatus) return false
      if (
        q &&
        !item.question.toLowerCase().includes(q) &&
        !(item.domain ?? '').toLowerCase().includes(q) &&
        !item.reason.toLowerCase().includes(q)
      ) {
        return false
      }
      return true
    })
  }, [reviews, filterStatus, query])

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pagedItems = useMemo(
    () => filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [filtered, safePage],
  )

  const selectedItem = reviews.find((r) => r.id === selectedId) ?? null

  const handleDecision = async (
    id: string,
    status: 'pending' | 'approved' | 'rejected',
  ) => {
    setUpdatingId(id)
    try {
      await updateReview(id, status)
      toast.success(
        status === 'approved'
          ? 'Review approved'
          : status === 'rejected'
            ? 'Review rejected'
            : 'Returned to pending',
        `Item #${id.slice(0, 8)} updated.`,
      )
      reload()
      onStatusChange?.()
    } catch (err) {
      toast.error(
        'Update failed',
        err instanceof Error ? err.message : 'Unable to update review item.',
      )
    } finally {
      setUpdatingId(null)
    }
  }

  return (
    <div className="page-enter space-y-6">
      <PageHeader
        eyebrow="Quality & Integrity"
        title="Review Queue"
        description="Inspect low-confidence or flagged variations persisted by the generation pipeline and record approve/reject decisions via PATCH /api/v1/reviews/{id}."
        actions={
          <button type="button" onClick={reload} className="btn-secondary">
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        }
      />

      {error && <ErrorState message={error} onRetry={reload} />}

      {/* Filter & search bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {(['all', 'pending', 'approved', 'rejected'] as const).map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => {
                setFilterStatus(status)
                setPage(1)
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-[12.5px] font-medium capitalize transition-colors ${
                filterStatus === status
                  ? 'border-[#45D6E8]/35 bg-[#45D6E8]/12 text-[#F3F6FC]'
                  : 'border-[#9AAAC0]/14 bg-[#172438]/40 text-[#9AAAC0] hover:text-[#F3F6FC]'
              }`}
            >
              {status}
              <span className="font-mono text-[11px] tabular-nums opacity-75">
                {counts[status]}
              </span>
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 z-10 h-3.5 w-3.5 -translate-y-1/2 text-[#6C7F99]" />
          <input
            type="search"
            className="amypo-input py-1.5 pl-9 text-[12.5px]"
            placeholder="Search question, domain, reason…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setPage(1)
            }}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        <GlassCard
          className={`overflow-hidden ${selectedItem ? 'xl:col-span-7' : 'xl:col-span-12'}`}
        >
          {loading ? (
            <div className="space-y-3 p-5">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-16 w-full" />
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <EmptyState
              icon={<ClipboardCheck className="h-5 w-5" />}
              title="No review items match"
              description={
                reviews.length === 0
                  ? 'No low-confidence or flagged variations are currently stored in the backend review queue.'
                  : 'Adjust your status filter or search query to view matching items.'
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[12.5px]">
                <thead className="border-b border-[#9AAAC0]/14 bg-[#0B1220]/45 text-[11px] uppercase tracking-wider text-[#6C7F99]">
                  <tr>
                    <th className="px-4 py-3">Domain</th>
                    <th className="px-4 py-3">Question</th>
                    <th className="hidden px-4 py-3 md:table-cell">Reason</th>
                    <th className="px-4 py-3 text-right">Confidence</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#9AAAC0]/10">
                  {pagedItems.map((item) => {
                    const isSelected = selectedItem?.id === item.id
                    return (
                      <tr
                        key={item.id}
                        onClick={() => setSelectedId(item.id)}
                        className={`cursor-pointer transition-colors ${
                          isSelected
                            ? 'bg-[#45D6E8]/8'
                            : 'hover:bg-white/[0.025]'
                        }`}
                      >
                        <td className="px-4 py-3 align-top">
                          <DomainBadge domain={item.domain} />
                        </td>
                        <td className="max-w-sm px-4 py-3 align-top">
                          <p className="line-clamp-2 text-[#F3F6FC]">{item.question}</p>
                          <p className="mt-1 text-[11px] text-[#6C7F99]">
                            {item.question_type ?? 'quantitative'} ·{' '}
                            {formatRelativeTime(item.created_at)}
                          </p>
                        </td>
                        <td className="hidden max-w-[200px] px-4 py-3 align-top text-[#9AAAC0] md:table-cell">
                          <span className="line-clamp-2">{formatReviewReason(item.reason)}</span>
                        </td>
                        <td className="px-4 py-3 text-right align-top font-mono tabular-nums text-[#F3F6FC]">
                          {(item.confidence_score * 100).toFixed(0)}%
                        </td>
                        <td className="px-4 py-3 align-top">
                          <StatusPill
                            tone={
                              item.status === 'approved'
                                ? 'mint'
                                : item.status === 'rejected'
                                  ? 'rose'
                                  : 'amber'
                            }
                            dot
                          >
                            {item.status}
                          </StatusPill>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {!loading && filtered.length > PAGE_SIZE && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#9AAAC0]/14 px-4 py-3 text-[12px] text-[#9AAAC0]">
              <span className="tabular-nums">
                Showing {(safePage - 1) * PAGE_SIZE + 1}–
                {Math.min(safePage * PAGE_SIZE, filtered.length)} of {filtered.length}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="btn-secondary px-2.5 py-1 text-[12px]"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <span className="font-mono text-[11.5px] tabular-nums text-[#F3F6FC]">
                  {safePage} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="btn-secondary px-2.5 py-1 text-[12px]"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </GlassCard>

        {/* Desktop inline inspector */}
        {selectedItem && (
          <GlassCard className="hidden p-5 xl:col-span-5 xl:block">
            <ReviewDetail
              item={selectedItem}
              updating={updatingId === selectedItem.id}
              onClose={() => setSelectedId(null)}
              onDecision={(s) => handleDecision(selectedItem.id, s)}
            />
          </GlassCard>
        )}
      </div>

      {/* Mobile / tablet modal inspector */}
      <div className="xl:hidden">
        <Modal
          open={Boolean(selectedItem)}
          onClose={() => setSelectedId(null)}
          title={selectedItem ? `Review #${selectedItem.id.slice(0, 8)}` : 'Review Item'}
          subtitle={selectedItem?.domain ?? undefined}
        >
          {selectedItem && (
            <ReviewDetail
              item={selectedItem}
              updating={updatingId === selectedItem.id}
              onDecision={(s) => handleDecision(selectedItem.id, s)}
            />
          )}
        </Modal>
      </div>
    </div>
  )
}

function ReviewDetail({
  item,
  updating,
  onClose,
  onDecision,
}: {
  item: ReviewItem
  updating: boolean
  onClose?: () => void
  onDecision: (status: 'pending' | 'approved' | 'rejected') => void
}) {
  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-2 border-b border-[#9AAAC0]/14 pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <DomainBadge domain={item.domain} />
            <StatusPill tone="neutral">{item.question_type ?? 'quantitative'}</StatusPill>
            <StatusPill
              tone={
                item.status === 'approved'
                  ? 'mint'
                  : item.status === 'rejected'
                    ? 'rose'
                    : 'amber'
              }
            >
              {item.status}
            </StatusPill>
          </div>
          <p className="mt-1.5 font-mono text-[11px] text-[#6C7F99]">ID: {item.id}</p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="btn-ghost px-2 py-1 text-[12px]"
          >
            Close
          </button>
        )}
      </div>

      <div>
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
          Question
        </h3>
        <p className="mt-1.5 text-[13.5px] leading-relaxed text-[#F3F6FC]">
          {item.question}
        </p>
      </div>

      <div className="rounded-xl border border-[#9AAAC0]/14 bg-[#0B1220]/65 p-3.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
          Answer Key
        </h3>
        <p className="mt-1.5 whitespace-pre-wrap text-[12.5px] leading-relaxed text-[#D7E1EE]">
          {item.answer_key}
        </p>
      </div>

      <div className="rounded-xl border border-[#E9B85C]/25 bg-[#E9B85C]/8 p-3 text-[12.5px] text-[#F1DBA9]">
        <span className="font-semibold text-[#E9B85C]">Flagged reason: </span>
        {formatReviewReason(item.reason)}
      </div>

      <div className="space-y-2">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#6C7F99]">
          Validation Scores
        </h3>
        <ScoreBar label="Difficulty" value={item.scores.difficulty} tone="cyan" />
        <ScoreBar label="Objective" value={item.scores.objective} tone="mint" />
        <ScoreBar label="Bloom" value={item.scores.bloom} tone="violet" />
        <ScoreBar label="Duplicate" value={item.scores.duplicate} tone="amber" />
        <ScoreBar label="Confidence" value={item.confidence_score} tone="cyan" />
      </div>

      <div className="flex flex-wrap gap-2 border-t border-[#9AAAC0]/14 pt-4">
        <button
          type="button"
          disabled={updating || item.status === 'approved'}
          onClick={() => onDecision('approved')}
          className="btn-success flex-1"
        >
          {updating ? <Spinner className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-4 w-4" />}
          Approve
        </button>
        <button
          type="button"
          disabled={updating || item.status === 'rejected'}
          onClick={() => onDecision('rejected')}
          className="btn-danger flex-1"
        >
          {updating ? <Spinner className="h-3.5 w-3.5" /> : <XCircle className="h-4 w-4" />}
          Reject
        </button>
        {item.status !== 'pending' && (
          <button
            type="button"
            disabled={updating}
            onClick={() => onDecision('pending')}
            className="btn-secondary"
            title="Return to pending"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    </div>
  )
}
