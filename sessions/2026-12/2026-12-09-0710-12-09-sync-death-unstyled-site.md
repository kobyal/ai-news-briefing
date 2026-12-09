---
title: "12-09 run died in [3c] S3 sync; site went unstyled; manual recovery + resume"
date: 2026-12-09
projects: [ai-news-briefing]
---

## Goal
Koby: today's (Wed 12-09) publication didn't come out and the site looked broken (unstyled).

## Done
- Diagnosed: launchd run died ~06:55 inside the [3c] full `aws s3 sync web/out --delete` (launchd exit 1,
  no ERROR in the log: the ERROR echo goes to stderr, which isn't tee'd). Same failure as 2026-11-25.
- Unstyled site: the full sync's `--delete` removed the old `_next` CSS (`175b27abzx~6l.css`) while
  CloudFront still served the 12-08 HTML pointing at it. The CSS URL returned the SPA HTML fallback → no styles.
- Fix (live ~06:47): removed today's 11 S3 delete markers under `_next/` (bucket is versioned) +
  invalidated `/_next/static/*` (a `~` in a path made the per-file invalidation fail).
- Resume (scratchpad script, ~6 min): sync WITHOUT --delete (stderr → `logs/s3-sync-stderr-2026-12-09.log`)
  → cp 4 data JSONs → `/*` invalidate → separate `--delete --exclude "_next/*"` pass → IndexNow → commit/push
  → QA → email.
- Commit `89190217` (briefing: 2026-12-09 local subscription run). Email sent (SMTP dropped → Gmail API fallback).

## Verified
- Headless screenshot: homepage shows "Wednesday, December 9, 2026", 19 stories, fully styled.
- All CSS/JS referenced by the live homepage return 200 with the right content types.
- Root cause of the original sync failure: NOT found. The resume sync's stderr was clean (only crt warnings),
  so it looks transient.

## Open / next
- Proposed (awaiting Koby's OK): change local-cycle.sh [3c] to the order used today (upload with no
  delete → data publish → invalidate → delete pass) and write sync stderr to a log file.
- QA: 3 P0 (agent_silent_failure, semantic_url_mismatch, card_photo_too_small_or_broken), not triaged.
- twitter agent: no output today. LinkedIn: stale fallback (Apify 401, new key needed). library-agent failed
  mid yt-red-hat-agentic-ai-sdlc (its untracked session dir is left in place).

## Commits
- 89190217 briefing: 2026-12-09 local subscription run (made by the manual resume)
