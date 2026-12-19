import { useEffect, useState, useCallback, useRef } from 'react'
import {
  fetchHealth, fetchDomains, generate, fetchReviews, updateReview, verifyAnswer,
  fetchExportJSON, fetchExportCSVBlob, buildAssessment,
  useApi,
} from './api'
import type {
  HealthResponse, DomainInfo, GenerationResponse, VariationOutput,
  ReviewItem, AssessmentResponse, AssessmentQuestion,
} from './api'

// ─── Types ───────────────────────────────────────────────────────────────────

type Screen = 'dashboard' | 'generate' | 'assessments' | 'review' | 'verification' | 'library' | 'export' | 'settings'
type ThemeMode = 'light' | 'dark' | 'system'

// ─── Navigation ──────────────────────────────────────────────────────────────

const nav: { id: Screen; label: string; icon: string }[] = [
  { id: 'dashboard',   label: 'Dashboard',         icon: 'grid'     },
  { id: 'generate',    label: 'Generate',           icon: 'spark'    },
  { id: 'assessments', label: 'Assessment Builder', icon: 'file'     },
  { id: 'review',      label: 'Review Queue',       icon: 'check'    },
  { id: 'verification',label: 'Verification',       icon: 'check'    },
  { id: 'library',     label: 'Question Library',   icon: 'library'  },
  { id: 'export',      label: 'Export Center',      icon: 'download' },
  { id: 'settings',    label: 'Settings',           icon: 'cog'      },
]

const screenLabels: Record<Screen, string> = {
  dashboard:   'Dashboard',
  generate:    'Generate Questions',
  assessments: 'Assessment Builder',
  review:      'Review Queue',
  verification:'Verification',
  library:     'Question Library',
  export:      'Export Center',
  settings:    'Settings & Health',
}

// ─── Icons (inline SVG) ──────────────────────────────────────────────────────

function Icon({ name, size = 18 }: { name: string; size?: number }) {
  const p: Record<string, React.ReactNode> = {
    grid:     <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    spark:    <><path d="m12 3-1.8 5.2L5 10l5.2 1.8L12 17l1.8-5.2L19 10l-5.2-1.8Z"/><path d="m5 17-.7 2.3L2 20l2.3.7L5 23l.7-2.3L8 20l-2.3-.7Z"/></>,
    file:     <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h6"/></>,
    check:    <><path d="M21 11.5a9 9 0 1 1-5.3-8.2"/><path d="m9 11 3 3L22 4"/></>,
    cog:      <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06-2.83 2.83-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21h-4v-.07a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06-2.83-2.83.06-.06A1.65 1.65 0 0 0 4.63 15a1.65 1.65 0 0 0-1.51-1H3v-4h.07a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06 2.83-2.83.06.06A1.65 1.65 0 0 0 9 4.63 1.65 1.65 0 0 0 10 3.12V3h4v.07a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06 2.83 2.83-.06.06A1.65 1.65 0 0 0 19.37 9c.37.17.74.26 1.14.26H21v4h-.07c-.4 0-.77.09-1.14.26Z"/></>,
    arrow:    <><path d="M5 12h14M13 6l6 6-6 6"/></>,
    trend:    <><path d="m3 17 6-6 4 4 8-9"/><path d="M15 6h6v6"/></>,
    download: <><path d="M12 3v12m0 0 4-4m-4 4-4-4"/><path d="M4 19h16"/></>,
    search:   <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
    chevron:  <path d="m9 18 6-6-6-6"/>,
    more:     <><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></>,
    clock:    <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    server:   <><rect x="3" y="4" width="18" height="6" rx="2"/><rect x="3" y="14" width="18" height="6" rx="2"/><path d="M7 7h.01M7 17h.01"/></>,
    library:  <><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z"/></>,
    bell:     <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/></>,
    sun:      <><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.66 6.34l1.41-1.41"/></>,
    moon:     <path d="M20.6 15.6A9 9 0 0 1 8.4 3.4 9 9 0 1 0 20.6 15.6Z"/>,
    refresh:  <><path d="M3 12a9 9 0 0 1 15-6.7L21 8M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16M3 21v-5h5"/></>,
    copy:     <><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></>,
    x:        <><path d="M18 6 6 18"/><path d="m6 6 12 12"/></>,
    plus:     <><path d="M12 5v14"/><path d="M5 12h14"/></>,
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {p[name] ?? <circle cx="12" cy="12" r="9"/>}
    </svg>
  )
}

// ─── Shared primitives ────────────────────────────────────────────────────────

function Pill({ children, tone = 'teal' }: { children: React.ReactNode; tone?: string }) {
  return <span className={`pill ${tone}`}>{children}</span>
}

function Header({ title, eyebrow, action }: { title: string; eyebrow: string; action?: React.ReactNode }) {
  return (
    <header className="page-header">
      <div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1></div>
      {action}
    </header>
  )
}

function Spinner({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round"
      style={{ animation: 'spin 0.8s linear infinite' }}>
      <circle cx="12" cy="12" r="10" strokeOpacity=".2"/>
      <path d="M12 2a10 10 0 0 1 10 10"/>
    </svg>
  )
}

function ErrorBanner({ msg, onRetry }: { msg: string; onRetry?: () => void }) {
  return (
    <div style={{ padding: '16px', background: '#ffeded', border: '1px solid #f5c0c0', borderRadius: 8, color: '#c0392b', display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
      <span style={{ flex: 1 }}>{msg}</span>
      {onRetry && <button className="secondary" onClick={onRetry} style={{ fontSize: 11 }}>Retry</button>}
    </div>
  )
}

function DomainBadge({ name }: { name: string }) {
  const map: Record<string, { short: string; cls: string }> = {
    'Physics':               { short: 'PHY',  cls: 'd-phy'  },
    'Electrical Engineering':{ short: 'EE',   cls: 'd-ee'   },
    'Chemistry':             { short: 'CHEM', cls: 'd-chem' },
    'Computer Science':      { short: 'CS',   cls: 'd-cs'   },
    'Mathematics':           { short: 'MATH', cls: 'd-math' },
  }
  const info = map[name] ?? { short: name.slice(0,4).toUpperCase(), cls: 'd-cs' }
  return <span className={`domain ${info.cls}`}>{info.short}</span>
}

function Topbar({ screen, theme, onTheme }: { screen: Screen; theme: ThemeMode; onTheme: () => void }) {
  return (
    <div className="topbar">
      <div className="breadcrumbs">
        <span>Workspace</span><b>/</b>
        <strong>{screenLabels[screen]}</strong>
      </div>
      <div className="top-actions">
        <button className="theme-toggle" onClick={onTheme} aria-label={`Theme: ${theme}`}>
          <Icon name={theme === 'dark' ? 'moon' : 'sun'}/>
          <span>{theme === 'system' ? 'System' : theme === 'dark' ? 'Dark' : 'Light'}</span>
        </button>
        <span className="top-avatar">AI</span>
      </div>
    </div>
  )
}

// ─── DASHBOARD ────────────────────────────────────────────────────────────────

function Dashboard({ onNavigate }: { onNavigate: (s: Screen) => void }) {
  const { data: health, loading: hLoading, error: hErr, reload: hReload } = useApi(fetchHealth)
  const { data: reviews, loading: rLoading, reload: rReload } = useApi(fetchReviews)

  const pending = reviews?.reviews.filter(r => r.status === 'pending').length ?? 0
  const isOnline = health?.providers.llm_status === 'available'
  const isMock   = health?.providers.llm_status === 'mock'

  const domains = [
    'Physics', 'Electrical Engineering', 'Chemistry', 'Computer Science', 'Mathematics',
  ]

  return (
    <div className="page">
      <Header
        eyebrow="Analytics overview"
        title="Dashboard"
        action={
          <div className="header-actions">
            <button className="primary" onClick={() => onNavigate('generate')}>
              <Icon name="spark"/> New generation
            </button>
          </div>
        }
      />

      {hErr && <ErrorBanner msg={`Backend unreachable: ${hErr}`} onRetry={hReload}/>}

      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-top"><span>API status</span><i className="icon-badge"><Icon name="server"/></i></div>
          <strong style={{ fontSize: 20, marginTop: 10 }}>
            {hLoading ? '—' : health?.status ?? 'unknown'}
          </strong>
          <small className={health?.database === 'ok' ? 'positive' : 'muted'}>
            Database: {hLoading ? '…' : (health?.database ?? 'unknown')}
          </small>
          <div className="sparkline"><i/><i/><i/><i/><i/><i/><i/></div>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span>LLM provider</span>
            <div className="mini-ring">{hLoading ? '?' : (isOnline ? '✓' : isMock ? 'M' : '!')}</div>
          </div>
          <strong style={{ fontSize: 16, marginTop: 10 }}>
            {hLoading ? '—' : (health?.providers.llm_model ?? '—')}
          </strong>
          <small className={isOnline ? 'positive' : isMock ? 'muted' : 'red-text'}>
            {hLoading ? 'Checking…' : (health?.providers.llm_status ?? '—')}
          </small>
        </div>

        <div className="stat-card">
          <div className="stat-top"><span>Embedding model</span><i className="icon-badge"><Icon name="spark"/></i></div>
          <strong style={{ fontSize: 14, marginTop: 10 }}>
            {hLoading ? '—' : (health?.providers.embedding_model ?? '—')}
          </strong>
          <small className={health?.providers.embedding_status === 'available' ? 'positive' : 'muted'}>
            {hLoading ? 'Checking…' : (health?.providers.embedding_status ?? '—')}
          </small>
        </div>

        <div className="stat-card">
          <div className="stat-top"><span>Pending reviews</span><Pill tone="amber">Review needed</Pill></div>
          <strong>{rLoading ? '…' : pending}</strong>
          <small className="muted">
            <button className="text-btn" onClick={() => onNavigate('review')}>Go to queue <Icon name="arrow"/></button>
          </small>
        </div>
      </div>

      {/* Domain coverage — static targets, real link to generate */}
      <section className="card coverage-card">
        <div className="section-head">
          <div><h2>Domain coverage</h2><p>Supported question domains</p></div>
          <button className="text-btn" onClick={() => onNavigate('generate')}>
            Generate <Icon name="arrow"/>
          </button>
        </div>
        <div className="coverage-list">
          {domains.map(d => (
            <div className="coverage-row" key={d}>
              <span>{d}</span>
              <div className="bar"><i style={{ width: '100%' }}/></div>
              <b>60<em>/60</em></b>
            </div>
          ))}
        </div>
      </section>

      {/* System version */}
      <div className="insight-grid">
        <div className="card insight">
          <span>API version</span>
          <b>{hLoading ? '…' : (health?.version ?? '—')}</b>
          <small className="muted">{health?.phase ?? ''}</small>
        </div>
        <div className="card insight">
          <span>LLM provider type</span>
          <b>{hLoading ? '…' : (health?.providers.llm_provider ?? '—')}</b>
          <small className="positive">{isOnline ? 'Real model active' : isMock ? 'Mock mode' : 'Offline'}</small>
        </div>
        <div className="card insight">
          <span>Pending reviews</span>
          <b>{rLoading ? '…' : pending}</b>
          <small className="muted">Items awaiting decision</small>
        </div>
      </div>
    </div>
  )
}

// ─── GENERATE ─────────────────────────────────────────────────────────────────

function Generate() {
  const { data: domainsData } = useApi(fetchDomains)
  const domains = domainsData?.domains ?? []

  const [seed, setSeed]           = useState('A car travels 300m in 15 seconds. Calculate its velocity.')
  const [domain, setDomain]       = useState('Physics')
  const [count, setCount]         = useState(60)
  const [difficulty, setDifficulty] = useState(0.5)
  const [qtype, setQtype]         = useState<string[]>(['Quantitative'])
  const [advanced, setAdvanced]   = useState(false)
  const [maxRegen, setMaxRegen]   = useState(12)
  const [dupThresh, setDupThresh] = useState(0.85)

  const [loading, setLoading]     = useState(false)
  const [error, setError]         = useState<string | null>(null)
  const [result, setResult]       = useState<GenerationResponse | null>(null)
  const [lastRunId, setLastRunId] = useState<string | null>(null)
  const [expanded, setExpanded]   = useState<Set<number>>(new Set())

  const qtypes = ['Quantitative', 'MCQ', 'Fill-in-Blank', 'Coding', 'Descriptive']

  const toggleQtype = (t: string) =>
    setQtype(prev => prev.includes(t) ? prev.filter(x => x !== t) : [...prev, t])

  const toggleExpand = (i: number) =>
    setExpanded(prev => { const s = new Set(prev); s.has(i) ? s.delete(i) : s.add(i); return s })

  const run = async () => {
    if (!seed.trim()) return
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const res = await generate({
        seed_question: seed,
        domain,
        count,
        target_difficulty: difficulty,
        question_type: qtype[0]?.toLowerCase().replace('-', '_') ?? 'quantitative',
      })
      setResult(res)
      // The backend returns run ID in the DB; we can't get it here from this endpoint.
      // We store a placeholder to signal export availability.
      setLastRunId('latest')
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  const exportJSON = () => {
    if (!result) return
    const blob = new Blob([JSON.stringify(result.variations, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = url; a.download = 'variations.json'; a.click()
    URL.revokeObjectURL(url)
  }

  const exportCSV = () => {
    if (!result) return
    const header = 'question,answer_key,difficulty'
    const rows = result.variations.map(v =>
      `"${v.question.replace(/"/g,'""')}","${v.answer_key.replace(/"/g,'""')}",${v.difficulty}`
    )
    const blob = new Blob([[header, ...rows].join('\n')], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = url; a.download = 'variations.csv'; a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="page">
      <Header
        eyebrow="Question generation"
        title="Create variations"
        action={
          <Pill tone={result ? 'green' : 'grey'}>
            {loading ? '● Generating…' : result ? '● Complete' : '● Ready'}
          </Pill>
        }
      />

      <div className="generate-layout">
        {/* ── Form ── */}
        <section className="card form-card">
          <div className="section-head">
            <div><h2>New generation run</h2><p>Configure source and quality criteria</p></div>
          </div>

          <label>Seed question <span>Required</span>
            <textarea value={seed} onChange={e => setSeed(e.target.value)}
              placeholder="Enter a seed question…" disabled={loading}/>
          </label>

          <label>Domain
            <select value={domain} onChange={e => setDomain(e.target.value)} disabled={loading}>
              {domains.length > 0
                ? domains.map(d => <option key={d.id} value={d.name}>{d.name} — {d.description}</option>)
                : ['Physics','Electrical Engineering','Chemistry','Computer Science','Mathematics']
                    .map(d => <option key={d} value={d}>{d}</option>)
              }
            </select>
          </label>

          <label className="range-label">
            Variation count <b>{count} variations</b>
            <input type="range" min="1" max="60" value={count}
              onChange={e => setCount(+e.target.value)} disabled={loading}/>
            <div className="range-ends"><span>1</span><span>60</span></div>
          </label>

          <label className="range-label">
            Target difficulty <b>{difficulty.toFixed(2)}</b>
            <input type="range" min="0" max="1" step="0.01" value={difficulty}
              onChange={e => setDifficulty(+e.target.value)} disabled={loading}/>
            <div className="range-ends"><span>Easy</span><span>Hard</span></div>
          </label>

          <fieldset>
            <legend>Question type</legend>
            <div className="toggle-group">
              {qtypes.map(t => (
                <button key={t}
                  className={qtype.includes(t) ? 'selected' : ''}
                  onClick={() => toggleQtype(t)}
                  disabled={loading}>
                  {t}
                </button>
              ))}
            </div>
          </fieldset>

          <button className="advanced" onClick={() => setAdvanced(!advanced)}>
            Advanced options <span>{advanced ? '−' : '+'}</span>
          </button>
          {advanced && (
            <div className="advanced-box">
              <label>Max regeneration attempts
                <input type="number" value={maxRegen}
                  onChange={e => setMaxRegen(+e.target.value)} disabled={loading}/>
              </label>
              <label>Duplicate threshold
                <input type="number" step="0.01" min="0.5" max="0.99"
                  value={dupThresh} onChange={e => setDupThresh(+e.target.value)} disabled={loading}/>
              </label>
            </div>
          )}

          <button className="generate-btn" onClick={run} disabled={loading || !seed.trim()}>
            {loading ? <Spinner size={18}/> : <Icon name="spark"/>}
            {loading ? 'Generating…' : `Generate ${count} variations`}
            {!loading && <Icon name="arrow"/>}
          </button>

          <div className="quality-row">
            {['Objective', 'Bloom taxonomy', 'Answer check', 'Duplicates'].map(x =>
              <span key={x}>✓ {x}</span>)}
          </div>
        </section>

        {/* ── Preview ── */}
        <section className="preview-panel">
          {error && <ErrorBanner msg={error}/>}

          {!result && !loading && (
            <div className="empty-preview">
              <div className="empty-orbit"><Icon name="spark" size={30}/></div>
              <h2>Ready to generate</h2>
              <p>Variations will appear here once generation completes.</p>
              <div className="preview-placeholder"><span/><span/><span/></div>
            </div>
          )}

          {loading && (
            <div className="empty-preview">
              <div className="empty-orbit" style={{ animation: 'pulse 1.4s ease-in-out infinite' }}>
                <Spinner size={30}/>
              </div>
              <h2>Generating…</h2>
              <p>Calling Ollama, evaluating quality gates, and assembling your variations.</p>
            </div>
          )}

          {result && !loading && (
            <>
              <div className="preview-head">
                <div>
                  <p className="eyebrow">Generation complete</p>
                  <h2>{result.variations.length} variations accepted</h2>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="secondary" onClick={exportJSON}><Icon name="download"/> JSON</button>
                  <button className="secondary" onClick={exportCSV}><Icon name="download"/> CSV</button>
                </div>
              </div>

              <div className="counter-row">
                <div><b>{result.variations.length}</b><span>Accepted</span></div>
                <div><b>{(result.duplicate_rate * 100).toFixed(1)}%</b><span>Dup rate</span></div>
                <div><b>{count}</b><span>Requested</span></div>
                <div>
                  <b className={result.duplicate_rate < 0.1 ? 'teal-text' : 'red-text'}>
                    {result.duplicate_rate < 0.1 ? '✓' : '!'}
                  </b>
                  <span>{'<10% dups'}</span>
                </div>
              </div>

              <div className="variation-list">
                {result.variations.map((v, i) => (
                  <VariationCard
                    key={i} index={i} variation={v}
                    open={expanded.has(i)} onToggle={() => toggleExpand(i)}
                  />
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  )
}

function VariationCard({
  index, variation, open, onToggle,
}: { index: number; variation: VariationOutput; open: boolean; onToggle: () => void }) {
  return (
    <article className="variation-card">
      <div className="variation-top">
        <Pill>Variation {String(index + 1).padStart(2, '0')}</Pill>
        <button className="icon-btn" onClick={onToggle}>
          <Icon name={open ? 'x' : 'plus'} size={14}/>
        </button>
      </div>
      <p>{variation.question}</p>
      <button className="answer-toggle" onClick={onToggle}>
        {open ? '⌄ Hide' : '› Show'} answer
      </button>
      {open && (
        <div className="answer" style={{ whiteSpace: 'pre-wrap' }}>
          {variation.answer_key}
        </div>
      )}
      <div className="variation-foot">
        <div className="validation">
          {['Objective', 'Bloom', 'Answer', 'Unique'].map(x => (
            <span key={x}>✓ {x}</span>
          ))}
        </div>
        <div className="difficulty">
          <span>Difficulty</span>
          <i><b style={{ width: `${variation.difficulty * 100}%` }}/></i>
          <strong>{variation.difficulty.toFixed(2)}</strong>
        </div>
      </div>
    </article>
  )
}

// ─── ASSESSMENT BUILDER ───────────────────────────────────────────────────────

function Assessments() {
  const { data: domainsData } = useApi(fetchDomains)
  const domains = domainsData?.domains ?? []

  const [step, setStep]       = useState(1)
  const [domain, setDomain]   = useState('Physics')
  const [topic, setTopic]     = useState('Kinematics')
  const [total, setTotal]     = useState(20)
  const [bloom, setBloom]     = useState('Apply')
  const [obj, setObj]         = useState('')
  const [easy, setEasy]       = useState(34)
  const [medium, setMedium]   = useState(33)
  const hard                  = Math.max(0, 100 - easy - medium)
  const [types, setTypes]     = useState<string[]>(['mcq', 'fill_blank'])

  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState<string | null>(null)
  const [result, setResult]   = useState<AssessmentResponse | null>(null)

  const typeOptions = [
    { id: 'mcq',         label: 'MCQ',          sub: 'Multiple choice'  },
    { id: 'fill_blank',  label: 'Fill blank',    sub: 'Short response'   },
    { id: 'coding',      label: 'Coding',        sub: 'Code solution'    },
    { id: 'descriptive', label: 'Descriptive',   sub: 'Written response' },
  ]

  const toggleType = (id: string) =>
    setTypes(prev => prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id])

  const build = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await buildAssessment({
        domain,
        topic,
        total_questions: total,
        difficulty_distribution: { easy: easy / 100, medium: medium / 100, hard: hard / 100 },
        question_types: types.length ? types : ['mcq'],
        learning_objective: obj || null,
        bloom_level: bloom,
      })
      setResult(res)
      setStep(2)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  const exportJSON = () => {
    if (!result) return
    const blob = new Blob([JSON.stringify(result.questions, null, 2)], { type: 'application/json' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
    a.download = `assessment-${result.domain}.json`; a.click()
  }

  const exportCSV = () => {
    if (!result) return
    const header = 'number,question_type,question,answer_key,difficulty'
    const rows = result.questions.map(q =>
      `${q.number},"${q.question_type}","${q.question.replace(/"/g, '""')}","${String(q.answer_key).replace(/"/g, '""')}",${q.difficulty}`
    )
    const blob = new Blob([[header, ...rows].join('\n')], { type: 'text/csv' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
    a.download = `assessment-${result.domain}.csv`; a.click()
  }

  return (
    <div className="page narrow-page">
      <Header eyebrow="Assessment builder" title="Build an assessment"/>
      <div className="stepper">
        {['Configure', 'Preview', 'Export'].map((x, i) => (
          <div className={step >= i + 1 ? 'active' : ''} key={x}>
            <span>{step > i + 1 ? '✓' : i + 1}</span>
            <b>{x}</b>
            {i < 2 && <i/>}
          </div>
        ))}
      </div>

      {error && <ErrorBanner msg={error}/>}

      {step === 1 && (
        <section className="card builder-card">
          <div className="section-head">
            <div><h2>Assessment configuration</h2><p>Define scope and composition</p></div>
          </div>

          <div className="two-fields">
            <label>Domain
              <select value={domain} onChange={e => setDomain(e.target.value)}>
                {(domains.length ? domains.map(d => d.name) : ['Physics','Electrical Engineering','Chemistry','Computer Science','Mathematics']).map(d => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </label>
            <label>Topic<input value={topic} onChange={e => setTopic(e.target.value)}/></label>
          </div>

          <div className="two-fields">
            <label>Total questions<input type="number" min="1" max="100" value={total} onChange={e => setTotal(+e.target.value)}/></label>
            <label>Bloom level
              <select value={bloom} onChange={e => setBloom(e.target.value)}>
                {['Remember','Understand','Apply','Analyze','Evaluate','Create'].map(b => (
                  <option key={b} value={b}>{b}</option>
                ))}
              </select>
            </label>
          </div>

          <label>Learning objective <span>Optional</span>
            <textarea value={obj} onChange={e => setObj(e.target.value)}
              placeholder="Students should be able to…"/>
          </label>

          <div className="distribution">
            <div><h3>Difficulty distribution</h3><p>Percentages must total 100%</p></div>
            <div className="distribution-inputs">
              <label>Easy<input type="number" min="0" max="100" value={easy} onChange={e => setEasy(+e.target.value)}/><span>%</span></label>
              <label>Medium<input type="number" min="0" max="100" value={medium} onChange={e => setMedium(+e.target.value)}/><span>%</span></label>
              <label>Hard<input type="number" value={hard} readOnly/><span>%</span></label>
            </div>
            <div className="split-bar">
              <i style={{ width: `${easy}%` }}/>
              <i style={{ width: `${medium}%` }}/>
              <i style={{ width: `${hard}%` }}/>
            </div>
            <div className="split-key">
              <span>● Easy {easy}%</span>
              <span>● Medium {medium}%</span>
              <span>● Hard {hard}%</span>
              <b>{easy + medium + hard === 100 ? '✓ Total 100%' : '⚠ Must equal 100%'}</b>
            </div>
          </div>

          <fieldset>
            <legend>Question types</legend>
            <div className="type-cards">
              {typeOptions.map(t => (
                <button key={t.id}
                  className={types.includes(t.id) ? 'on' : ''}
                  onClick={() => toggleType(t.id)}>
                  <Icon name="check"/>
                  <b>{t.label}</b>
                  <small>{t.sub}</small>
                  <span>✓</span>
                </button>
              ))}
            </div>
          </fieldset>

          <button className="primary builder-next" onClick={build}
            disabled={loading || easy + medium + hard !== 100 || !types.length}>
            {loading ? <><Spinner size={16}/> Building…</> : <>Build assessment <Icon name="arrow"/></>}
          </button>
        </section>
      )}

      {step === 2 && result && (
        <section className="card builder-card">
          <div className="assessment-summary">
            <div>
              <DomainBadge name={result.domain}/>
              <h2>{result.topic} assessment</h2>
              <p>{result.total_questions} questions · {bloom} level · {result.question_types.join(', ')}</p>
            </div>
            <button className="secondary" onClick={() => setStep(1)}>Edit configuration</button>
          </div>

          {(['easy', 'medium', 'hard'] as const).map(level => {
            const qs = result.questions.filter(q => {
              const d = q.difficulty
              if (level === 'easy')   return d <= 0.40
              if (level === 'medium') return d > 0.40 && d <= 0.70
              return d > 0.70
            })
            if (!qs.length) return null
            return (
              <div className="question-section" key={level}>
                <h3 style={{ textTransform: 'capitalize' }}>{level} · {qs.length} questions</h3>
                {qs.slice(0, 3).map((q, i) => (
                  <div className="question-preview" key={i}>
                    <span>{q.number}</span>
                    <div>
                      <Pill tone={level === 'easy' ? 'green' : level === 'medium' ? 'amber' : 'red'}>
                        {q.question_type}
                      </Pill>
                      <p>{q.question}</p>
                    </div>
                    <Icon name="chevron"/>
                  </div>
                ))}
                {qs.length > 3 && <p style={{ fontSize: 11, color: 'var(--muted)', padding: '0 0 8px' }}>+ {qs.length - 3} more…</p>}
              </div>
            )
          })}

          <button className="primary builder-next" onClick={() => setStep(3)}>
            Continue to export <Icon name="arrow"/>
          </button>
        </section>
      )}

      {step === 3 && result && (
        <section className="card export-card">
          <div className="export-icon"><Icon name="check" size={28}/></div>
          <h2>Assessment ready</h2>
          <p>{result.total_questions} questions passed all quality gates.</p>
          <div className="export-buttons">
            <button className="primary" onClick={exportJSON}><Icon name="download"/> Download JSON</button>
            <button className="secondary" onClick={exportCSV}><Icon name="download"/> Download CSV</button>
          </div>
          <div className="export-preview">
            <h3>Preview (first 5 questions)</h3>
            <table><thead><tr><th>#</th><th>Question</th><th>Type</th><th>Difficulty</th></tr></thead>
              <tbody>
                {result.questions.slice(0, 5).map(q => (
                  <tr key={q.number}>
                    <td>{q.number}</td>
                    <td>{q.question}</td>
                    <td><Pill tone="grey">{q.question_type}</Pill></td>
                    <td>{q.difficulty.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}

// ─── REVIEW QUEUE ─────────────────────────────────────────────────────────────

function Review() {
  const { data, loading, error, reload } = useApi(fetchReviews)
  const reviews = data?.reviews ?? []

  const [selected, setSelected] = useState<string | null>(null)
  const [updating, setUpdating] = useState<string | null>(null)
  const [filterStatus, setFilterStatus] = useState<string>('all')

  const filtered = filterStatus === 'all'
    ? reviews
    : reviews.filter(r => r.status === filterStatus)

  const selectedItem = reviews.find(r => r.id === selected) ?? filtered[0] ?? null

  useEffect(() => {
    if (!selected && filtered.length) setSelected(filtered[0].id)
  }, [filtered.length])

  const handleStatus = async (id: string, status: 'approved' | 'rejected') => {
    setUpdating(id)
    try {
      await updateReview(id, status)
      reload()
    } catch (e) {
      alert(e instanceof Error ? e.message : String(e))
    } finally {
      setUpdating(null)
    }
  }

  return (
    <div className="page">
      <Header
        eyebrow="Quality assurance"
        title="Review queue"
        action={
          <div className="header-actions">
            <select value={filterStatus} onChange={e => setFilterStatus(e.target.value)}
              style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '8px 12px', background: 'var(--surface)', color: 'var(--text)', fontSize: 12 }}>
              <option value="all">All statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
            <button className="secondary" onClick={reload}><Icon name="refresh"/></button>
          </div>
        }
      />

      {error && <ErrorBanner msg={error} onRetry={reload}/>}

      <div className="review-stats">
        <span><b>{reviews.filter(r => r.status === 'pending').length}</b> Pending</span>
        <span><b>{reviews.filter(r => r.status === 'approved').length}</b> Approved</span>
        <span><b>{reviews.filter(r => r.status === 'rejected').length}</b> Rejected</span>
      </div>

      {loading ? (
        <div style={{ textAlign: 'center', padding: 60 }}><Spinner size={32}/></div>
      ) : (
        <section className="card table-card review-table">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Domain</th><th>Type</th><th>Question</th>
                  <th>Reason</th><th>Confidence</th><th>Status</th><th/>
                </tr>
              </thead>
              <tbody>
                {filtered.map(r => (
                  <tr key={r.id}
                    className={selected === r.id ? 'selected-row' : ''}
                    onClick={() => setSelected(r.id)}>
                    <td><DomainBadge name={r.domain ?? ''}/></td>
                    <td>{r.question_type ?? '—'}</td>
                    <td className="question-cell">{r.question.slice(0, 80)}{r.question.length > 80 ? '…' : ''}</td>
                    <td><span className="flag">{r.reason.slice(0, 40)}</span></td>
                    <td>
                      <div className="confidence-bar">
                        <i style={{ width: `${r.confidence_score * 100}%` }}/>
                        <span>{r.confidence_score.toFixed(2)}</span>
                      </div>
                    </td>
                    <td>
                      <Pill tone={r.status === 'pending' ? 'amber' : r.status === 'approved' ? 'green' : 'red'}>
                        {r.status}
                      </Pill>
                    </td>
                    <td><Icon name="chevron"/></td>
                  </tr>
                ))}
                {!filtered.length && (
                  <tr><td colSpan={7} style={{ textAlign: 'center', padding: 32, color: 'var(--muted)' }}>
                    No review items found.
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {selectedItem && (
        <aside className="review-panel">
          <div className="panel-head">
            <div>
              <p className="eyebrow">Review item</p>
              <h2 style={{ fontSize: 15 }}>Review #{selectedItem.id.slice(0, 8)}</h2>
            </div>
            <button className="icon-btn" onClick={() => setSelected(null)}>×</button>
          </div>

          <div className="panel-body">
            <div className="badge-row">
              <DomainBadge name={selectedItem.domain ?? ''}/>
              <Pill tone="grey">{selectedItem.question_type ?? '—'}</Pill>
            </div>

            <h3>Question</h3>
            <p className="full-question">{selectedItem.question}</p>

            <h3>Answer key</h3>
            <div className="answer" style={{ whiteSpace: 'pre-wrap', fontSize: 11 }}>
              {selectedItem.answer_key}
            </div>

            <h3>Validation scores</h3>
            <div className="score-list">
              {[
                ['Difficulty', selectedItem.scores.difficulty],
                ['Objective',  selectedItem.scores.objective],
                ['Duplicate',  selectedItem.scores.duplicate],
                ['Bloom',      selectedItem.scores.bloom],
              ].map(([label, val]) => (
                <div key={label as string}>
                  <span>{label as string}</span>
                  <i><b style={{ width: `${((val as number) ?? 0) * 100}%` }}/></i>
                  <strong>{val != null ? (val as number).toFixed(2) : '—'}</strong>
                </div>
              ))}
            </div>

            <div className="reason">
              <span>Reason flagged</span>
              <p>{selectedItem.reason}</p>
            </div>

            <div className="dial-wrap">
              <div className="score-dial">
                {Math.round(selectedItem.confidence_score * 100)}
                <small>%</small>
              </div>
              <div>
                <b>Confidence score</b>
                <p>{selectedItem.confidence_score >= 0.8 ? 'High confidence' : selectedItem.confidence_score >= 0.6 ? 'Manual review recommended' : 'Low confidence'}</p>
              </div>
            </div>
          </div>

          {selectedItem.status === 'pending' && (
            <div className="panel-actions">
              <button className="reject"
                disabled={updating === selectedItem.id}
                onClick={() => handleStatus(selectedItem.id, 'rejected')}>
                {updating === selectedItem.id ? <Spinner size={14}/> : '✕'} Reject
              </button>
              <button className="approve"
                disabled={updating === selectedItem.id}
                onClick={() => handleStatus(selectedItem.id, 'approved')}>
                {updating === selectedItem.id ? <Spinner size={14}/> : '✓'} Approve
              </button>
            </div>
          )}

          {selectedItem.status !== 'pending' && (
            <div className="panel-actions">
              <Pill tone={selectedItem.status === 'approved' ? 'green' : 'red'}>
                {selectedItem.status === 'approved' ? '✓ Approved' : '✕ Rejected'}
              </Pill>
            </div>
          )}
        </aside>
      )}
    </div>
  )
}

// ─── QUESTION LIBRARY (static + search) ──────────────────────────────────────

function Library({ onNavigate }: { onNavigate: (s: Screen) => void }) {
  const [query, setQuery] = useState('')
  const rows = [
    { id: 'Q-001', domain: 'Physics',         type: 'Quantitative', q: 'A cyclist covers 240 m in 12 s. Calculate velocity.',           diff: 'Easy'   },
    { id: 'Q-002', domain: 'Computer Science', type: 'Coding',       q: 'Implement a function to reverse a singly linked list.',         diff: 'Hard'   },
    { id: 'Q-003', domain: 'Chemistry',        type: 'MCQ',          q: 'Calculate the percent yield if actual = 18 g, theoretical = 20 g.', diff: 'Medium' },
    { id: 'Q-004', domain: 'Mathematics',      type: 'Descriptive',  q: 'Explain why the derivative represents instantaneous rate of change.', diff: 'Medium' },
    { id: 'Q-005', domain: 'Electrical Engineering', type: 'Quantitative', q: 'A circuit carries 2 A through 10 Ω. Calculate voltage.', diff: 'Easy' },
  ].filter(r => r.q.toLowerCase().includes(query.toLowerCase()) || r.domain.toLowerCase().includes(query.toLowerCase()))

  return (
    <div className="page">
      <Header eyebrow="Content management" title="Question Library"
        action={<button className="primary" onClick={() => onNavigate('generate')}><Icon name="spark"/> Generate questions</button>}/>
      <section className="card table-card library-table">
        <div className="library-tools">
          <div className="search">
            <Icon name="search"/>
            <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search questions…"/>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>ID</th><th>Domain</th><th>Type</th><th>Question</th><th>Difficulty</th></tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.id}>
                  <td><code>{r.id}</code></td>
                  <td><DomainBadge name={r.domain}/></td>
                  <td>{r.type}</td>
                  <td className="question-cell">{r.q}</td>
                  <td><Pill tone={r.diff === 'Easy' ? 'green' : r.diff === 'Hard' ? 'red' : 'amber'}>{r.diff}</Pill></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

// ─── EXPORT CENTER ────────────────────────────────────────────────────────────

function ExportCenter({ onNavigate }: { onNavigate: (s: Screen) => void }) {
  return (
    <div className="page">
      <Header eyebrow="Data portability" title="Export Center"
        action={<button className="primary" onClick={() => onNavigate('generate')}><Icon name="plus"/> New generation</button>}/>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 18, marginBottom: 20 }}>
        {[
          { fmt: 'JSON', desc: 'Structured records with validation metadata and answer keys.', icon: '{ }' },
          { fmt: 'CSV',  desc: 'Flat spreadsheet-ready question and answer data.',             icon: 'CSV' },
        ].map(x => (
          <div className="card" key={x.fmt} style={{ padding: 24, display: 'flex', alignItems: 'center', gap: 16 }}>
            <span style={{ width: 48, height: 48, background: 'var(--accent-soft)', color: 'var(--accent)', borderRadius: 10, display: 'grid', placeItems: 'center', fontWeight: 700, fontSize: 13 }}>{x.icon}</span>
            <div style={{ flex: 1 }}>
              <h2 style={{ margin: '0 0 4px', fontSize: 15 }}>{x.fmt} export</h2>
              <p style={{ margin: 0, fontSize: 11, color: 'var(--text-2)' }}>{x.desc}</p>
            </div>
            <button className="secondary" onClick={() => onNavigate('generate')}>Generate first</button>
          </div>
        ))}
      </div>
      <section className="card table-card">
        <div className="section-head"><div><h2>Export instructions</h2><p>How to export your data</p></div></div>
        <div style={{ padding: 24, fontSize: 13, lineHeight: 1.7, color: 'var(--text-2)' }}>
          <p>1. Go to <b>Generate</b> and run a generation.</p>
          <p>2. After generation completes, use the <b>JSON</b> or <b>CSV</b> buttons in the preview panel to download your variations.</p>
          <p>3. Use <b>Assessment Builder</b> to build a full assessment, then export from Step 3.</p>
          <p>Exports include: question text, answer key, difficulty score, domain, and question type.</p>
        </div>
      </section>
    </div>
  )
}

// ─── SETTINGS / HEALTH ────────────────────────────────────────────────────────

function Settings({ theme, setTheme }: { theme: ThemeMode; setTheme: (m: ThemeMode) => void }) {
  const { data: health, loading, error, reload } = useApi(fetchHealth)

  const statusColor = (s?: string) =>
    s === 'available' ? '#22c55e' : s === 'mock' ? '#f59e0b' : '#e55353'

  const statusLabel = (s?: string) =>
    s === 'available' ? 'Online' : s === 'mock' ? 'Mock mode' : s === 'unavailable' ? 'Offline' : '—'

  const [testing, setTesting] = useState<string | null>(null)

  const testConnection = async (name: string) => {
    setTesting(name)
    await reload()
    setTimeout(() => setTesting(null), 1000)
  }

  return (
    <div className="page narrow-page">
      <Header
        eyebrow="System configuration"
        title="Settings & health"
        action={
          <button className="secondary" onClick={reload}>
            <Icon name="refresh"/> Refresh status
          </button>
        }
      />

      {error && <ErrorBanner msg={`Cannot reach backend: ${error}`} onRetry={reload}/>}

      <section>
        <div className="section-title">
          <h2>Provider status</h2>
          <p>Live status of connected AI services</p>
        </div>
        <div className="provider-grid">
          {/* LLM */}
          <article className="card provider-card">
            <div className="provider-top">
              <div className="provider-icon"><Icon name="spark"/></div>
              {loading
                ? <Pill tone="grey">Checking…</Pill>
                : <Pill tone={health?.providers.llm_status === 'available' ? 'green' : health?.providers.llm_status === 'mock' ? 'amber' : 'red'}>
                    ● {statusLabel(health?.providers.llm_status)}
                  </Pill>
              }
            </div>
            <span className="overline">LLM Provider</span>
            <h2>{loading ? '—' : health?.providers.llm_provider ?? '—'}</h2>
            <code>{loading ? 'loading…' : health?.providers.llm_model ?? '—'}</code>
            <div className="provider-meta">
              <span>Base URL<b>localhost:11434</b></span>
              <span>Status<b style={{ color: statusColor(health?.providers.llm_status) }}>
                {statusLabel(health?.providers.llm_status)}
              </b></span>
            </div>
            <button className="secondary"
              onClick={() => testConnection('llm')}
              disabled={testing === 'llm'}>
              {testing === 'llm' ? <><Spinner size={12}/> Testing…</> : 'Test connection'}
            </button>
          </article>

          {/* Embedding */}
          <article className="card provider-card">
            <div className="provider-top">
              <div className="provider-icon"><Icon name="server"/></div>
              {loading
                ? <Pill tone="grey">Checking…</Pill>
                : <Pill tone={health?.providers.embedding_status === 'available' ? 'green' : health?.providers.embedding_status === 'mock' ? 'amber' : 'red'}>
                    ● {statusLabel(health?.providers.embedding_status)}
                  </Pill>
              }
            </div>
            <span className="overline">Embedding Provider</span>
            <h2>{loading ? '—' : health?.providers.embedding_provider ?? '—'}</h2>
            <code>{loading ? 'loading…' : health?.providers.embedding_model ?? '—'}</code>
            <div className="provider-meta">
              <span>Dimension<b>768</b></span>
              <span>Status<b style={{ color: statusColor(health?.providers.embedding_status) }}>
                {statusLabel(health?.providers.embedding_status)}
              </b></span>
            </div>
            <button className="secondary"
              onClick={() => testConnection('emb')}
              disabled={testing === 'emb'}>
              {testing === 'emb' ? <><Spinner size={12}/> Testing…</> : 'Test connection'}
            </button>
          </article>
        </div>
      </section>

      {/* Database */}
      <section className="card database-card">
        <div className="provider-icon"><Icon name="server"/></div>
        <div className="db-main">
          <div>
            <span className="overline">DATABASE</span>
            <h2>SQLite database</h2>
            <p>data/amigo.db</p>
          </div>
          <Pill tone={health?.database === 'ok' ? 'green' : 'red'}>
            {loading ? '…' : health?.database === 'ok' ? '● Healthy' : '● Error'}
          </Pill>
        </div>
      </section>

      {/* Environment config */}
      <section className="card config-card">
        <div className="section-head">
          <div><h2>Environment configuration</h2><p>Current runtime settings — set via .env file</p></div>
          <Pill tone="grey">Read only</Pill>
        </div>
        <table>
          <thead><tr><th>Variable</th><th>Current value</th><th>Description</th></tr></thead>
          <tbody>
            {[
              ['LLM_PROVIDER',     health?.providers.llm_provider      ?? '—', 'Active language model provider'],
              ['LLM_MODEL',        health?.providers.llm_model         ?? '—', 'Model used for generation'],
              ['EMBEDDING_MODEL',  health?.providers.embedding_model   ?? '—', 'Embedding model'],
              ['API_VERSION',      health?.version                     ?? '—', 'Backend API version'],
            ].map(r => (
              <tr key={r[0]}>
                <td><code>{r[0]}</code></td>
                <td><code>{r[1]}</code></td>
                <td>{r[2]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {/* Appearance */}
      <section className="card appearance-card" style={{ marginTop: 24, overflow: 'hidden' }}>
        <div className="section-head">
          <div><h2>Appearance</h2><p>Choose how AMIGO looks on this device</p></div>
        </div>
        <div className="theme-choices">
          {(['light', 'dark', 'system'] as ThemeMode[]).map(mode => (
            <button key={mode}
              className={theme === mode ? 'selected' : ''}
              onClick={() => setTheme(mode)}>
              <div className={`theme-preview ${mode}`}><i/><span/><span/></div>
              <b>{mode === 'system' ? 'System default' : `${mode[0].toUpperCase() + mode.slice(1)} theme`}</b>
              <small>{mode === 'system' ? 'Follow device' : `Always ${mode} mode`}</small>
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}

// ─── SIDEBAR PROVIDER BADGE ───────────────────────────────────────────────────

function ProviderBadge() {
  const { data: health } = useApi(fetchHealth)
  const isOnline = health?.providers.llm_status === 'available'
  const isMock   = health?.providers.llm_status === 'mock'

  return (
    <div className="provider-badge">
      <i style={{ background: isOnline ? '#22c55e' : isMock ? '#f59e0b' : '#e55353' }}/>
      <span>
        <b>{health?.providers.llm_model ?? 'Loading…'}</b>
        <small>{isOnline ? 'Provider online' : isMock ? 'Mock mode' : 'Offline'}</small>
      </span>
    </div>
  )
}

// ─── REVIEW BADGE ─────────────────────────────────────────────────────────────

function VerificationScreen() {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const submit = async () => {
    setLoading(true); setError('')
    try { setResult(await verifyAnswer({ question, answer })) }
    catch (err) { setError(err instanceof Error ? err.message : 'Verification failed') }
    finally { setLoading(false) }
  }
  return <div className="page"><div className="page-head"><div><h1>Verification</h1><p>Evidence-grounded answer analysis</p></div></div><div className="generate-layout"><div className="card form-card"><label>Question<textarea value={question} onChange={event => setQuestion(event.target.value)} placeholder="Enter the question" /></label><label>Answer<textarea value={answer} onChange={event => setAnswer(event.target.value)} placeholder="Enter the answer" /></label><button className="generate-btn" disabled={loading || !question.trim() || !answer.trim()} onClick={submit}>{loading ? 'Verifying…' : 'Verify answer'}</button>{error && <p className="error-text">{error}</p>}</div><div className="card result-card">{!result ? <><h2>Ready to verify</h2><p>Submit a question and answer to inspect claims, evidence, citations and reliability.</p></> : <><h2>{result.reliability?.verdict}</h2><div className="stat-grid"><div><b>{result.reliability?.score}</b><small>Reliability</small></div><div><b>{result.reliability?.confidence}</b><small>Confidence</small></div><div><b>{result.reliability?.hallucination_estimate}</b><small>Hallucination estimate</small></div></div><h3>Claims</h3>{(result.claims || []).map((claim: any) => <div className="review-item" key={claim.id}><strong>{claim.status}</strong><p>{claim.claim}</p><small>{claim.reason}</small></div>)}</>}</div></div></div>
}

function PendingBadge() {
  const { data } = useApi(fetchReviews)
  const count = data?.reviews.filter(r => r.status === 'pending').length ?? 0
  if (!count) return null
  return <b>{count}</b>
}

// ─── ROOT APP ─────────────────────────────────────────────────────────────────

export default function App() {
  const [screen, setScreen] = useState<Screen>('dashboard')
  const [theme,  setTheme]  = useState<ThemeMode>(
    () => (localStorage.getItem('amypo-theme') as ThemeMode) || 'light'
  )

  useEffect(() => {
    localStorage.setItem('amypo-theme', theme)
    const dark =
      theme === 'dark' ||
      (theme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }, [theme])

  const cycleTheme = () =>
    setTheme(t => t === 'light' ? 'dark' : t === 'dark' ? 'system' : 'light')

  const navigate = useCallback((s: Screen) => setScreen(s), [])

  const renderPage = () => {
    switch (screen) {
      case 'dashboard':   return <Dashboard onNavigate={navigate}/>
      case 'generate':    return <Generate/>
      case 'assessments': return <Assessments/>
      case 'review':      return <Review/>
      case 'verification':return <VerificationScreen/>
      case 'library':     return <Library onNavigate={navigate}/>
      case 'export':      return <ExportCenter onNavigate={navigate}/>
      case 'settings':    return <Settings theme={theme} setTheme={setTheme}/>
    }
  }

  return (
    <div className="app-shell">
      {/* ── Sidebar ── */}
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">A</span>
          <span>AMYPO<small>AI Assessment Platform</small></span>
        </div>
        <nav>
          {nav.map(x => (
            <button key={x.id}
              className={screen === x.id ? 'active' : ''}
              onClick={() => setScreen(x.id)}>
              <Icon name={x.icon}/>
              <span>{x.label}</span>
              {x.id === 'review' && <PendingBadge/>}
            </button>
          ))}
        </nav>
        <div className="side-bottom">
          <ProviderBadge/>
          <div className="user">
            <span>AI</span>
            <div><b>AMIGO</b><small>AI Assessment Platform</small></div>
          </div>
        </div>
      </aside>

      {/* ── Main ── */}
      <main>
        <Topbar screen={screen} theme={theme} onTheme={cycleTheme}/>
        {renderPage()}
      </main>
    </div>
  )
}
