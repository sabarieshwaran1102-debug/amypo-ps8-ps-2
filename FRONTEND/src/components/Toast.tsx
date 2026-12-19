import { createContext, useCallback, useContext, useState } from 'react'
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react'

type ToastTone = 'success' | 'error' | 'info'

interface ToastItem {
  id: number
  tone: ToastTone
  title: string
  description?: string
}

interface ToastContextValue {
  push: (tone: ToastTone, title: string, description?: string) => void
  success: (title: string, description?: string) => void
  error: (title: string, description?: string) => void
  info: (title: string, description?: string) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)

let nextId = 1

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((item) => item.id !== id))
  }, [])

  const push = useCallback(
    (tone: ToastTone, title: string, description?: string) => {
      const id = nextId++
      setItems((prev) => [...prev.slice(-3), { id, tone, title, description }])
      window.setTimeout(() => dismiss(id), tone === 'error' ? 5600 : 3800)
    },
    [dismiss],
  )

  const value: ToastContextValue = {
    push,
    success: (title, description) => push('success', title, description),
    error: (title, description) => push('error', title, description),
    info: (title, description) => push('info', title, description),
  }

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-label="Notifications"
        className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2.5"
      >
        {items.map((item) => {
          const icon =
            item.tone === 'success' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#54D6A0]" />
            ) : item.tone === 'error' ? (
              <AlertCircle className="h-4 w-4 shrink-0 text-[#EC7B87]" />
            ) : (
              <Info className="h-4 w-4 shrink-0 text-[#45D6E8]" />
            )
          const borderColor =
            item.tone === 'success'
              ? 'border-[#54D6A0]/30'
              : item.tone === 'error'
                ? 'border-[#EC7B87]/35'
                : 'border-[#45D6E8]/30'
          return (
            <div
              key={item.id}
              role={item.tone === 'error' ? 'alert' : 'status'}
              className={`toast-enter pointer-events-auto glass-panel-strong flex items-start gap-3 p-3.5 ${borderColor}`}
            >
              <div className="mt-0.5">{icon}</div>
              <div className="min-w-0 flex-1">
                <p className="text-[13px] font-semibold text-[#F3F6FC]">{item.title}</p>
                {item.description && (
                  <p className="mt-0.5 text-[12px] leading-relaxed text-[#9AAAC0]">
                    {item.description}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="rounded-md p-1 text-[#6C7F99] transition-colors hover:bg-white/5 hover:text-[#F3F6FC]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext)
  if (!ctx) {
    throw new Error('useToast must be used within ToastProvider')
  }
  return ctx
}
