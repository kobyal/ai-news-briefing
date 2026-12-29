#!/usr/bin/env python3
"""Run all agents: source agents in parallel, then Merger.

Usage:
    python run_all.py                 # all agents + Merger
    python run_all.py --merge-only    # only Merger (reuses latest outputs)
    python run_all.py --skip xai rss  # skip specific agents
    python run_all.py --only adk tavily merger  # run ONLY these agents
"""
import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

# Resolve agents wherever they live (agents/active, agents/inactive, ...).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from shared.repo_root import agent_dir  # noqa: E402

# ── Agent registry: name → (agent dir name, cost tier, API) ───────────────
# The dir name is resolved to its actual location via agent_dir(), so agents
# can be moved (top level → agents/active/, etc.) without touching this file.
AGENTS = {
    # Core source agents
    "adk":        ("adk-news-agent",          "paid",  "Google Gemini API"),
    "perplexity": ("perplexity-news-agent",   "paid",  "Perplexity API"),
    "rss":        ("rss-news-agent",          "paid",  "RSS/HN/HF feeds + claude -p (subscription)"),
    "tavily":     ("tavily-news-agent",       "paid",  "Tavily + Anthropic (haiku)"),
    # Supplemental agents
    "article":    ("article-reader-agent",    "cheap", "Jina (free tier)"),
    "youtube":    ("youtube-news-agent",      "free",  "YouTube Data API (free quota)"),
    "github":     ("github-trending-agent",   "free",  "GitHub API (free)"),
    "xai":        ("xai-twitter-agent",       "paid",  "xAI Grok-4 — parked in agents/inactive/ (disabled)"),
    "twitter":    ("twitter-agent",           "free",  "X GraphQL direct (no API key)"),
    "linkedin":   ("linkedin-agent",          "paid",  "Apify HarvestAPI (~$0.04/day for 31 profiles)"),
    # Merger (always runs last)
    "merger":     ("merger-agent",            "paid",  "Anthropic Claude"),
}

def _is_inactive(name: str) -> bool:
    """True when the agent's dir resolves under agents/inactive/ (parked)."""
    return "inactive" in agent_dir(AGENTS[name][0]).parts


AGENT_DISPLAY = {
    "adk": "ADK News Agent", "perplexity": "Perplexity News Agent",
    "rss": "RSS News Agent", "tavily": "Tavily News Agent",
    "article": "Article Reader Agent",
    "youtube": "YouTube News Agent", "github": "GitHub Trending Agent",
    "xai": "xAI Twitter Agent", "twitter": "Twitter Agent",
    "linkedin": "LinkedIn Agent", "merger": "Merger Agent",
}


def _run(script: Path, label: str) -> bool:
    print(f"\n{'='*60}")
    print(f"  Running: {label}")
    print(f"  Script:  {script}")
    print("=" * 60)
    result = subprocess.run(
        [sys.executable, str(script)], cwd=script.parent,
        stderr=subprocess.PIPE, text=True,
    )
    if result.returncode != 0:
        print(f"\n[ERROR] {label} failed (exit {result.returncode})")
        if result.stderr:
            print(f"STDERR:\n{result.stderr[-2000:]}")
        return False
    return True


def _run_parallel(agents: list[tuple[Path, str]]) -> dict[str, bool]:
    if not agents:
        return {}

    print(f"\n{'='*60}")
    print(f"  Launching {len(agents)} agents in parallel...")
    print("=" * 60)

    # Stream each child's output LIVE with a [label] prefix instead of buffering
    # it until the agent exits (the old communicate() approach hid in-flight
    # hangs — 2026-06-25: a source agent ran 1h46m and we couldn't see which
    # call was stalling until it was over). A reader thread per child pumps its
    # stdout line-by-line; paired with local-cycle.sh's per-line wall-clock
    # timestamper, a stalled agent is now visible in real time.
    def _pump(label, proc):
        try:
            for line in proc.stdout:
                print(f"  [{label}] {line}", end="", flush=True)
        except Exception:
            pass

    procs = []
    t0 = time.time()
    for script, label in agents:
        proc = subprocess.Popen(
            [sys.executable, str(script)],
            cwd=script.parent,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            bufsize=1,  # line-buffered so streaming is prompt
        )
        t = threading.Thread(target=_pump, args=(label, proc), daemon=True)
        t.start()
        procs.append((label, proc, t))
        print(f"  ▶  {label}  (pid {proc.pid})  +{time.time()-t0:.0f}s", flush=True)

    print(flush=True)
    TIMEOUT = int(os.environ.get("AGENT_TIMEOUT", "1200"))

    # proc.wait(timeout=) uses a monotonic clock that pauses while macOS sleeps,
    # so an agent hung across a lid-close never timed out (2026-12-26: +21347s).
    # Poll against the wall clock instead.
    def _wait_wall(proc, timeout):
        deadline = time.time() + timeout
        while proc.poll() is None:
            if time.time() > deadline:
                raise subprocess.TimeoutExpired(proc.args, timeout)
            time.sleep(2)

    results = {}
    for label, proc, t in procs:
        try:
            _wait_wall(proc, TIMEOUT)
            ok = proc.returncode == 0
            status = "✓" if ok else "✗ FAILED"
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            ok = False
            status = f"✗ TIMEOUT (>{TIMEOUT}s)"
        t.join(timeout=10)  # let the pump drain remaining buffered lines
        elapsed = time.time() - t0
        results[label] = ok
        print(f"\n{'='*60}", flush=True)
        print(f"  {status}  {label}  (+{elapsed:.0f}s wall clock)", flush=True)
        print("=" * 60, flush=True)

    return results


def main():
    parser = argparse.ArgumentParser(description="Run AI news agent pipelines")
    parser.add_argument("--merge-only", action="store_true", help="Only run the Merger")
    parser.add_argument("--skip", nargs="*", default=[], metavar="AGENT",
                        help=f"Skip these agents. Choices: {', '.join(AGENTS.keys())}")
    parser.add_argument("--only", nargs="*", default=[], metavar="AGENT",
                        help="Run ONLY these agents (+ merger). Choices: same as --skip")
    parser.add_argument("--free-only", action="store_true",
                        help="Run only free/cheap agents (skip all paid APIs)")
    parser.add_argument("--list", action="store_true", help="List all agents and their cost tiers")
    args = parser.parse_args()

    if args.list:
        print(f"\n{'Agent':<14} {'Tier':<6} {'API Cost'}")
        print("-" * 50)
        for name, (_, tier, api) in AGENTS.items():
            icon = {"free": "🟢", "cheap": "🟡", "paid": "🔴"}[tier]
            note = "  [inactive — skipped unless --only]" if _is_inactive(name) else ""
            print(f"  {icon} {name:<12} {tier:<6} {api}{note}")
        return

    if args.merge_only:
        _run(agent_dir("merger-agent") / "run.py", "Merger Agent")
        return

    skip = set(args.skip)

    # Determine which agents to run
    if args.only:
        enabled = set(args.only)
        enabled.discard("merger")  # merger runs separately
    elif args.free_only:
        enabled = {name for name, (_, tier, _) in AGENTS.items() if tier in ("free", "cheap")}
        enabled.add("merger")  # merger always runs
    else:
        enabled = set(AGENTS.keys())

    enabled -= skip
    enabled.discard("merger")  # merger runs after all others

    # Agents parked under agents/inactive/ never run by default (their dir still
    # resolves, so the registry alone would launch them); --only forces one.
    for name in sorted(enabled):
        if _is_inactive(name) and name not in args.only:
            print(f"  Skipping {name}: parked in agents/inactive/ (use --only {name} to force)")
            enabled.discard(name)

    # Build parallel list (everything except merger)
    agents = []
    for name in AGENTS:
        if name == "merger":
            continue
        if name in enabled:
            script = agent_dir(AGENTS[name][0]) / "run.py"
            agents.append((script, AGENT_DISPLAY[name]))

    if agents:
        skipped = set(AGENTS.keys()) - enabled - {"merger"}
        if skipped:
            print(f"\n  Skipping: {', '.join(sorted(skipped))}")

        results = _run_parallel(agents)
        failed = [label for label, ok in results.items() if not ok]
        if failed:
            print(f"\n[WARNING] Failed: {', '.join(failed)} — continuing with available outputs")

    # Merger always runs (unless explicitly skipped)
    if "merger" not in skip:
        _run(agent_dir("merger-agent") / "run.py", "Merger Agent")


if __name__ == "__main__":
    main()
