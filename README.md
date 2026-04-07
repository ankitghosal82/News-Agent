# 📰 Autonomous AI Newsroom

![Python](https://img.shields.io/badge/Python-3.13-blue)
![LangGraph](https://img.shields.io/badge/LangGraph-State_Machine-orange)
![Groq](https://img.shields.io/badge/Groq-Llama_3.3_70B-black)
![Streamlit](https://img.shields.io/badge/Streamlit-UI-red)

An intelligent, multi-agent AI workflow that autonomously researches real-world topics, drafts engaging newsletters, and performs strict fact-checking before rendering a beautiful markdown UI. 

Instead of relying on fragile LLM-based tool routing, this project utilizes **LangGraph** to construct a deterministic state machine, ensuring crash-proof sequential execution and zero schema-validation errors.

---

## 🚀 The Architecture (State Machine)

This application abandons the "black box" approach of standard agent managers. By defining a strict `StateGraph`, data flows sequentially through specialized nodes, minimizing token consumption and API limits.

1. **🔎 The Researcher Node:** Queries DuckDuckGo for the top real-time search results and extracts raw facts, statistics, and URLs into a structured state dictionary.
2. **✍️ The Writer Node:** Ingests the raw state data and utilizes strict markdown prompting to draft a highly readable, cohesive newsletter.
3. **✅ The Fact-Checker Node:** Reviews the drafted state, neutralizes biased language, corrects grammatical errors, and compiles the source URLs into a strict citation block.

## ⚡ Tech Stack
* **Orchestration:** LangChain & LangGraph
* **LLM Engine:** Groq (Llama-3.3-70b-versatile) for blazing-fast inference
* **Search Tool:** DuckDuckGoSearchResults (LangChain Community)
* **Frontend:** Streamlit
* **Environment Management:** `uv` (Fastest Python package installer)

---


🧠 Lessons Learned & Engineering Decisions
Rate Limits: Initially hit 6,000 TPM limits on free-tier API endpoints. Solved by optimizing the Researcher prompt and explicitly capping max_results in the search tool.

Tool Validation Errors: Bypassed smaller-model JSON schema generation failures by moving from a dynamic agent manager to a strict LangGraph sequential pipeline.

State Management: Utilized Python TypedDict to pass immutable context safely between agents.

🗺️ Future Roadmap
[ ] Integrate YFinance tools for stock market and ticker analysis.

[ ] Add Text-to-Speech (TTS) to generate an audio podcast version of the newsletter.

[ ] Deploy live via Streamlit Community Cloud.
