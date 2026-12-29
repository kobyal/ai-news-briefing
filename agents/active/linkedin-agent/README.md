# linkedin-agent

Recent posts from 31 tracked AI people on LinkedIn, via an Apify actor.

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** `APIFY_API_TOKEN`, `LOOKBACK_DAYS`.
- **Outputs:** `output/<date>/linkedin_*.json` (`briefing.linkedin_posts`, `fallback` flag) → merger-agent (`social_briefing.linkedin_posts`) and the hot-agent.
- **LLM:** a small `claude -p` step via `shared/anthropic_cc` (subscription).
- **Cost:** Apify free plan, $5/month cap (~$0.02/run when working), see docs/PROVIDERS.md.
- **Run by hand:** `.venv/bin/python run_all.py --only linkedin`.
- **Status:** the Apify token has been dead since mid-November. The fallback to the last good posts now drops posts older than 7 days (`FALLBACK_MAX_AGE_DAYS`, 2026-12-29), so the section hides instead of re-serving stale posts. Waiting on Koby: a new token, or drop the agent.
