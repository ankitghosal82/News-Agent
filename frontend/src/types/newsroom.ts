export type EditorialFormat =
  | 'smart_brevity'
  | 'executive_brief'
  | 'investigative'
  | 'tech_dispatch'
  | 'social_kit';

export type DepthMode = 'quick' | 'standard' | 'deep';
export type TimeWindow = '24h' | '7d' | '30d' | 'all';
export type AudienceType = 'general' | 'executive' | 'developer' | 'investor';
export type ClaimStatus = 'verified' | 'partial' | 'unverified';
export type BeatCadence = 'manual' | 'daily' | 'weekly';

export interface SourceItem {
  id: number;
  title: string;
  url: string;
  domain: string;
  snippet: string;
  published_at?: string | null;
  source_type: 'news' | 'web' | 'rss' | 'custom_url' | 'reference';
  credibility_tier: 'tier_1' | 'tier_2' | 'tier_3';
  relevance_score: number;
}

export interface ClaimCheck {
  id: number;
  claim: string;
  status: ClaimStatus;
  confidence: number;
  source_ids: number[];
  note: string;
}

export interface MetricCallout {
  label: string;
  value: string;
  context: string;
}

export interface SentimentBreakdown {
  label: 'Positive' | 'Neutral' | 'Cautious' | 'Mixed';
  score: number;
  positive_pct: number;
  neutral_pct: number;
  negative_pct: number;
}

export interface MarketSnapshot {
  symbol: string;
  name: string;
  price: number | null;
  change_pct: number | null;
  currency: string;
  sparkline: number[];
}

export interface PerspectiveSummary {
  bull_case: string[];
  bear_case: string[];
  synthesis: string;
}

export interface PodcastLine {
  speaker: 'Anchor' | 'Analyst';
  text: string;
}

export interface SocialKit {
  x_thread: string[];
  linkedin_post: string;
  slack_digest: string;
  tldr: string;
}

export interface NodeTrace {
  node: string;
  label: string;
  status: 'pending' | 'running' | 'completed' | 'error';
  duration_ms: number;
  summary: string;
  output_preview: string;
}

export interface EditionMetrics {
  trust_score: number;
  neutrality_score: number;
  source_diversity_score: number;
  readability_grade: number;
  reading_time_minutes: number;
  word_count: number;
  verified_claims: number;
  partial_claims: number;
  unverified_claims: number;
  total_latency_ms: number;
  estimated_tokens: number;
}

export interface EditionSummary {
  id: string;
  topic: string;
  title: string;
  subtitle: string;
  category: string;
  editorial_format: EditorialFormat;
  audience: AudienceType;
  depth: DepthMode;
  time_window: TimeWindow;
  provider: string;
  model: string;
  is_demo: boolean;
  is_bookmarked: boolean;
  tags: string[];
  trust_score: number;
  reading_time_minutes: number;
  word_count: number;
  source_count: number;
  created_at: string;
}

export interface EditionDetail extends EditionSummary {
  draft_markdown: string;
  final_markdown: string;
  key_takeaways: string[];
  key_metrics: MetricCallout[];
  sources: SourceItem[];
  claims: ClaimCheck[];
  sentiment: SentimentBreakdown;
  perspectives: PerspectiveSummary | null;
  markets: MarketSnapshot[];
  entities: string[];
  podcast_script: PodcastLine[];
  social_kit: SocialKit;
  search_queries: string[];
  pipeline_trace: NodeTrace[];
  metrics: EditionMetrics;
  beat_id?: string | null;
  audio_available: boolean;
  updated_at: string;
}

export interface GenerateEditionRequest {
  topic: string;
  editorial_format: EditorialFormat;
  depth: DepthMode;
  time_window: TimeWindow;
  audience: AudienceType;
  angle: string;
  custom_urls: string[];
  compare_perspectives: boolean;
  include_markets: boolean;
  include_audio: boolean;
  beat_id?: string | null;
  provider_override?: 'auto' | 'groq' | 'openai' | 'gemini' | 'fallback' | null;
}

export interface ChatMessage {
  id: string;
  edition_id: string;
  role: 'user' | 'assistant';
  content: string;
  cited_source_ids: number[];
  created_at: string;
}

export interface BeatItem {
  id: string;
  name: string;
  topic_query: string;
  category: string;
  editorial_format: EditorialFormat;
  audience: AudienceType;
  cadence: BeatCadence;
  is_active: boolean;
  run_count: number;
  last_run_at: string | null;
  last_edition_id: string | null;
  created_at: string;
}

export interface BeatCreateRequest {
  name: string;
  topic_query: string;
  category: string;
  editorial_format: EditorialFormat;
  audience: AudienceType;
  cadence: BeatCadence;
}

export interface TrendItem {
  id: string;
  title: string;
  category: string;
  source: string;
  url: string;
  snippet: string;
  published_at: string;
  suggested_prompt: string;
}

export interface TrendsResponse {
  category: string;
  categories: string[];
  is_live: boolean;
  items: TrendItem[];
}

export interface DiffSegment {
  kind: 'equal' | 'added' | 'removed';
  text: string;
}

export interface DiffResponse {
  left_label: string;
  right_label: string;
  added_words: number;
  removed_words: number;
  change_ratio: number;
  segments: DiffSegment[];
}

export interface SettingsResponse {
  provider_status: {
    requested_provider: string;
    active_provider: string;
    active_model: string;
    configured: Record<string, boolean>;
    models: Record<string, string>;
    features: {
      market_data: boolean;
      edge_tts: boolean;
      max_search_results: number;
    };
  };
  preferences: {
    llm_provider: string;
    default_format: EditorialFormat;
    default_depth: DepthMode;
    default_audience: AudienceType;
    max_search_results: number;
    enable_market_data: boolean;
  };
}

export interface AnalyticsOverview {
  total_editions: number;
  bookmarked_editions: number;
  total_sources_verified: number;
  total_claims_audited: number;
  average_trust_score: number;
  total_beats: number;
  formats_breakdown: Record<string, number>;
  categories_breakdown: Record<string, number>;
  recent_runs: Array<{
    id: string;
    edition_id: string | null;
    topic: string;
    provider: string;
    status: string;
    total_latency_ms: number;
    source_count: number;
    trust_score: number;
    created_at: string;
  }>;
}

export type StreamEvent =
  | { type: 'run_started'; topic: string; provider: string; model: string; nodes: Array<{ node: string; label: string }> }
  | { type: 'node_started'; node: string; label: string; message: string }
  | { type: 'sources_ready'; sources: SourceItem[] }
  | { type: 'claims_ready'; claims: ClaimCheck[]; trust_score: number }
  | { type: 'node_completed'; node: string; trace: NodeTrace }
  | { type: 'edition_completed'; edition: EditionDetail }
  | { type: 'error'; message: string };

export interface CopilotAction {
  label: string;
  kind: 'dispatch' | 'create_beat' | 'open_edition' | 'open_page';
  payload: Record<string, unknown>;
}

export interface CopilotResponse {
  reply: string;
  provider: string;
  suggested_prompts: string[];
  actions: CopilotAction[];
}

export interface EvalCheck {
  id: string;
  name: string;
  passed: boolean;
  score: number;
  detail: string;
}

export interface EditionEvalReport {
  edition_id: string;
  title: string;
  overall_score: number;
  grade: string;
  passed: number;
  total: number;
  checks: EvalCheck[];
}

export interface EvalsSuiteResponse {
  editions_evaluated: number;
  average_score: number;
  pass_rate_pct: number;
  grade: string;
  check_averages: Array<{
    id: string;
    name: string;
    avg_score: number;
    pass_count: number;
    total: number;
  }>;
  editions: EditionEvalReport[];
}


