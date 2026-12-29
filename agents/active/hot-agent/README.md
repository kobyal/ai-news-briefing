# hot-agent

Builds `data/hot/<date>.json`, the "what's hot" topics for the /pulse/ (דופק) tab, from the AI WhatsApp groups plus the latest X / LinkedIn / RSS outputs.

- **Schedule:** step [0/6] of `local-cycle.sh`, before `run_all.py`, because the merger reads the file. Non-blocking: on failure there is no hot block that day. Skips if today's output already exists.
- **Inputs (read-only):** both `wa.db` files (read from sqlite backup copies), only the chats under `categories.ai.chats` of `writing-playbook/network/state/wa_digest_categories_real.json` (fail-closed; bank group and `from_me` excluded), last 36h; the newest twitter / linkedin / rss outputs; yesterday's hot file.
- **Outputs:** `output/<date>/hot.json` (+ `raw_model.json`, `usage.json`); copied to `data/hot/<date>.json` only if absent (or `--force`) → `shared/hot_topics` → merger + `publish_data` (`hot` in docs/data/<date>.json). `data/hot/` is gitignored.
- **Checks (code, not the model):** `sources` counts and rank come from the cited input ids. Links must come from those cited items, https only, no shorteners / invites / Drive / personal LinkedIn, no X accounts outside the twitter-agent's `TRACKED_HANDLES`, and at least one link's host+path must name the title's product. A topic is dropped if it quotes a message, or contains a sender name, a group name or a phone number. Fewer than 3 topics left means no file.
- **LLM:** one `claude -p` call via `shared/anthropic_cc` (subscription), ~30s.
- **Cost:** $0 on the subscription.
- **Run by hand:** `MERGER_VIA_CLAUDE_CODE=1 .venv/bin/python agents/active/hot-agent/run.py [--date YYYY-MM-DD] [--dry-run] [--force]`.
- **Status:** new 2026-12-29; first real cycle run 12-30 04:45. cicero's nightly file stays as the fallback until 2 clean days.
