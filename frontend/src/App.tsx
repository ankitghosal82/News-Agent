import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Clock3,
  Compass,
  FileText,
  FlaskConical,
  LoaderCircle,
  MessageCircle,
  Plus,
  Search,
  Send,
  Sparkles,
  SquareArrowOutUpRight,
} from "lucide-react";

import {
  askQuestion,
  createResearch,
  downloadExport,
  getAuthStatus,
  getResearch,
  listResearch,
  login,
  logout,
} from "./api";
import type { NewsletterType, ResearchDepth, ResearchSession } from "./types";

type View = "dashboard" | "history";

const steps = ["Planning research", "Research workflow", "Report ready"];

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(value),
  );
}

function statusLabel(status: ResearchSession["status"]) {
  if (status === "completed") return "Ready";
  if (status === "failed") return "Needs attention";
  if (status === "queued") return "In queue";
  return "In research";
}

function App() {
  const [view, setView] = useState<View>("dashboard");
  const [history, setHistory] = useState<ResearchSession[]>([]);
  const [selected, setSelected] = useState<ResearchSession | null>(null);
  const [topic, setTopic] = useState("");
  const [depth, setDepth] = useState<ResearchDepth>("standard");
  const [newsletterType, setNewsletterType] = useState<NewsletterType>("topic");
  const [submitting, setSubmitting] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [authStatus, setAuthStatus] = useState({ auth_required: false, authenticated: true });
  const [authReady, setAuthReady] = useState(false);
  const [password, setPassword] = useState("");
  const [loggingIn, setLoggingIn] = useState(false);

  const refreshHistory = useCallback(async () => {
    try {
      const result = await listResearch();
      setHistory(result.items);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load research history.");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    getAuthStatus()
      .then(async (status) => {
        if (cancelled) return;
        setAuthStatus(status);
        if (status.authenticated) await refreshHistory();
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Could not connect to the newsroom.");
        }
      })
      .finally(() => {
        if (!cancelled) setAuthReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [refreshHistory]);

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoggingIn(true);
    setError("");
    try {
      const status = await login(password);
      setAuthStatus(status);
      setPassword("");
      await refreshHistory();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not sign in.");
    } finally {
      setLoggingIn(false);
    }
  }

  async function handleLogout() {
    setError("");
    try {
      await logout();
      setAuthStatus({ auth_required: true, authenticated: false });
      setHistory([]);
      setSelected(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not sign out.");
    }
  }

  useEffect(() => {
    if (!selected || !["queued", "running"].includes(selected.status)) return;
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    const poll = async () => {
      try {
        const updated = await getResearch(selected.id);
        if (cancelled) return;
        setSelected(updated);
        setHistory((items) => [updated, ...items.filter((item) => item.id !== updated.id)]);
        if (["queued", "running"].includes(updated.status)) {
          timer = setTimeout(poll, 1800);
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Progress refresh failed.");
          timer = setTimeout(poll, 4000);
        }
      }
    };
    timer = setTimeout(poll, 900);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [selected?.id, selected?.status]);

  const completedCount = useMemo(
    () => history.filter((item) => item.status === "completed").length,
    [history],
  );

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    if (topic.trim().length < 3) {
      setError("Add a research topic with at least three characters.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await createResearch({
        topic: topic.trim(),
        depth,
        newsletter_type: newsletterType,
      });
      setSelected(created);
      setHistory((items) => [created, ...items.filter((item) => item.id !== created.id)]);
      setView("dashboard");
      setAnswer("");
      setNotice("Research request saved. Progress will update from the backend.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not start research.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || question.trim().length < 3) return;
    setAsking(true);
    setError("");
    try {
      const result = await askQuestion(selected.id, question.trim());
      setAnswer(result.answer);
      setQuestion("");
      const updated = await getResearch(selected.id);
      setSelected(updated);
      setHistory((items) => [updated, ...items.filter((item) => item.id !== updated.id)]);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not answer that question.");
    } finally {
      setAsking(false);
    }
  }

  async function handleExport(format: "md" | "pdf") {
    if (!selected) return;
    setError("");
    try {
      await downloadExport(selected.id, format);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not export this report.");
    }
  }

  function openResearch(item: ResearchSession) {
    setSelected(item);
    setAnswer("");
    setView("dashboard");
    setError("");
  }

  if (!authReady) {
    return <main className="auth-screen"><p>Connecting to the newsroom…</p></main>;
  }

  if (authStatus.auth_required && !authStatus.authenticated) {
    return (
      <main className="auth-screen">
        <form className="auth-card" onSubmit={handleLogin}>
          <div className="brand-mark"><BookOpen size={19} strokeWidth={2.2} /></div>
          <div className="eyebrow"><span className="eyebrow-line" /> PRIVATE RESEARCH WORKSPACE</div>
          <h1>Welcome back.</h1>
          <p>Enter your workspace password to continue.</p>
          {error && <div className="notice error-notice" role="alert"><CircleAlert size={17} />{error}</div>}
          <label className="field-label" htmlFor="workspace-password">WORKSPACE PASSWORD</label>
          <input
            id="workspace-password"
            className="auth-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
          />
          <button className="primary-button submit-button" type="submit" disabled={loggingIn}>
            {loggingIn ? <><LoaderCircle className="spin" size={17} /> Signing in…</> : <>Sign in <ArrowRight size={17} /></>}
          </button>
        </form>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#" onClick={() => setView("dashboard")} aria-label="Newsroom home">
          <span className="brand-mark"><BookOpen size={19} strokeWidth={2.2} /></span>
          <span>fieldnotes<span className="brand-period">.</span></span>
        </a>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="main-nav" aria-label="Main navigation">
          <button className={view === "dashboard" && !selected ? "nav-item active" : "nav-item"} onClick={() => { setView("dashboard"); setSelected(null); }}>
            <Compass size={17} /> Overview
          </button>
          <button className={view === "history" ? "nav-item active" : "nav-item"} onClick={() => { setView("history"); setSelected(null); }}>
            <Clock3 size={17} /> Research library <span className="nav-count">{history.length}</span>
          </button>
        </nav>
        <div className="sidebar-divider" />
        <div className="sidebar-section-heading">
          <span>RECENT RESEARCH</span>
          <button className="icon-button subtle" onClick={() => { setSelected(null); setView("dashboard"); }} aria-label="New research">
            <Plus size={16} />
          </button>
        </div>
        <div className="recent-list">
          {history.slice(0, 5).map((item) => (
            <button key={item.id} className="recent-item" onClick={() => openResearch(item)} title={item.topic}>
              <span className={`status-dot ${item.status}`} />
              <span>{item.topic}</span>
            </button>
          ))}
          {!history.length && <p className="sidebar-empty">Your saved reports will appear here.</p>}
        </div>
        <div className="sidebar-bottom">
          <div className="edition-card">
            <span className="edition-icon"><FlaskConical size={16} /></span>
            <div><strong>Evidence first</strong><small>Every report keeps its sources close.</small></div>
          </div>
          <div className="profile-row"><span className="profile-avatar">N</span><span><strong>Newsroom</strong><small>Research desk</small></span><ChevronDown size={15} /></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Newsroom</span><span className="crumb-slash">/</span><strong>{selected ? "Research report" : view === "history" ? "Library" : "Overview"}</strong></div>
          <div className="topbar-right"><span className="api-indicator"><span /> API workspace</span><span className="date-stamp">{new Intl.DateTimeFormat(undefined, { dateStyle: "full" }).format(new Date())}</span>{authStatus.auth_required && <button className="sign-out-button" onClick={handleLogout}>Sign out</button>}</div>
        </header>

        <div className="content-wrap">
          {error && <div className="notice error-notice" role="alert"><CircleAlert size={17} />{error}<button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
          {notice && <div className="notice success-notice" role="status"><CheckCircle2 size={17} />{notice}<button onClick={() => setNotice("")} aria-label="Dismiss message">×</button></div>}

          {view === "history" ? (
            <Library items={history} onOpen={openResearch} />
          ) : selected ? (
            <ResearchReport
              session={selected}
              answer={answer}
              question={question}
              asking={asking}
              onQuestionChange={setQuestion}
              onAsk={handleQuestion}
              onExport={handleExport}
              onBack={() => setSelected(null)}
            />
          ) : (
            <Dashboard
              history={history}
              completedCount={completedCount}
              topic={topic}
              depth={depth}
              newsletterType={newsletterType}
              submitting={submitting}
              onTopicChange={setTopic}
              onDepthChange={setDepth}
              onTypeChange={setNewsletterType}
              onSubmit={handleSubmit}
              onOpen={openResearch}
            />
          )}
        </div>
        <footer className="footer-note"><span>FIELDNOTES RESEARCH DESK</span><span>Grounded in sources. Honest about uncertainty.</span></footer>
      </main>
    </div>
  );
}

interface DashboardProps {
  history: ResearchSession[];
  completedCount: number;
  topic: string;
  depth: ResearchDepth;
  newsletterType: NewsletterType;
  submitting: boolean;
  onTopicChange: (value: string) => void;
  onDepthChange: (value: ResearchDepth) => void;
  onTypeChange: (value: NewsletterType) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onOpen: (item: ResearchSession) => void;
}

function Dashboard(props: DashboardProps) {
  const { history, completedCount, topic, depth, newsletterType, submitting } = props;
  return (
    <>
      <section className="welcome-row">
        <div><div className="eyebrow"><span className="eyebrow-line" /> YOUR EDITORIAL DESK</div><h1>Curiosity, <em>well sourced.</em></h1><p>Follow a question past the headline. Find the evidence, weigh the claims, and keep the receipts.</p></div>
        <div className="issue-mark"><span>ISSUE</span><strong>{String(new Date().getMonth() + 1).padStart(2, "0")}<i> / </i>{new Date().getFullYear()}</strong><small>INDEPENDENT RESEARCH</small></div>
      </section>

      <section className="dashboard-grid">
        <div className="research-composer panel">
          <div className="panel-kicker"><span className="kicker-icon"><Sparkles size={15} /></span> START A RESEARCH BRIEF</div>
          <h2>What deserves a closer look?</h2>
          <p className="panel-intro">We'll search for reporting and primary sources, compare the evidence, and show where certainty ends.</p>
          <form onSubmit={props.onSubmit}>
            <label className="field-label" htmlFor="topic">YOUR QUESTION OR TOPIC</label>
            <div className="topic-input-wrap"><Search size={18} /><input id="topic" value={topic} onChange={(event) => props.onTopicChange(event.target.value)} placeholder="e.g. What is changing in grid-scale batteries?" maxLength={240} minLength={3} required /></div>
            <div className="select-row">
              <label>Research depth<select value={depth} onChange={(event) => props.onDepthChange(event.target.value as ResearchDepth)}><option value="quick">Quick · 2 searches</option><option value="standard">Standard · 4 searches</option><option value="deep">Deep · 6 searches</option></select></label>
              <label>Brief format<select value={newsletterType} onChange={(event) => props.onTypeChange(event.target.value as NewsletterType)}><option value="topic">Topic brief</option><option value="report">Research report</option><option value="daily">Daily digest</option><option value="weekly">Weekly digest</option></select></label>
            </div>
            <button className="primary-button submit-button" type="submit" disabled={submitting}>
              {submitting ? <><LoaderCircle className="spin" size={17} /> Starting research…</> : <>Open research desk <ArrowRight size={17} /></>}
            </button>
          </form>
          <div className="composer-footnote"><span><Check size={13} /> Sources linked</span><span><Check size={13} /> Uncertainty surfaced</span><span><Check size={13} /> No API key? Evidence-only mode</span></div>
        </div>

        <aside className="dashboard-aside">
          <div className="stat-panel panel">
            <div className="panel-kicker">YOUR RESEARCH LEDGER</div>
            <div className="stat-number">{String(completedCount).padStart(2, "0")}<span> reports</span></div>
            <div className="stat-detail">Saved to this workspace</div>
            <div className="stat-rule" />
            <div className="stat-bottom"><span>Across all topics</span>            <span className="stat-caption">SAVED REPORTS</span></div>
          </div>
          <div className="principle-panel">
            <span className="principle-quote">“</span>
            <p>A source score is a starting point for judgment, never a substitute for it.</p>
            <span className="principle-credit">THE NEWSROOM STANDARD</span>
          </div>
        </aside>
      </section>

      <section className="recent-section">
        <div className="section-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> THE RESEARCH LEDGER</div><h2>Recent inquiries</h2></div><span className="section-count">{history.length} {history.length === 1 ? "ENTRY" : "ENTRIES"}</span></div>
        {history.length ? <div className="ledger-list">{history.slice(0, 5).map((item, index) => <LedgerRow key={item.id} item={item} index={index} onClick={() => props.onOpen(item)} />)}</div> : <div className="empty-ledger"><span><FileText size={19} /></span><div><strong>A clear page.</strong><p>Your first research report will be saved here.</p></div></div>}
      </section>
    </>
  );
}

function LedgerRow({ item, index, onClick }: { item: ResearchSession; index: number; onClick: () => void }) {
  return (
    <button className="ledger-row" onClick={onClick}>
      <span className="ledger-index">{String(index + 1).padStart(2, "0")}</span>
      <span className="ledger-topic"><strong>{item.topic}</strong><small>{item.newsletter_type} · {item.depth} research</small></span>
      <span className={`ledger-status ${item.status}`}><i />{statusLabel(item.status)}</span>
      <span className="ledger-date">{formatDate(item.created_at)}</span>
      <ArrowRight className="ledger-arrow" size={16} />
    </button>
  );
}

function Library({ items, onOpen }: { items: ResearchSession[]; onOpen: (item: ResearchSession) => void }) {
  return (
    <section className="library-view">
      <div className="eyebrow"><span className="eyebrow-line" /> THE RESEARCH LEDGER</div>
      <div className="section-heading library-title"><div><h1>Research library</h1><p>Every question, source, and editorial note in one place.</p></div><span className="section-count">{items.length} REPORTS</span></div>
      {items.length ? <div className="ledger-list">{items.map((item, index) => <LedgerRow key={item.id} item={item} index={index} onClick={() => onOpen(item)} />)}</div> : <div className="empty-ledger"><span><BookOpen size={19} /></span><div><strong>No reports yet.</strong><p>Start a research brief from the overview.</p></div></div>}
    </section>
  );
}

interface ReportProps {
  session: ResearchSession;
  answer: string;
  question: string;
  asking: boolean;
  onQuestionChange: (value: string) => void;
  onAsk: (event: FormEvent<HTMLFormElement>) => void;
  onExport: (format: "md" | "pdf") => void;
  onBack: () => void;
}

function ResearchReport(props: ReportProps) {
  const { session, answer, question, asking } = props;
  const done = session.status === "completed";
  const failed = session.status === "failed";
  const progressIndex = session.status === "queued" ? 0 : session.status === "running" ? 1 : 2;
  return (
    <section className="report-view">
      <button className="back-link" onClick={props.onBack}><ArrowLeft size={15} /> Back to overview</button>
      <div className="report-header">
        <div>
          <div className="eyebrow"><span className="eyebrow-line" /> {session.newsletter_type.toUpperCase()} BRIEF · {formatDate(session.created_at).toUpperCase()}</div>
          <h1>{session.topic}</h1>
          <p className="report-deck">Research desk · {session.depth} research · {session.sources.length} sources collected</p>
        </div>
        {done && <div className="export-actions"><button className="outline-button" onClick={() => props.onExport("md")}><ArrowDownToLine size={15} /> Markdown</button><button className="primary-button compact" onClick={() => props.onExport("pdf")}><ArrowDownToLine size={15} /> PDF</button></div>}
      </div>

      {!done && !failed && <div className="progress-panel panel"><div className="progress-top"><span className="live-label"><span /> LIVE RESEARCH PROGRESS</span><span>{session.stage}</span></div><div className="progress-track"><span style={{ width: `${((progressIndex + 1) / steps.length) * 100}%` }} /></div><div className="progress-steps">{steps.map((step, index) => <span key={step} className={index <= progressIndex ? "done" : ""}>{index < progressIndex ? <CheckCircle2 size={15} /> : index === progressIndex ? <LoaderCircle className="spin" size={15} /> : <span className="step-number">{index + 1}</span>}{step}</span>)}</div><div className="activity-feed">{session.events.slice(-4).map((event, index) => <div key={`${event.at}-${index}`}><span className="activity-dot" /><p>{event.detail}</p><time>{new Intl.DateTimeFormat(undefined, { timeStyle: "short" }).format(new Date(event.at))}</time></div>)}</div></div>}
      {failed && <div className="notice error-notice"><CircleAlert size={17} />This research job did not complete. The saved error is shown below.</div>}
      {session.errors.length > 0 && <div className="warning-box"><CircleAlert size={16} /><div><strong>Research notes</strong><ul>{session.errors.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul></div></div>}

      {done && <div className="report-layout">
        <article className="article-column">
          <div className="summary-card"><div className="panel-kicker"><Sparkles size={14} /> EXECUTIVE SUMMARY</div><p>{session.executive_summary}</p>{session.key_takeaways.length > 0 && <div className="takeaways"><span>KEY TAKEAWAYS</span><ul>{session.key_takeaways.map((item) => <li key={item}>{item}</li>)}</ul></div>}</div>
          <div className="article-body"><ReactMarkdown remarkPlugins={[remarkGfm]} components={{ a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}<SquareArrowOutUpRight size={12} /></a> }}>{session.newsletter ?? ""}</ReactMarkdown></div>
          <div className="quality-note"><CircleAlert size={16} /><span><strong>Editorial review is not proof.</strong> Automated checks can miss errors. Follow the source links before relying on consequential claims.</span></div>
        </article>
        <aside className="evidence-column">
          <div className="evidence-card panel"><div className="evidence-title"><div><div className="panel-kicker">THE EVIDENCE FILE</div><h3>Sources & claims</h3></div><span className="evidence-total">{session.sources.length}</span></div>
            <p className="evidence-caption">Source quality scores are transparent domain-based heuristics, not verified truth.</p>
            <div className="source-list">{session.sources.map((source, index) => <details className="source-item" key={source.id}><summary><span className="source-number">S{index + 1}</span><span className="source-title"><strong>{source.title}</strong><small>{source.domain} · {source.published_at || source.content_status}{source.possible_duplicate_of ? " · possible duplicate" : ""}</small></span><ChevronDown size={15} /></summary><div className="source-detail"><p>{source.snippet}</p>{source.content && <p>{source.content.slice(0, 700)}{source.content.length > 700 ? "…" : ""}</p>}{source.possible_duplicate_of && <p className="duplicate-note">Possible duplicate reporting of source {session.sources.findIndex((item) => item.id === source.possible_duplicate_of) + 1}; check before treating it as independent corroboration.</p>}<div className="source-meter"><span>Domain heuristic</span><span>{Math.round(source.quality_score * 100)}%</span></div><div className="meter-track"><span style={{ width: `${source.quality_score * 100}%` }} /></div><small>{source.quality_reason}</small><a className="source-link" href={source.url} target="_blank" rel="noreferrer">Read original source <SquareArrowOutUpRight size={13} /></a></div></details>)}</div>
            {!session.sources.length && <p className="no-results">No source records were saved.</p>}
          </div>
          {session.claims.length > 0 && <div className="claims-card panel"><div className="panel-kicker">CLAIM REVIEW</div><h3>What the evidence says</h3>{session.claims.slice(0, 8).map((claim, index) => <details className="claim-item" key={`${index}-${claim.text}`}><summary><span className={`claim-mark ${claim.status.replaceAll(" ", "-").toLowerCase()}`}>{claim.status === "Supported" ? <Check size={12} /> : <CircleAlert size={12} />}</span><span>{claim.status}</span><ChevronDown size={14} /></summary><p>{claim.text}</p><small>{claim.explanation}</small>{claim.evidence_source_ids.length > 0 && <div className="claim-evidence">Evidence: {claim.evidence_source_ids.map((sourceId) => { const sourceIndex = session.sources.findIndex((source) => source.id === sourceId); return sourceIndex >= 0 ? <a key={sourceId} href={session.sources[sourceIndex].url} target="_blank" rel="noreferrer">S{sourceIndex + 1}</a> : null; })}</div>}</details>)}</div>}
          <div className="qa-card panel"><div className="panel-kicker"><MessageCircle size={14} /> ASK THE SOURCES</div><h3>A follow-up, grounded in this file</h3><form onSubmit={props.onAsk}><input value={question} onChange={(event) => props.onQuestionChange(event.target.value)} placeholder="Ask about this research…" minLength={3} maxLength={1200} required disabled={!done || asking} /><button type="submit" aria-label="Ask question" disabled={!done || asking || question.trim().length < 3}>{asking ? <LoaderCircle className="spin" size={16} /> : <Send size={16} />}</button></form>{(session.messages.length > 0 || answer) && <div className="answer-card"><span>SAVED CONVERSATION · GROUNDED IN THIS RESEARCH</span>{session.messages.length > 0 ? session.messages.map((message, index) => <div className={`chat-message ${message.role}`} key={`${message.created_at}-${index}`}><strong>{message.role === "user" ? "You" : "Research answer"}</strong>{message.role === "assistant" ? <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown> : <p>{message.content}</p>}</div>) : <ReactMarkdown remarkPlugins={[remarkGfm]}>{answer}</ReactMarkdown>}</div>}{!done && <small className="disabled-hint">Available when this research finishes.</small>}</div>
          {session.audit.issues?.length ? <div className="audit-card"><div className="panel-kicker"><CircleAlert size={14} /> QUALITY REVIEW</div><p>{session.audit.notes}</p><ul>{session.audit.issues.map((issue) => <li key={issue}>{issue}</li>)}</ul></div> : session.audit.approved && <div className="audit-card approved"><div className="panel-kicker"><CheckCircle2 size={14} /> QUALITY REVIEW</div><p>{session.audit.notes}</p></div>}
        </aside>
      </div>}
      {done && <div className="report-footnote"><span>END OF BRIEF</span><span>Prepared by the Newsroom · {session.sources.length} linked sources</span></div>}
    </section>
  );
}

export default App;
