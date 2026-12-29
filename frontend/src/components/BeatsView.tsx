import { useState } from 'react';
import { CalendarClock, Play, Plus, Trash2, X } from 'lucide-react';
import { api } from '../services/api';
import type { AudienceType, BeatCadence, BeatItem, EditorialFormat } from '../types/newsroom';

interface BeatsViewProps {
  beats: BeatItem[];
  onBeatsChanged: () => void;
  onRunBeat: (beat: BeatItem) => void;
  onOpenEdition: (id: string) => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function BeatsView({ beats, onBeatsChanged, onRunBeat, onOpenEdition, onNotify }: BeatsViewProps) {
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState('');
  const [topicQuery, setTopicQuery] = useState('');
  const [category, setCategory] = useState('AI & Tech');
  const [format, setFormat] = useState<EditorialFormat>('smart_brevity');
  const [audience, setAudience] = useState<AudienceType>('executive');
  const [cadence, setCadence] = useState<BeatCadence>('daily');
  const [creating, setCreating] = useState(false);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !topicQuery.trim()) return;
    setCreating(true);
    try {
      await api.createBeat({
        name: name.trim(),
        topic_query: topicQuery.trim(),
        category,
        editorial_format: format,
        audience,
        cadence,
      });
      setName('');
      setTopicQuery('');
      setShowCreate(false);
      onBeatsChanged();
      onNotify('Topic Beat created.');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to create beat.', true);
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (beat: BeatItem) => {
    if (!window.confirm(`Remove beat "${beat.name}"?`)) return;
    try {
      await api.deleteBeat(beat.id);
      onBeatsChanged();
      onNotify('Topic Beat removed.');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Delete failed.', true);
    }
  };

  return (
    <section className="animate-in">
      <div className="section-header-rule">
        <div>
          <span className="section-kicker">Recurring Desks</span>
          <h1 style={{ fontFamily: 'var(--font-display)', fontSize: '2.1rem', marginTop: 4 }}>
            Topic Beats & Watchlists
          </h1>
        </div>
        <button type="button" className="btn btn-crimson btn-sm" onClick={() => setShowCreate(true)}>
          <Plus size={14} /> New Beat
        </button>
      </div>

      <p style={{ fontFamily: 'var(--font-serif)', color: 'var(--ink-muted)', marginBottom: 20, maxWidth: '68ch' }}>
        Configure persistent reporting beats to track industries, companies, or policy shifts. Trigger any beat with one click to stream a fresh verified edition straight into your archive.
      </p>

      {beats.length === 0 ? (
        <div className="empty-state">
          <CalendarClock size={26} style={{ opacity: 0.55, marginBottom: 8 }} />
          <p style={{ fontFamily: 'var(--font-display)', fontSize: '1.2rem', color: 'var(--ink-primary)' }}>
            No beats configured yet
          </p>
          <p style={{ fontSize: '0.84rem', marginTop: 4 }}>Create your first recurring topic beat above.</p>
        </div>
      ) : (
        <div className="edition-grid">
          {beats.map((b) => (
            <div key={b.id} className="edition-card" style={{ cursor: 'default' }}>
              <div className="edition-card-kicker">
                <span className="kicker-text">{b.category}</span>
                <span className="badge badge-tier1">{b.cadence}</span>
              </div>
              <h2 className="edition-card-title">{b.name}</h2>
              <p className="edition-card-sub" style={{ WebkitLineClamp: 2 }}>
                {b.topic_query}
              </p>
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                <span className="badge">{b.editorial_format.replace('_', ' ')}</span>
                <span className="badge">{b.audience}</span>
                <span className="badge tabular">{b.run_count} runs</span>
              </div>
              <div className="edition-card-foot" style={{ gap: 8 }}>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => onRunBeat(b)}>
                    <Play size={12} /> Dispatch Now
                  </button>
                  {b.last_edition_id && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onOpenEdition(b.last_edition_id!)}
                    >
                      Latest
                    </button>
                  )}
                </div>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => handleDelete(b)}
                  aria-label={`Delete ${b.name}`}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="modal-backdrop" onClick={() => setShowCreate(false)}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem' }}>Create Topic Beat</h2>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowCreate(false)}>
                <X size={16} />
              </button>
            </div>
            <form onSubmit={handleCreate} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <label className="field-inline">
                <span className="field-label">Beat Name</span>
                <input
                  className="input-clean"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g., Sovereign AI & Compute"
                  required
                />
              </label>
              <label className="field-inline">
                <span className="field-label">Research Query</span>
                <input
                  className="input-clean"
                  value={topicQuery}
                  onChange={(e) => setTopicQuery(e.target.value)}
                  placeholder="e.g., Sovereign AI data centers semiconductor investments news"
                  required
                />
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <label className="field-inline">
                  <span className="field-label">Category</span>
                  <select className="select-clean" value={category} onChange={(e) => setCategory(e.target.value)}>
                    <option>AI & Tech</option>
                    <option>Markets</option>
                    <option>Science</option>
                    <option>India</option>
                    <option>World</option>
                  </select>
                </label>
                <label className="field-inline">
                  <span className="field-label">Cadence</span>
                  <select className="select-clean" value={cadence} onChange={(e) => setCadence(e.target.value as BeatCadence)}>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="manual">Manual</option>
                  </select>
                </label>
                <label className="field-inline">
                  <span className="field-label">Editorial Format</span>
                  <select className="select-clean" value={format} onChange={(e) => setFormat(e.target.value as EditorialFormat)}>
                    <option value="smart_brevity">Smart Brevity</option>
                    <option value="executive_brief">Executive Brief</option>
                    <option value="investigative">Investigative</option>
                    <option value="tech_dispatch">Tech Dispatch</option>
                    <option value="social_kit">Social Kit</option>
                  </select>
                </label>
                <label className="field-inline">
                  <span className="field-label">Audience</span>
                  <select className="select-clean" value={audience} onChange={(e) => setAudience(e.target.value as AudienceType)}>
                    <option value="executive">Executive</option>
                    <option value="investor">Investor</option>
                    <option value="developer">Developer</option>
                    <option value="general">General</option>
                  </select>
                </label>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                <button type="button" className="btn" onClick={() => setShowCreate(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-crimson" disabled={creating}>
                  {creating ? 'Creating…' : 'Create Beat'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
