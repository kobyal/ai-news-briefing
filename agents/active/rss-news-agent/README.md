# rss-news-agent

Reads vendor blogs, news RSS, Hacker News, HF papers and Reddit (Arctic Shift when up, else one Apify run a day — `APIFY_API_TOKEN`), then writes a briefing (EN + HE).

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** the feed list in `rss_news_agent/feeds.py` (types `rss` / `hn` / `hf_papers` / `arctic`); `LOOKBACK_DAYS`; model overrides `RSS_WRITER_MODEL`, `RSS_TRANSLATOR_MODEL`. No paid keys.
- **Outputs:** `output/<date>/rss_*.json` (`briefing.news_items`, `community_pulse`, `community_urls`) + `usage_*.json` → merger-agent; the hot-agent also reads the latest `news_items`.
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription).
- **Cost:** $0 marginal (subscription + free feeds).
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python run_all.py --only rss`.
- **Status (22–28.12):** 36 stories, 19 from this source only. The Reddit part returned 0 every day 12-22 → 12-29 (Arctic Shift down, reddit.com blocks this IP); since 12-29 it falls back to Apify (`apify~reddit-scraper`, 12 subs × top-2, ~$0.10/run, cached per day). First run: 32 posts → 20 published.
