---
title: "/library item pages fell back to the homepage: 16 backfilled + ~25 new re:Invent pages deployed, ai-roundup cover refreshed"
date: 2026-12-12
projects: [ai-news-briefing]
---

## Goal
Johnny (Koby's coordinator) relayed: /library/reinvent26-port-dark-factory "not working" (homepage
fallback). Work with Sandra to fix it, then check every library item.

## Done
- Diagnosed: 16 reinvent26-* items were filed after the last frontend build (12-11 09:00) → no
  static `/library/<slug>/` page → CloudFront SPA fallback. Cards + PDFs were fine. qodo was already live
  (Koby likely saw a cache). Saturday = no cycle, so nothing would have rebuilt them.
- Deployed the 16 on Koby's typed "go" (build → `_next` --size-only → only `library/<slug>` → invalidate).
- Koby: "its ok, sandra - listen to her" → standing approval; deployed each slug Sandra pinged
  (~25 more re:Invent breakouts/sponsored talks, 12-12 → 12-13), each verified by live `<title>` + CSS 200.
- 12-13 ~03:15: disk full (124 MB) → build ENOSPC. Johnny cleaned (28 GB free) with Koby's OK; that
  cleanup removed Playwright `chromium_headless_shell-1243` (venv QA probe) → reinstalled; Johnny restored
  other installs' browsers.
- Southwest item (05:10) was picked up by the 12-13 cycle's full build (cycle started 04:45, not 06:00).
- ai-roundup: rebuilt page twice for Sandra's v5 PDFs/blurb; re-rendered its stale v1 cover from the live HE
  PDF with `publish_library._render_cover` and replaced it on S3 (+ invalidation).
- Queue-end check (12-13 09:05): all 200 library.json items have a live page with their own title.

## Verified
- Every deploy: S3 `index.html` present, live `<title>` is the item's, page CSS 200 text/css.
- Full 200/200 title sweep. Cover on CDN byte-identical to the new render.
- NOT verified: visual screenshots of the new pages (title/CSS checks only); browsers that cached the
  old ai-roundup cover (immutable, 1y) still show v1 until a hard refresh.

## Open / next
- Proposed, awaiting Koby: version covers (`?v=` from PDF mtime) + re-render cover when the PDF changes
  (build_library_manifest + publish_library) — otherwise in-place PDF updates leave stale covers.
- Ergo talk price conflict (cached input $0.03 slide vs $0.10 footnote) — Koby to decide; Sandra left roundup as is.
- Sandra's queue on hold until Koby decides on "tier 2".
- Disk ~13 GB free and falling; 98 GB Photos library in Trash awaits Koby.
- Shell gotchas hit (in memory): zsh doesn't word-split `$VAR` (use arrays); don't leave cwd in web/out
  (build recreates it → aws getcwd ENOENT); no `cd && write` chains.

## Commits
- Docs only (this file + sessions/next-session.txt). library.json changes were committed by the daily cycles.
