import type { NewsletterType, ResearchDepth, ResearchList, ResearchSession, Source } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export interface AuthStatus {
  auth_required: boolean;
  authenticated: boolean;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
  } catch (error) {
    throw new Error(
      error instanceof Error ? `Could not reach the newsroom API: ${error.message}` : "Could not reach the newsroom API.",
    );
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Request failed with status ${response.status}.`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getAuthStatus(): Promise<AuthStatus> {
  return request<AuthStatus>("/auth/me");
}

export function login(password: string): Promise<AuthStatus> {
  return request<AuthStatus>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ password }),
  });
}

export async function logout(): Promise<void> {
  await request<void>("/auth/logout", { method: "POST" });
}

export function listResearch(): Promise<ResearchList> {
  return request<ResearchList>("/research?limit=30");
}

export function getResearch(id: string): Promise<ResearchSession> {
  return request<ResearchSession>(`/research/${encodeURIComponent(id)}`);
}

export function createResearch(input: {
  topic: string;
  depth: ResearchDepth;
  newsletter_type: NewsletterType;
}): Promise<ResearchSession> {
  return request<ResearchSession>("/research", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function askQuestion(id: string, question: string): Promise<{ answer: string; sources: Source[] }> {
  return request(`/research/${encodeURIComponent(id)}/questions`, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export async function downloadExport(id: string, format: "md" | "pdf"): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/research/${encodeURIComponent(id)}/export.${format}`, {
      credentials: "include",
    });
  } catch (error) {
    throw new Error(error instanceof Error ? error.message : "Export request failed.");
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Export failed with status ${response.status}.`);
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = `newsroom-${id.slice(0, 8)}.${format}`;
  anchor.click();
  URL.revokeObjectURL(objectUrl);
}
