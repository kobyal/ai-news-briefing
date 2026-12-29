"""Merger Agent — reads latest JSON outputs from all pipelines and produces a unified briefing.

Steps
-----
1. Find latest JSON from adk-news-agent/output/        (source: "adk")
2. Find latest JSON from perplexity-news-agent/output/ (source: "perplexity")
3. Find latest JSON from rss-news-agent/output/        (source: "rss")
4. Find latest JSON from tavily-news-agent/output/     (source: "tavily")
5. Load social data from twitter-agent/output/ (people + trending); falls
   back to inactive/xai-twitter-agent/output/ if present
6. Merge + deduplicate stories with Claude via shared/anthropic_cc (`claude -p` on the
   subscription, Bedrock fallback; MERGER_WRITER_MODEL)
7. Translate the merged briefing to Hebrew the same way (MERGER_TRANSLATOR_MODEL)
8. Build and save HTML with a distinct gold/combined theme
"""
import json
import os
import re
import subprocess
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import anthropic
import requests

from .prompts import MERGER_PROMPT, TRANSLATOR_PROMPT, VENDOR_ENUM
from .schemas import BriefingContent, HebrewBriefing
from .tools import build_and_save_html, _parse

# Bootstrap repo root so shared/ is importable (matches rss/tavily).
import sys
sys.path.insert(0, str(next((_p for _p in Path(__file__).resolve().parents if (_p / "shared" / "__init__.py").exists()), Path(__file__).resolve().parents[2])))
from shared.repo_root import agent_dir as _agent_dir  # noqa: E402
from shared.pricing import estimate_cost  # noqa: E402
from shared import anthropic_cc  # noqa: E402
from shared.models import OPUS, SONNET  # noqa: E402
from shared.he_glossary import HE_TERM_GLOSSARY  # noqa: E402
from shared import article_date  # noqa: E402
from shared import story_similarity as _story_similarity  # noqa: E402

# Freshness/repetition policy (tightened 2026-08-02 after an audit showed 47% of a
# day's briefing had already run in the prior 3 days and 15% of checkable stories
# were ≥7 days old). Ship FEWER genuinely-new stories over a padded rerun list.
_MAX_STORY_AGE_DAYS = article_date.MAX_STORY_AGE_DAYS  # shared with publish_data's re-verify
_DEDUP_LOOKBACK_DAYS = 7  # was 2 — day-3+ recurrence used to sail through

# ---------------------------------------------------------------------------
# Config — Two execution paths (mutually exclusive, selected at call time):
#   1. Subscription via `claude -p` — OAuth keychain, uses MERGER_CC_MODEL.
#      Activated when MERGER_VIA_CLAUDE_CODE=1. Never reads ANTHROPIC_API_KEY.
#   2. API key via anthropic SDK — uses MERGER_WRITER_MODEL + ANTHROPIC_API_KEY.
#      This is the default; CI uses this path.
# ---------------------------------------------------------------------------

_API_KEY   = lambda: os.environ.get("ANTHROPIC_API_KEY", "")
_WRITER_MODEL     = lambda: os.environ.get("MERGER_WRITER_MODEL",     SONNET)
_TRANSLATOR_MODEL = lambda: os.environ.get("MERGER_TRANSLATOR_MODEL", SONNET)

_VIA_CC     = lambda: os.environ.get("MERGER_VIA_CLAUDE_CODE") == "1"
_CC_MODEL   = lambda: os.environ.get("MERGER_CC_MODEL",  OPUS)
_CC_EFFORT  = lambda: os.environ.get("MERGER_CC_EFFORT", "low")

_ROOT = next((_p for _p in Path(__file__).resolve().parents if (_p / "shared" / "__init__.py").exists()), Path(__file__).resolve().parents[2])  # repo root


# ---------------------------------------------------------------------------
# JSON source finder
# ---------------------------------------------------------------------------

def _find_latest_json(output_dir: Path) -> dict | None:
    """Walk output/YYYY-MM-DD/ directories newest-first, return first .json found.

    Skips usage*.json — those are cost-tracking files with no news_items and
    would be picked first by reverse-alphabetical sort ('u' > 'b').
    """
    if not output_dir.exists():
        return None
    for date_dir in sorted(output_dir.iterdir(), reverse=True):
        if not date_dir.is_dir():
            continue
        candidates = [p for p in date_dir.glob("*.json") if not p.name.startswith("usage")]
        for json_file in sorted(candidates, reverse=True):
            try:
                with open(json_file, encoding="utf-8") as f:
                    data = json.load(f)
                print(f"  Found: {json_file.relative_to(_ROOT)}")
                return data
            except Exception as e:
                print(f"  Skipping {json_file}: {e}")
    return None


# ---------------------------------------------------------------------------
# Usage tracking
# ---------------------------------------------------------------------------
_usage_log: list[dict] = []

# ---------------------------------------------------------------------------
# Core: Anthropic API call
# ---------------------------------------------------------------------------

def _agent(
    input_text: str,
    *,
    model: str,
    max_steps: int = 1,
    instructions: str = None,
    json_mode: bool = False,
    label: str = "",
) -> str:
    """Router: subscription path when MERGER_VIA_CLAUDE_CODE=1, API key otherwise."""
    if _VIA_CC():
        return _agent_via_claude_code(input_text, instructions=instructions,
                                       json_mode=json_mode, label=label)
    return _agent_via_anthropic_sdk(input_text, model=model, instructions=instructions,
                                     json_mode=json_mode, label=label)


def _agent_via_anthropic_sdk(
    input_text: str,
    *,
    model: str,
    instructions: str = None,
    json_mode: bool = False,
    label: str = "",
) -> str:
    """Original execution path — uses ANTHROPIC_API_KEY + anthropic SDK."""
    if not _API_KEY():
        raise RuntimeError("ANTHROPIC_API_KEY not set — add it to .env or GitHub secrets")

    client = anthropic.Anthropic(api_key=_API_KEY())
    system_prompt = instructions or "You are a helpful assistant. Return only the requested output."

    t0 = time.time()
    _RETRY_DELAYS = [5, 15, 30]

    resp = None
    for _attempt in range(len(_RETRY_DELAYS) + 1):
        try:
            resp = client.messages.create(
                model=model,
                max_tokens=32000,
                system=system_prompt,
                messages=[{"role": "user", "content": input_text}],
                timeout=600,  # 10 min timeout
            )
            break
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            status = getattr(e, 'status_code', 0)
            if status in {429, 500, 502, 503, 529} and _attempt < len(_RETRY_DELAYS):
                delay = _RETRY_DELAYS[_attempt]
                print(f"    ⟳  [{label}] Anthropic API {status} — retrying in {delay}s (attempt {_attempt + 1}/{len(_RETRY_DELAYS)})...")
                time.sleep(delay)
                continue
            raise RuntimeError(f"[{label}] Anthropic API error: {e}")

    elapsed = time.time() - t0
    text = resp.content[0].text if resp and resp.content else ""
    stop = resp.stop_reason if resp else "unknown"

    usage = resp.usage if resp else None
    tokens = f"  in={usage.input_tokens} out={usage.output_tokens}" if usage else ""
    print(f"    ✓  {label:<22} {elapsed:5.1f}s   model={model}{tokens}  stop={stop}")
    if usage:
        _cost = estimate_cost(model, usage.input_tokens, usage.output_tokens)
        _usage_log.append({"step": label, "model": model, "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "cost_usd": _cost, "via": "api_key"})

    if stop == "max_tokens":
        print(f"    ⚠  [{label}] Response truncated (max_tokens) — output may be incomplete")

    # Validate JSON output if json_mode was requested
    if json_mode and text:
        stripped = text.strip()
        if not (stripped.startswith("{") or stripped.startswith("[")):
            print(f"    ⚠  [{label}] Expected JSON but got: {repr(stripped[:80])}")

    return text


def _agent_via_claude_code(
    input_text: str,
    *,
    instructions: str = None,
    json_mode: bool = False,
    label: str = "",
) -> str:
    """Subscription path — delegates to the shared `claude -p` wrapper.

    The implementation (env-stripping, stream-json parsing, 529 + silent-failure
    retry, and the AUP `UsagePolicyRefusal` detection) lives ONCE in
    shared/anthropic_cc.py. The merger's historical 600s→1800s soft-retry (the
    2026-05-09 fast-fail) is preserved via soft_timeout. MERGER_CC_MODEL /
    MERGER_CC_EFFORT are honoured by shared._cc_model()/_cc_effort().
    """
    return anthropic_cc.agent(
        input_text,
        instructions=instructions,
        json_mode=json_mode,
        label=label,
        usage_log=_usage_log,
        soft_timeout=600,
    )


# ---------------------------------------------------------------------------
# Pipeline steps
# ---------------------------------------------------------------------------

def _load_article_reader() -> dict[str, dict]:
    """Load enriched articles from the Article Reader Agent output."""
    ar_dir = _agent_dir("article-reader-agent") / "output"
    if not ar_dir.exists():
        return {}
    for date_dir in sorted(ar_dir.iterdir(), reverse=True):
        if not date_dir.is_dir():
            continue
        for json_file in sorted(date_dir.glob("articles_*.json"), reverse=True):
            try:
                with open(json_file, encoding="utf-8") as f:
                    data = json.load(f)
                articles = data.get("articles", {})
                stats = data.get("stats", {})
                print(f"  ArticleReader: {stats.get('articles_read', len(articles))} articles "
                      f"(jina={stats.get('jina', '?')}, firecrawl={stats.get('firecrawl', '?')})")
                return articles
            except Exception:
                continue
    return {}


def _build_enriched_context(articles: dict[str, dict], all_urls: list[str]) -> str:
    """Build a condensed enriched context block for the merger prompt.

    Picks the top articles by content length and formats them for the LLM.
    """
    if not articles:
        return ""

    # Match URLs from source briefings to enriched articles
    matched = []
    for url in all_urls:
        if url in articles:
            a = articles[url]
            matched.append((url, a.get("title", ""), a.get("text", "")))

    if not matched:
        return ""

    # Top 15 articles by text length (most content = most valuable)
    matched.sort(key=lambda x: len(x[2]), reverse=True)
    parts = []
    for url, title, text in matched[:15]:
        parts.append(f"URL: {url}\nTITLE: {title}\nCONTENT:\n{text[:2500]}")

    return "\n\n---\n\n".join(parts)


def _step1_load_sources() -> tuple:
    print("\n[1/4] Loading source briefings...")

    # Core sources (used in merger prompt with dedicated placeholders)
    adk_data    = _find_latest_json(_agent_dir("adk-news-agent") / "output")
    px_data     = _find_latest_json(_agent_dir("perplexity-news-agent") / "output")
    rss_data    = _find_latest_json(_agent_dir("rss-news-agent") / "output")
    tavily_data = _find_latest_json(_agent_dir("tavily-news-agent") / "output")
    if not any([adk_data, px_data, rss_data, tavily_data]):
        raise RuntimeError(
            "No source briefings found. Run at least one source pipeline first."
        )
    adk_briefing    = (adk_data    or {}).get("briefing", adk_data    or {})
    px_briefing     = (px_data     or {}).get("briefing", px_data     or {})
    rss_briefing    = (rss_data    or {}).get("briefing", rss_data    or {})
    tavily_briefing = (tavily_data or {}).get("briefing", tavily_data or {})

    # Supplementary sources (new agents — loaded dynamically)
    extra_sources = []
    youtube_data = []  # Separate — rendered as its own HTML section
    github_data = []  # Separate — rendered as its own HTML section
    extra_agents: list[tuple[str, str]] = []
    for agent_dir, label in extra_agents:
        data = _find_latest_json(_ROOT / agent_dir / "output")
        if data:
            briefing = data.get("briefing", data)
            n = len(briefing.get("news_items", []))
            if n > 0:
                extra_sources.append({"label": label, "briefing": briefing})
                print(f"  Found: {label} ({n} items)")

    # External "what's hot" topics (shared/hot_topics.py) — fed as an extra
    # source so their links also join the URL allow-list below.
    from shared.hot_topics import load_hot_topics
    hot = load_hot_topics()
    if hot:
        extra_sources.append({"label": "What's hot (AI community chatter: WhatsApp groups, LinkedIn, X)", "briefing": {
            "news_items": [{"headline": t["topic"], "vendor": t.get("vendor", ""), "summary": t.get("summary", ""),
                            "urls": [l["url"] for l in t["links"]]} for t in hot]}})
        print(f"  Found: what's hot ({len(hot)} topics)")

    # YouTube — load for dedicated HTML section (not merged into news items)
    yt_data = _find_latest_json(_agent_dir("youtube-news-agent") / "output")
    if yt_data:
        yt_briefing = yt_data.get("briefing", yt_data)
        youtube_data = yt_briefing.get("news_items", [])
        if youtube_data:
            print(f"  Found: YouTube ({len(youtube_data)} videos)")

    # GitHub — load for dedicated HTML section
    gh_data = _find_latest_json(_agent_dir("github-trending-agent") / "output")
    if gh_data:
        gh_briefing = gh_data.get("briefing", gh_data)
        github_data = gh_briefing.get("news_items", [])
        if github_data:
            print(f"  Found: GitHub ({len(github_data)} items)")

    # Twitter/social — check twitter-agent first, fall back to xai-twitter-agent
    xai_data = {}
    social_briefing = {}
    xai_raw = (
        _find_latest_json(_agent_dir("twitter-agent") / "output")
        or _find_latest_json(_ROOT / "inactive" / "xai-twitter-agent" / "output")
    )
    if xai_raw:
        xai_briefing = xai_raw.get("briefing", xai_raw)
        xai_people = xai_briefing.get("people_highlights", [])
        xai_trending = xai_briefing.get("trending_posts", [])
        xai_community = xai_briefing.get("community_pulse", "")
        if xai_people or xai_trending:
            xai_data = {"people": xai_people, "trending": xai_trending, "community": xai_community}
            # Also use as social_briefing for the merger prompt and translation
            social_briefing = {
                "people_highlights": xai_people,
                "community_pulse": xai_community,
                "community_urls": [],
                "top_reddit": [],
            }
            print(f"  Found: Social/xAI ({len(xai_people)} people, {len(xai_trending)} trending)")

    # Reddit posts from RSS agent (Arctic Shift) — populate Hot on Reddit section
    if rss_data:
        reddit_posts = rss_data.get("reddit_posts", [])
        if reddit_posts:
            social_briefing["top_reddit"] = reddit_posts
            print(f"  Found: Reddit posts from RSS ({len(reddit_posts)} posts)")

    # LinkedIn posts — inject into social_briefing so the merger can surface
    # LinkedIn discussions as community pulse items and news signals
    li_raw = _find_latest_json(_agent_dir("linkedin-agent") / "output")
    if li_raw:
        li_posts = (li_raw.get("briefing") or li_raw).get("linkedin_posts", [])
        if li_posts:
            social_briefing["linkedin_posts"] = [
                {"author": p.get("author"), "title": p.get("title"), "org": p.get("vendor"),
                 "date": p.get("date"), "post": p.get("post"), "url": p.get("url"),
                 "likes": p.get("likes", 0), "comments": p.get("comments", 0)}
                for p in li_posts
            ]
            print(f"  Found: LinkedIn ({len(li_posts)} posts)")

    # Enriched articles from Article Reader
    enriched_articles = _load_article_reader()

    n_adk    = len(adk_briefing.get("news_items", []))
    n_px     = len(px_briefing.get("news_items", []))
    n_rss    = len(rss_briefing.get("news_items", []))
    n_tavily = len(tavily_briefing.get("news_items", []))
    n_social = len(social_briefing.get("people_highlights", []))
    n_li     = len(social_briefing.get("linkedin_posts", []))
    n_articles = len(enriched_articles)
    n_extra = sum(len(s["briefing"].get("news_items", [])) for s in extra_sources)
    print(f"  ADK: {n_adk}  |  Perplexity: {n_px}  |  RSS: {n_rss}  |  Tavily: {n_tavily}  |  Social/xAI: {n_social} people  |  LinkedIn: {n_li}  |  Articles: {n_articles}  |  Extra: {n_extra}")
    return adk_briefing, px_briefing, rss_briefing, tavily_briefing, social_briefing, enriched_articles, extra_sources, youtube_data, github_data, xai_data


def _recent_headlines(n_days: int = 3) -> str:
    """Last N days of published headlines so the merger can avoid deja-vu and use
    'UPDATE:' / continuation framing when a story is still trending. Reads from
    docs/data/{date}.json (the live published JSON), not merger raw output."""
    out_lines = []
    today = datetime.now().date()
    for delta in range(1, n_days + 1):
        day = (today - timedelta(days=delta)).strftime("%Y-%m-%d")
        path = f"docs/data/{day}.json"
        try:
            with open(path) as fh:
                d = json.load(fh)
        except Exception:
            continue
        items = d.get("briefing", {}).get("news_items", []) or d.get("stories", []) or []
        if not items:
            continue
        out_lines.append(f"[{day}] ({len(items)} stories):")
        for s in items[:25]:  # cap each day
            vendor = s.get("vendor", "?")
            headline = (s.get("headline") or "").strip()
            if headline:
                out_lines.append(f"  · [{vendor}] {headline[:140]}")
    return "\n".join(out_lines) if out_lines else "(no recent briefings available)"


def _sanitize_briefings(briefs: list, extras: list):
    """Drop news_items that look AUP-violative (bio/cyber) from the source
    briefings + extras — they trip claude -p's classifier during the merge.
    Returns (new_briefs, new_extras, removed_count); operates on deep copies."""
    import copy
    removed = 0

    def _risky(it: dict) -> bool:
        return anthropic_cc.looks_cyber_risky(
            f"{it.get('headline', '')} {it.get('summary', '')} {it.get('detail', '')}")

    new_briefs = []
    for b in briefs:
        b2 = copy.deepcopy(b) if isinstance(b, dict) else b
        if isinstance(b2, dict) and isinstance(b2.get("news_items"), list):
            kept = [it for it in b2["news_items"] if not _risky(it)]
            removed += len(b2["news_items"]) - len(kept)
            b2["news_items"] = kept
        new_briefs.append(b2)

    new_extras = []
    for src in extras:
        s2 = copy.deepcopy(src)
        bj = s2.get("briefing") if isinstance(s2, dict) else None
        if isinstance(bj, dict) and isinstance(bj.get("news_items"), list):
            kept = [it for it in bj["news_items"] if not _risky(it)]
            removed += len(bj["news_items"]) - len(kept)
            bj["news_items"] = kept
        new_extras.append(s2)

    return new_briefs, new_extras, removed


def _step2_merge(adk_briefing: dict, px_briefing: dict, rss_briefing: dict,
                 tavily_briefing: dict, social_briefing: dict,
                 enriched_articles: dict = None, extra_sources: list = None) -> str:
    print("\n[2/4] Merger — deduplicating and merging stories...")
    enriched_articles = enriched_articles or {}
    extra_sources = extra_sources or []

    # Collect all URLs from all sources for article matching
    all_urls = []
    for briefing in [adk_briefing, px_briefing, rss_briefing, tavily_briefing]:
        for item in briefing.get("news_items", []):
            all_urls.extend(item.get("urls", []))
    for src in extra_sources:
        for item in src["briefing"].get("news_items", []):
            all_urls.extend(item.get("urls", []))

    enriched_context = _build_enriched_context(enriched_articles, all_urls)

    schema_desc = json.dumps(BriefingContent.model_json_schema(), indent=2)

    def _build_input(briefs: list, extras: list) -> str:
        adk_b, px_b, rss_b, tav_b, soc_b = briefs
        extra_context = ""
        for src in extras:
            extra_context += f"\n\nSOURCE ({src['label']}):\n"
            extra_context += json.dumps(src["briefing"], ensure_ascii=False, indent=2)
        prompt = MERGER_PROMPT
        prompt = prompt.replace("{adk_briefing}", json.dumps(adk_b, ensure_ascii=False, indent=2))
        prompt = prompt.replace("{perplexity_briefing}", json.dumps(px_b, ensure_ascii=False, indent=2))
        prompt = prompt.replace("{rss_briefing}", json.dumps(rss_b, ensure_ascii=False, indent=2))
        prompt = prompt.replace("{tavily_briefing}", json.dumps(tav_b, ensure_ascii=False, indent=2))
        prompt = prompt.replace("{social_briefing}", json.dumps(soc_b, ensure_ascii=False, indent=2))
        prompt = prompt.replace("{enriched_articles}", enriched_context)
        prompt = prompt.replace("{extra_sources}", extra_context)
        prompt = prompt.replace("{vendor_enum}", VENDOR_ENUM)
        prompt = prompt.replace("{recent_headlines}", _recent_headlines(5))
        # Anchor "today" so the §3.0 freshness ranking is operable — without this the
        # LLM sees per-story published_dates but has no reference for "today/yesterday"
        # and falls back to importance, surfacing 3-day-old launches over fresh items
        # (2026-06-12: 8 Jun-9 stories in a Jun-12 briefing despite 14 fresh Jun-11 ones).
        _today = datetime.now()
        prompt = prompt.replace("{today}", f"{_today.strftime('%B %d, %Y').replace(' 0', ' ')} ({_today.strftime('%Y-%m-%d')})")
        return f"{prompt}\n\nJSON SCHEMA:\n{schema_desc}"

    def _call(input_text: str) -> str:
        return _agent(
            input_text=input_text,
            model=_WRITER_MODEL(),
            instructions=(
                "Output ONLY a valid JSON object matching the schema. "
                "No markdown fences, no explanation, no trailing text."
            ),
            json_mode=True,
            max_steps=1,
            label="Merger",
        )

    # Sanitize-retry: a "violative" (bio/cyber) story in a source briefing can
    # trip the AUP classifier and make claude -p refuse — which used to fail the
    # ENTIRE daily run (2026-06-07). On a UsagePolicyRefusal, drop the flagged
    # stories from the source briefings and re-merge, so the run survives minus
    # the offending item instead of producing nothing.
    briefs = [adk_briefing, px_briefing, rss_briefing, tavily_briefing, social_briefing]
    extras = extra_sources
    for _round in range(3):
        try:
            return _call(_build_input(briefs, extras))
        except anthropic_cc.UsagePolicyRefusal:
            briefs, extras, _removed = _sanitize_briefings(briefs, extras)
            if not _removed:
                raise
            print(f"    ⚠  [Merger] Usage-Policy refusal — dropped {_removed} flagged "
                  f"story/ies from source briefings, re-merging (round {_round + 1}/3)")
    raise anthropic_cc.UsagePolicyRefusal(
        "[Merger] still Usage-Policy blocked after sanitize rounds")


def _step3_translate(merged_json: str, social_data: dict = None, youtube_data: list = None, xai_data: dict = None) -> str:
    print("\n[3/4] Translator — three parallel calls (headers+pulse / summaries / people+pulse-items)...")
    full  = _parse(merged_json)
    items = full.get("news_items", [])

    # ── Call A: short fields (tldr + headlines + community_pulse) ─────────────
    def _translate_short():
        slim = json.dumps({
            "tldr":            full.get("tldr", []),
            "headlines":       [it.get("headline", "") for it in items],
            "community_pulse": full.get("community_pulse", ""),
        }, ensure_ascii=False, indent=2)
        schema_desc = json.dumps(HebrewBriefing.model_json_schema(), indent=2)
        return _agent(
            input_text=TRANSLATOR_PROMPT.replace("{briefing_json}", slim)
                       + f"\n\nJSON SCHEMA:\n{schema_desc}",
            model=_TRANSLATOR_MODEL(),
            instructions=(
                "Output ONLY a valid JSON object matching the schema. "
                "No markdown fences, no explanation, no trailing text. "
                "CRITICAL: all double-quote characters inside string values MUST be escaped as \\\" — "
                "this is especially important for Hebrew text."
            ),
            json_mode=True,
            max_steps=1,
            label="Translator-A (short)",
        )

    # ── Call B: summaries ─────────────────────────────────────────────────────
    def _translate_summaries():
        summaries_input = json.dumps(
            {"summaries": [it.get("summary", "") for it in items]},
            ensure_ascii=False, indent=2,
        )
        return _agent(
            input_text=(
                "אתה כתב טכנולוגיה בכיר ב-Geektime. כתוב מחדש את הסיכומים הבאים בעברית — לא תרגום, כתיבה מאפס.\n\n"
                "הקורא: מפתח/ת ישראלי/ת שעובד/ת עם AI ביומיום.\n\n"
                "כללים:\n"
                "- שמות חברות ומוצרים — תמיד באנגלית (Claude, OpenAI, AWS, Bedrock, Gemini וכו׳)\n"
                "- מונחים טכניים באנגלית: AI, API, LLM, benchmark, agent, open-source, cybersecurity, inference, token, prompt, deploy, fine-tune, alignment, sandbox, zero-day\n"
                "- launched = 'השיקה' תמיד. לעולם לא 'הטיסה'.\n"
                "- כתוב בגוף שלישי פעיל: 'השיקה', 'חשפה', 'הכריזה' (לא 'הושקה', 'הוכרזה')\n"
                "- אם המשפט נשמע מתורגם — כתוב אותו מחדש. אם מפתח ישראלי היה מגלגל עיניים — כתוב מחדש.\n\n"
                + HE_TERM_GLOSSARY + "\n\n"
                + summaries_input
                + '\n\nהחזר JSON בלבד: {"summaries_he": ["סיכום 1", "סיכום 2", ...]}'
            ),
            model=_TRANSLATOR_MODEL(),
            instructions=(
                "Output ONLY a valid JSON object with key summaries_he (array of strings). "
                "No markdown fences. CRITICAL: escape all \" inside strings as \\\"."
            ),
            json_mode=True,
            max_steps=1,
            label="Translator-B (summaries)",
        )

    # ── Call D: details (in-depth analysis) ────────────────────────────────────
    # Chunked: 18 details × ~1300 chars EN → ~30K chars HE output blew through
    # the 1800s `claude -p` timeout on 2026-05-06 (entire details_he came back
    # empty). Splitting into ≤6-story batches in parallel finished the same
    # work in ~110s. Each batch is a self-contained Translator-D LLM call;
    # outputs are stitched back into one JSON the parent expects.
    _TRANSLATOR_D_CHUNK = 6

    def _translate_details_chunk(offset: int, chunk_details: list) -> tuple[int, list]:
        """Translate one slice; returns (offset, list_of_he_strings)."""
        details_input = json.dumps(
            {"details": chunk_details},
            ensure_ascii=False, indent=2,
        )
        raw = _agent(
            input_text=(
                "אתה כתב טכנולוגיה בכיר ב-Geektime. כתוב מחדש את הניתוחים המעמיקים הבאים בעברית — לא תרגום, כתיבה מאפס.\n\n"
                "הקורא: מפתח/ת ישראלי/ת שעובד/ת עם AI ביומיום.\n\n"
                "כללים:\n"
                "- שמות חברות ומוצרים — תמיד באנגלית (Claude, OpenAI, AWS, Bedrock, Gemini וכו׳)\n"
                "- מונחים טכניים באנגלית: AI, API, LLM, benchmark, agent, open-source, cybersecurity, inference, token, prompt, deploy, fine-tune, alignment, sandbox, zero-day\n"
                "- launched = 'השיקה' תמיד. לעולם לא 'הטיסה'.\n"
                "- כתוב בגוף שלישי פעיל: 'השיקה', 'חשפה', 'הכריזה' (לא 'הושקה', 'הוכרזה')\n"
                "- שמור על 2-3 פסקאות לכל ניתוח — אל תקצר.\n"
                "- אם המשפט נשמע מתורגם — כתוב אותו מחדש.\n\n"
                + HE_TERM_GLOSSARY + "\n\n"
                + details_input
                + '\n\nהחזר JSON בלבד: {"details_he": ["ניתוח 1", "ניתוח 2", ...]}'
            ),
            model=_TRANSLATOR_MODEL(),
            instructions=(
                "Output ONLY a valid JSON object with key details_he (array of strings). "
                "No markdown fences. CRITICAL: escape all \" inside strings as \\\"."
            ),
            json_mode=True,
            max_steps=1,
            label=f"Translator-D[{offset}:{offset + len(chunk_details)}]",
        )
        try:
            parsed = json.loads(raw) if raw else {}
        except Exception:
            parsed = {}
        return offset, parsed.get("details_he", [])

    def _translate_details():
        details = [it.get("detail", "") for it in items]
        if not any(details):
            return '{"details_he": []}'

        chunks = [(i, details[i:i + _TRANSLATOR_D_CHUNK])
                  for i in range(0, len(details), _TRANSLATOR_D_CHUNK)]
        results: list[str] = [""] * len(details)

        # Parallelism = number of chunks. Each is an independent `claude -p`
        # subprocess; on a 4-core box 3 concurrent calls is fine.
        with ThreadPoolExecutor(max_workers=len(chunks)) as inner_pool:
            futs = [inner_pool.submit(_translate_details_chunk, off, ch)
                    for off, ch in chunks]
            for fut in futs:
                try:
                    off, he_list = fut.result()
                    for i, t in enumerate(he_list):
                        if off + i < len(results) and isinstance(t, str):
                            results[off + i] = t
                except Exception as e:
                    print(f"  [Translator-D] chunk failed: {e}")

        # Note: a partially-failed run yields some empty strings. Caller's
        # `if details_he:` truthiness check at the merge step still treats
        # the array as non-empty as long as at least one slot is filled,
        # so partial coverage beats the previous all-or-nothing behaviour.
        return json.dumps({"details_he": results}, ensure_ascii=False)

    # ── Call C: people highlights + community pulse items + twitter descs ─────
    def _translate_people_and_pulse():
        social = social_data or {}
        people = social.get("people_highlights", []) or []
        pulse_items = full.get("community_pulse_items", []) or []
        yt_items = youtube_data or []
        xai = xai_data or {}
        trending = xai.get("trending", []) or []

        if not people and not pulse_items and not yt_items and not trending:
            return "{}"

        translate_input = {}
        if people:
            # No slice cap: prior `people[:6]` left up to 6 people-highlights
            # without Hebrew when X tracker has 12 active handles. Translator-C
            # output stays well under the 32K ceiling even at full count.
            translate_input["people"] = [
                {"post": p.get("post", ""), "why": p.get("why", "")}
                for p in people
            ]
        if pulse_items:
            # No slice cap: prior `pulse_items[:7]` orphaned the 8th item on
            # busy news days when merger exceeded its own 5-7 prompt target.
            translate_input["pulse_items"] = [
                {"headline": pi.get("headline", ""), "body": pi.get("body", "")}
                for pi in pulse_items
            ]
        if yt_items:
            # Cap at 30 (was 12 — matched only the old /media render limit). The
            # editorial lenses + /media surface MORE than 12 videos, so a 12-cap left
            # the rest with English titles. 30 covers the daily pool; output JSON
            # still stays well under the 32K ceiling (same as the un-capped people list).
            yt_descs = []
            yt_headlines = []
            for v in yt_items[:30]:
                # Headline for title translation
                yt_headlines.append(v.get("headline", ""))
                # Description for summary translation
                summary = v.get("summary", "")
                m = re.match(r'\[([^\]]+)\]\s*(.*)', summary, re.DOTALL)
                desc = m.group(2).strip() if m else summary.strip()
                desc = re.sub(r'https?://\S+', '', desc).strip()
                desc = re.sub(r'(?i)(try|get|check out|sign up|use code|sponsored by|thank you .{0,30} for sponsoring).*$', '', desc, flags=re.MULTILINE).strip()
                lines = [l.strip() for l in desc.split('\n') if l.strip()]
                desc = lines[0] if lines else ""
                yt_descs.append(desc)
            if yt_headlines:
                translate_input["youtube_headlines"] = yt_headlines
            if any(yt_descs):
                translate_input["youtube_descs"] = yt_descs

        if trending:
            # Short post summaries for Hebrew readers (not full translation)
            twitter_posts = []
            for tp in trending[:10]:
                post = tp.get("post", "") or tp.get("tweet", "")
                post = re.sub(r'<grok:render[\s\S]*?</grok:render>', '', post)
                post = re.sub(r'</?(?:grok:[^>]*|argument[^>]*)>', '', post)
                author = tp.get("name", "") or tp.get("author", "")
                topic = tp.get("topic", "")
                if post:
                    twitter_posts.append(f"{author}: {post[:200]}" + (f" [{topic}]" if topic else ""))
            if twitter_posts:
                translate_input["twitter_posts"] = twitter_posts

        return _agent(
            input_text=(
                "אתה כתב טכנולוגיה בכיר ב-Geektime. כתוב מחדש את התוכן הבא בעברית — לא תרגום, כתיבה מאפס.\n\n"
                "הקורא: מפתח/ת ישראלי/ת שעובד/ת עם AI ביומיום, קורא/ת TechCrunch, ומדבר/ת על AI עם חברים.\n\n"
                "כללים:\n"
                "- שמות אנשים, חברות ומוצרים — תמיד באנגלית\n"
                "- מונחים טכניים באנגלית: AI, API, LLM, benchmark, agent, open-source, cybersecurity, token, prompt, inference, alignment, sandbox, chain-of-thought, vibe coding\n"
                "- launched = 'השיקה'. לעולם לא 'הטיסה'.\n"
                "- הציטוטים הם פוסטים מ-X/Twitter ו-Reddit — כתוב בטון ישיר ותכליתי, כמו שמפתח ישראלי היה מספר לחבר\n"
                "- אם המשפט נשמע כמו Google Translate — כתוב אותו מחדש\n\n"
                + json.dumps(translate_input, ensure_ascii=False, indent=2)
                + '\n\nהחזר JSON בלבד עם:\n'
                  '- people_he: [{\"post_he\": \"...\", \"why_he\": \"...\"}] (אותו סדר)\n'
                  '- pulse_items_he: [{\"headline_he\": \"...\", \"body_he\": \"...\"}] (אותו סדר)\n'
                  '- youtube_headlines_he: [\"כותרת 1\", \"כותרת 2\", ...] (אותו סדר, רק אם youtube_headlines קיים — כותרת קצרה ותמציתית בעברית)\n'
                  '- youtube_descs_he: [\"תיאור 1\", \"תיאור 2\", ...] (אותו סדר, רק אם youtube_descs קיים)\n'
                  '- twitter_descs_he: [\"משפט אחד שמסביר במה הפוסט עוסק\", ...] (אותו סדר, רק אם twitter_posts קיים — לא תרגום! שורה אחת קצרה שמסבירה על מה הפוסט מדבר)'
            ),
            model=_TRANSLATOR_MODEL(),
            instructions=(
                "Output ONLY a valid JSON object with keys people_he and pulse_items_he. "
                "No markdown fences. CRITICAL: escape all \" inside strings as \\\"."
            ),
            json_mode=True,
            max_steps=1,
            label="Translator-C (people+pulse)",
        )

    result_short = "{}"
    result_summaries = "{}"
    result_details = "{}"
    result_people = "{}"
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_short     = pool.submit(_translate_short)
        f_summaries = pool.submit(_translate_summaries)
        f_details   = pool.submit(_translate_details)
        f_people    = pool.submit(_translate_people_and_pulse)
        try:
            result_short     = f_short.result()
        except Exception as e:
            print(f"  [Translator-A] failed: {e}")
        try:
            result_summaries = f_summaries.result()
        except Exception as e:
            print(f"  [Translator-B] failed: {e}")
        try:
            result_details   = f_details.result()
        except Exception as e:
            print(f"  [Translator-D] failed: {e}")
        try:
            result_people    = f_people.result()
        except Exception as e:
            print(f"  [Translator-C] failed: {e}")

    # Merge all Hebrew results
    he = _parse(result_short)
    summaries_he = _parse(result_summaries).get("summaries_he", [])
    if summaries_he:
        he["summaries_he"] = summaries_he
    details_he = _parse(result_details).get("details_he", [])
    if details_he:
        he["details_he"] = details_he
    people_parsed = _parse(result_people)
    # A translator that returns real text but parses to {} silently drops every
    # key it owns — on 2026-09-08 Translator-C finished end_turn with 7.7K output
    # tokens and pulse_items_he/people_he/twitter_descs_he/youtube_*_he all
    # vanished with no log line at all. Save the raw text so the next occurrence
    # is diagnosable instead of invisible.
    for _label, _raw, _parsed in (
        ("Translator-A", result_short, he),
        ("Translator-B", result_summaries, _parse(result_summaries)),
        ("Translator-D", result_details, _parse(result_details)),
        ("Translator-C", result_people, people_parsed),
    ):
        if not _parsed and len((_raw or "").strip()) > 40:
            try:
                _dbg = _agent_dir("merger-agent") / "output" / datetime.now().strftime("%Y-%m-%d")
                _dbg.mkdir(parents=True, exist_ok=True)
                _p = _dbg / f"translator_unparsed_{_label}_{datetime.now().strftime('%H%M%S')}.txt"
                _p.write_text(_raw, encoding="utf-8")
                print(f"  ⚠ {_label}: returned {len(_raw)} chars but parsed to empty — raw saved to {_p}")
            except Exception as _e:
                print(f"  ⚠ {_label}: returned {len(_raw)} chars but parsed to empty (raw save failed: {_e})")

    if people_parsed.get("people_he"):
        he["people_he"] = people_parsed["people_he"]
    if people_parsed.get("pulse_items_he"):
        he["pulse_items_he"] = people_parsed["pulse_items_he"]
    if people_parsed.get("youtube_headlines_he"):
        he["youtube_headlines_he"] = people_parsed["youtube_headlines_he"]
    if people_parsed.get("youtube_descs_he"):
        he["youtube_descs_he"] = people_parsed["youtube_descs_he"]
    if people_parsed.get("twitter_descs_he"):
        he["twitter_descs_he"] = people_parsed["twitter_descs_he"]

    try:
        return json.dumps(he, ensure_ascii=False)
    except Exception:
        return result_short


def _step4_publish(merged_json: str, hebrew_json: str, social_briefing: dict = None, youtube_data: list = None, github_data: list = None, xai_data: dict = None) -> dict:
    print("\n[4/4] Publisher — building combined HTML newsletter...")
    result = build_and_save_html(merged_json, hebrew_json, topic="AI", social_data=social_briefing, youtube_data=youtube_data, github_data=github_data, xai_data=xai_data)

    # Save raw JSON too
    html_path = result["saved_to"]
    json_path = html_path.replace(".html", ".json")
    data = _parse(merged_json)
    he   = _parse(hebrew_json)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"source": "merged", "briefing": data, "briefing_he": he}, f, ensure_ascii=False)
    result["json_saved_to"] = json_path
    return result


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def run_pipeline() -> dict:
    """Run the full Merger pipeline.

    Returns:
        {"saved_to": path, "success": True}
    """
    print("=" * 60)
    print(" Merger Agent")
    print(f" {datetime.now().strftime('%B %d, %Y')}")
    print(f" writer={_WRITER_MODEL()}")
    print(f" translator={_TRANSLATOR_MODEL()}")
    print("=" * 60)

    t_start = time.time()

    adk_briefing, px_briefing, rss_briefing, tavily_briefing, social_briefing, enriched_articles, extra_sources, youtube_data, github_data, xai_data = _step1_load_sources()
    # Merge with validation — retry once if JSON is invalid. Saves the failed
    # output to disk first so we can diagnose what went wrong instead of
    # losing it to the retry.
    merged_json = _step2_merge(adk_briefing, px_briefing, rss_briefing, tavily_briefing, social_briefing, enriched_articles, extra_sources)
    parsed = _parse(merged_json)
    if not parsed or not parsed.get("news_items"):
        # MUST be resolved via agent_dir, not a bare relative path. The old
        # literal "merger-agent/output/..." predates the 2026-07-14 move to
        # agents/active/ and, being relative to CWD, CREATED a stray
        # <repo-root>/merger-agent/ directory whenever a merge failed. Because
        # shared.repo_root._SEARCH_BASES probes the repo root FIRST, that empty
        # shadow dir then won find_dir("merger-agent") and every later
        # run_all.py invoked "<root>/merger-agent/run.py" — which does not
        # exist. One failed merge silently disabled the merger for all
        # subsequent runs, and 2026-09-09 shipped an empty briefing that way.
        _fail_path = str(_agent_dir("merger-agent") / "output"
                         / datetime.now().strftime('%Y-%m-%d')
                         / f"merger_failed_{datetime.now().strftime('%H%M%S')}.txt")
        try:
            os.makedirs(os.path.dirname(_fail_path), exist_ok=True)
            with open(_fail_path, "w", encoding="utf-8") as _fh:
                _fh.write(merged_json or "")
        except Exception:
            pass
        # Log the first/last chars so the workflow log shows the shape of the failure.
        _snippet = (merged_json or "")
        _head = _snippet[:200].replace("\n", "\\n")
        _tail = _snippet[-200:].replace("\n", "\\n")
        print(f"  ⚠ Merge output invalid — retrying once. Saved to {_fail_path}")
        print(f"    head: {_head}")
        print(f"    tail: {_tail}")
        merged_json = _step2_merge(adk_briefing, px_briefing, rss_briefing, tavily_briefing, social_briefing, enriched_articles, extra_sources)
        parsed = _parse(merged_json)
        if not parsed or not parsed.get("news_items"):
            raise RuntimeError(f"Merger returned invalid JSON after retry: {repr(merged_json[:200])}")

    # ── Ground published_date in the ACTUAL article, then filter on it ────────
    # This filter used to read item["published_date"] — a string the LLM WRITES,
    # not one it observes. Audited 2026-08-02: the field is essentially always
    # "yesterday" no matter the truth (an AWS post from 2026-07-16 shipped
    # claiming "August 01, 2026"; a Mistral post from 07-08 claimed "July 30"),
    # so a 3-day cutoff was validating a hallucination and 2-3 week old vendor
    # blogs sailed through as today's news. We now fetch the real date from the
    # page (shared/article_date.py) and overwrite the claim before gating.
    #
    # An UNRESOLVABLE date (paywall, 403, no metadata) is kept — we can't prove
    # it's stale — but it is NOT silently relabelled as fresh.
    parsed = _parse(merged_json)
    _items = parsed.get("news_items", [])
    cutoff_date = (datetime.now() - timedelta(days=_MAX_STORY_AGE_DAYS)).date()
    _primaries = [(it.get("urls") or [""])[0] for it in _items]
    try:
        _real = article_date.fetch_many([u for u in _primaries if u])
    except Exception as e:  # never let date resolution break a run
        print(f"  ⚠ article-date resolution failed ({e}); falling back to claimed dates")
        _real = {}

    original_count = len(_items)
    fresh_items = []
    corrected = unresolved = 0
    for item, primary in zip(_items, _primaries):
        real = _real.get(primary)
        if real is None:
            unresolved += 1
            fresh_items.append(item)          # unknown ≠ stale, and ≠ fresh
            item["date_verified"] = False
            continue
        claimed = article_date.parse_us(item.get("published_date", ""))
        if claimed != real:
            corrected += 1
            item["published_date"] = article_date.format_us(real)
        item["date_verified"] = True
        if real >= cutoff_date:
            fresh_items.append(item)
        else:
            age = (datetime.now().date() - real).days
            print(f"  ✂ Dropped stale story ({age}d old, claimed "
                  f"{claimed or '?'}): {item.get('headline', '?')[:70]}")
    if corrected:
        print(f"  📅 Corrected {corrected} fabricated published_date value(s) to the real article date")
    if unresolved:
        print(f"  📅 {unresolved} story/ies had an unresolvable article date (kept, unverified)")
    if len(fresh_items) < original_count:
        parsed["news_items"] = fresh_items
        print(f"  Kept {len(fresh_items)}/{original_count} stories after freshness filter")
    merged_json = json.dumps(parsed, ensure_ascii=False)

    # Enforce URL whitelist — drop any URL the merger invented that isn't in the source briefings.
    # Prevents cross-story URL assignment (e.g. Grok story linking to an Anthropic article).
    def _norm_url(u: str) -> str:
        return (u or "").split("#")[0].rstrip("/").lower()
    whitelist = set()
    for briefing in [adk_briefing, px_briefing, rss_briefing, tavily_briefing, social_briefing]:
        for item in briefing.get("news_items", []):
            for u in item.get("urls", []):
                whitelist.add(_norm_url(u))
    for src in extra_sources:
        for item in src["briefing"].get("news_items", []):
            for u in item.get("urls", []):
                whitelist.add(_norm_url(u))
    for url in enriched_articles.keys():
        whitelist.add(_norm_url(url))

    parsed = _parse(merged_json)
    hallucinated = 0
    deduped = 0
    for item in parsed.get("news_items", []):
        # Whitelist + de-dup in one pass: _norm_url collapses trailing-slash and
        # case variants (e.g. ".../apis/" and ".../apis"), so the same source
        # can't be listed twice on a story.
        kept, dropped, seen = [], [], set()
        for u in item.get("urls", []):
            n = _norm_url(u)
            if n not in whitelist:
                dropped.append(u)
            elif n in seen:
                deduped += 1
            else:
                seen.add(n)
                kept.append(u)
        if dropped:
            hallucinated += len(dropped)
            for u in dropped:
                print(f"  ✂ Hallucinated URL dropped from '{item.get('headline', '?')[:50]}': {u[:80]}")
        item["urls"] = kept
    if hallucinated or deduped:
        merged_json = json.dumps(parsed, ensure_ascii=False)
        if hallucinated:
            print(f"  URL whitelist: stripped {hallucinated} URLs not found in any source briefing")
        if deduped:
            print(f"  URL dedup: collapsed {deduped} duplicate URL(s) (trailing-slash/case variants)")

    # Cross-day dup suppression: drop any story whose entire URL set was already
    # published in the prior 2 days. The merger prompt asks the LLM to avoid
    # deja-vu, but it's a soft instruction — observed today (2026-05-02) that
    # Mistral 3.5 / DeepSeek V4-Pro / Claude Security all resurfaced as
    # near-duplicates of yesterday with no new URL. Any genuine continuation
    # adds at least one new source URL, so "every URL is stale" is a high-
    # confidence "this isn't actually a new development" signal.
    # Widened from 2 → 7 days and from "every URL stale" to "same anchor story".
    # The old rule let a story return on day 3, and let ANY single new URL
    # resurrect it — so Claude Opus 5 ran four days straight, the OpenAI sandbox
    # story five, and 47% of 2026-08-02's briefing had already run in the prior
    # three days. urls[0] is the story's anchor (it also derives the story_id),
    # so a repeat primary means "same story", not "a development".
    prior_urls: set[str] = set()
    prior_primaries: set[str] = set()
    prior_headlines: list = []          # (headline, date) for subject-level dedup
    for delta in range(1, _DEDUP_LOOKBACK_DAYS + 1):
        day = (datetime.now() - timedelta(days=delta)).strftime("%Y-%m-%d")
        try:
            with open(f"docs/data/{day}.json") as fh:
                prior = json.load(fh)
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        for it in prior.get("briefing", {}).get("news_items", []):
            urls = it.get("urls") or []
            for u in urls:
                prior_urls.add(_norm_url(u))
            if urls:
                prior_primaries.add(_norm_url(urls[0]))
            if it.get("headline"):
                prior_headlines.append((it["headline"], day))

    if prior_urls:
        parsed = _parse(merged_json)
        kept_items = []
        suppressed = 0
        for item in parsed.get("news_items", []):
            urls_norm = [_norm_url(u) for u in item.get("urls", [])]
            if not urls_norm:
                kept_items.append(item)
                continue
            fresh_urls = [u for u in urls_norm if u not in prior_urls]
            reason = None
            # Subject-level check FIRST: a rerun arrives with brand-new URLs
            # (a different outlet's article about the same event), so the URL
            # tests below cannot see it. This is what made the briefing "look a
            # lot like the other day" while URL-repeat sat at only 6%.
            _rerun = _story_similarity.find_rerun(item.get("headline", ""), prior_headlines)
            if _rerun:
                _ph, _pday, _score = _rerun
                reason = (f"same story as {_pday} (similarity {_score:.2f}: "
                          f"'{_ph[:52]}')")
            elif not fresh_urls:
                reason = "no new sources"
            elif urls_norm[0] in prior_primaries and len(fresh_urls) < 2:
                # Same anchor article as an earlier day, with at most one added
                # link — a re-run, not a genuine follow-up. Two or more new
                # sources is our bar for "the story actually moved".
                reason = "same primary source as an earlier day"
            if reason:
                suppressed += 1
                print(f"  ✂ Cross-day dup dropped ({reason}): {item.get('headline', '?')[:70]}")
            else:
                kept_items.append(item)
        if suppressed:
            parsed["news_items"] = kept_items
            merged_json = json.dumps(parsed, ensure_ascii=False)
            print(f"  Cross-day URL dedup: dropped {suppressed} story/ies already "
                  f"published in the prior {_DEDUP_LOOKBACK_DAYS} days")

    # Validate URLs — strip broken ones (404, timeouts)
    parsed = _parse(merged_json)
    total_urls = 0
    stripped_urls = 0
    for item in parsed.get("news_items", []):
        valid_urls = []
        for url in item.get("urls", []):
            total_urls += 1
            try:
                resp = requests.head(url, timeout=8, allow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; ai-news-briefing/1.0)"})
                # Only strip on a DEFINITIVE dead-link status (404/410). Everything
                # else — 400/403/405/429/5xx — is almost always a bot-block, rate
                # limit, or HEAD-unsupported server, NOT a missing page. Stripping
                # those false-negatives is what left 3 real stories sourceless on
                # 2026-07-01 (blog.google + businesswire HEAD-timed-out and
                # techcommunity 400'd, yet all three articles existed).
                if resp.status_code in (404, 410):
                    stripped_urls += 1
                    print(f"  ✂ URL {resp.status_code} (dead): {url[:60]}")
                else:
                    valid_urls.append(url)
            except Exception:
                # Timeout / connection error ≠ dead link. Many live articles block
                # or rate-limit HEAD; keep the URL (publish_data re-validates on GET).
                valid_urls.append(url)
                print(f"  ↻ URL HEAD failed, kept (transient): {url[:60]}")
        item["urls"] = valid_urls
        item["source_count"] = len(valid_urls)
    if stripped_urls:
        merged_json = json.dumps(parsed, ensure_ascii=False)
        print(f"  URL validation: {total_urls - stripped_urls}/{total_urls} passed, {stripped_urls} stripped")

    # Backstop — never emit a sourceless story. If the whitelist / cross-day /
    # HEAD-validation passes above stripped every URL from a story, drop the whole
    # story rather than ship a card with no sources (2026-07-01 incident: 3 stories
    # went live with urls:[]). Runs before _step3_translate so the Hebrew arrays
    # are built from surviving items only — no index drift.
    _items = parsed.get("news_items", []) or []
    _sourced = [it for it in _items if it.get("urls")]
    if len(_sourced) != len(_items):
        for it in _items:
            if not it.get("urls"):
                print(f"  ✂ Sourceless story dropped: {it.get('headline', '?')[:70]}")
        parsed["news_items"] = _sourced
        merged_json = json.dumps(parsed, ensure_ascii=False)
        print(f"  Sourceless drop: {len(_sourced)}/{len(_items)} stories kept")

    # Validate community pulse URLs — drop items with broken source_url.
    # Runs before _step3_translate so Hebrew variants are only generated for
    # surviving items (index alignment with pulse_items_he stays intact).
    pulse_items = parsed.get("community_pulse_items", []) or []
    if pulse_items:
        valid_pulse = []
        pulse_dropped = 0
        for item in pulse_items:
            src = item.get("source_url", "")
            keep = True
            if src:
                try:
                    resp = requests.head(src, timeout=8, allow_redirects=True,
                        headers={"User-Agent": "Mozilla/5.0 (compatible; ai-news-briefing/1.0)"})
                    if not (resp.status_code < 400 or resp.status_code in (403, 405)):
                        keep = False
                        print(f"  ✂ Pulse URL {resp.status_code}: {item.get('headline', '?')[:50]} → {src[:60]}")
                except Exception:
                    keep = False
                    print(f"  ✂ Pulse URL timeout: {item.get('headline', '?')[:50]} → {src[:60]}")
            if keep:
                valid_pulse.append(item)
            else:
                pulse_dropped += 1
        if pulse_dropped:
            parsed["community_pulse_items"] = valid_pulse
            merged_json = json.dumps(parsed, ensure_ascii=False)
            print(f"  Pulse URL validation: {len(valid_pulse)}/{len(pulse_items)} kept, {pulse_dropped} dropped")

    # Per-story URL relevance filter — a source URL's path slug must share at
    # least one significant (non-stopword, ≥4 char) token with the story
    # headline, otherwise the reader clicks a "source" and lands on a
    # different topic. Today's incident (2026-05-05): the Amazon/Claude Code
    # rollout story carried an xda-developers link titled
    # "if-claude-code-is-going-away-for-pro-users-cant-recommend-claude-anymore"
    # — vendor-matched but subject-orthogonal. A single required non-vendor
    # token overlap is enough to catch this without blocking legitimate
    # sources (press releases, tweets with slugless URLs are always kept).
    _URL_STOP = {
        "the","a","an","and","or","but","for","with","on","in","at","to","of","is","are","new",
        "html","htm","php","aspx","index","news","article","blog","post","page","story","www","com",
        "co","uk","io","ai","app","apps","read","full","more","view","main",
        # Generic action/slug words that match across unrelated stories. The
        # 2026-05-10 Barrons-NVIDIA-stock slug got attached to an xAI/Colossus
        # story because both headline+slug shared "deal" — vendor-stop and
        # subject-stop on this set keeps that single-token coincidence from
        # validating an off-topic source.
        "deal","deals","news","brief","plan","plans","plan","says","said","told",
        "raise","raised","raises","launch","launched","launches","ship","ships","shipped",
        "debut","debuts","sale","sales","week","month","year","years","day","days","time",
        "ipo","valuation","stock","stocks","price","prices","report","reports","update","updates",
        "partner","partners","partnership","deal-with","based","amid","over",
        # Attribution / confirmation verbs — same class as "says"/"reports" above.
        # On 2026-07-31 the Anthropic cyber-evals story kept a BleepingComputer
        # link about a completely different event (a worldwide Claude OUTAGE)
        # because headline and slug both contained "confirms" — that lone
        # generic verb was the only non-vendor token they shared.
        "confirm","confirms","confirmed","admit","admits","admitted",
        "deny","denies","denied","reveal","reveals","revealed",
        "warn","warns","warned","claim","claims","claimed",
        "unveil","unveils","unveiled","introduce","introduces","introduced",
        "announce","announces","announced","announcement",
    }
    _VENDOR_STOP = {
        "claude","anthropic","openai","gpt","chatgpt","codex","sora",
        "google","gemini","gemma","deepmind",
        "aws","amazon","bedrock","azure","microsoft","copilot","github",
        "meta","llama","xai","grok","nvidia","mistral","apple","siri",
        "cerebras","deepseek","samsung","alibaba","qwen","code",
    }
    def _headline_tokens(h: str) -> set:
        toks = set(re.findall(r"[a-z0-9]{4,}", (h or "").lower()))
        return toks - _URL_STOP
    def _slug_tokens(u: str) -> set:
        # last path segment — usually the SEO slug on news sites
        try:
            path = u.split("://", 1)[-1].split("/", 1)[-1]
            # Keep only the last segment with alphabetic content (drops date dirs like /2026/05/04/)
            segs = [s for s in re.split(r"[/?#]", path) if re.search(r"[a-z]{3,}", s, re.I)]
            slug = segs[-1] if segs else path
        except Exception:
            slug = u
        return set(re.findall(r"[a-z0-9]{4,}", slug.lower())) - _URL_STOP

    parsed = _parse(merged_json)
    total_checked = 0
    total_dropped = 0
    for item in parsed.get("news_items", []):
        h_toks = _headline_tokens(item.get("headline", ""))
        h_non_vendor = h_toks - _VENDOR_STOP
        if not h_toks:
            continue  # headline too generic to score against; leave URLs alone
        kept = []
        vendor_only = []  # vendor-overlap only — eligible for fallback
        for url in item.get("urls", []):
            total_checked += 1
            s_toks = _slug_tokens(url)
            if not s_toks or len(s_toks) <= 2:
                kept.append(url)  # slugless or near-slugless (press release, tweet) — trust
                continue
            # Drop only on zero overlap. Audit on 2026-05-05 showed that
            # requiring a NON-vendor token nuked legitimate sources
            # (e.g. "9to5google gemini-full-redesign" under a Vertex-AI-retirement
            # story, where the headline's non-vendor tokens were ["retires","unveils"]).
            # Zero overlap still catches the xda "claude-code-going-away-pro"
            # mis-attachment because headline+slug must share SOMETHING.
            overlap_all = h_toks & s_toks
            overlap_non_vendor = h_non_vendor & s_toks
            # Keep if ANY overlap exists AND it's either non-vendor OR headline
            # is vendor-dominated (no non-vendor tokens to match against).
            if overlap_non_vendor or (overlap_all and not h_non_vendor):
                kept.append(url)
            elif overlap_all:
                # Vendor-only overlap when headline DOES have non-vendor tokens —
                # normally the wrong-topic signal (xda case), but hold in reserve:
                # the filter uses exact token matching and can't handle synonyms
                # (e.g. "earnings" ≠ "revenue" for an NVIDIA financial story).
                # If this URL ends up being the only evidence, we restore it below.
                total_dropped += 1
                vendor_only.append(url)
                print(f"  ✂ Vendor-only URL (tentative) from '{item.get('headline','')[:50]}': {url[:80]}")
            else:
                total_dropped += 1
                print(f"  ✂ Irrelevant URL dropped from '{item.get('headline','')[:50]}': {url[:80]}")
        # Fallback: if the filter left a story sourceless but we had vendor-matched
        # URLs, restore them. A vendor-matched source from a credible briefing is
        # better than no source; the LLM's URL-VALIDATION GATE already dropped the
        # clearly-wrong ones before we even see them here.
        if not kept and vendor_only:
            kept = vendor_only
            total_dropped -= len(vendor_only)
            print(f"  ↩ Relevance fallback: restored {len(vendor_only)} vendor-matched URL(s) for '{item.get('headline','')[:50]}'")
        item["urls"] = kept
        item["source_count"] = len(kept)
    if total_dropped:
        merged_json = json.dumps(parsed, ensure_ascii=False)
        print(f"  URL relevance filter: kept {total_checked - total_dropped}/{total_checked}, dropped {total_dropped}")

    # ── Language / edition ordering ────────────────────────────────────────
    # urls[0] is the PRIMARY source the card links to, so it must not be a
    # translated regional edition when an English original is available. On
    # 2026-07-31 the Anthropic cyber-evals story linked
    # nytimes.com/es/2026/07/30/espanol/negocios/anthropic-hackeo.html as its
    # primary — a Spanish edition of an English NYT piece. Nothing anywhere
    # looked at language: the only language-aware code was a report-only audit
    # in publish_data.py that tested TLDs (.cn/.ru/.jp/...), which a
    # path-localized .com edition sails straight past.
    #
    # This is a STABLE sort, so the first-party-first ordering the prompt
    # produces is preserved among URLs of the same tier. Localized editions are
    # demoted, never dropped — a translated source still beats no source.
    _LOCALIZED_PATH_RE = re.compile(
        r"/(?:es|fr|de|it|pt|pt-br|ja|ko|ru|ar|he|tr|nl|pl|sv|id|vi|th|hi"
        r"|zh|zh-hans|zh-hant|espanol|deutsch|francais|portugues|italiano)(?:/|$)",
        re.I,
    )
    _NON_EN_TLD_RE = re.compile(
        r"://[^/]*\.(?:cn|ru|jp|kr|de|fr|es|it|br|nl|pl|tr|cz|se|no|fi|dk|gr|il|in|vn|th|id)(?:[:/]|$)",
        re.I,
    )

    def _is_localized_edition(u: str) -> bool:
        try:
            path = "/" + urllib.parse.urlsplit(u).path.lstrip("/")
        except Exception:
            path = u
        return bool(_LOCALIZED_PATH_RE.search(path) or _NON_EN_TLD_RE.search(u or ""))

    _demoted = 0
    for item in parsed.get("news_items", []):
        urls = item.get("urls") or []
        if len(urls) < 2:
            continue
        localized = [u for u in urls if _is_localized_edition(u)]
        if not localized or len(localized) == len(urls):
            continue  # nothing to demote, or everything is localized (leave as-is)
        reordered = [u for u in urls if not _is_localized_edition(u)] + localized
        if reordered != urls:
            _demoted += 1
            print(f"  🌐 Demoted localized edition below English source for "
                  f"'{item.get('headline','')[:50]}': {urls[0][:70]}")
            item["urls"] = reordered
    if _demoted:
        merged_json = json.dumps(parsed, ensure_ascii=False)
        print(f"  Language ordering: {_demoted} story/stories re-ordered to an English primary")

    # TLDR orphan-bullet guard + index-binding — every tldr bullet must map to
    # a news_item, otherwise a click on the bullet card in the UI lands on the
    # wrong story (2026-05-05: "Google webhooks for Gemini API" bullet with no
    # matching story → frontend matcher picked the next Google story →
    # unrelated headline). The contract: bullet text ↔ a SPECIFIC news_item.
    #
    # We also emit tldr_story_indices[i] = index of the matching news_item,
    # preferring the LLM's own index (it knows what each bullet is ABOUT) but
    # only when that index survives shared/tldr_binding's scoring. This replaces
    # the frontend's brittle vendor+keyword scoring (2026-05-12: "typosquatted
    # 'OpenAI Privacy Filter' on Hugging Face" was getting routed to OpenAI's
    # shopping-ads story on a +100 subject-vendor bonus).
    #
    # Running BEFORE the translator matters: dropping an orphan bullet here keeps
    # tldr and tldr_he the same length by construction.
    parsed = _parse(merged_json)
    tldr = parsed.get("tldr", [])
    items = parsed.get("news_items", [])
    if tldr and items:
        from shared.tldr_binding import bind_bullets, describe, story_text
        bound = bind_bullets(tldr, [story_text(it) for it in items],
                             parsed.get("tldr_story_indices"))
        kept_tldr: list[str] = []
        kept_indices: list[int] = []
        for bullet, (idx, why, score) in zip(tldr, bound):
            if idx is None:
                print(f"  ✂ Orphan TLDR bullet dropped (no matching story, best {score:.1f}): {bullet[:80]}")
                continue
            if why == "overlap":
                print(f"  ↻ TLDR bullet re-bound to '{items[idx].get('headline','')[:50]}': {bullet[:60]}")
            kept_tldr.append(bullet)
            kept_indices.append(idx)
        parsed["tldr"] = kept_tldr
        parsed["tldr_story_indices"] = kept_indices
        merged_json = json.dumps(parsed, ensure_ascii=False)
        print(f"  TLDR guard: kept {len(kept_tldr)}/{len(tldr)} bullets ({describe(bound)})")

    try:
        hebrew_json = _step3_translate(merged_json, social_data=social_briefing, youtube_data=youtube_data, xai_data=xai_data)
    except Exception as e:
        print(f"  [Translator] failed ({e}) — publishing without Hebrew")
        hebrew_json = "{}"
    result       = _step4_publish(merged_json, hebrew_json, social_briefing=social_briefing, youtube_data=youtube_data, github_data=github_data, xai_data=xai_data)

    elapsed = time.time() - t_start
    print(f"\n{'='*60}")
    print(f" Done in {elapsed:.0f}s")
    print(f" Output: {result['saved_to']}")
    print("=" * 60)

    # Save usage report
    if _usage_log:
        # Timestamped filename so multi-run days don't overwrite prior runs.
        usage_path = os.path.join(os.path.dirname(result["saved_to"]), f"usage_{datetime.now().strftime('%H%M%S')}.json")
        total_in = sum(u["input_tokens"] for u in _usage_log)
        total_out = sum(u["output_tokens"] for u in _usage_log)
        total_cost = sum(u.get("cost_usd", 0) for u in _usage_log)
        api = "Anthropic (subscription)" if _VIA_CC() else "Anthropic"
        with open(usage_path, "w") as f:
            json.dump({"agent": "merger", "api": api, "total_input_tokens": total_in, "total_output_tokens": total_out, "total_cost_usd": round(total_cost, 4), "calls": _usage_log}, f, indent=2)
        print(f" Usage: {total_in:,} in + {total_out:,} out tokens, ~${total_cost:.4f} ({len(_usage_log)} calls)")

    # Write daily marker when subscription path ran successfully, so the
    # scheduled CI run can skip the merger step and reuse this output.
    if _VIA_CC() and _usage_log:
        marker_dir = Path(result["saved_to"]).parent
        marker = marker_dir / ".via_subscription.done"
        marker.write_text(json.dumps({
            "completed_at": datetime.now().isoformat(timespec="seconds"),
            "model": _CC_MODEL(),
            "effort": _CC_EFFORT(),
            "merged_output": Path(result["saved_to"]).name,
            "total_input_tokens": sum(u["input_tokens"] for u in _usage_log),
            "total_output_tokens": sum(u["output_tokens"] for u in _usage_log),
            "calls": len(_usage_log),
        }, indent=2))
        print(f" Marker: {marker.relative_to(_ROOT)}")

    return result
