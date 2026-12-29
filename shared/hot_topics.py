"""External "what's hot" input: data/hot/<YYYY-MM-DD>.json, written by
agents/active/hot-agent as step [0/6] of local-cycle.sh (since 2026-12-29;
before that cicero, Koby's WhatsApp-room assistant, dropped it nightly) from
the AI WhatsApp groups + X/LinkedIn/RSS — topics and links only, no names.

    {"date": "2026-12-28", "source": "external-hot", "generated_at": "...",
     "topics": [{"topic": "...", "vendor": "anthropic", "rank": 1,
                 "summary": "optional one line", "links": [{"url": "...", "title": "..."}]}]}

Only today's file is read (never an older one), so a missed drop means no hot
block rather than stale topics. Used by the merger (as an extra source) and by
publish_data (as `hot` in docs/data/<date>.json).
"""
import json
from datetime import date

from shared.repo_root import repo_root


def load_hot_topics(day: str | None = None) -> list[dict]:
    day = day or date.today().isoformat()
    path = repo_root() / "data" / "hot" / f"{day}.json"
    try:
        topics = json.loads(path.read_text(encoding="utf-8")).get("topics") or []
    except (OSError, ValueError):
        return []
    out = []
    for t in topics:
        links = [l for l in (t.get("links") or []) if isinstance(l, dict) and str(l.get("url", "")).startswith("http")]
        if t.get("topic") and links:
            out.append({**t, "links": links})
    return sorted(out, key=lambda t: t.get("rank") or 999)
