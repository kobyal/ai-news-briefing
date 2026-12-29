# article-reader-agent

Fetches full article text for the day's top AI news URLs, so the merger can write from the full article.

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run), **in parallel** with the collectors.
- **Inputs:** URLs from earlier source-agent outputs plus a Tavily / DuckDuckGo search (`TAVILY_API_KEY`, `TAVILY_API_KEY2`); article text via Jina Reader (no-key mode) with Firecrawl as fallback; `ARTICLE_READ_TIMEOUT`, `LOOKBACK_DAYS`.
- **Outputs:** `output/<date>/*.json` (enriched articles) → merger-agent.
- **LLM:** none.
- **Cost:** "cheap" tier in `run_all.py` (Jina free / Firecrawl 1,000 credits a month), see docs/PROVIDERS.md.
- **Run by hand:** `.venv/bin/python run_all.py --only article`.
- **Status (22–28.12):** 0 of 117 published stories. It runs in parallel with the collectors, so it reads articles that don't make it into the briefing.
