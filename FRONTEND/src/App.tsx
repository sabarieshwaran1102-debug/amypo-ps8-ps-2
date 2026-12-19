import { Suspense, lazy, useCallback, useEffect, useState } from 'react'
import {
  fetchAuthMe,
  fetchAuthStatus,
  fetchHealth,
  fetchReviews,
  loginUser,
  setStoredToken,
  useApi,
} from './api'
import type {
  AssessmentResponse,
  AuthUser,
  GenerationQuestionType,
  GenerationResponse,
  Screen,
  SessionAssessmentRecord,
  SessionGenerationRun,
} from './api'
import { Shell } from './components/Shell'
import { ToastProvider, useToast } from './components/Toast'
import { GlassCard, Skeleton } from './components/ui'
import {
  clearSessionAssessments,
  clearSessionRuns,
  loadSessionAssessments,
  loadSessionRuns,
  saveSessionAssessment,
  saveSessionRun,
} from './store/sessionStore'

// Route-level code splitting for fast initial render
const Dashboard = lazy(() => import('./screens/Dashboard').then((m) => ({ default: m.Dashboard })))
const Generate = lazy(() => import('./screens/Generate').then((m) => ({ default: m.Generate })))
const Assessments = lazy(() => import('./screens/Assessments').then((m) => ({ default: m.Assessments })))
const ReviewQueue = lazy(() => import('./screens/ReviewQueue').then((m) => ({ default: m.ReviewQueue })))
const Verification = lazy(() => import('./screens/Verification').then((m) => ({ default: m.Verification })))
const Library = lazy(() => import('./screens/Library').then((m) => ({ default: m.Library })))
const ExportCenter = lazy(() => import('./screens/ExportCenter').then((m) => ({ default: m.ExportCenter })))
const Settings = lazy(() => import('./screens/Settings').then((m) => ({ default: m.Settings })))

function ScreenFallback() {
  return (
    <div className="space-y-4 py-4">
      <Skeleton className="h-10 w-64" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-28 w-full" />
      </div>
      <Skeleton className="h-64 w-full" />
    </div>
  )
}

function AuthGate({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const res = await loginUser(username, password)
      setStoredToken(res.access_token)
      onAuthenticated(res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <GlassCard className="w-full max-w-md space-y-5 p-6">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[#45D6E8]">
            AMYPO Authentication
          </p>
          <h1 className="mt-1 text-xl font-semibold text-[#F3F6FC]">Sign in to continue</h1>
          <p className="mt-1 text-xs text-[#9AAAC0]">
            This deployment has <code className="text-[#45D6E8]">AUTH_ENABLED=true</code>.
          </p>
        </div>
        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div>
            <label className="field-label" htmlFor="auth-user">Username or Email</label>
            <input
              id="auth-user"
              className="field-input"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="field-label" htmlFor="auth-pass">Password</label>
            <input
              id="auth-pass"
              type="password"
              className="field-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          {error && <p className="text-xs text-[#EC7B87]">{error}</p>}
          <button type="submit" className="btn-primary w-full" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </GlassCard>
    </div>
  )
}

function Workspace() {
  const toast = useToast()
  const [screen, setScreen] = useState<Screen>('dashboard')
  const [sessionRuns, setSessionRuns] = useState<SessionGenerationRun[]>(() =>
    loadSessionRuns(),
  )
  const [sessionAssessments, setSessionAssessments] = useState<SessionAssessmentRecord[]>(
    () => loadSessionAssessments(),
  )
  const [verifyPrefill, setVerifyPrefill] = useState<{
    question: string
    answer: string
    domain?: string
  } | null>(null)
  const [authRequired, setAuthRequired] = useState(false)
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null)

  useEffect(() => {
    let active = true
    fetchAuthStatus()
      .then(async (status) => {
        if (!active || !status.auth_enabled) return
        try {
          const me = await fetchAuthMe()
          if (active && me.authenticated && me.user) {
            setCurrentUser(me.user)
          } else if (active) {
            setAuthRequired(true)
          }
        } catch {
          if (active) setAuthRequired(true)
        }
      })
      .catch(() => {
        // Backend offline or legacy server without /auth/status — keep workspace accessible
      })
    return () => {
      active = false
    }
  }, [])

  const health = useApi(fetchHealth)
  const pendingReviews = useApi(() => fetchReviews('pending'))

  const refreshGlobal = useCallback(() => {
    health.reload()
    pendingReviews.reload()
  }, [health.reload, pendingReviews.reload])

  const handleRunComplete = useCallback(
    (params: {
      seed_question: string
      domain: string
      requested_count: number
      target_difficulty: number
      question_type: GenerationQuestionType
      response: GenerationResponse
    }) => {
      saveSessionRun(params)
      setSessionRuns(loadSessionRuns())
    },
    [],
  )

  const handleAssessmentComplete = useCallback((assessment: AssessmentResponse) => {
    saveSessionAssessment(assessment)
    setSessionAssessments(loadSessionAssessments())
  }, [])

  const handleClearSession = useCallback(() => {
    clearSessionRuns()
    clearSessionAssessments()
    setSessionRuns([])
    setSessionAssessments([])
    toast.info('Session cache cleared', 'Local browser cache removed. Database records remain untouched.')
  }, [toast])

  const handleSendToVerify = useCallback(
    (payload: { question: string; answer: string; domain?: string }) => {
      setVerifyPrefill(payload)
      setScreen('verification')
      toast.info('Loaded into Verification', 'Add evidence passages to ground claim checks.')
    },
    [toast],
  )

  const clearPrefill = useCallback(() => setVerifyPrefill(null), [])

  if (authRequired && !currentUser) {
    return (
      <AuthGate
        onAuthenticated={(user) => {
          setCurrentUser(user)
          setAuthRequired(false)
          refreshGlobal()
        }}
      />
    )
  }

  const renderScreen = () => {
    switch (screen) {
      case 'dashboard':
        return <Dashboard onNavigate={setScreen} sessionRuns={sessionRuns} />
      case 'generate':
        return (
          <Generate
            onRunComplete={handleRunComplete}
            onSendToVerify={handleSendToVerify}
          />
        )
      case 'assessments':
        return <Assessments onAssessmentComplete={handleAssessmentComplete} />
      case 'review':
        return <ReviewQueue onStatusChange={pendingReviews.reload} />
      case 'verification':
        return (
          <Verification
            prefill={verifyPrefill}
            onClearPrefill={clearPrefill}
          />
        )
      case 'library':
        return (
          <Library
            onNavigate={setScreen}
            sessionRuns={sessionRuns}
            sessionAssessments={sessionAssessments}
            onClearSession={handleClearSession}
            onSendToVerify={handleSendToVerify}
          />
        )
      case 'export':
        return (
          <ExportCenter
            onNavigate={setScreen}
            sessionRuns={sessionRuns}
            sessionAssessments={sessionAssessments}
          />
        )
      case 'settings':
        return <Settings onRefreshGlobal={refreshGlobal} />
    }
  }

  return (
    <Shell
      screen={screen}
      onNavigate={setScreen}
      pendingReviews={pendingReviews.data?.reviews.length ?? 0}
      health={health.data}
      healthError={health.error}
      onRefreshStatus={refreshGlobal}
    >
      <Suspense fallback={<ScreenFallback />}>{renderScreen()}</Suspense>
    </Shell>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <Workspace />
    </ToastProvider>
  )
}
