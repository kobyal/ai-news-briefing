# tavily-news-agent

Per-vendor news search via Tavily (Serper as fallback), then writes a briefing (EN + HE).

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** `TAVILY_API_KEY`, `TAVILY_API_KEY2`, `TAVILY_API_KEY3` (rotation), `SERPER_API_KEY` (fallback), `LOOKBACK_DAYS`; model overrides `TAVILY_WRITER_MODEL`, `TAVILY_TRANSLATOR_MODEL`.
- **Outputs:** `output/<date>/*.json` + `usage_*.json` → merger-agent.
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription).
- **Cost:** free Tavily Researcher plan per key (1,000 credits/month each), see docs/PROVIDERS.md.
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python run_all.py --only tavily`.
- **Status (22–28.12):** 32 stories, 17 from this source only.
