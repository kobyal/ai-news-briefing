---
title: "/library: AWS re:Invent 2026 collection (bilingual, pinned roundup) + collapsible layout"
date: 2026-12-02
projects: [library]
---

## Goal
Sandra (recording-to-review) asked, for Koby, for a /library section for AWS re:Invent 2026
like the Summit collection: HE + EN per session, a pinned "every AI announcement" roundup, and
a less messy /library with collapsible collections and groups. Koby confirmed in this session.

## Done
- `scripts/build_library_manifest.py`: new `aws-reinvent-2026` collection (root
  `~/vscode/projects/aws-reinvent-2026/04-reviews`, first in page order). `bilingual: True` picks
  `out/*_HE.pdf` / `*_EN.pdf` (+ docx). Items get `pdf_en`/`docx_en` (`<slug>_en.pdf` on S3).
  `pinned: ["ai-roundup"]`: sorted first, and its URLs carry `?v=<mtime>` because it's
  re-rendered in place (assets are cached immutable). `source_files()` is shared with
  `publish_library.py`, which strips `?v=` for the S3 key. The English blurb falls back to
  `content_en.json`. A `speakers` list in an index entry is joined to a string (a list
  crashed the page's search filter, caught on Sandra's first entry).
- `web/src/components/ui/Collapsible.tsx` (new, shared). /library: each collection is
  collapsible (first open), with jump chips at the top; empty collections are hidden.
  Collections with >12 results split into collapsible topic/track groups (first open,
  expand/collapse all; any filter opens all). Pinned overview card. HE/EN PDF buttons on
  bilingual cards. The doc page follows the site language for the viewer and downloads.
- Deployed (Koby's "go" in this session): manifest + publish (6 files), full frontend
  deploy (build → RSC-trim → sync `_next` → sync `--delete` with data/audio/img/library-assets
  excluded → invalidate `/*`).

## Verified
- The existing talks and Summit manifest output is byte-identical to before.
- Local dev screenshots: desktop, mobile and HE (RTL); fixed a bidi bug where the count ran
  into a Latin title. tsc + eslint clean.
- Live: /library, /library/reinvent26-dev-keynote/ and /library/ai-roundup/ return 200 with
  correct content, no page errors (headless); PDFs, covers, a Summit PDF and archive.json
  still return 200 after the `--delete` sync.
- NOT verified: the PDF iframe rendering (headless Chromium has no PDF viewer).

## Open / next
- **KEY002 `reinvent26-ceo-keynote` is published by Sandra (card live) but its page
  is NOT deployed**: /library/reinvent26-ceo-keynote/ falls back to the homepage. Built locally
  (`web/out` has it). Waiting on Koby's "go" in this session. Johnny relayed a go at 17:10,
  but it wasn't accepted as approval (it came from another session). The next daily cycle's
  frontend build will also fix it.
- Koby hasn't answered whether later page deploys this week (KEY003 Data & AI, Technical
  Innovations) are pre-approved.
- `docs/data/library.json` is modified locally (Sandra's KEY002 rebuild) and left uncommitted.
- Lighter option for single-slug deploys: the page-only recipe in
  sessions/2026-12/2026-12-01-1330-sandra-talk-098-page.md.

## Commits
- 1afbdcb3 library: AWS re:Invent 2026 collection + collapsible /library
- 0586d095 library: re:Invent 2026 — ai-roundup + KEY001 developer keynote (Sandra handoff)
