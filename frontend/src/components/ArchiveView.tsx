import { useState } from 'react';
import { Bookmark, GitCompare, Search, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import type { DiffResponse, EditionSummary } from '../types/newsroom';

interface ArchiveViewProps {
  editions: EditionSummary[];
  onOpenEdition: (id: string) => void;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function ArchiveView({ editions, onOpenEdition, onNotify }: ArchiveViewProps) {
  const [search, setSearch] = useState('');
  const [onlyBookmarked, setOnlyBookmarked] = useState(false);
  const [formatFilter, setFormatFilter] = useState('');
  const [compareSelection, setCompareSelection] = useState<string[]>([]);
  const [compareDiff, setCompareDiff] = useState<DiffResponse | null>(null);
  const [loadingCompare, setLoadingCompare] = useState(false);

  const filtered = editions.filter((ed) => {
    if (onlyBookmarked && !ed.is_bookmarked) return false;
    if (formatFilter && ed.editorial_format !== formatFilter) return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        ed.title.toLowerCase().includes(q) ||
        ed.topic.toLowerCase().includes(q) ||
        ed.subtitle.toLowerCase().includes(q) ||
        ed.category.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const toggleCompare = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setCompareSelection((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 2 ? [...prev, id] : [prev[1], id],
    );
  };

  const runCompare = async () => {
    if (compareSelection.length !== 2) return;
    setLoadingCompare(true);
    try {
      const diff = await api.getDiff(compareSelection[0], compareSelection[1]);
      setCompareDiff(diff);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Comparison failed.', true);
    } finally {
      setLoadingCompare(false);
    }
  };

  return (
    <section className="animate-in">
      <div className="section-header-rule">
        <div>
          <span className="section-kicker">Editorial Archive</span>
          <h1 style={{ fontFamily: 'var(--font-display)', fontSize: '2.1rem', marginTop: 4 }}>
            Published Editions & Saved Briefs
          </h1>
        </div>
        <span className="mono" style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
          {filtered.length} of {editions.length} editions
        </span>
      </div>

      <div className="filter-bar">
        <div style={{ position: 'relative', flex: '1 1 240px' }}>
          <Search
            size={14}
            style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--ink-faint)' }}
          />
          <input
            className="input-clean"
            style={{ paddingLeft: 32 }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search editions by title, topic, or category…"
          />
        </div>
        <select
          className="select-clean"
          value={formatFilter}
          onChange={(e) => setFormatFilter(e.target.value)}
          aria-label="Filter by format"
        >
          <option value="">All Formats</option>
          <option value="smart_brevity">Smart Brevity</option>
          <option value="executive_brief">Executive Brief</option>
          <option value="investigative">Investigative</option>
          <option value="tech_dispatch">Tech Dispatch</option>
          <option value="social_kit">Social Kit</option>
        </select>
        <button
          type="button"
          className={`btn btn-sm ${onlyBookmarked ? 'btn-crimson' : ''}`}
          onClick={() => setOnlyBookmarked((v) => !v)}
        >
          <Bookmark size={13} fill={onlyBookmarked ? 'currentColor' : 'none'} /> Bookmarked
        </button>
        {compareSelection.length === 2 && (
          <button type="button" className="btn btn-sm btn-primary" onClick={runCompare} disabled={loadingCompare}>
            <GitCompare size={13} /> {loadingCompare ? 'Comparing…' : 'Compare Selected (2)'}
          </button>
        )}
      </div>

      {filtered.length === 0 ? (
        <div className="empty-state">
          <p style={{ fontFamily: 'var(--font-display)', fontSize: '1.2rem', color: 'var(--ink-primary)', marginBottom: 6 }}>
            No matching editions found
          </p>
          <p style={{ fontSize: '0.86rem' }}>Try clearing your filters or dispatch a new topic from the Newsroom Studio.</p>
        </div>
      ) : (
        <div className="edition-grid">
          {filtered.map((ed) => {
            const isPicked = compareSelection.includes(ed.id);
            return (
              <article
                key={ed.id}
                className="edition-card"
                onClick={() => onOpenEdition(ed.id)}
                style={isPicked ? { borderColor: 'var(--accent-teal)', boxShadow: '0 0 0 2px var(--accent-teal-soft)' } : undefined}
              >
                <div className="edition-card-kicker">
                  <span className="kicker-text">{ed.category}</span>
                  <div style={{ display: 'flex', gap: 5, alignItems: 'center' }}>
                    <span className="badge badge-verified tabular">
                      <ShieldCheck size={10} /> {ed.trust_score}
                    </span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      style={{ padding: '2px 6px', fontSize: '0.68rem' }}
                      onClick={(e) => toggleCompare(ed.id, e)}
                      title="Select two editions to diff"
                    >
                      <GitCompare size={12} color={isPicked ? 'var(--accent-teal)' : undefined} />
                    </button>
                  </div>
                </div>
                <h2 className="edition-card-title">{ed.title}</h2>
                <p className="edition-card-sub">{ed.subtitle}</p>
                <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                  <span className="badge">{ed.editorial_format.replace('_', ' ')}</span>
                  <span className="badge">{ed.source_count} sources</span>
                  {ed.is_bookmarked && <span className="badge badge-partial">Saved</span>}
                </div>
                <div className="edition-card-foot tabular">
                  <span>{ed.created_at.slice(0, 10)}</span>
                  <span>{ed.reading_time_minutes} min · {ed.word_count}w</span>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {compareDiff && (
        <div className="modal-backdrop" onClick={() => setCompareDiff(null)}>
          <div className="modal-panel" style={{ maxWidth: 820 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.35rem' }}>Side-by-Side Editorial Diff</h2>
                <div className="mono" style={{ fontSize: '0.68rem', color: 'var(--ink-muted)' }}>
                  {compareDiff.left_label} → {compareDiff.right_label}
                </div>
              </div>
              <button type="button" className="btn btn-sm" onClick={() => setCompareDiff(null)}>
                Close
              </button>
            </div>
            <div style={{ display: 'flex', gap: 6, marginBottom: 12 }}>
              <span className="badge badge-verified">+{compareDiff.added_words} added</span>
              <span className="badge badge-unverified">-{compareDiff.removed_words} removed</span>
            </div>
            <div className="diff-view">
              {compareDiff.segments.map((seg, i) =>
                seg.kind === 'added' ? (
                  <ins key={i} className="diff-add">{seg.text}</ins>
                ) : seg.kind === 'removed' ? (
                  <del key={i} className="diff-del">{seg.text}</del>
                ) : (
                  <span key={i}>{seg.text}</span>
                ),
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
