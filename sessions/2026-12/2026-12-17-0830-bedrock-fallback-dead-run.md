---
title: "12-17 run died on the Bedrock fallback (subscription weekly limit); re-ran and published"
date: 2026-12-17
projects: [ai-news-briefing]
---

## Goal
Koby: "pls fix todays publication". The 04:59 launchd run had published nothing.

## Done
- Diagnosed the run: the subscription probe got "You've hit your weekly limit · resets 10pm (Asia/Jerusalem)", so local-cycle.sh
  switched to Bedrock (sandbox-36). The AWS SSO check passed, but every Bedrock `claude -p` call failed in about 3 seconds
  (rc=1, 0 tokens, `stop_reason: stop_sequence`). That killed tavily, rss and perplexity, then the merger, and the
  cycle stopped at [2/6].
- Tried the same calls by hand (`claude -p` plain, then the exact `shared/anthropic_cc` command). Both worked, so the
  cause could not be reproduced.
- Re-ran `caffeinate -dimsu ./local-cycle.sh` from this interactive Bedrock session (06:56 → 08:40, exit 0). It used
  this session's env, model `eu.anthropic.claude-opus-5-5[1m]`.
- Published: 19 stories with 19 HE. Live `aibriefing.dev/data/2026-12-17.json` Last-Modified 06:38 GMT. Commit 8a62d246.
  Email sent.

## Verified
- Every LLM step succeeded in the log (merger 178.8s, all translators ✓). Live data file updated.
- NOT verified: the site in a browser (no screenshot). Root cause of the 04:59 Bedrock failures: unknown, because the
  log cuts the error detail to 400 chars.

## Open / next
- QA: P0=4, P1=15. All 4 P0s are `url_health.semantic_url_mismatch`: a secondary source that doesn't cover the headline
  (Wiz on Gemini Titanium, dev.to on ChatGPT/Codex limits, TechCrunch Muse on the India Muse launch, GuruFocus Copilot
  80M on the MSFT/Azure story). Asked Koby whether to strip or replace them. No answer yet.
- If the subscription is still over its limit at 05:30 on 12-18, the run goes to Bedrock again and may fail the same way.
  Next time, capture the full `result` event and stderr.
- Still broken: LinkedIn Apify key returns 401. Reddit Arctic Shift returns 422 on every subreddit.

## Commits
- 8a62d246 briefing: 2026-12-17 local subscription run (by the cycle)
- this wrap-up commit
