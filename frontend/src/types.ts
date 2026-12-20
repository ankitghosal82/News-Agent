export type ResearchStatus = "queued" | "running" | "completed" | "failed";
export type ResearchDepth = "quick" | "standard" | "deep";
export type NewsletterType = "daily" | "weekly" | "topic" | "report";
export type EvidenceStatus =
  | "Supported"
  | "Partially supported"
  | "Contradicted"
  | "Insufficient evidence";

export interface Source {
  id: string;
  title: string;
  url: string;
  domain: string;
  snippet: string;
  content: string;
  content_status: string;
  published_at: string | null;
  source_kind: string;
  quality_score: number;
  quality_reason: string;
  relevance_score: number;
  possible_duplicate_of: string | null;
}

export interface Claim {
  text: string;
  status: EvidenceStatus;
  evidence_source_ids: string[];
  explanation: string;
}

export interface ResearchEvent {
  at: string;
  stage: string;
  detail: string;
}

export interface Message {
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ResearchSession {
  id: string;
  topic: string;
  depth: ResearchDepth;
  newsletter_type: NewsletterType;
  status: ResearchStatus;
  stage: string;
  newsletter: string | null;
  executive_summary: string | null;
  key_takeaways: string[];
  sources: Source[];
  claims: Claim[];
  events: ResearchEvent[];
  messages: Message[];
  errors: string[];
  audit: {
    approved?: boolean;
    issues?: string[];
    notes?: string;
  };
  created_at: string;
  updated_at: string;
}

export interface ResearchList {
  items: ResearchSession[];
  total: number;
}
