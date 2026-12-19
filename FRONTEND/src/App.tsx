import { useCallback, useState } from 'react'
import {
  fetchHealth,
  fetchReviews,
  useApi,
} from './api'
import type {
  AssessmentResponse,
  GenerationQuestionType,
  GenerationResponse,
  Screen,
  SessionAssessmentRecord,
  SessionGenerationRun,
} from './api'
import { Shell } from './components/Shell'
import { ToastProvider, useToast } from './components/Toast'
import { Dashboard } from './screens/Dashboard'
import { Generate } from './screens/Generate'
import { Assessments } from './screens/Assessments'
import { ReviewQueue } from './screens/ReviewQueue'
import { Verification } from './screens/Verification'
import { Library } from './screens/Library'
import { ExportCenter } from './screens/ExportCenter'
import { Settings } from './screens/Settings'
import {
  clearSessionAssessments,
  clearSessionRuns,
  loadSessionAssessments,
  loadSessionRuns,
  saveSessionAssessment,
  saveSessionRun,
} from './store/sessionStore'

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
    toast.info('Session data cleared', 'Browser-stored runs and assessments removed.')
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
      {renderScreen()}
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
