import type {
  AnalyticsOverview,
  AudienceType,
  BeatCreateRequest,
  BeatItem,
  ChatMessage,
  CopilotResponse,
  DiffResponse,
  EditionDetail,
  EditionSummary,
  EditorialFormat,
  EvalsSuiteResponse,
  GenerateEditionRequest,
  SettingsResponse,
  StreamEvent,
  TrendsResponse,
} from '../types/newsroom';

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') || '/api';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!resp.ok) {
    let msg = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      msg = data.detail || msg;
    } catch {
      // ignore json parse errors
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: () => requestJson<{ status: string; provider: string; model: string; editions_count: number }>('/health'),

  getSettings: () => requestJson<SettingsResponse>('/settings'),

  updateSettings: (payload: Partial<SettingsResponse['preferences']>) =>
    requestJson<SettingsResponse>('/settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  getAnalytics: () => requestJson<AnalyticsOverview>('/analytics'),

  getEvals: () => requestJson<EvalsSuiteResponse>('/evals'),

  getTrends: (category = 'Top Stories', limit = 12) =>
    requestJson<TrendsResponse>(`/trends?category=${encodeURIComponent(category)}&limit=${limit}`),

  listEditions: (params?: { search?: string; bookmarked?: boolean; editorial_format?: string; category?: string }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.bookmarked) qs.set('bookmarked', 'true');
    if (params?.editorial_format) qs.set('editorial_format', params.editorial_format);
    if (params?.category) qs.set('category', params.category);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return requestJson<EditionSummary[]>(`/editions${suffix}`);
  },

  getEdition: (id: string) => requestJson<EditionDetail>(`/editions/${id}`),

  updateEdition: (id: string, payload: { is_bookmarked?: boolean; tags?: string[]; title?: string }) =>
    requestJson<EditionDetail>(`/editions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteEdition: (id: string) => requestJson<{ deleted: boolean }>(`/editions/${id}`, { method: 'DELETE' }),

  rewriteEdition: (id: string, payload: { editorial_format: EditorialFormat; audience: AudienceType; angle?: string }) =>
    requestJson<EditionDetail>(`/editions/${id}/rewrite`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getDiff: (id: string, compareId?: string) =>
    requestJson<DiffResponse>(`/editions/${id}/diff${compareId ? `?compare_id=${encodeURIComponent(compareId)}` : ''}`),

  listChat: (id: string) => requestJson<ChatMessage[]>(`/editions/${id}/chat`),

  askEdition: (id: string, question: string) =>
    requestJson<ChatMessage[]>(`/editions/${id}/chat`, {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),

  listBeats: () => requestJson<BeatItem[]>('/beats'),

  createBeat: (payload: BeatCreateRequest) =>
    requestJson<BeatItem>('/beats', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteBeat: (id: string) => requestJson<{ deleted: boolean }>(`/beats/${id}`, { method: 'DELETE' }),

  runBeat: (id: string) => requestJson<EditionDetail>(`/beats/${id}/run`, { method: 'POST' }),

  askCopilot: (payload: {
    message: string;
    active_edition_id?: string | null;
    page_context?: string;
    history?: Array<{ role: string; content: string }>;
  }) =>
    requestJson<CopilotResponse>('/copilot', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  exportUrl: (id: string, fmt: 'md' | 'html' | 'json') => `${API_BASE}/editions/${id}/export/${fmt}`,

  audioUrl: (id: string) => `${API_BASE}/editions/${id}/audio`,

  async streamEdition(
    payload: GenerateEditionRequest,
    onEvent: (event: StreamEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const resp = await fetch(`${API_BASE}/editions/generate/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    });
    if (!resp.ok || !resp.body) {
      let msg = `Stream failed (${resp.status})`;
      try {
        const err = await resp.json();
        msg = err.detail || msg;
      } catch {
        // ignore
      }
      throw new Error(msg);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() ?? '';
      for (const block of parts) {
        const line = block.split('\n').find((l) => l.startsWith('data: '));
        if (!line) continue;
        try {
          const parsed = JSON.parse(line.slice(6)) as StreamEvent;
          onEvent(parsed);
        } catch {
          // ignore malformed event chunk
        }
      }
    }
  },
};
