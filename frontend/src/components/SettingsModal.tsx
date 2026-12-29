import { useEffect, useState } from 'react';
import { CheckCircle2, Moon, Server, Sun, X } from 'lucide-react';
import { api } from '../services/api';
import type { AudienceType, DepthMode, EditorialFormat, SettingsResponse } from '../types/newsroom';

interface SettingsModalProps {
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  onClose: () => void;
  onSaved: (settings: SettingsResponse) => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function SettingsModal({ theme, onToggleTheme, onClose, onSaved, onNotify }: SettingsModalProps) {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getSettings().then(setData).catch(() => onNotify('Could not load backend settings.', true));
  }, [onNotify]);

  const handleSave = async () => {
    if (!data) return;
    setSaving(true);
    try {
      const updated = await api.updateSettings(data.preferences);
      setData(updated);
      onSaved(updated);
      onNotify('Newsroom preferences saved.');
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed saving settings.', true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Newsroom Settings">
        <div className="modal-header">
          <div>
            <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.45rem' }}>Newsroom Control Panel</h2>
            <p className="mono" style={{ fontSize: '0.68rem', color: 'var(--ink-muted)' }}>
              Providers, editorial defaults & display preferences
            </p>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close settings">
            <X size={16} />
          </button>
        </div>

        {/* Theme toggle */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 14px', background: 'var(--bg-subtle)', borderRadius: 4, marginBottom: 16 }}>
          <div>
            <div style={{ fontWeight: 600, fontSize: '0.88rem' }}>Editorial Theme</div>
            <div style={{ fontSize: '0.76rem', color: 'var(--ink-muted)' }}>
              {theme === 'light' ? 'Archival Broadsheet (warm newsprint)' : 'Late Edition (dark studio)'}
            </div>
          </div>
          <button type="button" className="btn btn-sm" onClick={onToggleTheme}>
            {theme === 'light' ? <Moon size={13} /> : <Sun size={13} />}
            Switch to {theme === 'light' ? 'Dark' : 'Light'}
          </button>
        </div>

        {data && (
          <>
            <div style={{ marginBottom: 16 }}>
              <div className="field-label" style={{ marginBottom: 8 }}>
                <Server size={11} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                Active Engine Diagnostics
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
                {(['groq', 'openai', 'gemini'] as const).map((prov) => {
                  const configured = data.provider_status.configured[prov];
                  return (
                    <div
                      key={prov}
                      style={{
                        padding: '10px 12px',
                        border: '1px solid var(--rule-hairline)',
                        borderRadius: 4,
                        background: 'var(--bg-elevated)',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <strong style={{ textTransform: 'uppercase', fontSize: '0.74rem' }}>{prov}</strong>
                        <CheckCircle2
                          size={12}
                          color={configured ? 'var(--accent-forest)' : 'var(--ink-faint)'}
                        />
                      </div>
                      <div className="mono" style={{ fontSize: '0.64rem', color: 'var(--ink-muted)', marginTop: 4 }}>
                        {configured ? 'Key loaded' : 'Not configured'}
                      </div>
                    </div>
                  );
                })}
              </div>
              <p className="mono" style={{ fontSize: '0.66rem', color: 'var(--ink-muted)', marginTop: 8 }}>
                Active runtime: <strong>{data.provider_status.active_provider}</strong> ({data.provider_status.active_model}). Set <code>GROQ_API_KEY</code> in <code>.env</code> to enable Llama 3.3 70B inference.
              </p>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 18 }}>
              <label className="field-inline">
                <span className="field-label">LLM Provider Mode</span>
                <select
                  className="select-clean"
                  value={data.preferences.llm_provider}
                  onChange={(e) =>
                    setData({ ...data, preferences: { ...data.preferences, llm_provider: e.target.value } })
                  }
                >
                  <option value="auto">Auto (Best Available)</option>
                  <option value="groq">Groq (Llama 3.3)</option>
                  <option value="openai">OpenAI</option>
                  <option value="gemini">Gemini</option>
                  <option value="fallback">Live Web Editorial (No Key)</option>
                </select>
              </label>

              <label className="field-inline">
                <span className="field-label">Default Format</span>
                <select
                  className="select-clean"
                  value={data.preferences.default_format}
                  onChange={(e) =>
                    setData({
                      ...data,
                      preferences: { ...data.preferences, default_format: e.target.value as EditorialFormat },
                    })
                  }
                >
                  <option value="smart_brevity">Smart Brevity</option>
                  <option value="executive_brief">Executive Brief</option>
                  <option value="investigative">Investigative</option>
                  <option value="tech_dispatch">Tech Dispatch</option>
                  <option value="social_kit">Social Kit</option>
                </select>
              </label>

              <label className="field-inline">
                <span className="field-label">Default Depth</span>
                <select
                  className="select-clean"
                  value={data.preferences.default_depth}
                  onChange={(e) =>
                    setData({
                      ...data,
                      preferences: { ...data.preferences, default_depth: e.target.value as DepthMode },
                    })
                  }
                >
                  <option value="quick">Quick Flash (4 sources)</option>
                  <option value="standard">Standard (8 sources)</option>
                  <option value="deep">Deep Dive (12 sources)</option>
                </select>
              </label>

              <label className="field-inline">
                <span className="field-label">Default Audience</span>
                <select
                  className="select-clean"
                  value={data.preferences.default_audience}
                  onChange={(e) =>
                    setData({
                      ...data,
                      preferences: { ...data.preferences, default_audience: e.target.value as AudienceType },
                    })
                  }
                >
                  <option value="executive">Executive</option>
                  <option value="general">General</option>
                  <option value="developer">Developer</option>
                  <option value="investor">Investor</option>
                </select>
              </label>
            </div>

            <div style={{ padding: '10px 12px', background: 'var(--bg-subtle)', borderRadius: 4, marginBottom: 18 }}>
              <div className="field-label" style={{ marginBottom: 4 }}>Keyboard Shortcuts</div>
              <div className="mono" style={{ fontSize: '0.7rem', color: 'var(--ink-secondary)' }}>
                <code>Ctrl/Cmd + K</code> Focus Dispatch Composer &nbsp;·&nbsp; <code>Esc</code> Close Modals &nbsp;·&nbsp; <code>OpenAPI</code> <code>/docs</code>
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={onClose}>
                Cancel
              </button>
              <button type="button" className="btn btn-primary" onClick={handleSave} disabled={saving}>
                {saving ? 'Saving…' : 'Save Preferences'}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
