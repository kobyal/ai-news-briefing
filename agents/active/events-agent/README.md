# events-agent

Upcoming AI / cloud / developer events in central Israel for /events.

- **Schedule:** step [3b/6] of `local-cycle.sh` (non-blocking; log `logs/events-<date>.log`), 04:45 / 07:30 / 10:00 / 13:00, no Saturday run.
- **Inputs:** Meetup groups (each group's events page `__NEXT_DATA__`), Eventbrite, Luma, the AWS events directory, vendor pages (AWS Loft TLV, AWS IL user group, Microsoft Reactor, GDG, Google Cloud OnAir, Nvidia), plus one Perplexity web search (`shared/perplexity`). Every source is best-effort; a non-200 logs `✗ HTTP <code> <url>`.
- **Outputs:** `docs/data/events.json` (next ~60 days, merged with the previous file); verdict cache in `cache/` (committed by the cycle).
- **LLM:** one batched `claude -p` call (classify + translate NEW events only, cached by id).
- **Cost:** one Perplexity call per run; the Claude part is $0 on the subscription.
- **Run by hand:** `.venv/bin/python agents/active/events-agent/run.py [--dry-run | --publish]`.
- **Status (22–28.12):** 37–40 events a day, OK all week. Meetup groups back on 12-29 (105 events from 50 groups in the test).
