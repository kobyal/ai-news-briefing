---
title: "/library: re:Invent KEY002 + KEY003 page deploys, week pre-approval, Cicero briefing"
date: 2026-12-02
projects: [library]
---

## Goal
Continue the re:Invent 2026 /library work with Sandra: deploy the pages for the new talks,
and get Koby's answer on pre-approving this week's deploys.

## Done
- Koby typed "go" for KEY002 in this session and **pre-approved new aws-reinvent-2026 page deploys
  for the rest of re:Invent week** (saved to memory: project_sandra_library_handoff).
- KEY002 `reinvent26-ceo-keynote`: single-page deploy (build → sync `_next` --size-only →
  sync only `library/<slug>/` → invalidate `/library/<slug>/*`). Committed library.json `ba91e6a4`.
- KEY003 `reinvent26-data-ai-keynote` (Sandra's request, covered by the pre-approval): same
  recipe, `ce55deb0`. Told Sandra (recording-to-review session) after each deploy.
- Sandra's ai-roundup re-render (new `?v=` links, larger PDFs) went in with the 2026-12-04 daily commit.
- Answered two read-only requests from Cicero (Koby's LinkedIn/Medium writing session):
  (1) the re:Invent entries, stats and best link; (2) community reaction 29.11–3.12 from
  docs/data (Ergo dominated: HN ~1.8K pts, r/LocalLLaMA 1.1K, "open-ish" license, measured
  ~258 tok/s vs 400+ claimed; Greenlight "useful but can't prove the spec").
- 2026-12-04 status check: daily briefing published 06:32 (19 stories). The run started 04:45,
  not 05:30.

## Verified
- Both pages: live `<title>` correct after the invalidation; headless screenshot shows the
  title, speakers, EN+HE PDF buttons and the talk link, with no page errors.
- NOT verified: the PDF iframe (headless Chromium has no PDF viewer); whether the
  `/library/#c-aws-reinvent-2026` anchor scrolls there on load.

## Open / next
- Technical Innovations keynote: not filed by Sandra yet. Deploy its page when she sends the
  slug (pre-approved this week only).
- Page count on bilingual items shows the HE count even in EN (KEY003: 77 shown, EN is 80).
  Fix = a per-language page count in build_library_manifest. Not requested yet.
- No session named `johnny` was running, so Johnny wasn't told about KEY002/KEY003.

## Commits
- ba91e6a4 library: re:Invent 2026 KEY002 CEO keynote (Sandra) + page deploy
- ce55deb0 library: re:Invent 2026 KEY003 Data & AI keynote (Sandra) + page deploy
