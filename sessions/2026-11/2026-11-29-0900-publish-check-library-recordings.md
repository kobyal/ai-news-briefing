---
title: "11-29 publish check; Sandra → /library contract; 'Koby's recordings' filter + New badge"
date: 2026-11-29
projects: [ai-news-briefing, library]
---

## Goal
Morning publish check, then (via the recording-to-review session) agree how Koby's own
talk reviews reach /library and make them findable there.

## Done
- **11-29 publish: OK.** Run 04:45→06:11, 15 stories / 15 HE / 8 TL;DR, live
  (`archive.json` Last-Modified 06:08 local), email sent via the gws fallback (SMTP disconnected).
- **11-28 never published:** run started 04:48 on battery, the Mac slept in step [1/6],
  resumed ~19:18, the log ends at 19:21 inside [3/6]. No `docs/data/2026-11-28.json`, no email.
- **Sandra contract** (with recording-to-review-4e): Sandra writes
  `agents/active/library-agent/collections/talks/sessions/rv-<slug>/` (content.json + out/*.pdf)
  plus an index.json entry, then runs build_library_manifest + publish_library. She never
  deploys or commits here and stays out of 04:30–06:30. Koby chose auto-publish. 9 talks were
  filed today (TALK-089..097), PDFs on S3. Copy of the contract:
  `~/vscode/projects/recording-to-review/talks/LIBRARY.md`.
- **/library "Koby's recordings":** the manifest sets `origin:"recording"` for `rv-` slugs.
  The page gets a Source filter row (`🎙 Koby's recordings · 13`), a card badge, and a green
  "New" badge (`added` within 7 days).

## Verified
- Typecheck clean. A headless Playwright screenshot against `next dev` confirmed the filter
  (13 of 95), the badges and the counts. Covers were blank locally because the assets are on S3 only.
- NOT verified on the live site: it ships with the 11-30 cycle build.

## Open / next
- QA P0s for 11-29: two stories whose only source is a hub page (llama.cpp v1.0 → last30days.ai,
  HF GGUF malware → ai-today.com hub). Not fixed; Koby hasn't decided.
- Nov 28 sleep: caffeinate didn't keep the Mac awake on battery. Needs investigation;
  11-28 is left as a gap unless Koby wants a backfill.
- Sandra's `added` = talk date, not filing date → the New badge and newest-first sort undercount
  new filings. The choice is with Koby/Sandra.
- 11-30 morning: confirm /library shows the Source row live.

## Commits
- library: "Koby's recordings" filter + New badge (this wrap-up)
