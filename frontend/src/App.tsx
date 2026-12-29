import { useCallback, useEffect, useRef, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  CalendarClock,
  Headphones,
  Loader2,
  Moon,
  Newspaper,
  Radio,
  Scale,
  Send,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  TrendingUp,
  Zap,
} from 'lucide-react';
import { AnalyticsView } from './components/AnalyticsView';
import { ArchiveView } from './components/ArchiveView';
import { BeatsView } from './components/BeatsView';
import { DeskCopilot } from './components/DeskCopilot';
import { EditionReader } from './components/EditionReader';
import { PipelineStrip } from './components/PipelineStrip';
import { SettingsModal } from './components/SettingsModal';
import { TrendsView } from './components/TrendsView';
import { api } from './services/api';
import type {
  AudienceType,
  BeatCreateRequest,
  BeatItem,
  DepthMode,
  EditionDetail,
  EditionSummary,
  EditorialFormat,
  NodeTrace,
  SettingsResponse,
  TimeWindow,
  TrendItem,
} from './types/newsroom';

type NavPage = 'studio' | 'trends' | 'archive' | 'beats' | 'analytics';

const STARTER_TOPICS = [
  'Solid-state EV batteries manufacturing breakthroughs',
  'Enterprise AI agents vs chat copilots',
  'India UPI global expansion & fintech outlook',
  'Nuclear energy deals powering AI data centers',
];

const INITIAL_PIPELINE: NodeTrace[] = [
  { node: 'planner', label: 'Desk Planner', status: 'pending', duration_ms: 0, summary: '', output_preview: '' },
  { node: 'researcher', label: 'Source Researcher', status: 'pending', duration_ms: 0, summary: '', output_preview: '' },
  { node: 'analyst', label: 'Market Analyst', status: 'pending', duration_ms: 0, summary: '', output_preview: '' },
  { node: 'writer', label: 'Lead Writer', status: 'pending', duration_ms: 0, summary: '', output_preview: '' },
  { node: 'fact_checker', label: 'Fact-Checker', status: 'pending', duration_ms: 0, summary: '', output_preview: '' },
  { node: 'producer', label: 'Audio & Social', status: 'pending', duration_ms: 0, summary: '', output_preview: '' },
];

export function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    return (localStorage.getItem('dispatchos-theme') as 'light' | 'dark') || 'light';
  });
  const [page, setPage] = useState<NavPage>('studio');
  const [activeEdition, setActiveEdition] = useState<EditionDetail | null>(null);
  const [editions, setEditions] = useState<EditionSummary[]>([]);
  const [beats, setBeats] = useState<BeatItem[]>([]);
  const [topTrends, setTopTrends] = useState<TrendItem[]>([]);
  const [settingsInfo, setSettingsInfo] = useState<SettingsResponse | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [toasts, setToasts] = useState<Array<{ id: number; msg: string; isError?: boolean }>>([]);

  // Composer state
  const [topic, setTopic] = useState('');
  const [format, setFormat] = useState<EditorialFormat>('smart_brevity');
  const [depth, setDepth] = useState<DepthMode>('standard');
  const [timeWindow, setTimeWindow] = useState<TimeWindow>('7d');
  const [audience, setAudience] = useState<AudienceType>('executive');
  const [angle, setAngle] = useState('');
  const [customUrlsText, setCustomUrlsText] = useState('');
  const [comparePerspectives, setComparePerspectives] = useState(true);
  const [includeMarkets, setIncludeMarkets] = useState(true);
  const [includeAudio, setIncludeAudio] = useState(true);
  const [showAdvanced, setShowAdvanced] = useState(false);

  // Streaming pipeline state
  const [isGenerating, setIsGenerating] = useState(false);
  const [pipelineNodes, setPipelineNodes] = useState<NodeTrace[]>([]);
  const [activeStreamMsg, setActiveStreamMsg] = useState('');
  const [streamMeta, setStreamMeta] = useState<{ provider?: string; model?: string }>({});
  const abortRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const notify = useCallback((msg: string, isError = false) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, msg, isError }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3600);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('dispatchos-theme', theme);
  }, [theme]);

  const refreshLibrary = useCallback(async () => {
    try {
      const [eds, bts] = await Promise.all([api.listEditions(), api.listBeats()]);
      setEditions(eds);
      setBeats(bts);
    } catch {
      // handled silently on startup retry
    }
  }, []);

  useEffect(() => {
    refreshLibrary();
    api.getSettings().then((s) => {
      setSettingsInfo(s);
      setFormat(s.preferences.default_format);
      setDepth(s.preferences.default_depth);
      setAudience(s.preferences.default_audience);
    }).catch(() => {});
    api.getTrends('Top Stories', 6).then((r) => setTopTrends(r.items)).catch(() => {});
  }, [refreshLibrary]);

  // Global keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setActiveEdition(null);
        setPage('studio');
        setTimeout(() => inputRef.current?.focus(), 60);
      } else if ((e.metaKey || e.ctrlKey) && e.key === '/') {
        e.preventDefault();
        setCopilotOpen((v) => !v);
      } else if (e.key === 'Escape') {
        if (showSettings) setShowSettings(false);
        else if (copilotOpen) setCopilotOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [showSettings, copilotOpen]);

  const openEditionById = async (id: string) => {
    try {
      const ed = await api.getEdition(id);
      setActiveEdition(ed);
      setPipelineNodes(ed.pipeline_trace || []);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not load edition.', true);
    }
  };

  const dispatchTopic = async (overrideTopic?: string, beatId?: string) => {
    const targetTopic = (overrideTopic ?? topic).trim();
    if (!targetTopic) {
      notify('Enter a topic or pick a breaking headline to dispatch.', true);
      inputRef.current?.focus();
      return;
    }
    if (isGenerating) return;

    const urls = customUrlsText
      .split(/[\n,]+/)
      .map((u) => u.trim())
      .filter((u) => u.startsWith('http'));

    setActiveEdition(null);
    setPage('studio');
    setIsGenerating(true);
    setPipelineNodes(INITIAL_PIPELINE.map((n) => ({ ...n, status: 'pending', duration_ms: 0 })));
    setActiveStreamMsg('Initializing 6-agent LangGraph state machine…');

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      await api.streamEdition(
        {
          topic: targetTopic,
          editorial_format: format,
          depth,
          time_window: timeWindow,
          audience,
          angle: angle.trim(),
          custom_urls: urls,
          compare_perspectives: comparePerspectives,
          include_markets: includeMarkets,
          include_audio: includeAudio,
          beat_id: beatId ?? null,
        },
        (evt) => {
          if (evt.type === 'run_started') {
            setStreamMeta({ provider: evt.provider, model: evt.model });
          } else if (evt.type === 'node_started') {
            setActiveStreamMsg(evt.message);
            setPipelineNodes((prev) =>
              prev.map((n) => (n.node === evt.node ? { ...n, status: 'running' } : n)),
            );
          } else if (evt.type === 'node_completed') {
            setPipelineNodes((prev) =>
              prev.map((n) => (n.node === evt.node ? evt.trace : n)),
            );
          } else if (evt.type === 'edition_completed') {
            setActiveEdition(evt.edition);
            setTopic('');
            refreshLibrary();
            notify(`Edition published — Trust Score ${evt.edition.metrics.trust_score}/100.`);
          } else if (evt.type === 'error') {
            notify(evt.message, true);
          }
        },
        ctrl.signal,
      );
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        notify(err instanceof Error ? err.message : 'Pipeline failed.', true);
      }
    } finally {
      setIsGenerating(false);
      abortRef.current = null;
    }
  };

  const handleRunBeat = (beat: BeatItem) => {
    setFormat(beat.editorial_format);
    setAudience(beat.audience);
    dispatchTopic(beat.topic_query, beat.id);
  };

  const activeProvider = settingsInfo?.provider_status.active_provider ?? 'connecting';
  const isLlmLive = ['groq', 'openai', 'gemini'].includes(activeProvider);
  const avgTrust = editions.length
    ? Math.round(editions.reduce((a, e) => a + e.trust_score, 0) / editions.length)
    : 0;
  const totalSources = editions.reduce((a, e) => a + e.source_count, 0);

  const todayFormatted = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date());

  return (
    <div className="app-shell">
      {/* Persistent Broadsheet Masthead */}
      <header className="masthead">
        <div className="masthead-inner">
          <button
            type="button"
            className="brand-group"
            onClick={() => {
              setActiveEdition(null);
              setPage('studio');
            }}
          >
            <div className="brand-mark">D</div>
            <div className="brand-text">
              <span className="brand-name">DispatchOS</span>
              <span className="brand-sub">Autonomous AI Newsroom</span>
            </div>
          </button>

          <nav className="primary-nav" aria-label="Main navigation">
            {(
              [
                ['studio', 'Studio', Newspaper],
                ['trends', 'Radar', Radio],
                ['archive', 'Archive', BookOpen],
                ['beats', 'Beats', CalendarClock],
                ['analytics', 'Telemetry', BarChart3],
              ] as const
            ).map(([key, label, Icon]) => (
              <button
                key={key}
                type="button"
                className={`nav-tab ${page === key && !activeEdition ? 'active' : ''}`}
                onClick={() => {
                  setActiveEdition(null);
                  setPage(key);
                }}
              >
                <Icon size={15} /> {label}
              </button>
            ))}
          </nav>

          <div className="masthead-actions">
            <button
              type="button"
              className="provider-indicator"
              onClick={() => setShowSettings(true)}
              title="Configure LLM Provider & Engine Settings"
            >
              <span className={`provider-dot ${isLlmLive ? '' : 'fallback'}`} />
              <span>{activeProvider === 'live-web-editorial' ? 'Live Web Mode' : activeProvider}</span>
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-icon"
              onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
              aria-label="Toggle color theme"
              title="Toggle Archival Light / Late Edition Dark"
            >
              {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-icon"
              onClick={() => setShowSettings(true)}
              aria-label="Open settings"
              title="Newsroom Settings"
            >
              <Settings size={16} />
            </button>
          </div>
        </div>
      </header>

      <main className="main-container">
        {/* Live Pipeline Strip (shown while running or after a fresh edition) */}
        {(isGenerating || (pipelineNodes.length > 0 && activeEdition)) && page === 'studio' && (
          <PipelineStrip
            isRunning={isGenerating}
            nodes={pipelineNodes}
            activeMessage={activeStreamMsg}
            provider={streamMeta.provider ?? activeEdition?.provider}
            model={streamMeta.model ?? activeEdition?.model}
            onDismiss={() => setPipelineNodes([])}
          />
        )}

        {/* Active Edition Reader View */}
        {activeEdition ? (
          <EditionReader
            edition={activeEdition}
            onBack={() => setActiveEdition(null)}
            onEditionChange={(updated) => {
              setActiveEdition(updated);
              refreshLibrary();
            }}
            onDeleted={() => {
              setActiveEdition(null);
              refreshLibrary();
            }}
            onNotify={notify}
          />
        ) : (
          <>
            {page === 'studio' && (
              <div className="animate-in">
                {/* Broadsheet Studio Hero Masthead */}
                <section className="studio-masthead">
                  <div>
                    <div className="studio-dateline">{todayFormatted} · Edition Desk</div>
                    <h1 className="studio-headline">
                      Briefings verified before they print.
                    </h1>
                    <p className="studio-deck">
                      Dispatch any topic to six specialized LangGraph agents—planning queries, triangulating live sources, tracking markets, auditing every claim, and scripting a dual-voice audio briefing.
                    </p>
                  </div>
                  <div className="studio-metrics">
                    <div className="studio-metric-item">
                      <span className="studio-metric-val tabular">{editions.length}</span>
                      <span className="studio-metric-lbl">Editions</span>
                    </div>
                    <div className="studio-metric-item">
                      <span className="studio-metric-val tabular">{totalSources}</span>
                      <span className="studio-metric-lbl">Sources</span>
                    </div>
                    <div className="studio-metric-item">
                      <span className="studio-metric-val tabular">{avgTrust || '—'}</span>
                      <span className="studio-metric-lbl">Avg Trust</span>
                    </div>
                  </div>
                </section>

                {/* Assignment Desk Composer */}
                <section className="composer-card" aria-label="Dispatch Assignment Desk">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      dispatchTopic();
                    }}
                  >
                    <div className="composer-input-row">
                      <input
                        ref={inputRef}
                        id="topic-input"
                        className="composer-topic-input"
                        type="text"
                        value={topic}
                        onChange={(e) => setTopic(e.target.value)}
                        placeholder="Assign a story — e.g., Latest breakthroughs in solid-state EV batteries…"
                        disabled={isGenerating}
                      />
                      <button
                        type="submit"
                        className="btn btn-crimson"
                        style={{ padding: '0 22px', fontSize: '0.92rem' }}
                        disabled={isGenerating}
                      >
                        {isGenerating ? (
                          <>
                            <Loader2 size={16} className="spin" /> Running Desk…
                          </>
                        ) : (
                          <>
                            <Send size={15} /> Dispatch
                          </>
                        )}
                      </button>
                    </div>

                    <div className="composer-controls">
                      <label className="field-inline">
                        <span className="field-label">Format</span>
                        <select
                          className="select-clean"
                          value={format}
                          onChange={(e) => setFormat(e.target.value as EditorialFormat)}
                        >
                          <option value="smart_brevity">Smart Brevity</option>
                          <option value="executive_brief">Executive Brief</option>
                          <option value="investigative">Investigative</option>
                          <option value="tech_dispatch">Tech Dispatch</option>
                          <option value="social_kit">Social Kit</option>
                        </select>
                      </label>

                      <label className="field-inline">
                        <span className="field-label">Audience</span>
                        <select
                          className="select-clean"
                          value={audience}
                          onChange={(e) => setAudience(e.target.value as AudienceType)}
                        >
                          <option value="executive">Executive</option>
                          <option value="investor">Investor</option>
                          <option value="developer">Developer</option>
                          <option value="general">General</option>
                        </select>
                      </label>

                      <label className="field-inline">
                        <span className="field-label">Window</span>
                        <select
                          className="select-clean"
                          value={timeWindow}
                          onChange={(e) => setTimeWindow(e.target.value as TimeWindow)}
                        >
                          <option value="24h">Past 24 hours</option>
                          <option value="7d">Past 7 days</option>
                          <option value="30d">Past 30 days</option>
                          <option value="all">All time</option>
                        </select>
                      </label>

                      <label className="field-inline">
                        <span className="field-label">Depth</span>
                        <select
                          className="select-clean"
                          value={depth}
                          onChange={(e) => setDepth(e.target.value as DepthMode)}
                        >
                          <option value="quick">Quick (4 src)</option>
                          <option value="standard">Standard (8 src)</option>
                          <option value="deep">Deep (12 src)</option>
                        </select>
                      </label>

                      <button
                        type="button"
                        className={`toggle-chip ${comparePerspectives ? 'active' : ''}`}
                        onClick={() => setComparePerspectives((v) => !v)}
                        title="Generate Bull / Bear / Synthesis framing"
                      >
                        <Scale size={12} /> Perspectives
                      </button>

                      <button
                        type="button"
                        className={`toggle-chip ${includeMarkets ? 'active' : ''}`}
                        onClick={() => setIncludeMarkets((v) => !v)}
                        title="Attach live Yahoo Finance ticker snapshots"
                      >
                        <TrendingUp size={12} /> Markets
                      </button>

                      <button
                        type="button"
                        className={`toggle-chip ${includeAudio ? 'active' : ''}`}
                        onClick={() => setIncludeAudio((v) => !v)}
                        title="Generate dual-host podcast script"
                      >
                        <Headphones size={12} /> Audio
                      </button>

                      <button
                        type="button"
                        className="toggle-chip"
                        style={{ marginLeft: 'auto' }}
                        onClick={() => setShowAdvanced((v) => !v)}
                      >
                        <SlidersHorizontal size={12} /> {showAdvanced ? 'Hide' : 'Angle & URLs'}
                      </button>
                    </div>

                    {showAdvanced && (
                      <div className="advanced-drawer animate-in">
                        <label className="field-inline">
                          <span className="field-label">Editorial Angle / Lens (optional)</span>
                          <input
                            className="input-clean"
                            value={angle}
                            onChange={(e) => setAngle(e.target.value)}
                            placeholder="e.g., Focus on unit economics and enterprise adoption"
                          />
                        </label>
                        <label className="field-inline">
                          <span className="field-label">Include Primary Source URLs (comma-separated, SSRF-safe)</span>
                          <input
                            className="input-clean"
                            value={customUrlsText}
                            onChange={(e) => setCustomUrlsText(e.target.value)}
                            placeholder="https://reuters.com/..., https://arxiv.org/..."
                          />
                        </label>
                      </div>
                    )}

                    <div className="starter-chips">
                      <span className="starter-label">Suggested:</span>
                      {STARTER_TOPICS.map((st) => (
                        <button
                          key={st}
                          type="button"
                          className="starter-chip"
                          onClick={() => setTopic(st)}
                        >
                          {st}
                        </button>
                      ))}
                    </div>
                  </form>
                </section>

                {/* Two-Column Studio Desk: Recent Editions + Live Wire */}
                <div className="studio-sections-grid">
                  <section>
                    <div className="section-header-rule">
                      <span className="section-kicker">Latest From the Desk</span>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPage('archive')}>
                        View Archive →
                      </button>
                    </div>
                    <div className="edition-grid" style={{ gridTemplateColumns: '1fr' }}>
                      {editions.slice(0, 4).map((ed) => (
                        <article
                          key={ed.id}
                          className="edition-card"
                          onClick={() => openEditionById(ed.id)}
                        >
                          <div className="edition-card-kicker">
                            <span className="kicker-text">{ed.category}</span>
                            <span className="badge badge-verified tabular">
                              <ShieldCheck size={10} /> Trust {ed.trust_score}
                            </span>
                          </div>
                          <h2 className="edition-card-title">{ed.title}</h2>
                          <p className="edition-card-sub">{ed.subtitle}</p>
                          <div className="edition-card-foot tabular">
                            <span>
                              {ed.editorial_format.replace('_', ' ')} · {ed.source_count} sources
                            </span>
                            <span>
                              {ed.reading_time_minutes} min · {ed.created_at.slice(0, 10)}
                            </span>
                          </div>
                        </article>
                      ))}
                    </div>
                  </section>

                  <section>
                    <div className="section-header-rule">
                      <span className="section-kicker" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <Radio size={12} color="var(--accent-crimson)" /> Breaking Radar
                      </span>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPage('trends')}>
                        All Wires →
                      </button>
                    </div>
                    <div className="wire-list">
                      {topTrends.slice(0, 6).map((item) => (
                        <div key={item.id} className="wire-item">
                          <div>
                            <div className="wire-item-title">{item.title}</div>
                            <div className="wire-item-meta">
                              {item.source} · {item.published_at}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="btn btn-sm"
                            style={{ flexShrink: 0 }}
                            onClick={() => dispatchTopic(item.suggested_prompt || item.title)}
                            disabled={isGenerating}
                          >
                            <Zap size={12} /> Dispatch
                          </button>
                        </div>
                      ))}
                    </div>
                  </section>
                </div>
              </div>
            )}

            {page === 'trends' && (
              <TrendsView onDispatchTopic={(t) => dispatchTopic(t)} />
            )}

            {page === 'archive' && (
              <ArchiveView
                editions={editions}
                onOpenEdition={openEditionById}
                onNotify={notify}
              />
            )}

            {page === 'beats' && (
              <BeatsView
                beats={beats}
                onBeatsChanged={refreshLibrary}
                onRunBeat={handleRunBeat}
                onOpenEdition={openEditionById}
                onNotify={notify}
              />
            )}

            {page === 'analytics' && <AnalyticsView />}
          </>
        )}
      </main>

      <footer className="site-footer no-print">
        <div className="site-footer-inner">
          <span className="mono" style={{ fontSize: '0.7rem' }}>
            DispatchOS v2.0 · 6-Agent LangGraph State Machine · FastAPI + React
          </span>
          <div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
            <a href="/docs" target="_blank" rel="noopener noreferrer" className="mono" style={{ fontSize: '0.7rem' }}>
              OpenAPI Docs
            </a>
            <span className="mono" style={{ fontSize: '0.7rem' }}>
              <code>Ctrl+K</code> dispatch · <code>Ctrl+/</code> copilot
            </span>
          </div>
        </div>
      </footer>

      {showSettings && (
        <SettingsModal
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
          onClose={() => setShowSettings(false)}
          onSaved={(updated) => setSettingsInfo(updated)}
          onNotify={notify}
        />
      )}

      <DeskCopilot
        isOpen={copilotOpen}
        onToggle={() => setCopilotOpen((v) => !v)}
        activeEdition={activeEdition}
        pageContext={page}
        onDispatchTopic={(t) => dispatchTopic(t)}
        onCreateBeat={async (payload: BeatCreateRequest) => {
          await api.createBeat(payload);
          await refreshLibrary();
        }}
        onNavigate={(target) => {
          setActiveEdition(null);
          setPage(target);
        }}
        onNotify={notify}
      />

      {/* Toast stack */}
      <div className="toast-container" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.isError ? 'error' : ''}`}>
            {t.msg}
          </div>
        ))}
      </div>
    </div>
  );
}

export default App;
