import { useState } from 'react';
import { CheckCircle2, Circle, Loader2, AlertCircle, X } from 'lucide-react';
import type { NodeTrace } from '../types/newsroom';

interface PipelineStripProps {
  isRunning: boolean;
  nodes: NodeTrace[];
  activeMessage?: string;
  provider?: string;
  model?: string;
  onDismiss?: () => void;
}

export function PipelineStrip({
  isRunning,
  nodes,
  activeMessage,
  provider,
  model,
  onDismiss,
}: PipelineStripProps) {
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const inspected = nodes.find((n) => n.node === selectedNode) ?? null;

  if (!nodes.length) return null;

  const totalMs = nodes.reduce((acc, n) => acc + (n.duration_ms || 0), 0);

  return (
    <section className="pipeline-strip animate-in" aria-label="Agent Pipeline Trace">
      <div className="pipeline-header">
        <div className="pipeline-title">
          {isRunning ? <span className="live-dot" /> : <CheckCircle2 size={14} color="var(--accent-forest)" />}
          <span>
            {isRunning
              ? activeMessage || 'Agents assembling verified edition…'
              : `6-Agent LangGraph Pipeline Complete · ${(totalMs / 1000).toFixed(1)}s`}
          </span>
        </div>
        <div className="toolbar-group">
          {provider && (
            <span className="badge">
              {provider} · {model}
            </span>
          )}
          {!isRunning && onDismiss && (
            <button className="btn btn-ghost btn-sm" onClick={onDismiss} aria-label="Close trace">
              <X size={14} />
            </button>
          )}
        </div>
      </div>

      <div className="pipeline-nodes">
        {nodes.map((node, idx) => {
          const isSelected = selectedNode === node.node;
          return (
            <button
              key={node.node}
              type="button"
              className={`node-card ${node.status}`}
              onClick={() => setSelectedNode(isSelected ? null : node.node)}
              aria-expanded={isSelected}
              title="Click to inspect agent output"
            >
              <div className="node-step-row">
                <span className="node-num">0{idx + 1}</span>
                {node.status === 'running' && <Loader2 size={13} className="spin" color="var(--accent-crimson)" />}
                {node.status === 'completed' && <CheckCircle2 size={13} color="var(--accent-forest)" />}
                {node.status === 'error' && <AlertCircle size={13} color="var(--accent-crimson)" />}
                {node.status === 'pending' && <Circle size={12} color="var(--ink-faint)" />}
              </div>
              <span className="node-label">{node.label}</span>
              <span className="node-meta tabular">
                {node.status === 'completed'
                  ? `${node.duration_ms}ms`
                  : node.status === 'running'
                    ? 'active'
                    : 'queued'}
              </span>
            </button>
          );
        })}
      </div>

      {inspected && (
        <div className="node-inspector-box animate-in">
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
            <strong style={{ color: 'var(--ink-primary)' }}>
              {inspected.label} — Inspector
            </strong>
            <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--ink-muted)' }}>
              {inspected.duration_ms}ms
            </span>
          </div>
          <p style={{ marginBottom: inspected.output_preview ? 6 : 0 }}>{inspected.summary || 'Waiting for stage output…'}</p>
          {inspected.output_preview && (
            <pre
              className="mono"
              style={{
                fontSize: '0.72rem',
                whiteSpace: 'pre-wrap',
                margin: 0,
                padding: '8px 10px',
                background: 'var(--bg-paper)',
                border: '1px solid var(--rule-hairline)',
                borderRadius: 3,
              }}
            >
              {inspected.output_preview}
            </pre>
          )}
        </div>
      )}
    </section>
  );
}
