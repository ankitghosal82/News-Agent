import { useEffect, useState } from 'react';
import { BarChart3, CheckCircle2, Clock, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import type { AnalyticsOverview, EvalsSuiteResponse } from '../types/newsroom';

export function AnalyticsView() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [evals, setEvals] = useState<EvalsSuiteResponse | null>(null);

  useEffect(() => {
    api.getAnalytics().then(setData).catch(() => {});
    api.getEvals().then(setEvals).catch(() => {});
  }, []);

  if (!data) {
    return (
      <div className="empty-state">
        <p className="mono" style={{ fontSize: '0.8rem' }}>Loading newsroom telemetry…</p>
      </div>
    );
  }

  const maxFormat = Math.max(1, ...Object.values(data.formats_breakdown));
  const maxCat = Math.max(1, ...Object.values(data.categories_breakdown));

  return (
    <section className="animate-in">
      <div className="section-header-rule">
        <div>
          <span className="section-kicker" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <BarChart3 size={13} /> Newsroom Telemetry & Evals
          </span>
          <h1 style={{ fontFamily: 'var(--font-display)', fontSize: '2.1rem', marginTop: 4 }}>
            Editorial Quality & Pipeline Metrics
          </h1>
        </div>
        {evals && evals.editions_evaluated > 0 && (
          <span className="badge badge-verified tabular" style={{ fontSize: '0.78rem', padding: '5px 10px' }}>
            <CheckCircle2 size={13} /> Eval Grade {evals.grade} · {evals.average_score}/100 ({evals.pass_rate_pct}% pass)
          </span>
        )}
      </div>

      <div className="stat-grid">
        <div className="stat-card">
          <div className="studio-metric-val tabular">{data.total_editions}</div>
          <div className="studio-metric-lbl">Total Editions</div>
        </div>
        <div className="stat-card">
          <div className="studio-metric-val tabular">{data.average_trust_score}/100</div>
          <div className="studio-metric-lbl">Avg Trust Score</div>
        </div>
        <div className="stat-card">
          <div className="studio-metric-val tabular">{data.total_sources_verified}</div>
          <div className="studio-metric-lbl">Sources Indexed</div>
        </div>
        <div className="stat-card">
          <div className="studio-metric-val tabular">{data.total_claims_audited}</div>
          <div className="studio-metric-lbl">Claims Audited</div>
        </div>
        <div className="stat-card">
          <div className="studio-metric-val tabular">{data.total_beats}</div>
          <div className="studio-metric-lbl">Active Beats</div>
        </div>
      </div>

      {evals && evals.check_averages.length > 0 && (
        <div className="article-paper" style={{ padding: '22px 24px', marginBottom: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 8 }}>
            <div className="field-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <ShieldCheck size={12} /> Automated Editorial Evals ({evals.editions_evaluated} editions evaluated)
            </div>
            <span className="mono tabular" style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
              Avg {evals.average_score}/100 · {evals.pass_rate_pct}% checks passing
            </span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14 }}>
            {evals.check_averages.map((chk) => {
              const perfect = chk.pass_count === chk.total;
              return (
                <div key={chk.id} style={{ padding: '10px 12px', background: 'var(--bg-subtle)', borderRadius: 4, border: '1px solid var(--rule-hairline)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                    <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>{chk.name}</span>
                    <span className={`badge tabular ${perfect ? 'badge-verified' : 'badge-partial'}`}>
                      {chk.pass_count}/{chk.total}
                    </span>
                  </div>
                  <div className="confidence-bar" style={{ height: 6, marginTop: 6 }}>
                    <div
                      className="confidence-fill"
                      style={{
                        width: `${chk.avg_score}%`,
                        background: chk.avg_score >= 90 ? 'var(--accent-forest)' : chk.avg_score >= 70 ? 'var(--accent-ochre)' : 'var(--accent-crimson)',
                      }}
                    />
                  </div>
                  <div className="mono tabular" style={{ fontSize: '0.64rem', color: 'var(--ink-muted)', marginTop: 5 }}>
                    Avg score: {chk.avg_score}/100
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="studio-sections-grid" style={{ marginBottom: 24 }}>
        <div className="article-paper" style={{ padding: '22px 24px' }}>
          <div className="field-label" style={{ marginBottom: 14 }}>Formats Breakdown</div>
          {Object.entries(data.formats_breakdown).map(([fmt, count]) => (
            <div key={fmt} style={{ marginBottom: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', marginBottom: 4 }}>
                <span style={{ textTransform: 'capitalize' }}>{fmt.replace('_', ' ')}</span>
                <span className="mono tabular">{count}</span>
              </div>
              <div className="confidence-bar" style={{ height: 7, marginTop: 0 }}>
                <div className="confidence-fill" style={{ width: `${(count / maxFormat) * 100}%`, background: 'var(--accent-teal)' }} />
              </div>
            </div>
          ))}
        </div>

        <div className="article-paper" style={{ padding: '22px 24px' }}>
          <div className="field-label" style={{ marginBottom: 14 }}>Coverage by Desk</div>
          {Object.entries(data.categories_breakdown).map(([cat, count]) => (
            <div key={cat} style={{ marginBottom: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', marginBottom: 4 }}>
                <span>{cat}</span>
                <span className="mono tabular">{count}</span>
              </div>
              <div className="confidence-bar" style={{ height: 7, marginTop: 0 }}>
                <div className="confidence-fill" style={{ width: `${(count / maxCat) * 100}%`, background: 'var(--accent-crimson)' }} />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="article-paper" style={{ padding: '22px 24px' }}>
        <div className="field-label" style={{ marginBottom: 12, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Clock size={12} /> Recent Pipeline Runs
        </div>
        {data.recent_runs.length === 0 ? (
          <p style={{ fontSize: '0.85rem', color: 'var(--ink-muted)' }}>
            Dispatch a live edition to record pipeline latency and quality telemetry.
          </p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--rule-medium)', textAlign: 'left', color: 'var(--ink-muted)' }}>
                  <th style={{ padding: '8px 6px' }}>Topic</th>
                  <th style={{ padding: '8px 6px' }}>Provider</th>
                  <th style={{ padding: '8px 6px' }}>Sources</th>
                  <th style={{ padding: '8px 6px' }}>Trust</th>
                  <th style={{ padding: '8px 6px' }}>Latency</th>
                  <th style={{ padding: '8px 6px' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_runs.map((r) => (
                  <tr key={r.id} style={{ borderBottom: '1px solid var(--rule-hairline)' }}>
                    <td style={{ padding: '9px 6px', fontWeight: 500 }}>{r.topic}</td>
                    <td className="mono" style={{ padding: '9px 6px', fontSize: '0.72rem' }}>{r.provider}</td>
                    <td className="mono tabular" style={{ padding: '9px 6px' }}>{r.source_count}</td>
                    <td className="mono tabular" style={{ padding: '9px 6px' }}>
                      <ShieldCheck size={11} style={{ verticalAlign: 'middle', marginRight: 3 }} />
                      {r.trust_score}
                    </td>
                    <td className="mono tabular" style={{ padding: '9px 6px' }}>
                      {(r.total_latency_ms / 1000).toFixed(2)}s
                    </td>
                    <td style={{ padding: '9px 6px' }}>
                      <span className={`badge ${r.status === 'completed' ? 'badge-verified' : 'badge-unverified'}`}>
                        {r.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
