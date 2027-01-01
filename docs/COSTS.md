# Costs

Live cost picture for the ai-news-briefing pipeline. Refresh numbers when provider dashboards change.

## TL;DR

| Run mode | Per-run | Per month (1×/day) | Per month (3×/day) |
|----------|--------:|-------------------:|-------------------:|
| **Anthropic API path** (default) | ~$1.01 | ~$30 | ~$91 |
| **Claude Max subscription path** (`MERGER_VIA_CLAUDE_CODE=1`) | ~$0.16 | ~$5 | ~$15 |
| `--merge-only` (API path) | ~$0.76 | — | — |
| `--free-only` | $0 | $0 | $0 (skips paid LLM agents → thinner content) |

The subscription path saves ~$0.85/run by routing all four LLM-using agents (merger + RSS + Tavily + Perplexity writer/translator) through `claude -p` instead of the metered API. Sonar search and Gemini-via-ADK still hit their respective APIs — those are the residual ~$0.16/run.

## Current per-run cost — Anthropic API path

Measured **2026-04-24** with `python3 run_all.py --skip xai`.

| Agent | API | Input tok | Output tok | Cost/run |
|-------|-----|----------:|-----------:|---------:|
| merger-agent | Anthropic (Sonnet 4.6) | 28,692 | 44,698 | **$0.7566** |
| rss-news-agent | Anthropic (Haiku 4.5) | 14,488 | 8,918 | $0.0473 |
| tavily-news-agent | Anthropic (Haiku 4.5) | 14,193 | 8,008 | $0.0434 |
| perplexity-news-agent | Perplexity Sonar + Anthropic direct | 5,082 | 7,285 | $0.1216 |
| adk-news-agent | Google Gemini 2.5 Flash | 158,289 | 30,669 | $0.0420 |
| **TOTAL** | | | | **$1.0109** |

Free-tier / no-LLM agents (twitter scrape, RSS feeds, Reddit Arctic Shift (when up — else Apify, ~$0.10/run), GitHub Trending, YouTube, Jina, Firecrawl, Apify): **$0** marginal cost.

## Current per-run cost — Claude Max subscription path

Same agents, but `MERGER_VIA_CLAUDE_CODE=1` routes the four Anthropic calls through `claude -p` (OAuth subscription credentials).

| Agent | What's still paid | Cost/run |
|-------|-------------------|---------:|
| merger-agent | — (Opus 5.5 via subscription) | **$0.0000** |
| rss-news-agent | — (Opus 5.5 via subscription) | $0.0000 |
| tavily-news-agent | — (Opus 5.5 via subscription; Tavily search on free keys) | $0.0000 |
| perplexity-news-agent | research step: Claude Haiku 4.5 via Perplexity web search (writer/translator on subscription) | ~$0.25–0.33 |
| adk-news-agent | Google Gemini 3.8 Flash + Search grounding | ~$0.03 |
| linkedin-agent | Apify actor (free plan, $5/month cap) | ~$0.02 — token renewed 2026-12-29, **expires 2027-12-30** |
| **TOTAL** | | **~$0.30–0.40** |

The `usage_*.json` log records `via=subscription` and `cost_usd=0.0` for these calls — that's how the email's `TOKEN USAGE` panel shows agents as `via=sub` (green) with a `~$X saved` column.

## Provider balances

The daily email checks every provider **live** via `shared/sources.py` (the source
registry): usage/limits endpoints where they exist (Tavily per key, Apify, Firecrawl,
Jina), a tiny real call where there's no balance API (Anthropic API key, Gemini), and
"balance: console only" where nothing is exposed (Perplexity, Gemini). Spend columns
(`today $X · 7d $Y`) come from our own `usage_*.json` files. The old hand-edited
`private/dashboard_mtd.json` is no longer read (it showed an April snapshot as current).

Snapshot **2026-11-06** (full audit — see `docs/PROVIDERS.md` for contribution + decisions):

| Provider | Balance / usage | Notes |
|----------|-----------------|-------|
| Anthropic API | $0.00 | By decision: subscription only, no API fallback |
| Google Gemini | ₪60 prepay added 2026-11-06; ~₪0.7/day | Tier 1; backup key = kobytest free tier |
| Perplexity | $21.96 after a $20 top-up, ~$5.6 / 30 days | #1 story source (27% sole-source) |
| Apify | $0 / $5 (12-29) | LinkedIn, account kobyal; token expires 2027-12-30 |
| Tavily | key #1 268/1,000 · #2 0/1,000 · #3 7/1,000 | free Researcher plan per key, monthly |
| Jina | both keys 402 — no-key mode on purpose | Firecrawl covers the misses |
| Firecrawl | 1,000 credits/month, key fixed 2026-11-06 | backup article reader is back |
| AWS S3 | Oct $14.29 → expected ~$2–3 after `--size-only` | 2.4M PUTs/month was the whole bill |
| xAI | ~$2.22 | parked (X backup) |

## What changed recently

- **2026-11-06** Provider audit (`docs/PROVIDERS.md`): Firecrawl key fixed, DeepL + NewsAPI deleted, Serper wired as Tavily fallback, Perplexity/Gemini low-balance alerts via `*_BALANCE_ANCHOR`, S3 sync `--size-only` (Oct's $11.92 of PUT requests → ~$1).
- **2026-09-29** Provider balances checked live by `shared/sources.py` (email no longer reads `dashboard_mtd.json`). Ingest Lambda retired. Models: Opus 5.5 (subscription), Gemini 3.8 Flash.
- **2026-04-27** Per-requirement pip install (CI + `local-cycle.sh`). The old single batched `pip install -r a -r b -r c` was atomic — if one git+https URL transiently 404'd, the whole batch rolled back, silently skipping `google-adk` / `firecrawl-py` / etc. ADK silently produced 0 items for ≥1 day before the cause was found. Splitting per-file fixes the root cause; per-cost impact zero, but per-run cost reliability went up.
- **2026-04-26** Lambda CDK redeploy passes `secondary_vendor` through; the old `local-cycle.sh` step that re-uploaded `docs/data/<date>.json` to S3 (and broke the website's `{date, stories}` shape) is now removed.
- **2026-04-24** Subscription path live: `MERGER_VIA_CLAUDE_CODE=1` routes Anthropic calls through `claude -p`. The maintainer's daily run is now zero-Anthropic-spend; CI sees a marker file and skips the redundant cron run within a 5-hour window.
- **2026-04-24** Timestamped usage files: multi-run days preserve every run's cost data separately (was: latest run overwrote earlier ones).
- **2026-04-23** Perplexity agent routing: writer + translator now use Anthropic SDK direct, not Perplexity's `/v1/responses` proxy. Per-run cost dropped from inferred ~$1.55 to **measured $0.12** (92% reduction). Sonar search itself stays on Perplexity — that's the value being paid for.
- **2026-04-23** Merger model snapshot: `claude-sonnet-4-20250514` → `claude-sonnet-4-6`. Same price tier, newer snapshot.

## Where the cost data lives in the pipeline

1. **Per-call** — Each LLM call appends one entry to a module-level `_usage_log` list:
   ```
   {step, model, api, input_tokens, output_tokens, cost_usd, via?}
   ```
   - Anthropic calls compute cost from `(input_tokens × in_price + output_tokens × out_price) / 1M`.
   - Perplexity calls pull the authoritative `usage.cost.total_cost` from the response.
   - ADK calls read `usage_metadata.prompt_token_count` / `candidates_token_count` from the event stream × Gemini per-1M rates.
   - Subscription-path calls record `via=subscription` and `cost_usd=0.0`.

2. **Per-run** — At agent shutdown, `_usage_log` is summed and written to:
   ```
   {agent}/output/{YYYY-MM-DD}/usage_{HHMMSS}.json
   ```
   Timestamped filename means re-runs don't overwrite each other.

3. **Daily / 7-day aggregation** — `send_email.py::_cost_by_provider_since()` sums across every `usage_*.json` whose directory is ≥ the requested start date. Powers the `today $X · 7d $Y` columns in the paid-API email section.

4. **Live balances** — `shared/sources.py::check_all()` probes each provider during the email step (see "Provider balances" above).

## Levers if you need cheaper

In order of size:

1. **Run via subscription** (`MERGER_VIA_CLAUDE_CODE=1`) — saves $0.85/run. Requires Claude Max account.
2. **Merger → Haiku 4.5** — saves ~$0.50/run on API path. Risk: noticeable quality drop on merge nuance. Maintainer veto'd 2026-04-21.
3. **Anthropic Batch API** — 50% off for non-time-sensitive runs. Async; fine for 1×/day, awkward for 3×/day at specific times.
4. **Cerebras Free / Groq Free for supplementary runs** — main keeps Sonnet 4.6; cheap supplementaries. Requires signup.
5. **Drop Perplexity Sonar** — $34.90/mo → $0. Risk: lose ~24% of headline contribution (measured across 15 days).

## Side-data cost additions (2026-05-10 / 11)

These are cheap but worth tracking:

- **Per-story audio** — 4 MP3s/story × ~22 stories = 88 MP3s/day via `edge-tts` (Microsoft Edge TTS, free; no API key). Adds ~2-3 min to publish_data wall-clock, $0 cost.
- **Hot Tools fetcher (`scripts/fetch_hot_tools.py`)** — 50+ HF API hits (free, no auth) + 14 Docker Hub hits (free) + 24 PyPI hits + pypistats hits (rate-limited, ~70% fill rate) + 16 npm registry hits. Hebrew descriptions via Claude Haiku (API key if present, else `claude -p`). Runs ~5-7 min wall-clock daily.
- **Podcasts fetcher (`scripts/fetch_podcasts.py`)** — 13 iTunes Search hits + 13 RSS parses. Free. ~30 sec wall-clock.
- **Search index builder (`scripts/build_search_index.py`)** — local file scan + S3 upload + CloudFront invalidation. Free for CF invalidations under 1000/month (we do 2-3/day = ~90/month).
- **QA functional probes** — Playwright launches one headless Chromium, runs 7 interaction tests, ~30-45 sec wall-clock. Free.

Total daily cost addition: **$0 on the subscription path**.

None of these are decided beyond the subscription path. See README → "Two ways to run the merger" for the active options.

## AWS S3 — site bucket `ai-news-briefing-web2` (review 2027-01-01)

Account 404197349453, profile `koby-personal` (IAM user `kobyal`; the cycle's `S3_PROFILE`).
December S3 ≈ $16: ~$12.6 Tier-1 requests (~80K PUTs/day), ~$3.3 storage. Cause: the Next.js build
ID was random per build and embedded in every page, so `[3c]` took the full-sync path daily and
re-PUT all ~79K pages; versioning kept every overwritten copy (13.8M objects / 177 GB, of which
only ~105K / 12 GB are current). Fixed by a stable build ID (`web/next.config.ts`: git tree hash of
`web/`). Expected after the fix: ~1–3K PUTs/day (~$0.5/mo).

**Watch:** the email's `S3 PUTs` row counts `upload:` lines in `logs/s3-sync-<date>.log`; >5,000 = warn
(a full re-upload). Weekly check (read-only):
`aws ce get-cost-and-usage --time-period Start=<YYYY-MM-01>,End=<YYYY-MM-DD> --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE --profile koby-personal --region us-east-1`

**Hand-resume rule:** any manual `aws s3 sync web/out …` pass — including the separate `--delete`
pass — must use `--size-only`. Without it every local file (newer mtime after a build) is re-PUT:
5 such passes on 2026-12-29 = 391K PUTs (~$2) and 391K noncurrent versions.

**Don't** move objects to Glacier IR / Standard-IA / Intelligent-Tiering: almost all are <128 KB
(IA/GIR bill 128 KB minimum; IT doesn't tier them) and transitions cost $0.01–0.02 per 1K objects.

### APPLIED 2027-01-01 — lifecycle rule (Koby approved in the CLI; permanently deletes ~13.7M old versions, ~165 GB)

Live on the bucket since 2027-01-01 ~23:40 (no previous lifecycle config). Check:
`aws s3api get-bucket-lifecycle-configuration --bucket ai-news-briefing-web2 --profile koby-personal`

Lifecycle: old (noncurrent) versions expire after 30 days (keeps a 30-day rollback), expired delete
markers removed, incomplete multipart uploads aborted after 7 days. Expirations are free.
```json
{"Rules": [{"ID": "expire-noncurrent-30d", "Status": "Enabled", "Filter": {},
  "NoncurrentVersionExpiration": {"NoncurrentDays": 30},
  "Expiration": {"ExpiredObjectDeleteMarker": true},
  "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 7}}]}
```
`aws s3api put-bucket-lifecycle-configuration --bucket ai-news-briefing-web2 --lifecycle-configuration file://lifecycle.json --profile koby-personal`
Storage after ≈ $0.3–0.5/mo (from ~$3.3–4 and growing ~1 GB/day).

### APPLIED 2027-01-01 — S3-only budget alert "S3 site bucket" (next to the account's "Course Budget" $10 total)

Check: `aws budgets describe-budgets --account-id 404197349453 --profile koby-personal`
```json
{"BudgetName": "S3 site bucket", "BudgetType": "COST", "TimeUnit": "MONTHLY",
 "BudgetLimit": {"Amount": "3", "Unit": "USD"},
 "CostFilters": {"Service": ["Amazon Simple Storage Service"]}}
```
`aws budgets create-budget --account-id 404197349453 --budget file://budget.json --notifications-with-subscribers '[{"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"kobyal@gmail.com"}]},{"Notification":{"NotificationType":"FORECASTED","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"kobyal@gmail.com"}]}]' --profile koby-personal`
