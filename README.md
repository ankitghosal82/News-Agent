# DispatchOS — Autonomous AI Newsroom

A production-grade, full-stack **Autonomous AI Newsroom** built with **FastAPI**, a **6-agent LangGraph state machine**, **SQLite (WAL)**, and a bespoke **React + TypeScript** editorial studio inspired by classic broadsheets (*Archival Broadsheet* light theme & *Late Edition* dark theme).

---

## Key Features

### 6-Agent Deterministic LangGraph Pipeline (Live SSE Streaming)
Every dispatch executes as an observable, streamable state graph where you can click any node to inspect its latency and output:
1. **Desk Planner (`planner`)** — Decomposes your topic and editorial angle into targeted search queries.
2. **Multi-Source Researcher (`researcher`)** — Triangulates **DuckDuckGo News**, **Web Search**, **Google News RSS**, and **optional user-supplied primary URLs** (SSRF-protected) with domain credibility tiers (`tier_1` / `tier_2` / `tier_3`).
3. **Market & Signal Analyst (`analyst`)** — Computes sentiment polarity, extracts entities and standout numeric callouts, and pulls **live Yahoo Finance (`yfinance`)** 7-day ticker sparklines.
4. **Lead Writer (`writer`)** — Drafts in your chosen editorial format: *Smart Brevity*, *Executive Brief*, *Investigative Longform*, *Tech Dispatch*, or *Social Kit*.
5. **Fact-Checker & Claim Auditor (`fact_checker`)** — Produces a structured claim verification ledger (`verified` / `partial` / `unverified` with confidence scores), overall **Trust Score (0–100)**, neutrality score, and inline citations `[1]`, `[2]`.
6. **Audio & Distribution Producer (`producer`)** — Scripts a **two-host podcast briefing** (*Anchor* & *Analyst*), **Bull / Bear / Synthesis** perspectives, and ready-to-share **X/Twitter thread, LinkedIn post, and Slack digest**.

### Full-Stack Editorial Studio
- **Desk Copilot (`Ctrl+/`)** — Global slide-over editorial assistant aware of your active edition, archive, and beats. Summarizes briefs, audits risks/blind spots, drafts LinkedIn posts, plans 3-part briefing series, creates Beats in one click, and guides local Groq/OpenAI/Gemini setup.
- **Live Wire Radar (`/trends`)** — Real-time headlines across *Top Stories*, *AI & Tech*, *Markets*, *Science*, *India*, and *World* with resolved publisher names and one-click **Dispatch Edition**.
- **Split-View Broadsheet Reader** — Interactive clickable citation chips `[1]`, **Key Numbers Ribbon**, **60s Executive Scan Mode**, **Source Authority Mix**, **Draft-vs-Final Word Diff**, **Rewrite in New Format** (zero redundant searches), and print-ready broadsheet PDF export.
- **LinkedIn Showcase Card Exporter (PNG / SVG)** — One-click `1200×628` broadsheet-styled graphic with headline, Trust Score, verified source count, and Tier-1 signals ready for LinkedIn or X.
- **Audio Briefing Player** — Synced dual-host transcript with animated equalizer bars, speed controls (`1×`–`2×`), browser Web Speech playback, and downloadable **dual-voice Neural MP3** via `edge-tts`.
- **Grounded Follow-Up Q&A (`Ask`)** — Chat with any edition strictly grounded in its verified sources.
- **Topic Beats / Watchlists** — Save recurring beats with cadence labels (`Daily`, `Weekly`, `Manual`) and run them in one click.
- **Persistent Archive & Side-by-Side Diff** — Full-text search, format filtering, bookmarking, and comparing any two editions word-by-word.
- **Export Center** — Download `.md`, standalone styled email `.html`, structured `.json`, or print to PDF.
- **Newsroom Telemetry** — Track average Trust Score, sources indexed, claims audited, format/desk distribution, and pipeline latencies.
- **Zero-Key Resilient Mode** — Primary inference uses **Groq (Llama 3.3 70B Versatile)** (plus optional OpenAI & Gemini). Without an API key, DispatchOS automatically runs in **Live Web Editorial mode** so every endpoint and UI flow works out of the box.

---

## Architecture

```text
News-Agent/
├── backend/
│   ├── app/
│   │   ├── agents/          # 6-node LangGraph graph, multi-provider LLM factory, fallback synthesizer
│   │   ├── api/             # FastAPI REST & SSE streaming endpoints (/api/*)
│   │   ├── core/            # pydantic-settings config, SSRF guard, rate limiter, security headers
│   │   ├── db/              # WAL-mode SQLite repository (editions, chat, beats, prefs, runs)
│   │   ├── models/          # Pydantic v2 domain & API schemas
│   │   ├── services/        # Multi-source search, yfinance markets, RSS trends, edge-tts audio, NLP/diff
│   │   └── main.py          # App factory + SPA static file serving
│   └── tests/               # pytest unit + integration test suite
├── frontend/
│   └── src/
│       ├── components/      # PipelineStrip, EditionReader, AudioBriefingPlayer, Archive, Beats, Trends, Analytics, Settings
│       ├── services/        # Typed REST + SSE client
│       ├── styles/          # Vanilla CSS Archival Broadsheet design system
│       └── types/           # TypeScript domain models
├── Dockerfile               # Multi-stage production container (Node build + FastAPI runtime)
├── docker-compose.yml       # Single-command deployment with persistent volume
├── start.sh                 # Local full-stack dev launcher
└── main.py                  # Original v1 Streamlit prototype (preserved for reference)
```

---

## Quick Start

### 1. Configure Environment (Optional)
```bash
cp .env.example .env
# Add GROQ_API_KEY (recommended) for Llama 3.3 70B Versatile inference.
```

### 2. Run Locally (Dev)
```bash
chmod +x start.sh
./start.sh
```
Or separately:
```bash
# Backend (http://127.0.0.1:8000 | OpenAPI Docs at /docs)
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --reload --port 8000

# Frontend (http://127.0.0.1:5173)
cd frontend && npm install && npm run dev
```

### 3. Run With Docker (Production)
```bash
docker compose up --build
```
Serves both the compiled React frontend and the FastAPI backend at `http://localhost:8000`.

### 4. Run Tests & Checks
```bash
.venv/bin/pytest -v
npm --prefix frontend run build
```

---

## Security & Production Hardening
- **SSRF Protection**: User-supplied source URLs are scheme-checked, hostname-blocked, and DNS-validated against loopback/private/link-local/metadata IP ranges.
- **Sliding-Window Rate Limiting**: Protects generation, rewrite, beat execution, and Q&A endpoints.
- **Security Headers**: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and request timing headers.
- **Secret Isolation**: API keys are loaded strictly from environment variables and never exposed by `/api/settings` (only boolean configuration flags).
