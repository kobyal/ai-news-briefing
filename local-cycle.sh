#!/usr/bin/env bash
# local-cycle.sh — full local subscription pipeline + publish + email + ingest.
#
# Usage:
#   ./local-cycle.sh             # full cycle
#   ./local-cycle.sh --no-ingest # skip the AWS lambda step (if SSO expired)
#   ./local-cycle.sh --no-push   # local-only, no commit/push, no ingest
#
# Gitignored on purpose — personal runner, not part of the repo's contract.
# The mechanics (env flag, marker, CI skip-window) are documented in
# memory/project_local_subscription_pipeline.md.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# ── Keep the Mac awake for the whole run ─────────────────────────────────────
# ROOT CAUSE of the 2026-06-25 "super slow" run (06:07→08:58, ~2h51m): the Mac
# was on battery, sleep timer = 120s, so 43s after the 06:07 cron launch it went
# "Sleep Service Back to Sleep" and stayed asleep until ~08:00. The network-bound
# source agents (tavily/github/rss) hung on their open sockets the entire time —
# tavily logged 2 LLM calls (~1min of work) but its process spanned 1h46m. Proof
# it's not the code: tavily standalone = 172s; 8 concurrent claude -p calls = 6s;
# pmset log shows the sleep. Lid open ≠ awake — on battery macOS idle-sleeps anyway.
# Fix: re-exec under caffeinate so no idle/system/disk sleep can happen mid-run.
# (-i works on battery; -s is AC-only/no-op on battery; -d/-m/-u for good measure.)
if [ -z "${_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  export _CAFFEINATED=1
  exec caffeinate -dimsu "$ROOT/local-cycle.sh" "$@"
fi

# Pin Python — `pip` and `python3` resolve to DIFFERENT interpreters on this
# Homebrew install (today: pip→3.11, python3→3.14). pip installs land in 3.11
# site-packages; run_all.py runs under 3.14 and ModuleNotFoundError-s on
# google.adk every day (ADK silent failure 2026-05-04 → 05-06). Pinning every
# step to the same interpreter — and using `$PYTHON_BIN -m pip` instead of bare
# `pip` — keeps install + run on the same Python.
# Prefer the repo's Python 3.14 venv (.venv — all per-agent deps, 2026-09-28;
# a venv also sidesteps Homebrew's PEP 668 block on system pip installs).
# Rebuild: python3.14 -m venv .venv && rm "$DEPS_MARKER" (step [deps] reinstalls).
if [ -x "$ROOT/.venv/bin/python" ]; then
  PYTHON_BIN="$ROOT/.venv/bin/python"
elif command -v python3.11 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3.11)"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "ERROR: no python3 in PATH" >&2; exit 1
fi
echo "Python: $PYTHON_BIN ($($PYTHON_BIN --version 2>&1))"

DATE=$(date +%Y-%m-%d)
DO_PUSH=1
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --no-push)   DO_PUSH=0 ;;
    --no-ingest) ;;  # no-op since the ingest step was retired (2026-09-29)
    --force)     FORCE=1 ;;
    *) echo "unknown flag: $arg" >&2; exit 2 ;;
  esac
done

# ── Run logging — capture EVERYTHING with per-line wall-clock timestamps ──────
# 2026-06-25: a source phase ran ~2h with zero visibility into what was waiting
# (tavily made 2 LLM calls / ~1min of generation but its process took 1h46m —
# stalled `claude -p` calls burning the 1800s timeout + retry backoffs, invisible
# because nothing was logged). Prefixing every line with HH:MM:SS makes the gaps
# self-evident: a 40-min jump between two lines = that's where the time went.
# Command substitutions ($(...)) are unaffected — they capture their own stdout,
# so the existing _ARCHIVE_UPDATED / _YT_VIDEOS parsing keeps working.
mkdir -p "$ROOT/logs"
RUN_LOG="$ROOT/logs/local-cycle-${DATE}.log"
exec > >(perl -MPOSIX -pe 'BEGIN{$|=1} $_=strftime("%H:%M:%S ",localtime).$_' | tee -a "$RUN_LOG") 2>&1
echo "▶ RUN START $(date '+%Y-%m-%d %H:%M:%S')  args:[$*]  log:$RUN_LOG"

# ── Saturday off ──────────────────────────────────────────────────────────
# No Shabbat edition. The lid is closed on Saturday, so a Saturday run hung
# mid-way and finished late (2026-12-26: 04:48 → 23:22). One still alive at
# Sunday's slot blocks Sunday entirely: launchd never starts a second copy.
if [ "$FORCE" -ne 1 ] && [ "$(date +%u)" = "6" ]; then
  echo " ⏸  Saturday — no edition (pass --force to run anyway)"
  exit 0
fi

# ── Today-already-done guard ──────────────────────────────────────────────
# Goal: 1 run per day, 1 email per day. The launchd job at 06:00 sends
# email #1; any manual `./local-cycle.sh` after that would re-merge and
# send email #2 (~6 min of Opus 4.7 wasted + duplicate inbox entry).
# Bypass with --force when you genuinely need to re-merge today (e.g.
# user added late stories, fixing a botched run).
# Established 2026-05-11 after a duplicate-email day.
EMAIL_STATUS="$ROOT/private/email_status.json"
if [ "$FORCE" -ne 1 ] && [ -f "$EMAIL_STATUS" ]; then
  ALREADY_SENT=$("$PYTHON_BIN" - <<EOF 2>/dev/null
import json, datetime
try:
    d = json.load(open("$EMAIL_STATUS"))
    sent = d.get("sent_at") or ""
    # Compare the edition that was emailed ("December 27, 2026"), not sent_at's
    # UTC date: a late run of yesterday's edition sent after 02:00 local has a
    # UTC date of today and used to skip today's run (2026-12-27).
    edition = datetime.datetime.strptime(d.get("date", ""), "%B %d, %Y").date()
    if edition == datetime.date.today():
        print(sent)
except Exception:
    pass
EOF
)
  if [ -n "$ALREADY_SENT" ]; then
    RECIP=$("$PYTHON_BIN" -c "import json; print(json.load(open('$EMAIL_STATUS')).get('recipient',''))" 2>/dev/null || echo "?")
    SUBJ=$("$PYTHON_BIN" -c "import json; print(json.load(open('$EMAIL_STATUS')).get('subject',''))" 2>/dev/null || echo "?")
    echo "================================================================"
    echo " ⏸  Skipping cycle — today's email already sent at $ALREADY_SENT"
    echo "    Recipient: $RECIP"
    echo "    Subject:   $SUBJ"
    echo ""
    echo " Pass --force to re-run anyway (will send a duplicate email)."
    echo "================================================================"
    exit 0
  fi
fi

# ── Branch guard — always run on main ────────────────────────────────────
# Root cause of 2026-05-18 incident: launchd fired while working branch was
# feature/editorial-home; today's data committed there instead of main;
# GitHub Pages / S3 never received Monday's briefing.
# Fix: if the current checkout is not main, auto-switch before doing anything
# that touches docs/ or git. This is safe because local-cycle.sh is gitignored
# and only touches data files — no in-progress feature code at risk.
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
if [ "$CURRENT_BRANCH" != "main" ]; then
  echo "================================================================"
  echo " ⚠  Working branch is '$CURRENT_BRANCH', not 'main'."
  echo "    Switching to main so today's data lands on the right branch."
  echo "================================================================"
  git stash push --include-untracked --message "auto-stash by local-cycle.sh (was on $CURRENT_BRANCH)" 2>/dev/null || true
  git checkout main
  echo " ✓ On main. Stashed $CURRENT_BRANCH changes (git stash pop to restore)."
fi

# ── Load env (private/.env has all provider keys, including DEEPL + Gmail) ──
set -a
[ -f "$ROOT/private/.env" ] && source "$ROOT/private/.env"
set +a


# Force subscription path for TEXT calls — but vision (image_fallback.py)
# needs the API key because Anthropic subscription doesn't accept image
# input. Stash a separate var BEFORE unsetting, so image_fallback's
# is_logo_or_generic can still use it. Without this, today's run shipped
# 7 logo-only og_images because the vision-judge silently no-op'd.
[ -n "${ANTHROPIC_API_KEY:-}" ] && export IMAGE_VISION_API_KEY="$ANTHROPIC_API_KEY"
unset ANTHROPIC_API_KEY
export MERGER_VIA_CLAUDE_CODE=1

# Subscription → Bedrock fallback (2026-12-15: subscription lapsed, launchd's
# bare `claude -p` returned "Not logged in" → whole run would have died).
# Probe the subscription with a 1-line call; if it doesn't answer OK, switch
# every `claude -p` in this run to Bedrock (sandbox-36, eu-west-1). Skipped
# when already in Bedrock mode (manual run from a claude-bedrock session).
# Plain Bedrock, no Mantle/[1m]: shared/anthropic_cc strips CLAUDE_CODE_USE_MANTLE.
if [ "${CLAUDE_CODE_USE_BEDROCK:-0}" != "1" ]; then
  _SUB_PROBE=$(env -u CLAUDECODE perl -e 'alarm 120; exec @ARGV' claude -p --strict-mcp-config "reply with just OK" </dev/null 2>&1 || true)
  if grep -q '^OK' <<<"$_SUB_PROBE"; then
    echo "Claude: subscription OK"
  else
    echo "⚠ Claude subscription unavailable (${_SUB_PROBE%%$'\n'*}) → falling back to Bedrock"
    export CLAUDE_CODE_USE_BEDROCK=1
    export AWS_PROFILE="${CLAUDE_BEDROCK_PROFILE:-aws-sandbox-personal-36}"
    export AWS_REGION="${CLAUDE_BEDROCK_REGION:-eu-west-1}"
    export ANTHROPIC_MODEL="eu.anthropic.claude-opus-5-5"
    export ANTHROPIC_DEFAULT_OPUS_MODEL="eu.anthropic.claude-opus-5-5"
    export ANTHROPIC_DEFAULT_SONNET_MODEL="eu.anthropic.claude-sonnet-5-5"
    export ANTHROPIC_DEFAULT_HAIKU_MODEL="eu.anthropic.claude-haiku-5-5"
    aws sts get-caller-identity --profile "$AWS_PROFILE" >/dev/null 2>&1 \
      || echo "✗ AWS SSO for $AWS_PROFILE expired — Bedrock calls will fail (run: aws sso login --profile $AWS_PROFILE)"
  fi
fi

# Bedrock mode: `claude -p` rejects short model names ("claude-opus-4-8" → 400
# "model identifier is invalid"). Detect and pass the full Bedrock ID instead.
# Without this, merger fails (rc=1, empty stderr) and QA's 20+ LLM judges all
# fall back to API — see 2026-05-14 17:00 re-run incident.
if [ "${CLAUDE_CODE_USE_BEDROCK:-0}" = "1" ]; then
  export MERGER_CC_MODEL="${ANTHROPIC_DEFAULT_OPUS_MODEL:-eu.anthropic.claude-opus-5-5}"
fi

# Suppress per-agent `open <output_json>` popups in pipeline runs (each
# agent's run.py auto-opens its result on macOS for standalone debugging,
# which floods the desktop with JSON viewers when run via the pipeline).
export AI_NEWS_NO_OPEN=1

echo "================================================================"
echo " Local cycle · $DATE"
echo " ANTHROPIC_API_KEY: <UNSET>   MERGER_VIA_CLAUDE_CODE: 1"
echo " push=$DO_PUSH"
# ── POWER / WAKE STATE ────────────────────────────────────────────────────────
# 2026-09-10 took 3h29m instead of ~30min. Root cause was NOT the code: the
# 05:30 launchd slot fired inside a Power-Nap **DarkWake** (a coincidental
# com.apple.searchd.heartbeat maintenance wake landed at 05:30:10), and the
# machine never reached FullWake until a keypress at 07:18. `caffeinate -i`
# blocks *idle* sleep but CANNOT block the DarkWake→sleep transition, so the
# system kept napping and every network-bound agent hung on its sockets — one
# Tavily call spanned 4785s against a ~150s norm.
#
# Same mechanism explains the 2026-09-08 MISSED run: no maintenance wake
# coincided with 05:30 that day, so launchd never fired at all.
#
# The real fix lives outside this repo and needs sudo — a scheduled wake is a
# true FullWake, unlike DarkWake:
#     sudo pmset repeat wake MTWRFSU 04:40:00     # verify: pmset -g sched
#
# These lines exist so the NEXT slow run is diagnosable from the log alone
# instead of by digging through `pmset -g log`.
_PWR="$(pmset -g ps 2>/dev/null | sed -n '1{s/^Now drawing from //; s/['"'"'"]//g; p;}' || true)"  # no head -1: a SIGPIPE on this pipe (exit 141 under pipefail) killed the 2026-11-06 run before step 1
_SCHED_WAKE="$(pmset -g sched 2>/dev/null | grep -ci 'repeat' || true)"
_LAST_WAKE="$(pmset -g log 2>/dev/null | grep -E '\sWake\s+(DarkWake to FullWake|from)' | tail -1 | cut -c1-19)"
echo " power=${_PWR:-unknown}  repeat-wake-configured=${_SCHED_WAKE:-0}  last-full-wake=${_LAST_WAKE:-unknown}"
if [ "${_PWR}" != "AC Power" ]; then
  echo " ⚠ ON BATTERY — caffeinate -s is AC-only and cannot hold a DarkWake awake."
  echo " ⚠ Expect stalls. Plug in, or run: sudo pmset repeat wake MTWRFSU 04:40:00"
fi
echo "================================================================"

echo
# Cache marker — skip pip install entirely if we already ran it today AND no
# requirements.txt has been modified since. Even quiet pip checks PyPI metadata
# for every spec, so 6 agents × ~100s = ~10 min of dead time on every run when
# nothing has actually changed. The marker is in $TMPDIR so it auto-clears
# across reboots and the first run of each day still does a real install.
DEPS_MARKER="${TMPDIR:-/tmp}/ai-briefing-deps-${DATE}.done"
deps_stale=0
if [ -f "$DEPS_MARKER" ]; then
  for req in agents/active/adk-news-agent/requirements.txt agents/active/perplexity-news-agent/requirements.txt \
             agents/active/tavily-news-agent/requirements.txt agents/active/merger-agent/requirements.txt \
             agents/active/rss-news-agent/requirements.txt agents/active/twitter-agent/requirements.txt \
             agents/active/linkedin-agent/requirements.txt \
             agents/active/events-agent/requirements.txt agents/active/library-agent/requirements.txt; do
    [ -f "$req" ] && [ "$req" -nt "$DEPS_MARKER" ] && { deps_stale=1; break; }
  done
fi

if [ -f "$DEPS_MARKER" ] && [ "$deps_stale" -eq 0 ]; then
  echo "[deps] Per-agent deps already installed today — skipping (marker: $DEPS_MARKER)"
  echo "      Force re-install: rm '$DEPS_MARKER'"
else
  echo "[deps] Ensuring per-agent deps are installed (mirrors CI)..."
  # Without this, missing tavily-python / exa-py / etc silently fall back to
  # empty results and the agents look "broken" when actually their package
  # just wasn't in the local Python. CI installs these in daily_briefing.yml;
  # local-cycle had no equivalent step until 2026-04-26.
  #
  # Per-requirement loop (NOT a single batched pip call) — pip installs are
  # atomic per invocation, so one failed dep (e.g. twitter-agent's git+https
  # x-client-transaction going temporarily unreachable) used to roll back the
  # entire batch and silently skip google-adk, firecrawl-py, etc.
  # Splitting per-file isolates failures: one agent can fail to install
  # without taking down the others. The 2026-04-27 ADK silent failure was
  # caused by the old batched form.
  for req in agents/active/adk-news-agent agents/active/perplexity-news-agent agents/active/tavily-news-agent \
             agents/active/merger-agent agents/active/rss-news-agent agents/active/twitter-agent agents/active/linkedin-agent \
             agents/active/events-agent agents/active/library-agent; do
    # Filter known-harmless 'x-client-transaction' upstream-unreachable error
    # (twitter-agent's git+https dep). Memory: package is already installed
    # locally; the per-requirement loop ensures one failed dep doesn't take
    # down the others. See commit decb2ff.
    "$PYTHON_BIN" -m pip install --quiet --disable-pip-version-check -r "${req}/requirements.txt" 2>&1 \
      | { grep -v 'x-client-transaction' || true; } \
      | tail -3 || \
      echo "  ⚠ ${req} requirements failed (continuing — package may already be installed)"
  done
  "$PYTHON_BIN" -m pip install --quiet --disable-pip-version-check firecrawl-py exa-py newsapi-python duckduckgo-search ddgs edge-tts Pillow 2>&1 | tail -3 || true
  touch "$DEPS_MARKER"
  echo "  ✓ Deps marker written: $DEPS_MARKER"
fi

# Loud validation: even when [deps] reports "already installed", confirm the
# critical imports actually resolve under $PYTHON_BIN. Without this the
# pipeline burns 20+ min before silently dropping ADK / Perplexity in [1/6].
echo "  Validating critical imports under $PYTHON_BIN..."
if ! "$PYTHON_BIN" - <<'PYEOF'
import importlib, sys
required = [
    ("dotenv",                "python-dotenv (perplexity-news-agent + adk-news-agent)"),
    ("anthropic",             "anthropic SDK (merger / rss / tavily)"),
    ("feedparser",            "feedparser (rss-news-agent — feed reader)"),
    ("google.adk.agents",     "google-adk (adk-news-agent)"),
    ("google.genai",          "google-genai (adk-news-agent)"),
    ("x_client_transaction",  "x-client-transaction (twitter-agent SearchTimeline tx-id signer)"),
    ("edge_tts",              "edge-tts (publish_data TLDR audio synthesis)"),
]
missing = []
for mod, label in required:
    try:
        importlib.import_module(mod)
    except ImportError as exc:
        missing.append(f"  · {mod}  ({label}) — {exc}")
if missing:
    sys.stderr.write("    " + "\n    ".join(missing) + "\n")
    sys.exit(1)
print("  ✓ All critical imports resolve")
PYEOF
then
  echo "  ✗ Critical deps missing — aborting before pipeline (saves 20+ min of partial run)" >&2
  echo "    Re-install: $PYTHON_BIN -m pip install -r agents/active/adk-news-agent/requirements.txt \\" >&2
  echo "                                            -r agents/active/perplexity-news-agent/requirements.txt \\" >&2
  echo "                                            -r agents/active/tavily-news-agent/requirements.txt \\" >&2
  echo "                                            -r agents/active/merger-agent/requirements.txt \\" >&2
  echo "                                            -r agents/active/rss-news-agent/requirements.txt \\" >&2
  echo "                                            -r agents/active/twitter-agent/requirements.txt" >&2
  exit 1
fi

echo
# Hot topics (data/hot/<date>.json) from the AI WhatsApp groups + X/LinkedIn/RSS —
# before [1/6] because the merger reads it. Non-blocking: no file = no hot block today.
echo "[0/6] hot-agent..."
if "$PYTHON_BIN" agents/active/hot-agent/run.py --date "$DATE" >"logs/hot-${DATE}.log" 2>&1; then
  echo "  ✓ hot-agent: $(grep -E '✓ (wrote|already)' "logs/hot-${DATE}.log" | tail -1 | sed 's/^ *//')"
else
  echo "  ⚠ hot-agent failed (skipping; see logs/hot-${DATE}.log)"
fi

echo
echo "[1/6] Running pipeline via subscription (claude -p / Opus 5.5)..."
"$PYTHON_BIN" run_all.py --skip xai

# Check if YouTube agent hit quota exhaustion (quota resets midnight PT = ~10:00 AM Israel)
_YT_OUT=$(ls -t "agents/active/youtube-news-agent/output/${DATE}/"*.json 2>/dev/null | head -1)
if [ -n "$_YT_OUT" ]; then
  _YT_VIDEOS=$("$PYTHON_BIN" -c "import json; d=json.load(open('$_YT_OUT')); print(len((d.get('briefing') or {}).get('news_items', [])))" 2>/dev/null || echo 0)
  _YT_QUOTA=$("$PYTHON_BIN" -c "import json; d=json.load(open('$_YT_OUT')); print(d.get('quota_exhausted','false'))" 2>/dev/null || echo false)
  if [ "$_YT_VIDEOS" = "0" ]; then
    echo "  ⚠ WARNING: YouTube agent returned 0 videos (quota_exhausted=${_YT_QUOTA})."
    echo "  ⚠ YouTube quota resets at midnight PT (~10:00 AM Israel)."
    echo "  ⚠ Re-run after reset: MERGER_VIA_CLAUDE_CODE=1 python3 agents/active/youtube-news-agent/youtube_news_agent/pipeline.py"
  else
    echo "  ✓ YouTube agent: ${_YT_VIDEOS} videos"
  fi
fi

# Stale-run stop: a run that started yesterday (hung across a sleep) must not
# publish yesterday's edition today; exiting frees launchd so the next slot
# runs today's edition.
if [ "$FORCE" -ne 1 ] && [ "$(date +%Y-%m-%d)" != "$DATE" ]; then
  echo " ✗ Run started on $DATE but it is now $(date +%Y-%m-%d) — stopping before publish; the next launchd slot runs today's edition"
  exit 1
fi

echo
echo "[2/6] Copying merged HTML to docs/index.html + docs/report/..."
LATEST=$(ls -t "agents/active/merger-agent/output/${DATE}/"merged_*.html 2>/dev/null | head -1)
if [ -z "$LATEST" ]; then
  echo "ERROR: no merged HTML produced for ${DATE}" >&2
  exit 1
fi
mkdir -p docs/report
cp "$LATEST" docs/index.html
cp "$LATEST" "docs/report/${DATE}.html"
cp "$LATEST" docs/report/latest.html
echo "  $(basename "$LATEST") → docs/{index, report/${DATE}, report/latest}.html"

echo
echo "[3/6] Building docs/data/${DATE}.json (publish_data.py)..."
"$PYTHON_BIN" publish_data.py

# Audio → S3. GitHub Pages used to serve docs/audio (URLs in the day JSON
# pointed at kobyal.github.io); retired 2026-09-29, so the MP3s must reach the
# bucket here. No --delete: the historical days live only on S3 now.
if aws s3 sync "docs/audio/${DATE}/" "s3://${S3_BUCKET:-ai-news-briefing-web2}/audio/${DATE}/" \
    --exclude "*" --include "*.mp3" --content-type "audio/mpeg" \
    --cache-control "public, max-age=31536000, immutable" \
    --profile "${S3_PROFILE:-koby-personal}" --region us-east-1 >/dev/null 2>&1; then
  echo "  ✓ audio/${DATE} synced to S3"
else
  echo "  ⚠ audio S3 sync failed (players will 404 for today until re-run)"
fi

# Mirror story-card og:images to first-party S3 + repoint the day JSON at them.
# 2026-06-27 root cause: this step (scripts/mirror_og_images.py — the replacement
# for the Lambda mirror that died 05-27) was NEVER wired into the pipeline, so
# every day cards hotlinked raw third-party URLs that 403/serve-tiny → "0/N cards
# on first-party mirrors" + missing photos. Runs after publish_data (og_images
# exist) and before build_search_index (so the index gets the mirrored URLs too);
# SKIP_S3_UPLOAD defers the day-JSON upload to the atomic publish (images upload now).
echo "  → mirroring og:images to first-party S3..."
SKIP_S3_UPLOAD=1 "$PYTHON_BIN" scripts/mirror_og_images.py --date "$DATE" 2>&1 | sed 's/^/  /' \
  || echo "  ⚠ og-mirror failed (non-blocking — cards will hotlink sources)"

# Refresh static side-data the ingest lambda doesn't (yet) build:
#   - docs/data/${DATE}.json    (daily briefing — must be on S3 so frontend can
#     serve it without Lambda; also ensures static aggregates override Lambda's
#     per-story copies which may omit fields like tldr, twitter, etc.)
#   - docs/data/archive.json   (date list for the archive page)
#   - docs/data/podcasts.json   (iTunes Search + RSS, scripts/fetch_podcasts.py)
#   - docs/data/search-index.json (handler.py code lives in this repo but
#     until CDK redeploys, the deployed lambda still emits stories-only.
#     /tmp/build_search_index.py expands to videos/repos/community/reddit/X.)
# All are uploaded directly to S3 + a targeted CF invalidation because the
# S3 sync excludes data/* (see reference_frontend_deploy.md DANGER warning).
# Established 2026-05-11. fail-soft: never blocks the email path.
echo
echo "[3b/6] Uploading daily data JSON + refreshing side-data on S3..."
# Exported so the Python deploy scripts (build_search_index, mirror_og_images,
# etc.) inherit them via shared/aws_config.py's env-overrides — local-cycle is
# the single authoritative source for the deploy target when the pipeline runs;
# the module defaults (same values) cover standalone script invocations.
export S3_BUCKET="ai-news-briefing-web2"
export S3_PROFILE="koby-personal"
export CF_DIST="E1TSW76SSEILK4"
# ATOMIC-LATE: today's briefing JSON is written locally by publish_data.py; its
# UPLOAD is deferred to the single atomic data-publish block after the frontend
# build (see [3c/6]) so the article list never goes live before its story pages.
# Regenerate archive.json by DERIVING the date list from the actual DATE.json
# day files on S3 (self-healing) — unioned with the existing archive + today.
# The old approach (union existing-archive + today only) silently LOST dates
# whenever something overwrote archive.json with a stale list (the ingest lambda
# regenerates it from its own source) — by 2026-06-20 the archive had drifted to
# 52 dates while 78 day files existed, so infinite-scroll skipped 06-18/06-19
# (jumped 06-20 → 06-17). Deriving from the S3 listing can never skip a date
# that has a published day file. (Lambda also writes archive on ingest, but the
# post-ingest re-derive below + this listing keep it authoritative.)
_ARCHIVE_UPDATED=$( { aws s3 ls "s3://${S3_BUCKET}/data/" --profile "$S3_PROFILE" --region us-east-1 2>/dev/null;
                      aws s3 cp "s3://${S3_BUCKET}/data/archive.json" - --profile "$S3_PROFILE" --region us-east-1 2>/dev/null; } | \
  python3 -c "
import json,sys,re
text = sys.stdin.read()
# day files: data/<YYYY-MM-DD>.json
dates = set(re.findall(r'(20\d{2}-\d{2}-\d{2})\.json', text))
# also union any dates already listed in an existing archive.json blob
for m in re.finditer(r'\"(20\d{2}-\d{2}-\d{2})\"', text):
    dates.add(m.group(1))
dates.add('${DATE}')
out = sorted(dates, reverse=True)[:90]
print(json.dumps({'dates': out}))
" 2>/dev/null || true)
# ATOMIC-LATE: write archive.json LOCALLY here; its upload is deferred to the
# atomic data-publish block after the frontend build (no early S3 cp / invalidate).
if [ -n "$_ARCHIVE_UPDATED" ]; then
  echo "$_ARCHIVE_UPDATED" > docs/data/archive.json \
    && echo "  ✓ archive.json derived locally (upload deferred to atomic publish)"
fi
if "$PYTHON_BIN" scripts/fetch_podcasts.py >/dev/null 2>&1; then
  aws s3 cp docs/data/podcasts.json "s3://${S3_BUCKET}/data/podcasts.json" \
    --content-type "application/json" --cache-control "no-cache, public, max-age=300" \
    --profile "$S3_PROFILE" --region us-east-1 >/dev/null 2>&1 \
    && echo "  ✓ podcasts.json refreshed + uploaded" \
    || echo "  ⚠ podcasts.json S3 upload failed (skipping)"
else
  echo "  ⚠ scripts/fetch_podcasts.py failed (skipping podcasts refresh)"
fi
# Hot Tools — HF trending models + Spaces (2026-05-11). Same fail-soft path.
if "$PYTHON_BIN" scripts/fetch_hot_tools.py >/dev/null 2>&1; then
  aws s3 cp docs/data/hot_tools.json "s3://${S3_BUCKET}/data/hot_tools.json" \
    --content-type "application/json" --cache-control "no-cache, public, max-age=300" \
    --profile "$S3_PROFILE" --region us-east-1 >/dev/null 2>&1 \
    && echo "  ✓ hot_tools.json refreshed + uploaded" \
    || echo "  ⚠ hot_tools.json S3 upload failed (skipping)"
else
  echo "  ⚠ scripts/fetch_hot_tools.py failed (skipping hot tools refresh)"
fi
# Upcoming events (central Israel) → docs/data/events.json; the agent uploads +
# invalidates itself (--publish). Fail-soft like the other side-data (2026-09-29).
mkdir -p logs
if "$PYTHON_BIN" agents/active/events-agent/run.py --publish >"logs/events-${DATE}.log" 2>&1; then
  echo "  ✓ events.json refreshed + uploaded ($(grep -c '"id"' docs/data/events.json 2>/dev/null || echo '?') events)"
else
  echo "  ⚠ events-agent failed (skipping; see logs/events-${DATE}.log)"
fi
# Library: one reviewed talk per run into /library "talks" (whisper + claude -p,
# ~5 min). Must run BEFORE the web build so its /library/<slug>/ page is
# generated; it publishes its own assets + manifest. Budget-capped + resumable.
if LIBRARY_TIME_BUDGET_S="${LIBRARY_TIME_BUDGET_S:-1500}" "$PYTHON_BIN" agents/active/library-agent/run.py >"logs/library-${DATE}.log" 2>&1; then
  echo "  ✓ library-agent: $(grep -o 'Done: [0-9]* talk(s)' "logs/library-${DATE}.log" | tail -1)"
else
  echo "  ⚠ library-agent failed (skipping; see logs/library-${DATE}.log)"
fi
# Blog moved to [blog], in the background after [3e] (2026-12-30).
# Search-index rebuild runs AFTER podcasts + hot_tools so it can index the
# fresh HF entries from hot_tools.json.
if [ -f scripts/build_search_index.py ]; then
  # SKIP_S3_UPLOAD=1: build LOCALLY (the frontend build reads it for
  # generateStaticParams); the upload is deferred to the atomic publish so the
  # article list never goes live before its story pages exist.
  if SKIP_S3_UPLOAD=1 "$PYTHON_BIN" scripts/build_search_index.py >/dev/null 2>&1; then
    echo "  ✓ search-index.json rebuilt locally (upload deferred to atomic publish)"
  else
    echo "  ⚠ search-index.json rebuild failed (skipping)"
  fi
fi
# Only podcasts/hot_tools were uploaded above (side-data); invalidate just those.
# search-index is deferred and covered by the final /* invalidation.
aws cloudfront create-invalidation --distribution-id "$CF_DIST" \
  --paths "/data/podcasts.json" "/data/hot_tools.json" \
  --profile "$S3_PROFILE" >/dev/null 2>&1 && \
  echo "  ✓ CloudFront invalidated (side-data)"

# Editorial synthesis — reads last 7 days of data, calls Opus for cross-vendor
# theme + 3 thematic lenses + editor picks. Output: docs/data/editorial.json
# Auto-uploaded to S3 so /main always shows fresh data. Non-blocking.
echo
echo "[3d/6] Editorial synthesis + S3 upload..."
if "$PYTHON_BIN" agents/active/editorial-agent/run.py --date "$DATE" 2>&1 | sed 's/^/  /'; then
  echo "  ✓ docs/data/editorial.json written (upload deferred to atomic publish)"
else
  echo "  ⚠ Editorial agent failed (non-blocking — pipeline continues)"
fi

# Frontend rebuild — bakes /story/[id]/index.html for every story_id in
# search-index.json (today + archive) via generateStaticParams in
# web/src/app/story/[id]/page.tsx. Without this, same-day re-runs that add
# new IDs leave S3 without per-story static pages → visitors hit the
# homepage shell as SPA fallback ("leads to nowhere"). Established
# 2026-05-12 after that exact afternoon incident — see
# memory/feedback_same_day_static_pages.md. Gated on DO_PUSH because the
# build + 30MB S3 sync + /* invalidation aren't useful for local-only
# --no-push dev runs. Build/sync/data-upload failures ABORT the run (exit 1)
# before commit + email: a "Done" email for a briefing that never went live
# is worse than no email (2026-10-31: Mac slept mid-sync, email shipped, site
# stayed on the previous day). The 05:00 UTC health-check flags the stale day.
if [ "$DO_PUSH" -eq 1 ]; then
  echo
  echo "[3c/6] Rebuilding Next.js + syncing /story/[id]/ to S3..."
  WEB_BUILD_LOG="/tmp/web-build-${DATE}.log"
  if (cd web && npm run build) >"$WEB_BUILD_LOG" 2>&1; then
    # NOTE: do NOT trim the __next*.txt RSC payloads — removing them makes
    # router.replace()/router.push() hard-reload (the RSC fetch 404s/returns the
    # SPA catch-all), which put /search into an infinite reload loop (its mount
    # effect calls router.replace to sync ?q=). Link clicks survive a trim but
    # programmatic navigation does not — so the payloads stay. (2026-06-23)
    # CHUNK-ORDER-SAFE deploy: upload immutable hashed assets (_next/) FIRST,
    # without --delete, so freshly-built HTML never references a JS chunk that
    # isn't on S3 yet (that skew made pages hang on "Loading…" during the ~8-min
    # sync window). THEN the full sync (with --delete) flips the HTML + removes
    # stale files — by which point every new chunk already exists on S3.
    # --size-only (2026-11-06): every `next build` rewrites all ~62k files with
    # fresh mtimes, so the default size+mtime compare re-PUT the whole bucket
    # daily — 2.4M Tier-1 requests = $11.92 of October's $14.29 S3 bill. Hashed
    # _next/ chunks get new names when they change; HTML that changes content
    # almost always changes size. Today's new story pages are new keys anyway.
    # EXCEPT when a chunk is renamed: the HTML/RSC that references it keeps the
    # same byte length (same-length hash), so --size-only skipped it while
    # --delete removed the old chunk → /community, /media, /tools, /search served
    # unstyled from 2026-11-08 to 11-15. So: if any local chunk is missing on S3
    # (= the build changed), this run does a full content sync.
    _SIZE_ONLY="--size-only"
    # `|| true`: under pipefail a failed listing (network blip) killed the whole
    # run here with nothing logged (2026-12-29 07:30 run: log ends at the [3c]
    # header). Empty listing = the size-only path, same as before.
    _S3_NEXT=$(aws s3 ls "s3://${S3_BUCKET}/_next/static/" --recursive \
      --profile "$S3_PROFILE" --region us-east-1 2>/dev/null | awk '{print $4}' || true)
    # The <buildId>/ manifests count too: the build ID is the git tree hash of web/
    # (next.config.ts), so it changes only with frontend code — when every page does
    # need a re-PUT. It used to be random per build, so this tripped daily and re-PUT
    # all ~79K pages (S3 cost review 2027-01-01).
    if [ -n "$_S3_NEXT" ] && (cd web/out && find _next/static -type f) | grep -vxF -f <(echo "$_S3_NEXT") -q; then
      _SIZE_ONLY=""
      echo "  ↻ _next chunks changed — full sync this run (no --size-only)"
    fi
    # Sync stdout ("upload: …" lines) goes to a per-run log so the PUT count can be
    # reported (email row "S3 PUTs") — S3 cost review 2027-01-01.
    _SYNC_OUT="logs/s3-sync-${DATE}.log"
    : >"$_SYNC_OUT"
    aws s3 sync web/out/_next "s3://${S3_BUCKET}/_next" --size-only --no-progress \
      --profile "$S3_PROFILE" --region us-east-1 >>"$_SYNC_OUT" 2>&1 || true
    # Up to 3 tries: one TLS-negotiation timeout on a single file makes the
    # whole sync exit 1 (seen 2026-12-27), and a re-run only sends what's
    # missing. Likely cause of the unexplained [3c] deaths (11-25, 12-09, 12-20).
    _SYNC_ERR="logs/s3-sync-stderr-${DATE}.log"
    _sync_ok=0
    for _try in 1 2 3; do
      if aws s3 sync web/out "s3://${S3_BUCKET}" --delete $_SIZE_ONLY --no-progress \
           --exclude "data/*" --exclude "audio/*" --exclude "img/*" --exclude "library-assets/*" \
           --profile "$S3_PROFILE" --region us-east-1 >>"$_SYNC_OUT" 2>>"$_SYNC_ERR"; then
        _sync_ok=1; break
      fi
      echo "  ⚠ S3 sync attempt $_try failed: $(grep -v max_queue_size "$_SYNC_ERR" | tail -1)"
    done
    echo "  S3 PUTs this run (site sync): $(grep -c '^upload:' "$_SYNC_OUT" || true)"
    if [ "$_sync_ok" = "1" ]; then
      # ── ATOMIC DATA PUBLISH ────────────────────────────────────────────────
      # The static story pages are now on S3. Push the data files they reference
      # (deferred from [3b]/[3d]) NOW, immediately before the single /* invalidation
      # — so the article list, editorial, and archive flip live AT THE SAME TIME
      # as their pages. No more "article appears but its page 404s" / stale editorial.
      for _pair in \
        "docs/data/${DATE}.json|data/${DATE}.json" \
        "docs/data/latest.json|data/latest.json" \
        "docs/data/archive.json|data/archive.json" \
        "docs/data/search-index.json|data/search-index.json" \
        "docs/data/editorial.json|data/editorial.json"; do
        _src="${_pair%%|*}"; _dst="${_pair##*|}"
        if [ -f "$_src" ]; then
          # Up to 3 tries, stderr kept: one failed latest.json cp aborted 2026-12-30.
          _cp_ok=0
          for _try in 1 2 3; do
            if aws s3 cp "$_src" "s3://${S3_BUCKET}/${_dst}" \
                 --content-type "application/json" --cache-control "public, max-age=300, s-maxage=300" \
                 --profile "$S3_PROFILE" --region us-east-1 --only-show-errors >/dev/null 2>>"$_SYNC_ERR"; then
              _cp_ok=1; break
            fi
            echo "  ⚠ ${_dst} upload attempt $_try failed: $(tail -1 "$_SYNC_ERR")"
            sleep $((_try * 5))
          done
          [ "$_cp_ok" = "1" ] && echo "  ✓ ${_dst} published" \
            || { echo "ERROR: ${_dst} upload failed — aborting before commit + email (site NOT updated)" >&2; exit 1; }
        fi
      done
      aws cloudfront create-invalidation --distribution-id "$CF_DIST" \
        --paths "/*" --profile "$S3_PROFILE" >/dev/null 2>&1 && \
        echo "  ✓ frontend + data published ATOMICALLY + CloudFront /* invalidated"

      # Post-deploy health check: homepage + 5 random story pages
      echo "  → health check..."
      sleep 5  # brief wait for invalidation to start propagating
      health_fail=0
      check_urls=("https://aibriefing.dev/")
      # Pick 5 random story IDs from search-index
      while IFS= read -r sid; do
        [ -n "$sid" ] && check_urls+=("https://aibriefing.dev/story/${sid}/")
      done < <(python3 -c "
import json,random
d=json.load(open('docs/data/search-index.json'))
ids=[s['story_id'] for s in d.get('stories',[]) if s.get('story_id')]
print('\n'.join(random.sample(ids, min(5,len(ids)))))" 2>/dev/null || true)
      for url in "${check_urls[@]}"; do
        # || echo "000" prevents curl timeout/DNS failures from triggering set -e
        status=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$url" || echo "000")
        if [ "$status" != "200" ]; then
          echo "  ⚠ health check FAIL: $url → HTTP $status"
          health_fail=1
        fi
      done
      if [ "$health_fail" -eq 0 ]; then
        echo "  ✓ health check passed (${#check_urls[@]} URLs → 200)"
      fi
    else
      echo "ERROR: S3 sync failed — aborting before commit + email (site NOT updated; re-run the sync + data publish from [3c/6])" >&2
      exit 1
    fi
  else
    echo "ERROR: npm run build failed — see $WEB_BUILD_LOG — aborting before commit + email (site NOT updated)" >&2
    exit 1
  fi
fi

# IndexNow ping — submit today's story URLs to Bing/Yandex so they crawl
# without waiting for their natural cycle (Google still relies on sitemap +
# its own discovery, no IndexNow equivalent). Gated on push because without
# the frontend deploy in [3c/6] the URLs aren't live yet. Non-blocking.
if [ "$DO_PUSH" -eq 1 ]; then
  echo
  echo "[3e/6] Pinging IndexNow (Bing/Yandex) with today's URLs..."
  "$PYTHON_BIN" scripts/ping_indexnow.py "$DATE" || echo "  ⚠ IndexNow ping failed (non-blocking)"
fi

# Blog (blog.aibriefing.dev) — one explained AI-engineering term per day, HE + EN, with
# diagrams/GIFs; publishes to its own bucket + distribution (2026-09-30). Fail-soft.
# Background since 2026-12-30: it held publishing ~1h daily 12-27..12-30, and the
# main site doesn't need it. Waited for (and its state committed) at the very end,
# after the email. Hard cap via perl alarm (no GNU timeout on macOS); good runs
# take 24-29 min, so 1800s.
BLOG_TIME_BUDGET_S="${BLOG_TIME_BUDGET_S:-1800}"
echo
echo "[blog] blog-agent started in the background (cap ${BLOG_TIME_BUDGET_S}s, log logs/blog-${DATE}.log)"
BLOG_TIME_BUDGET_S="$BLOG_TIME_BUDGET_S" caffeinate -dimsu perl -e 'alarm shift; exec @ARGV' "$BLOG_TIME_BUDGET_S" "$PYTHON_BIN" agents/active/blog-agent/run.py --publish >"logs/blog-${DATE}.log" 2>&1 &
_blog_pid=$!

if [ "$DO_PUSH" -eq 1 ]; then
  echo
  echo "[4/6] git add + commit + push..."
  # NOTE: agent output/ dirs are intentionally NOT committed. They're per-run
  # scratch (gitignored; consumed once by that morning's merger, never read
  # again) and force-adding them daily bloated the repo to ~80 days deep across
  # 14 agents — pruned 2026-06-25. Only the published site content (docs/) is
  # committed below. If you ever need a day's raw agent output in git, add it
  # manually for that one day.
  # docs/audio is gitignored since 2026-09-29 (S3 is the only copy; 4.5GB of
  # MP3s were what made every push and GH Pages build slow) — keep it out even
  # with -f.
  git add -f -- docs/ ':(exclude)docs/audio' 2>/dev/null || true
  # library/events agents persist small state (done-list, per-talk content, event
  # verdicts); their .gitignore keeps media out.
  git add agents/active/library-agent/state agents/active/library-agent/collections agents/active/events-agent/cache 2>/dev/null || true
  # blog-agent paths are committed at the end, once the background run is done.
  if git diff --staged --quiet; then
    echo "  (nothing new to commit — skipping push)"
  else
    if ! git commit -m "briefing: ${DATE} local subscription run"; then
      echo "  ⚠ git commit failed — continuing to email"
    elif ! git push; then
      echo "  ⚠ git push failed — continuing to email"
    fi
  fi
else
  echo
  echo "[4/6] git push SKIPPED (--no-push)"
fi

echo
echo "[4b/6] Running QA evaluator on ${DATE} (BEFORE the email)..."
# Ordering changed 2026-08-05 (Koby's call). QA used to run AFTER the email, so the
# email could only ever report the PREVIOUS day's findings — the accepted "day-delay"
# from 2026-06-14. That delay hid real damage: on 2026-08-05 QA raised 8 P0s including
# `data_integrity.en_he_length_mismatch` ("readers will see wrong Hebrew text per
# card"), which had correctly caught live Hebrew corruption — and wrote them to disk
# 3.5 minutes AFTER the only notification of the day. Koby was finding these by eye.
# send_email.py's _qa_row() already picks the most recent report.md, so running here
# needs no change there — today's findings now land in today's email.
#
# WATCHDOG: this now sits in front of the email, so a hung QA would delay the one
# thing that must always ship (see the send_email note below — a 2026-05-23 hang
# blocked the next day's cycle entirely). macOS has no GNU `timeout` and wrapping
# scripts in it is banned here, so poll-and-kill instead. QA takes ~4.5 min; 10 min
# is generous headroom.
QA_TIMEOUT_SECS="${QA_TIMEOUT_SECS:-600}"
"$PYTHON_BIN" private/qa-evaluator-agent/run.py --date "$DATE" &
_qa_pid=$!
_qa_waited=0
# Defensive: a bare `wait ""` waits on EVERY child, which would hang the cycle in
# front of the email — the exact failure this watchdog exists to prevent.
case "$_qa_pid" in
  ''|*[!0-9]*) echo "  ⚠ could not capture QA pid — skipping QA so the email still ships"
               _qa_pid="" ;;
esac
while [ -n "$_qa_pid" ] && kill -0 "$_qa_pid" 2>/dev/null && [ "$_qa_waited" -lt "$QA_TIMEOUT_SECS" ]; do
  sleep 5
  _qa_waited=$((_qa_waited + 5))
done
if [ -z "$_qa_pid" ]; then
  :   # already reported above
elif kill -0 "$_qa_pid" 2>/dev/null; then
  kill -9 "$_qa_pid" 2>/dev/null || true
  wait "$_qa_pid" 2>/dev/null || true
  echo "  ⚠ QA evaluator exceeded ${QA_TIMEOUT_SECS}s — killed so the email still ships"
else
  if wait "$_qa_pid"; then
    echo "  ✓ QA evaluator finished (${_qa_waited}s) — report at private/qa-evaluator-agent/output/${DATE}/report.md"
  else
    echo "  ⚠ QA evaluator returned non-zero — inspect private/qa-evaluator-agent/output/${DATE}/report.md"
  fi
fi

echo
echo "[5/6] Sending email (subject will be tagged [LOCAL])..."
# Email runs before the GH Pages wait so the Mac sleeping during the 3-min poll
# doesn't silently kill it. The "site=" delivery snapshot may show ⚠0 for some
# agents, but reliable delivery outweighs that cosmetic trade-off.
# Hard 3-min timeout guards against send_email.py hanging on a stale TCP
# connection (SMTP or Jina/Cloudflare HTTPS keepalive that never closes).
# Root cause: 2026-05-23 run hung in send_email.py for 24+ hours, blocking
# launchd from firing today's 06:00 cycle.
# macOS has no GNU timeout; send_email.py has internal urllib timeouts (10s/8s/5s)
"$PYTHON_BIN" send_email.py || echo "  ⚠ send_email.py failed (exit $?)"

# The ai-news-ingest Lambda step ([5a] GH-Pages wait → [5b] invoke → [5c]
# re-upload what it clobbered) was retired 2026-09-29: the site is static-first
# (reads S3 files uploaded in [3b]/[3c]), the Lambda's DynamoDB copy wasn't read
# by anything, and GH Pages builds (10-12 min) had outgrown the 3-min wait, so it
# was skipped every day since 09-10 anyway. AWS resources are left in place.

# NOTE: the QA evaluator moved UP to [4b/6], before the email — see the rationale
# there. Don't move it back after the email without also giving it its own alert.

echo
echo "[blog] Waiting for the background blog-agent..."
if wait "$_blog_pid"; then
  echo "  ✓ blog-agent: $(grep -o 'done in [0-9]*s — .*' "logs/blog-${DATE}.log" | tail -1)"
else
  echo "  ⚠ blog-agent failed or hit the ${BLOG_TIME_BUDGET_S}s cap (skipping; see logs/blog-${DATE}.log)"
fi
if [ "$DO_PUSH" -eq 1 ]; then
  git add agents/active/blog-agent/state blog/src/content blog/public/posts blog/public/og-default.jpg 2>/dev/null || true
  if ! git diff --staged --quiet; then
    { git commit -q -m "blog: ${DATE} post" && git push -q; } || echo "  ⚠ blog commit/push failed"
  fi
fi

echo
echo "================================================================"
echo " Done · $(date +'%H:%M:%S')"
echo "================================================================"
