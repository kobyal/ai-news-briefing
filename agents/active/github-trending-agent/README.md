# github-trending-agent

Trending AI repos from the GitHub API, each with a short explainer.

- **Schedule:** `run_all.py` source agent, step [1/6] of `local-cycle.sh` (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** `GITHUB_TOKEN`, `LOOKBACK_DAYS`; explainer cache in `cache/explainers.json`.
- **Outputs:** `output/<date>/*.json` → merger-agent (the repos section).
- **LLM:** explainers via `claude -p` (`shared/anthropic_cc`, subscription); cached per repo.
- **Cost:** $0 (GitHub API free).
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python run_all.py --only github`.
- **Status (22–28.12):** ~20 repos a day, no failures.
