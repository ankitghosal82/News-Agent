import React, { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowLeft,
  Bookmark,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  FileDiff,
  Headphones,
  Image as ImageIcon,
  MessageSquare,
  Printer,
  RefreshCw,
  Send,
  Share2,
  ShieldCheck,
  Sparkles,
  Trash2,
  TrendingUp,
  Zap,
} from 'lucide-react';
import { api } from '../services/api';
import { downloadShareCardPng, downloadShareCardSvg } from '../utils/shareCard';
import type {
  AudienceType,
  ChatMessage,
  DiffResponse,
  EditionDetail,
  EditorialFormat,
} from '../types/newsroom';
import { AudioBriefingPlayer } from './AudioBriefingPlayer';
import { Sparkline } from './Sparkline';

interface EditionReaderProps {
  edition: EditionDetail;
  onBack: () => void;
  onEditionChange: (ed: EditionDetail) => void;
  onDeleted: (id: string) => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

type RailTab = 'audit' | 'sources' | 'audio' | 'signals' | 'social' | 'chat';

const FORMAT_LABELS: Record<EditorialFormat, string> = {
  smart_brevity: 'Smart Brevity',
  executive_brief: 'Executive Brief',
  investigative: 'Investigative',
  tech_dispatch: 'Tech Dispatch',
  social_kit: 'Social Kit',
};

function trustColor(score: number): string {
  if (score >= 82) return 'var(--accent-forest)';
  if (score >= 68) return 'var(--accent-ochre)';
  return 'var(--accent-crimson)';
}

function stripLeadingHeader(md: string, subtitle: string): string {
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  let i = 0;
  while (i < lines.length && !lines[i].trim()) i++;
  if (i < lines.length && lines[i].trim().startsWith('# ')) {
    i++;
    while (i < lines.length && !lines[i].trim()) i++;
  }
  if (i < lines.length) {
    const line = lines[i].trim();
    const isItalicDeck = line.startsWith('*') && line.endsWith('*') && !line.startsWith('**');
    const cleanDeck = line.replace(/^\*+|\*+$/g, '').trim().toLowerCase();
    const cleanSub = (subtitle || '').trim().toLowerCase();
    if (isItalicDeck && (!cleanSub || cleanDeck === cleanSub || cleanSub.startsWith(cleanDeck.slice(0, 28)))) {
      i++;
      while (i < lines.length && !lines[i].trim()) i++;
    }
  }
  return lines.slice(i).join('\n');
}

function renderWithCitations(
  children: React.ReactNode,
  onCiteClick: (id: number) => void,
): React.ReactNode {
  return React.Children.map(children, (child) => {
    if (typeof child !== 'string') return child;
    const parts = child.split(/(\[\d+\])/g);
    return parts.map((part, idx) => {
      const m = part.match(/^\[(\d+)\]$/);
      if (!m) return part;
      const num = Number(m[1]);
      return (
        <button
          key={`${idx}-${num}`}
          type="button"
          className="cite-chip"
          onClick={() => onCiteClick(num)}
          title={`View verified source #${num}`}
        >
          {num}
        </button>
      );
    });
  });
}

export function EditionReader({
  edition,
  onBack,
  onEditionChange,
  onDeleted,
  onNotify,
}: EditionReaderProps) {
  const [railTab, setRailTab] = useState<RailTab>('audit');
  const [highlightedSource, setHighlightedSource] = useState<number | null>(null);
  const [viewMode, setViewMode] = useState<'read' | 'scan' | 'diff' | 'raw'>('read');
  const [diffData, setDiffData] = useState<DiffResponse | null>(null);
  const [loadingDiff, setLoadingDiff] = useState(false);

  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [askingChat, setAskingChat] = useState(false);

  const [showRewrite, setShowRewrite] = useState(false);
  const [rewriteFmt, setRewriteFmt] = useState<EditorialFormat>('executive_brief');
  const [rewriteAud, setRewriteAud] = useState<AudienceType>(edition.audience);
  const [rewriting, setRewriting] = useState(false);

  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    setDiffData(null);
    setViewMode('read');
    setHighlightedSource(null);
    api.listChat(edition.id).then(setChatMessages).catch(() => setChatMessages([]));
  }, [edition.id]);

  const handleCiteClick = (sourceId: number) => {
    setRailTab('sources');
    setHighlightedSource(sourceId);
    setTimeout(() => {
      document.getElementById(`source-card-${sourceId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 80);
  };

  const handleToggleDiff = async () => {
    if (viewMode === 'diff') {
      setViewMode('read');
      return;
    }
    setViewMode('diff');
    if (!diffData) {
      setLoadingDiff(true);
      try {
        const res = await api.getDiff(edition.id);
        setDiffData(res);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : 'Could not compute diff.', true);
      } finally {
        setLoadingDiff(false);
      }
    }
  };

  const handleBookmark = async () => {
    try {
      const updated = await api.updateEdition(edition.id, { is_bookmarked: !edition.is_bookmarked });
      onEditionChange(updated);
      onNotify(updated.is_bookmarked ? 'Saved to bookmarked editions.' : 'Removed bookmark.');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to update bookmark.', true);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(`Delete "${edition.title}" from your archive?`)) return;
    try {
      await api.deleteEdition(edition.id);
      onNotify('Edition deleted from archive.');
      onDeleted(edition.id);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Delete failed.', true);
    }
  };

  const handleCopy = async (key: string, text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      onNotify(`${label} copied to clipboard.`);
      setTimeout(() => setCopiedKey(null), 1600);
    } catch {
      onNotify('Clipboard unavailable in this browser context.', true);
    }
  };

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = chatInput.trim();
    if (!q || askingChat) return;
    setAskingChat(true);
    try {
      const msgs = await api.askEdition(edition.id, q);
      setChatMessages(msgs);
      setChatInput('');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Follow-up Q&A failed.', true);
    } finally {
      setAskingChat(false);
    }
  };

  const handleRewrite = async () => {
    setRewriting(true);
    try {
      const newEd = await api.rewriteEdition(edition.id, {
        editorial_format: rewriteFmt,
        audience: rewriteAud,
      });
      setShowRewrite(false);
      onEditionChange(newEd);
      onNotify(`Rewritten as ${FORMAT_LABELS[rewriteFmt]}.`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Rewrite failed.', true);
    } finally {
      setRewriting(false);
    }
  };

  const score = edition.metrics.trust_score;
  const ringRadius = 24;
  const circumference = 2 * Math.PI * ringRadius;
  const strokeDashoffset = circumference - (Math.min(100, Math.max(0, score)) / 100) * circumference;

  return (
    <div className="animate-in">
      {/* Top Action Toolbar */}
      <div className="edition-toolbar no-print">
        <div className="toolbar-group">
          <button type="button" className="btn btn-sm" onClick={onBack}>
            <ArrowLeft size={14} /> Studio
          </button>
          <button
            type="button"
            className={`btn btn-sm ${viewMode === 'read' ? 'btn-primary' : ''}`}
            onClick={() => setViewMode('read')}
          >
            Broadsheet
          </button>
          <button
            type="button"
            className={`btn btn-sm ${viewMode === 'scan' ? 'btn-primary' : ''}`}
            onClick={() => setViewMode('scan')}
          >
            <Zap size={12} /> 60s Scan
          </button>
          <button
            type="button"
            className={`btn btn-sm ${viewMode === 'diff' ? 'btn-primary' : ''}`}
            onClick={handleToggleDiff}
          >
            <FileDiff size={13} /> Draft Diff
          </button>
          <button
            type="button"
            className={`btn btn-sm ${viewMode === 'raw' ? 'btn-primary' : ''}`}
            onClick={() => setViewMode('raw')}
          >
            Markdown
          </button>
        </div>

        <div className="toolbar-group">
          <button type="button" className="btn btn-sm" onClick={() => setShowRewrite(true)}>
            <RefreshCw size={13} /> Rewrite Format
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => handleCopy('md', edition.final_markdown, 'Markdown')}
          >
            {copiedKey === 'md' ? <Check size={13} /> : <Copy size={13} />} Copy
          </button>
          <a className="btn btn-sm" href={api.exportUrl(edition.id, 'html')} download>
            <Download size={13} /> HTML
          </a>
          <a className="btn btn-sm" href={api.exportUrl(edition.id, 'md')} download>
            .MD
          </a>
          <button type="button" className="btn btn-sm" onClick={() => window.print()} title="Print or Save PDF">
            <Printer size={13} />
          </button>
          <button
            type="button"
            className={`btn btn-icon btn-sm ${edition.is_bookmarked ? 'btn-crimson' : ''}`}
            onClick={handleBookmark}
            aria-label={edition.is_bookmarked ? 'Remove bookmark' : 'Bookmark edition'}
            title="Bookmark edition"
          >
            <Bookmark size={14} fill={edition.is_bookmarked ? 'currentColor' : 'none'} />
          </button>
          <button
            type="button"
            className="btn btn-icon btn-sm"
            onClick={handleDelete}
            aria-label="Delete edition"
            title="Delete edition"
          >
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      {/* Main Split Grid */}
      <div className="reader-grid">
        <article className="article-paper">
          <header className="article-masthead">
            <div className="article-kicker-row">
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                <span className="kicker-text">{edition.category}</span>
                <span className="badge">{FORMAT_LABELS[edition.editorial_format]}</span>
                <span className="badge">{edition.audience}</span>
                {edition.is_demo && (
                  <span className="badge badge-partial" title="Showcase or offline research frame">
                    {edition.provider === 'dispatchos-showcase' ? 'Showcase Edition' : 'Offline Frame'}
                  </span>
                )}
              </div>
              <span className="badge badge-verified tabular">
                <ShieldCheck size={11} /> Trust {score}/100
              </span>
            </div>

            <h1 className="article-title">{edition.title}</h1>
            <p className="article-subtitle">{edition.subtitle}</p>

            <div className="article-byline tabular">
              <span>{edition.created_at.slice(0, 10)}</span>
              <span>·</span>
              <span>{edition.metrics.reading_time_minutes} min read</span>
              <span>·</span>
              <span>{edition.metrics.word_count} words</span>
              <span>·</span>
              <span>{edition.sources.length} sources</span>
              <span>·</span>
              <span>Grade {edition.metrics.readability_grade}</span>
              <span>·</span>
              <span style={{ whiteSpace: 'nowrap' }}>
                {edition.provider} ({(edition.metrics.total_latency_ms / 1000).toFixed(1)}s)
              </span>
            </div>
          </header>

          {/* Key Numbers Ribbon */}
          {edition.key_metrics.length > 0 && (viewMode === 'read' || viewMode === 'scan') && (
            <div className="metrics-ribbon">
              {edition.key_metrics.map((m, idx) => (
                <div key={`${m.label}-${idx}`} className="metric-box" title={m.context}>
                  <div className="metric-box-val tabular">{m.value}</div>
                  <div className="metric-box-lbl">{m.label}</div>
                </div>
              ))}
            </div>
          )}

          {viewMode === 'scan' && (
            <div className="animate-in">
              <div className="scan-card">
                <div className="field-label" style={{ color: 'var(--accent-crimson)' }}>
                  60-Second Executive TL;DR
                </div>
                <p style={{ fontFamily: 'var(--font-serif)', fontSize: '1.05rem', lineHeight: 1.55, marginTop: 6, color: 'var(--ink-primary)' }}>
                  {edition.social_kit.tldr || edition.subtitle}
                </p>
              </div>
              <div className="scan-card" style={{ borderLeftColor: 'var(--accent-teal)' }}>
                <div className="field-label" style={{ color: 'var(--accent-teal)' }}>
                  Key Takeaways
                </div>
                <ul className="scan-list">
                  {(edition.key_takeaways.length ? edition.key_takeaways : [edition.subtitle]).map((t, i) => (
                    <li key={i}>{t}</li>
                  ))}
                </ul>
              </div>
              <div className="scan-card" style={{ borderLeftColor: 'var(--accent-forest)' }}>
                <div className="field-label" style={{ color: 'var(--accent-forest)' }}>
                  Top Verified Claims
                </div>
                <ul className="scan-list">
                  {edition.claims.slice(0, 3).map((c) => (
                    <li key={c.id}>
                      {c.claim}{' '}
                      <span className="badge badge-verified" style={{ verticalAlign: 'middle' }}>
                        {c.confidence}%
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {viewMode === 'read' && (
            <>
              <div className="editorial-prose">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    p: ({ children }) => <p>{renderWithCitations(children, handleCiteClick)}</p>,
                    li: ({ children }) => <li>{renderWithCitations(children, handleCiteClick)}</li>,
                    a: ({ href, children }) => (
                      <a href={href} target="_blank" rel="noopener noreferrer">
                        {children}
                      </a>
                    ),
                  }}
                >
                  {stripLeadingHeader(edition.final_markdown, edition.subtitle)}
                </ReactMarkdown>
              </div>

              {edition.perspectives && (
                <section className="perspectives-box">
                  <div className="section-kicker" style={{ color: 'var(--accent-crimson)' }}>
                    Multi-Perspective Framing
                  </div>
                  <div className="perspectives-grid">
                    <div className="perspective-col">
                      <div className="field-label" style={{ color: 'var(--accent-forest)' }}>
                        Constructive / Bull Case
                      </div>
                      <ul>
                        {edition.perspectives.bull_case.map((pt, i) => (
                          <li key={i}>{pt}</li>
                        ))}
                      </ul>
                    </div>
                    <div className="perspective-col bear">
                      <div className="field-label" style={{ color: 'var(--accent-crimson)' }}>
                        Skeptical / Risk Case
                      </div>
                      <ul>
                        {edition.perspectives.bear_case.map((pt, i) => (
                          <li key={i}>{pt}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                  {edition.perspectives.synthesis && (
                    <p
                      style={{
                        marginTop: 12,
                        fontFamily: 'var(--font-serif)',
                        fontStyle: 'italic',
                        fontSize: '0.94rem',
                        color: 'var(--ink-secondary)',
                      }}
                    >
                      <strong>Editorial Synthesis:</strong> {edition.perspectives.synthesis}
                    </p>
                  )}
                </section>
              )}
            </>
          )}

          {viewMode === 'diff' && (
            <div>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 12,
                  flexWrap: 'wrap',
                  gap: 8,
                }}
              >
                <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
                  Comparing <strong>Writer Draft</strong> → <strong>Fact-Checked Final</strong>
                </div>
                {diffData && (
                  <div style={{ display: 'flex', gap: 6 }}>
                    <span className="badge badge-verified">+{diffData.added_words} words</span>
                    <span className="badge badge-unverified">-{diffData.removed_words} words</span>
                  </div>
                )}
              </div>
              {loadingDiff ? (
                <p className="mono" style={{ fontSize: '0.8rem', color: 'var(--ink-muted)' }}>
                  Computing editorial word diff…
                </p>
              ) : (
                <div className="diff-view">
                  {diffData?.segments.map((seg, i) =>
                    seg.kind === 'added' ? (
                      <ins key={i} className="diff-add">
                        {seg.text}
                      </ins>
                    ) : seg.kind === 'removed' ? (
                      <del key={i} className="diff-del">
                        {seg.text}
                      </del>
                    ) : (
                      <span key={i}>{seg.text}</span>
                    ),
                  )}
                </div>
              )}
            </div>
          )}

          {viewMode === 'raw' && (
            <pre
              className="mono"
              style={{
                whiteSpace: 'pre-wrap',
                fontSize: '0.78rem',
                lineHeight: 1.6,
                background: 'var(--bg-subtle)',
                padding: '18px 20px',
                borderRadius: 4,
                border: '1px solid var(--rule-hairline)',
                overflowX: 'auto',
              }}
            >
              {edition.final_markdown}
            </pre>
          )}
        </article>

        {/* Right Companion Intelligence Rail */}
        <aside className="companion-rail no-print" aria-label="Editorial Intelligence Rail">
          <div className="rail-tabs">
            {(
              [
                ['audit', 'Audit', ShieldCheck],
                ['sources', `Sources`, ExternalLink],
                ['audio', 'Audio', Headphones],
                ['signals', 'Signals', TrendingUp],
                ['social', 'Social', Share2],
                ['chat', 'Ask', MessageSquare],
              ] as const
            ).map(([key, label, Icon]) => (
              <button
                key={key}
                type="button"
                className={`rail-tab ${railTab === key ? 'active' : ''}`}
                onClick={() => setRailTab(key)}
              >
                <Icon size={12} /> {label}
              </button>
            ))}
          </div>

          <div className="rail-body">
            {railTab === 'audit' && (
              <>
                <div className="trust-header">
                  <div className="trust-ring-wrap">
                    <svg width="60" height="60" viewBox="0 0 60 60" style={{ transform: 'rotate(-90deg)' }}>
                      <circle cx="30" cy="30" r={ringRadius} fill="none" stroke="var(--rule-hairline)" strokeWidth="5" />
                      <circle
                        cx="30"
                        cy="30"
                        r={ringRadius}
                        fill="none"
                        stroke={trustColor(score)}
                        strokeWidth="5"
                        strokeDasharray={circumference}
                        strokeDashoffset={strokeDashoffset}
                        strokeLinecap="round"
                      />
                    </svg>
                    <div className="trust-ring-num tabular" style={{ color: trustColor(score) }}>
                      {score}
                    </div>
                  </div>
                  <div>
                    <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>Editorial Trust Score</div>
                    <div className="mono" style={{ fontSize: '0.67rem', color: 'var(--ink-muted)', marginTop: 2 }}>
                      Neutrality {edition.metrics.neutrality_score}% · Diversity {edition.metrics.source_diversity_score}%
                    </div>
                    <div style={{ display: 'flex', gap: 5, marginTop: 6, flexWrap: 'wrap' }}>
                      <span className="badge badge-verified">{edition.metrics.verified_claims} Verified</span>
                      {edition.metrics.partial_claims > 0 && (
                        <span className="badge badge-partial">{edition.metrics.partial_claims} Partial</span>
                      )}
                      {edition.metrics.unverified_claims > 0 && (
                        <span className="badge badge-unverified">{edition.metrics.unverified_claims} Flagged</span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="claim-card">
                  {(() => {
                    const total = Math.max(1, edition.sources.length);
                    const t1 = edition.sources.filter((s) => s.credibility_tier === 'tier_1').length;
                    const t2 = edition.sources.filter((s) => s.credibility_tier === 'tier_2').length;
                    const t3 = edition.sources.filter((s) => s.credibility_tier === 'tier_3').length;
                    const uniqueDomains = new Set(edition.sources.map((s) => s.domain)).size;
                    return (
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span className="field-label">Source Authority Mix</span>
                          <span className="mono tabular" style={{ fontSize: '0.66rem', color: 'var(--ink-muted)' }}>
                            {uniqueDomains} unique outlets
                          </span>
                        </div>
                        <div className="tier-bar" aria-label="Source credibility tier distribution">
                          <div style={{ width: `${(t1 / total) * 100}%`, background: 'var(--accent-teal)' }} title={`Tier 1: ${t1}`} />
                          <div style={{ width: `${(t2 / total) * 100}%`, background: 'var(--accent-forest)' }} title={`Tier 2: ${t2}`} />
                          <div style={{ width: `${(t3 / total) * 100}%`, background: 'var(--accent-ochre)' }} title={`Tier 3: ${t3}`} />
                        </div>
                        <div className="mono" style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.64rem', color: 'var(--ink-muted)' }}>
                          <span>Tier 1: {t1}</span>
                          <span>Tier 2: {t2}</span>
                          <span>Tier 3: {t3}</span>
                        </div>
                      </>
                    );
                  })()}
                </div>

                <div className="field-label">Claim-by-Claim Verification Ledger</div>
                {edition.claims.map((c) => (
                  <div key={c.id} className="claim-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                      <span
                        className={`badge ${
                          c.status === 'verified'
                            ? 'badge-verified'
                            : c.status === 'partial'
                              ? 'badge-partial'
                              : 'badge-unverified'
                        }`}
                      >
                        <CheckCircle2 size={10} /> {c.status}
                      </span>
                      <span className="mono tabular" style={{ fontSize: '0.67rem', color: 'var(--ink-muted)' }}>
                        {c.confidence}% conf.
                      </span>
                    </div>
                    <p>{c.claim}</p>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                      <span className="claim-note">{c.note}</span>
                      <div style={{ display: 'flex', gap: 3 }}>
                        {c.source_ids.map((sid) => (
                          <button
                            key={sid}
                            type="button"
                            className="cite-chip"
                            style={{ verticalAlign: 'baseline' }}
                            onClick={() => handleCiteClick(sid)}
                          >
                            {sid}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="confidence-bar">
                      <div
                        className="confidence-fill"
                        style={{
                          width: `${c.confidence}%`,
                          background: trustColor(c.confidence),
                        }}
                      />
                    </div>
                  </div>
                ))}
              </>
            )}

            {railTab === 'sources' && (
              <>
                <div className="field-label">{edition.sources.length} Attributed Sources</div>
                {edition.sources.map((s) => (
                  <div
                    key={s.id}
                    id={`source-card-${s.id}`}
                    className={`source-card ${highlightedSource === s.id ? 'highlighted' : ''}`}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                      <div style={{ display: 'flex', gap: 5, alignItems: 'center' }}>
                        <span className="cite-chip" style={{ verticalAlign: 'baseline', margin: 0 }}>
                          {s.id}
                        </span>
                        <span className={`badge ${s.credibility_tier === 'tier_1' ? 'badge-tier1' : ''}`}>
                          {s.credibility_tier.replace('_', ' ')}
                        </span>
                        <span className="badge">{s.source_type}</span>
                      </div>
                      <span className="mono" style={{ fontSize: '0.64rem', color: 'var(--ink-faint)' }}>
                        {s.domain}
                      </span>
                    </div>
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="source-card-title"
                    >
                      {s.title} <ExternalLink size={11} style={{ verticalAlign: 'middle', opacity: 0.7 }} />
                    </a>
                    {s.snippet && <p className="source-card-snippet">{s.snippet}</p>}
                  </div>
                ))}
              </>
            )}

            {railTab === 'audio' && (
              <AudioBriefingPlayer
                editionId={edition.id}
                title={edition.title}
                script={edition.podcast_script}
                onNotify={onNotify}
              />
            )}

            {railTab === 'signals' && (
              <>
                <div className="claim-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="field-label">Coverage Sentiment</span>
                    <span className="badge">
                      {edition.sentiment.label} ({edition.sentiment.score >= 0 ? '+' : ''}
                      {edition.sentiment.score.toFixed(2)})
                    </span>
                  </div>
                  <div className="sentiment-bar" aria-label="Sentiment distribution">
                    <div style={{ width: `${edition.sentiment.positive_pct}%`, background: 'var(--accent-forest)' }} title={`Positive ${edition.sentiment.positive_pct}%`} />
                    <div style={{ width: `${edition.sentiment.neutral_pct}%`, background: 'var(--ink-faint)' }} title={`Neutral ${edition.sentiment.neutral_pct}%`} />
                    <div style={{ width: `${edition.sentiment.negative_pct}%`, background: 'var(--accent-crimson)' }} title={`Cautious ${edition.sentiment.negative_pct}%`} />
                  </div>
                  <div className="mono" style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.65rem', color: 'var(--ink-muted)' }}>
                    <span>Positive {edition.sentiment.positive_pct}%</span>
                    <span>Neutral {edition.sentiment.neutral_pct}%</span>
                    <span>Risk {edition.sentiment.negative_pct}%</span>
                  </div>
                </div>

                {edition.markets.length > 0 && (
                  <>
                    <div className="field-label">Related Market Snapshots (7d)</div>
                    {edition.markets.map((m) => {
                      const pos = (m.change_pct ?? 0) >= 0;
                      return (
                        <div key={m.symbol} className="market-card">
                          <div>
                            <div style={{ fontWeight: 700, fontFamily: 'var(--font-mono)', fontSize: '0.82rem' }}>
                              {m.symbol}
                            </div>
                            <div style={{ fontSize: '0.73rem', color: 'var(--ink-muted)' }}>{m.name}</div>
                          </div>
                          <Sparkline data={m.sparkline} positive={pos} />
                          <div style={{ textAlign: 'right' }}>
                            <div className="mono tabular" style={{ fontWeight: 600, fontSize: '0.84rem' }}>
                              {m.price !== null ? `${m.currency === 'INR' ? '₹' : '$'}${m.price.toLocaleString()}` : '—'}
                            </div>
                            <div
                              className="mono tabular"
                              style={{
                                fontSize: '0.68rem',
                                color: pos ? 'var(--accent-forest)' : 'var(--accent-crimson)',
                              }}
                            >
                              {m.change_pct !== null ? `${pos ? '+' : ''}${m.change_pct.toFixed(2)}%` : ''}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </>
                )}

                {edition.entities.length > 0 && (
                  <>
                    <div className="field-label">Key Entities Tracked</div>
                    <div className="entity-cloud">
                      {edition.entities.map((ent) => (
                        <span key={ent} className="badge">
                          {ent}
                        </span>
                      ))}
                    </div>
                  </>
                )}

                {edition.search_queries.length > 0 && (
                  <>
                    <div className="field-label">Planner Research Queries</div>
                    {edition.search_queries.map((q, i) => (
                      <div key={i} className="mono" style={{ fontSize: '0.72rem', color: 'var(--ink-secondary)', padding: '6px 9px', background: 'var(--bg-subtle)', borderRadius: 3 }}>
                        {i + 1}. {q}
                      </div>
                    ))}
                  </>
                )}
              </>
            )}

            {railTab === 'social' && (
              <>
                <div className="social-box" style={{ background: 'var(--bg-subtle)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <span className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                      <ImageIcon size={11} /> LinkedIn Showcase Card (1200×628)
                    </span>
                  </div>
                  <p style={{ fontSize: '0.76rem', color: 'var(--ink-muted)', marginBottom: 10 }}>
                    Export a broadsheet-styled graphic with your headline, Trust Score, and verified source count ready to share on LinkedIn or X.
                  </p>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button
                      type="button"
                      className="btn btn-crimson btn-sm"
                      onClick={async () => {
                        try {
                          await downloadShareCardPng(edition);
                          onNotify('Downloaded LinkedIn Showcase Card (.png).');
                        } catch (err) {
                          onNotify(err instanceof Error ? err.message : 'PNG export failed.', true);
                        }
                      }}
                    >
                      <Download size={12} /> Download PNG
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => {
                        downloadShareCardSvg(edition);
                        onNotify('Downloaded Showcase Card (.svg).');
                      }}
                    >
                      .SVG
                    </button>
                  </div>
                </div>

                <div className="social-box">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <span className="field-label">X / Twitter Thread ({edition.social_kit.x_thread.length} posts)</span>
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      onClick={() => handleCopy('x', edition.social_kit.x_thread.join('\n\n'), 'Full X thread')}
                    >
                      <Copy size={12} /> Copy All
                    </button>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {edition.social_kit.x_thread.map((tweet, idx) => {
                      const len = tweet.length;
                      const ok = len <= 280;
                      const intentUrl = `https://twitter.com/intent/tweet?text=${encodeURIComponent(tweet)}`;
                      return (
                        <div
                          key={idx}
                          style={{
                            padding: '10px 11px',
                            background: 'var(--bg-paper)',
                            border: '1px solid var(--rule-hairline)',
                            borderRadius: 4,
                          }}
                        >
                          <div style={{ fontSize: '0.8rem', lineHeight: 1.48, color: 'var(--ink-primary)', whiteSpace: 'pre-wrap' }}>
                            {tweet}
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8, gap: 6 }}>
                            <span className={`badge tabular ${ok ? 'badge-verified' : 'badge-unverified'}`}>
                              {len}/280
                            </span>
                            <div style={{ display: 'flex', gap: 5 }}>
                              <button
                                type="button"
                                className="btn btn-sm btn-ghost"
                                onClick={() => handleCopy(`x-${idx}`, tweet, `Post ${idx + 1}`)}
                              >
                                <Copy size={11} /> Copy
                              </button>
                              <a
                                href={intentUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="btn btn-sm btn-primary"
                                style={{ textDecoration: 'none' }}
                              >
                                Post to X <ExternalLink size={11} />
                              </a>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div className="social-box">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="field-label">LinkedIn Post</span>
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      onClick={() => handleCopy('li', edition.social_kit.linkedin_post, 'LinkedIn post')}
                    >
                      <Copy size={12} /> Copy
                    </button>
                  </div>
                  <div className="social-pre">{edition.social_kit.linkedin_post}</div>
                </div>

                <div className="social-box">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="field-label">Slack Digest</span>
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      onClick={() => handleCopy('sl', edition.social_kit.slack_digest, 'Slack digest')}
                    >
                      <Copy size={12} /> Copy
                    </button>
                  </div>
                  <div className="social-pre mono" style={{ fontSize: '0.74rem' }}>
                    {edition.social_kit.slack_digest}
                  </div>
                </div>
              </>
            )}

            {railTab === 'chat' && (
              <>
                <div className="mono" style={{ fontSize: '0.67rem', color: 'var(--ink-muted)' }}>
                  Ask any follow-up question — replies are strictly grounded in this edition&apos;s verified sources.
                </div>
                <div className="chat-messages">
                  {chatMessages.length === 0 && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {[
                        'What are the biggest risks highlighted here?',
                        'Summarize the strongest verified fact.',
                        'Which source is most authoritative?',
                      ].map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          className="starter-chip"
                          style={{ textAlign: 'left', borderRadius: 4, padding: '7px 10px' }}
                          onClick={() => setChatInput(prompt)}
                        >
                          <Sparkles size={11} style={{ marginRight: 5, verticalAlign: 'middle' }} />
                          {prompt}
                        </button>
                      ))}
                    </div>
                  )}
                  {chatMessages.map((msg) => (
                    <div key={msg.id} className={`chat-bubble ${msg.role}`}>
                      {msg.role === 'assistant' ? (
                        <>
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                          {msg.cited_source_ids.length > 0 && (
                            <div style={{ display: 'flex', gap: 4, marginTop: 6, flexWrap: 'wrap' }}>
                              {msg.cited_source_ids.map((sid) => (
                                <button
                                  key={sid}
                                  type="button"
                                  className="cite-chip"
                                  style={{ verticalAlign: 'baseline' }}
                                  onClick={() => handleCiteClick(sid)}
                                >
                                  {sid}
                                </button>
                              ))}
                            </div>
                          )}
                        </>
                      ) : (
                        msg.content
                      )}
                    </div>
                  ))}
                </div>
                <form onSubmit={handleAsk} style={{ display: 'flex', gap: 6, marginTop: 'auto' }}>
                  <input
                    className="input-clean"
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    placeholder="Ask the edition…"
                    disabled={askingChat}
                  />
                  <button type="submit" className="btn btn-primary btn-sm" disabled={askingChat || !chatInput.trim()}>
                    <Send size={13} />
                  </button>
                </form>
              </>
            )}
          </div>
        </aside>
      </div>

      {/* Rewrite Format Modal */}
      {showRewrite && (
        <div className="modal-backdrop" onClick={() => setShowRewrite(false)}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem' }}>Rewrite Edition in New Format</h2>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowRewrite(false)}>
                Close
              </button>
            </div>
            <p style={{ fontSize: '0.86rem', color: 'var(--ink-muted)', marginBottom: 16 }}>
              Re-synthesizes a fresh edition reusing the exact same verified source corpus — zero duplicate search calls.
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, marginBottom: 20 }}>
              <label className="field-inline">
                <span className="field-label">Target Format</span>
                <select
                  className="select-clean"
                  value={rewriteFmt}
                  onChange={(e) => setRewriteFmt(e.target.value as EditorialFormat)}
                >
                  {Object.entries(FORMAT_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field-inline">
                <span className="field-label">Target Audience</span>
                <select
                  className="select-clean"
                  value={rewriteAud}
                  onChange={(e) => setRewriteAud(e.target.value as AudienceType)}
                >
                  <option value="executive">Executive</option>
                  <option value="general">General</option>
                  <option value="developer">Developer</option>
                  <option value="investor">Investor</option>
                </select>
              </label>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setShowRewrite(false)}>
                Cancel
              </button>
              <button type="button" className="btn btn-crimson" onClick={handleRewrite} disabled={rewriting}>
                {rewriting ? 'Rewriting…' : 'Create Rewritten Edition'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
