# library-agent

One reviewed long-form talk per run into /library ("talks"): discover+rank → prep (fetch / ASR / slides) → write → render (DOCX+PDF) → index → publish.

- **Schedule:** step [3b/6] of `local-cycle.sh` (non-blocking; `LIBRARY_TIME_BUDGET_S`, default 1500s; log `logs/library-<date>.log`), 04:45 / 07:30 / 10:00 / 13:00, no Saturday run. Stages are idempotent, so a run cut short resumes.
- **Inputs:** YouTube talks (`YT_CLIENT`), the recording-to-review skill (`R2R_HOME`); state in `state/`, sessions in `collections/talks/sessions/<yt-ID>/`.
- **Outputs:** `collections/talks/…` + `state/` (committed by the cycle); assets to S3 under `library-assets/` (never `library/`); the manifest via `scripts/build_library_manifest.py`.
- **LLM:** `claude -p` via `shared/anthropic_cc` (subscription; ranking on low effort, the writer on high).
- **Cost:** $0 on the subscription.
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python agents/active/library-agent/run.py [--url <youtube-url>] [--lang he|en] [--max N] [--dry-run] [--no-publish]`.
- **Status (22–28.12):** 2 talks in 7 days; failed 22–26.12 ("too thin").
