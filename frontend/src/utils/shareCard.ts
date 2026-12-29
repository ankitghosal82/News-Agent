import type { EditionDetail } from '../types/newsroom';

function escapeXml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function wrapLines(text: string, maxChars: number, maxLines: number): string[] {
  const words = text.trim().split(/\s+/);
  const lines: string[] = [];
  let current = '';
  for (const w of words) {
    const candidate = current ? `${current} ${w}` : w;
    if (candidate.length <= maxChars) {
      current = candidate;
    } else {
      if (current) lines.push(current);
      current = w;
      if (lines.length === maxLines - 1) break;
    }
  }
  if (current && lines.length < maxLines) {
    lines.push(current);
  }
  if (lines.length === maxLines && words.join(' ').length > lines.join(' ').length) {
    lines[maxLines - 1] = lines[maxLines - 1].replace(/[.,;:\s]*$/, '') + '…';
  }
  return lines;
}

export function buildShareCardSvg(edition: EditionDetail): string {
  const W = 1200;
  const H = 628;
  const titleLines = wrapLines(edition.title, 38, 3);
  const subLines = wrapLines(edition.subtitle, 66, 2);
  const uniqueOutlets = new Set(edition.sources.map((s) => s.domain)).size;
  const tier1 = edition.sources.filter((s) => s.credibility_tier === 'tier_1').length;
  const trustColor =
    edition.metrics.trust_score >= 82
      ? '#246A46'
      : edition.metrics.trust_score >= 68
        ? '#9A6B16'
        : '#B83227';

  const titleStartY = 205;
  const titleSvg = titleLines
    .map(
      (line, i) =>
        `<text x="72" y="${titleStartY + i * 62}" font-family="Georgia, 'Times New Roman', serif" font-size="52" font-weight="700" fill="#141413" letter-spacing="-0.8">${escapeXml(line)}</text>`,
    )
    .join('\n  ');

  const subStartY = titleStartY + titleLines.length * 62 + 12;
  const subSvg = subLines
    .map(
      (line, i) =>
        `<text x="72" y="${subStartY + i * 32}" font-family="Georgia, serif" font-style="italic" font-size="24" fill="#52514E">${escapeXml(line)}</text>`,
    )
    .join('\n  ');

  const stats = [
    { label: 'TRUST SCORE', value: `${edition.metrics.trust_score}/100`, color: trustColor },
    { label: 'SOURCES VERIFIED', value: `${edition.sources.length}`, color: '#141413' },
    { label: 'UNIQUE OUTLETS', value: `${uniqueOutlets}`, color: '#141413' },
    { label: 'TIER-1 SIGNALS', value: `${tier1}`, color: '#1E5B6B' },
  ];

  const statsSvg = stats
    .map((s, idx) => {
      const x = 72 + idx * 265;
      return `
      <rect x="${x}" y="456" width="238" height="92" rx="4" fill="#F1ECE2" />
      <line x1="${x}" y1="456" x2="${x + 238}" y2="456" stroke="${s.color}" stroke-width="3" />
      <text x="${x + 20}" y="502" font-family="Georgia, serif" font-size="34" font-weight="700" fill="${s.color}">${escapeXml(s.value)}</text>
      <text x="${x + 20}" y="530" font-family="monospace" font-size="12" letter-spacing="1.4" fill="#66635C">${escapeXml(s.label)}</text>`;
    })
    .join('\n');

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
  <rect width="${W}" height="${H}" fill="#F8F5EE" />
  <rect x="28" y="28" width="${W - 56}" height="${H - 56}" fill="#FFFFFF" stroke="#141413" stroke-opacity="0.16" stroke-width="1.5" />
  <line x1="72" y1="68" x2="${W - 72}" y2="68" stroke="#141413" stroke-width="3" />
  <line x1="72" y1="74" x2="${W - 72}" y2="74" stroke="#141413" stroke-width="1" />

  <rect x="72" y="96" width="38" height="38" rx="4" fill="#141413" />
  <text x="91" y="123" text-anchor="middle" font-family="Georgia, serif" font-size="24" font-weight="700" fill="#F8F5EE">D</text>
  <text x="124" y="114" font-family="Georgia, serif" font-size="22" font-weight="700" fill="#141413">DispatchOS</text>
  <text x="124" y="131" font-family="monospace" font-size="11" letter-spacing="2" fill="#B83227">${escapeXml(edition.category.toUpperCase())} · ${escapeXml(edition.editorial_format.replace('_', ' ').toUpperCase())}</text>

  <text x="${W - 72}" y="119" text-anchor="end" font-family="monospace" font-size="13" letter-spacing="1.2" fill="#66635C">${escapeXml(edition.created_at.slice(0, 10))} · ${edition.metrics.reading_time_minutes} MIN READ</text>

  ${titleSvg}
  ${subSvg}
  ${statsSvg}

  <text x="72" y="578" font-family="monospace" font-size="12" letter-spacing="1.2" fill="#66635C">VERIFIED BY 6-AGENT LANGGRAPH NEWSROOM · CLAIM-AUDITED &amp; SOURCE-CITED</text>
</svg>`;
}

export function downloadShareCardSvg(edition: EditionDetail): void {
  const svg = buildShareCardSvg(edition);
  const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const slug = edition.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 42);
  a.href = url;
  a.download = `${slug}-linkedin-card.svg`;
  a.click();
  URL.revokeObjectURL(url);
}

export async function downloadShareCardPng(edition: EditionDetail): Promise<void> {
  const svg = buildShareCardSvg(edition);
  const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  await new Promise<void>((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = 1200;
      canvas.height = 628;
      const ctx = canvas.getContext('2d');
      if (!ctx) {
        URL.revokeObjectURL(url);
        reject(new Error('Canvas unavailable'));
        return;
      }
      ctx.drawImage(img, 0, 0);
      URL.revokeObjectURL(url);
      canvas.toBlob((pngBlob) => {
        if (!pngBlob) {
          reject(new Error('PNG export failed'));
          return;
        }
        const dlUrl = URL.createObjectURL(pngBlob);
        const a = document.createElement('a');
        const slug = edition.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 42);
        a.href = dlUrl;
        a.download = `${slug}-linkedin-card.png`;
        a.click();
        URL.revokeObjectURL(dlUrl);
        resolve();
      }, 'image/png');
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error('Failed to render card image'));
    };
    img.src = url;
  });
}
