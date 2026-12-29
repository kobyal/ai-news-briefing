# editorial-agent

Writes the /main/ (מערכת) editorial: the day's theme, 3 thematic lenses and editor picks, selecting only from the site's own data by catalog ID.

- **Schedule:** step [3d/6] of `local-cycle.sh`, after publish_data (04:45 / 07:30 / 10:00 / 13:00, no Saturday run).
- **Inputs:** `docs/data/*` (stories, community, videos, tools). The LLM picks IDs and never invents names or URLs; invalid IDs are dropped.
- **Outputs:** `docs/data/editorial.json` (uploaded with the atomic data publish in [3c]); run artifacts in `output/<date>/`, parse failures in `output/_failures/`.
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription, Opus).
- **Cost:** $0 on the subscription.
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python agents/active/editorial-agent/run.py --date YYYY-MM-DD`.
- **Status (22–28.12):** 7 of 7 OK. Note: `retranslate.py` resolves `docs/` against the wrong parent (docs/REPO_MAP.md).
