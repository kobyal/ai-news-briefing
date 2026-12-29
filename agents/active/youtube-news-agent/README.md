# youtube-news-agent

Latest AI videos from 25+ known channels plus a few keyword searches (English only, no Shorts, view threshold).

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run). The quota resets at midnight PT (~10:00 Israel); the cycle warns on 0 videos.
- **Inputs:** `YOUTUBE_API_KEY`, `YOUTUBE_API_KEY_2`, `YOUTUBE_API_KEY_3` (YouTube Data API v3); `YOUTUBE_LOOKBACK_DAYS` / `LOOKBACK_DAYS`.
- **Outputs:** `output/<date>/*.json` (`quota_exhausted` flag) → merger-agent (/media).
- **LLM:** none.
- **Cost:** $0 (free quota, 10K units a day per key).
- **Run by hand:** `.venv/bin/python run_all.py --only youtube`.
- **Status (22–28.12):** ~30 videos a day, no failures.
