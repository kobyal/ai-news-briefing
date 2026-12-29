# twitter-agent

Scrapes X directly (GraphQL with the logged-in cookies) for tracked AI people's posts plus trending AI posts.

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** `TWITTER_AUTH_TOKEN`, `TWITTER_CT0` (x.com cookies); optional query-ID overrides `X_USER_BY_SCREEN_NAME_QUERY_ID`, `X_USER_TWEETS_QUERY_ID`, `X_SEARCH_QUERY_ID`; `LOOKBACK_DAYS`. The tracked people are `TRACKED_HANDLES` in `twitter_agent/pipeline.py` (40 handles; the hot-agent's X-link allow-list also uses it).
- **Outputs:** `output/<date>/twitter_*.json` (`briefing.people_highlights`, `trending_posts`, `_twitter_diagnostics`) → merger-agent (/community reads `twitter.people`); the hot-agent also reads `people_highlights`.
- **LLM:** none.
- **Cost:** $0 (no API key).
- **Run by hand:** `.venv/bin/python run_all.py --only twitter`.
- **Status (22–28.12):** 7–21 people a day. Trending has returned 0 since 12-29 (SearchTimeline 404, so the query ID needs re-grabbing).
- **Backup:** `agents/inactive/xai-twitter-agent` (`--only xai`).
