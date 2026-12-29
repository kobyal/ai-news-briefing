# rss-news-agent

Reads vendor blogs, news RSS, Hacker News, HF papers and Reddit (Arctic Shift), then writes a briefing (EN + HE).

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** the feed list in `rss_news_agent/feeds.py` (types `rss` / `hn` / `hf_papers` / `arctic`); `LOOKBACK_DAYS`; model overrides `RSS_WRITER_MODEL`, `RSS_TRANSLATOR_MODEL`. No paid keys.
- **Outputs:** `output/<date>/rss_*.json` (`briefing.news_items`, `community_pulse`, `community_urls`) + `usage_*.json` → merger-agent; the hot-agent also reads the latest `news_items`.
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription).
- **Cost:** $0 marginal (subscription + free feeds).
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python run_all.py --only rss`.
- **Status (22–28.12):** 36 stories, 19 from this source only. The Reddit part has returned 0 every day since 12-22.
