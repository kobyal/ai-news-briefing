# merger-agent

Merges every source agent's latest output into the day's briefing: dedup, rank, write, Hebrew translation, HTML.

- **Schedule:** last part of step [1/6] of `local-cycle.sh` (`run_all.py`, after the source agents finish); 04:45 / 07:30 / 10:00 / 13:00, no Saturday run. Same-day re-runs union stories with the earlier run (via publish_data).
- **Inputs:** latest `output/` JSON of adk / perplexity / rss / tavily / article-reader / youtube / github / twitter / linkedin, plus `data/hot/<date>.json` (`shared/hot_topics`) as an extra source. Model overrides `MERGER_CC_MODEL`, `MERGER_CC_EFFORT`, `MERGER_WRITER_MODEL`, `MERGER_TRANSLATOR_MODEL`.
- **Outputs:** `output/<date>/merged_*.json` + `merged_*.html` → `local-cycle.sh` [2/6] (docs/index.html) and `publish_data.py` [3/6] (docs/data/<date>.json).
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription; Bedrock fallback when the subscription probe fails). AUP refusals are quarantined.
- **Cost:** $0 on the subscription (docs/COSTS.md).
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python run_all.py --merge-only`.
- **Status (22–28.12):** writes all the stories, 11–35 a day.
