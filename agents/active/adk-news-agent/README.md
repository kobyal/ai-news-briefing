# adk-news-agent

Google ADK multi-agent research (Gemini + Search grounding, Tavily as a tool) that produces a vendor news briefing.

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** `GOOGLE_API_KEY` / `GOOGLE_API_KEY_2` (Gemini; `GOOGLE_GENAI_MODEL` override), `TAVILY_API_KEY*`, `LOOKBACK_DAYS`, `ADK_TIMEOUT` (default 900s).
- **Outputs:** `output/<date>/*.json` → merger-agent.
- **LLM:** Gemini via the Google API, not Claude.
- **Cost:** ~₪0.7/day on the Gemini prepay, ~$0.03/run (docs/COSTS.md, docs/PROVIDERS.md).
- **Run by hand:** `.venv/bin/python run_all.py --only adk`.
- **Status (22–28.12):** 11 stories, 2 from this source only (14 in November). Failed twice this week.
