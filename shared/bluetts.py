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


_ONES = ["", "אחת", "שתיים", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע"]
_TEENS = ["עשר", "אחת עשרה", "שתים עשרה", "שלוש עשרה", "ארבע עשרה", "חמש עשרה",
          "שש עשרה", "שבע עשרה", "שמונה עשרה", "תשע עשרה"]
_TENS = ["", "", "עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים"]
_HUNDREDS = ["", "מאה", "מאתיים", "שלוש מאות", "ארבע מאות", "חמש מאות",
             "שש מאות", "שבע מאות", "שמונה מאות", "תשע מאות"]
_SCALE = {"T": "טריליון", "B": "מיליארד", "M": "מיליון"}


def _he_number(n: int) -> str:
    """0-999 as Hebrew words ("חמש מאות ועשרים")."""
    if n == 0:
        return "אפס"
    parts = [_HUNDREDS[n // 100]] if n >= 100 else []
    r = n % 100
    if 10 <= r < 20:
        parts.append(_TEENS[r - 10])
    else:
        parts += [w for w in (_TENS[r // 10], _ONES[r % 10]) if w]
    if len(parts) > 1:
        parts[-1] = "ו" + parts[-1]
    return " ".join(parts)


def _expand_scaled(m: re.Match) -> str:
    whole, frac, scale = m.group(1), m.group(2), _SCALE[m.group(3).upper()]
    if int(whole) > 999:
        return m.group(0)
    if not frac and whole == "1":
        return scale
    if not frac and whole == "2":
        return f"שני {scale}"
    words = _he_number(int(whole))
    if frac:
        words += " נקודה " + " ".join(_he_number(int(d)) for d in frac)
    return f"{words} {scale}"


def expand_numbers(text: str) -> str:
    """"1.8T" / "500B" / "7M" → Hebrew words: the voice read 500B as "5.0.0 בי"
    and 3.6T as "3.60" (cicero's whisper check, 2026-12-29)."""
    return re.sub(r"(?<![A-Za-z0-9.])(\d{1,3})(?:\.(\d+))?([TBM])(?![A-Za-z0-9])", _expand_scaled, text)


def apply_lexicon(text: str) -> str:
    """Respell English brand names the Hebrew voice mangles ("Anthropic" came
    out as "N-THrapic"). Map lives in he_tts_lexicon.json; audio text only.
    An empty value drops the term (and any "()" it leaves)."""
    text = expand_numbers(text)
    try:
        terms = {k: v for k, v in json.loads(LEXICON.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    except Exception:
        return text
    if not terms:
        return text
    pattern = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(k) for k in sorted(terms, key=len, reverse=True)) + r")(?![A-Za-z])", re.I)
    lower = {k.lower(): v for k, v in terms.items()}
    text = pattern.sub(lambda m: lower[m.group(1).lower()], text)
    return re.sub(r" ?\(\s*\)", "", text)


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
