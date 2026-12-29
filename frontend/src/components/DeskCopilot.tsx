import { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowRight,
  Bot,
  CalendarPlus,
  Loader2,
  Send,
  Sparkles,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../services/api';
import type { BeatCreateRequest, CopilotAction, EditionDetail } from '../types/newsroom';

interface CopilotMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  provider?: string;
  actions?: CopilotAction[];
}

interface DeskCopilotProps {
  isOpen: boolean;
  onToggle: () => void;
  activeEdition: EditionDetail | null;
  pageContext: string;
  onDispatchTopic: (topic: string) => void;
  onCreateBeat: (payload: BeatCreateRequest) => Promise<void>;
  onNavigate: (page: 'studio' | 'trends' | 'archive' | 'beats' | 'analytics') => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function DeskCopilot({
  isOpen,
  onToggle,
  activeEdition,
  pageContext,
  onDispatchTopic,
  onCreateBeat,
  onNavigate,
  onNotify,
}: DeskCopilotProps) {
  const [messages, setMessages] = useState<CopilotMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [suggestions, setSuggestions] = useState<string[]>([
    'Plan a 3-part briefing series on AI agents',
    'Suggest high-signal angles for solid-state batteries',
    'How do I enable Groq Llama 3.3 locally?',
    'Give me a snapshot of my archive & beats',
  ]);
  const endRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (activeEdition) {
      setSuggestions([
        'Summarize this edition in 3 sharp bullets',
        'Draft a LinkedIn post from this brief',
        'Audit risks and blind spots in these claims',
        'Turn this topic into a daily Beat',
      ]);
    } else {
      setSuggestions([
        'Plan a 3-part briefing series on AI agents',
        'Suggest high-signal angles for India fintech',
        'How do I enable Groq Llama 3.3 locally?',
        'Give me a snapshot of my archive & beats',
      ]);
    }
  }, [activeEdition?.id]);

  useEffect(() => {
    if (isOpen) {
      setTimeout(() => inputRef.current?.focus(), 80);
    }
  }, [isOpen]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const sendMessage = async (textOverride?: string) => {
    const q = (textOverride ?? input).trim();
    if (!q || loading) return;

    const userMsg: CopilotMessage = { id: `u-${Date.now()}`, role: 'user', content: q };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const res = await api.askCopilot({
        message: q,
        active_edition_id: activeEdition?.id ?? null,
        page_context: pageContext,
        history: messages.slice(-6).map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: res.reply,
          provider: res.provider,
          actions: res.actions,
        },
      ]);
      if (res.suggested_prompts.length) {
        setSuggestions(res.suggested_prompts);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Desk Copilot unavailable.', true);
    } finally {
      setLoading(false);
    }
  };

  const handleAction = async (action: CopilotAction) => {
    if (action.kind === 'dispatch' && typeof action.payload.topic === 'string') {
      onDispatchTopic(action.payload.topic);
      onToggle();
      return;
    }
    if (action.kind === 'create_beat') {
      try {
        await onCreateBeat(action.payload as unknown as BeatCreateRequest);
        onNotify(`Created Beat "${String(action.payload.name || '')}".`);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : 'Could not create beat.', true);
      }
      return;
    }
    if (action.kind === 'open_page' && typeof action.payload.page === 'string') {
      onNavigate(action.payload.page as 'studio' | 'trends' | 'archive' | 'beats' | 'analytics');
      onToggle();
    }
  };

  return (
    <>
      {!isOpen && (
        <button
          type="button"
          className="copilot-fab no-print"
          onClick={onToggle}
          aria-label="Open Desk Copilot assistant"
          title="Desk Copilot (Ctrl+/)"
        >
          <Sparkles size={15} />
          <span>Desk Copilot</span>
        </button>
      )}

      {isOpen && (
        <aside className="copilot-drawer no-print animate-in" aria-label="Desk Copilot Assistant">
          <div className="copilot-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
              <div className="copilot-avatar">
                <Bot size={16} />
              </div>
              <div>
                <div style={{ fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: '1.08rem', lineHeight: 1.1 }}>
                  Desk Copilot
                </div>
                <div className="mono" style={{ fontSize: '0.62rem', color: 'var(--ink-muted)', marginTop: 2 }}>
                  {activeEdition ? `Context: ${activeEdition.category} Edition` : `Context: ${pageContext} view`}
                </div>
              </div>
            </div>
            <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={onToggle} aria-label="Close Copilot">
              <X size={16} />
            </button>
          </div>

          <div className="copilot-body">
            {messages.length === 0 && (
              <div className="copilot-welcome">
                <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.12rem', fontWeight: 600, color: 'var(--ink-primary)', marginBottom: 6 }}>
                  How can the desk help?
                </div>
                <p style={{ fontSize: '0.82rem', color: 'var(--ink-muted)', lineHeight: 1.5, marginBottom: 12 }}>
                  I can summarize editions, audit risks, draft LinkedIn posts, plan multi-part briefings, create Beats, or walk you through Groq setup.
                </p>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {suggestions.map((s) => (
                    <button
                      key={s}
                      type="button"
                      className="copilot-prompt-btn"
                      onClick={() => sendMessage(s)}
                    >
                      <span>{s}</span>
                      <ArrowRight size={12} style={{ flexShrink: 0, opacity: 0.6 }} />
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`copilot-msg ${m.role}`}>
                {m.role === 'assistant' ? (
                  <>
                    <div className="copilot-md">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                    </div>
                    {m.actions && m.actions.length > 0 && (
                      <div className="copilot-actions">
                        {m.actions.map((act, i) => (
                          <button
                            key={`${act.label}-${i}`}
                            type="button"
                            className="btn btn-sm btn-crimson"
                            onClick={() => handleAction(act)}
                          >
                            {act.kind === 'dispatch' ? <Zap size={11} /> : act.kind === 'create_beat' ? <CalendarPlus size={11} /> : <ArrowRight size={11} />}
                            {act.label}
                          </button>
                        ))}
                      </div>
                    )}
                    {m.provider && (
                      <div className="mono" style={{ fontSize: '0.6rem', color: 'var(--ink-faint)', marginTop: 6 }}>
                        via {m.provider}
                      </div>
                    )}
                  </>
                ) : (
                  <span>{m.content}</span>
                )}
              </div>
            ))}

            {loading && (
              <div className="copilot-msg assistant" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Loader2 size={14} className="spin" color="var(--accent-crimson)" />
                <span className="mono" style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
                  Thinking across your newsroom…
                </span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {messages.length > 0 && (
            <div className="copilot-quick-row">
              {suggestions.slice(0, 2).map((s) => (
                <button key={s} type="button" className="starter-chip" onClick={() => sendMessage(s)}>
                  {s.length > 34 ? `${s.slice(0, 32)}…` : s}
                </button>
              ))}
            </div>
          )}

          <form
            className="copilot-input-bar"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
          >
            <input
              ref={inputRef}
              className="input-clean"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Desk Copilot anything…"
              disabled={loading}
            />
            <button type="submit" className="btn btn-primary btn-sm" disabled={loading || !input.trim()} aria-label="Send message">
              <Send size={13} />
            </button>
          </form>
        </aside>
      )}
    </>
  );
}
