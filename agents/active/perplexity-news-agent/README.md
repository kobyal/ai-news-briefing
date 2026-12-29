# perplexity-news-agent

Searches the web for today's AI news per vendor via Perplexity, then writes the briefing (EN + HE).

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run), in parallel with the other collectors.
- **Inputs:** `PERPLEXITY_API_KEY` (search step; model overrides `PERPLEXITY_SEARCH_MODEL`, `PERPLEXITY_WRITER_MODEL`, `PERPLEXITY_TRANSLATOR_MODEL`), `LOOKBACK_DAYS`.
- **Outputs:** `output/<date>/*.json` + `usage_*.json` → read by merger-agent.
- **LLM:** search on the Perplexity API; writer + translator via `claude -p` (`shared/anthropic_cc`, subscription).
- **Cost:** the paid part is the Perplexity search, ~$5.6 / 30 days (docs/COSTS.md, docs/PROVIDERS.md).
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python run_all.py --only perplexity` (or `.venv/bin/python agents/active/perplexity-news-agent/run.py`).
- **Status (22–28.12, 117 stories):** 59 stories, 47 of them from this source only. The biggest source.
