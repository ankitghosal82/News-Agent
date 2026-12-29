import { useEffect, useState } from 'react';
import { ArrowUpRight, Radio, RefreshCw, Zap } from 'lucide-react';
import { api } from '../services/api';
import type { TrendItem, TrendsResponse } from '../types/newsroom';

interface TrendsViewProps {
  onDispatchTopic: (topic: string) => void;
}

export function TrendsView({ onDispatchTopic }: TrendsViewProps) {
  const [category, setCategory] = useState('Top Stories');
  const [data, setData] = useState<TrendsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const loadTrends = async (cat: string) => {
    setLoading(true);
    try {
      const res = await api.getTrends(cat, 14);
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTrends(category);
  }, [category]);

  const categories = data?.categories ?? ['Top Stories', 'AI & Tech', 'Markets', 'Science', 'India', 'World'];

  return (
    <section className="animate-in">
      <div className="section-header-rule">
        <div>
          <span className="section-kicker" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <Radio size={13} color="var(--accent-crimson)" /> Live Wire Radar
          </span>
          <h1 style={{ fontFamily: 'var(--font-display)', fontSize: '2.1rem', marginTop: 4 }}>
            Breaking Headlines & Story Leads
          </h1>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {data && (
            <span className={`badge ${data.is_live ? 'badge-verified' : 'badge-partial'}`}>
              {data.is_live ? 'Live RSS Feed' : 'Curated Desk Radar'}
            </span>
          )}
          <button type="button" className="btn btn-sm" onClick={() => loadTrends(category)} disabled={loading}>
            <RefreshCw size={13} className={loading ? 'spin' : ''} /> Refresh
          </button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 18 }}>
        {categories.map((cat) => (
          <button
            key={cat}
            type="button"
            className={`btn btn-sm ${category === cat ? 'btn-primary' : ''}`}
            onClick={() => setCategory(cat)}
          >
            {cat}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="empty-state">
          <p className="mono" style={{ fontSize: '0.8rem' }}>Scanning global news wires…</p>
        </div>
      ) : (
        <div className="edition-grid">
          {(data?.items ?? []).map((item: TrendItem) => (
            <article key={item.id} className="edition-card" style={{ cursor: 'default' }}>
              <div className="edition-card-kicker">
                <span className="kicker-text">{item.source}</span>
                <span className="mono" style={{ fontSize: '0.64rem', color: 'var(--ink-faint)' }}>
                  {item.published_at}
                </span>
              </div>
              <h2 className="edition-card-title" style={{ fontSize: '1.14rem' }}>
                {item.title}
              </h2>
              {item.snippet && <p className="edition-card-sub">{item.snippet}</p>}
              <div className="edition-card-foot">
                <button
                  type="button"
                  className="btn btn-crimson btn-sm"
                  onClick={() => onDispatchTopic(item.suggested_prompt || item.title)}
                >
                  <Zap size={12} /> Dispatch Edition
                </button>
                <a href={item.url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost btn-sm">
                  Source <ArrowUpRight size={12} />
                </a>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
