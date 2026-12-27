"""Hebrew TTS via local BlueTTS ("adam" voice) — Koby picked it over Google
Chirp3 / edge-tts Avri in an A/B on 2026-12-27.

BlueTTS lives in its own uv project (~/tools/bluetts-src/repo, onnxruntime +
blue_onnx), not in this repo's venv, so `synthesize()` runs this same file as a
subprocess under that project. ~6x realtime on CPU: a ~1.4k-char story detail
takes ~18s. Output matches the rest of the site's audio: MP3, mono, 24 kHz, 48 kbps.

    from shared.bluetts import synthesize
    ok = synthesize("טקסט", Path("out.mp3"))
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

BLUETTS_REPO = Path(os.environ.get("BLUETTS_REPO", Path.home() / "tools" / "bluetts-src" / "repo"))
VOICE = os.environ.get("BLUETTS_VOICE_HE", "adam")
LEXICON = Path(__file__).with_name("he_tts_lexicon.json")


def apply_lexicon(text: str) -> str:
    """Respell English brand names the Hebrew voice mangles ("Anthropic" came
    out as "N-THrapic"). Map lives in he_tts_lexicon.json; audio text only."""
    try:
        terms = {k: v for k, v in json.loads(LEXICON.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    except Exception:
        return text
    if not terms:
        return text
    pattern = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(k) for k in sorted(terms, key=len, reverse=True)) + r")(?![A-Za-z])", re.I)
    lower = {k.lower(): v for k, v in terms.items()}
    return pattern.sub(lambda m: lower[m.group(1).lower()], text)


def synthesize(text: str, out_path: Path, voice: str = VOICE, lang: str = "he") -> bool:
    """Write `text` as an MP3 at `out_path`. False on any failure (caller falls back)."""
    text = (text or "").strip()
    if not text or not BLUETTS_REPO.is_dir():
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run(
            ["uv", "run", "--project", str(BLUETTS_REPO), "python", __file__, str(out_path), voice, lang],
            input=apply_lexicon(text) if lang == "he" else text, text=True, capture_output=True, timeout=600,
        )
    except Exception as e:
        print(f"  BlueTTS failed for {out_path.name}: {e}")
        return False
    if r.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        print(f"  BlueTTS failed for {out_path.name}: rc={r.returncode} {r.stderr.strip()[-300:]}")
        out_path.unlink(missing_ok=True)
        return False
    print(f"  TLDR audio: wrote {out_path.name} ({out_path.stat().st_size / 1024:.0f} KB, voice=bluetts-{voice})")
    return True


def _worker(out_path: str, voice: str, lang: str) -> None:
    # Runs inside the BlueTTS uv project. Text arrives on stdin.
    import soundfile as sf
    from blue_onnx import BlueTTS

    tts = BlueTTS(onnx_dir=str(BLUETTS_REPO / "bluev3_onnx" / "onnx"),
                  style_json=str(BLUETTS_REPO / "voices" / f"{voice}.json"))
    samples, sr = tts.synthesize(sys.stdin.read(), lang=lang)
    wav = f"{out_path}.wav"
    sf.write(wav, samples, sr)
    try:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav,
                        "-ac", "1", "-ar", "24000", "-b:a", "48k", out_path], check=True)
    finally:
        Path(wav).unlink(missing_ok=True)


if __name__ == "__main__":
    _worker(*sys.argv[1:4])
