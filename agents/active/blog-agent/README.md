# blog-agent

blog.aibriefing.dev posts: discover → research → write (HE + EN) → media → publish.

- **Schedule:** step [3b/6] of `local-cycle.sh`, daily (non-blocking; `BLOG_TIME_BUDGET_S`, default 900s, under `caffeinate`; log `logs/blog-<date>.log`), 04:45 / 07:30 / 10:00 / 13:00, no Saturday run. The pipeline docstring still says "weekly, standalone"; that is outdated.
- **Inputs:** `TAVILY_API_KEY` (research), `series.json`, `house_positions.md`, state in `state/`.
- **Outputs:** MDX in `blog/src/content`, media in `blog/public/posts` (committed by the cycle); run artifacts in `output/`.
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription).
- **Cost:** $0 on the subscription + Tavily free credits.
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python agents/active/blog-agent/run.py [--publish] [--draft] [--kind …] [--seed …] [--term …] [--video …] [--brief …] [--hook …] [--reuse …]`.
- **Status (22–28.12):** 2 posts in the week, failed 6 of 8 days, ~1h runtime. On 12-29 a run hung 52 min on dead sockets, past its budget.
