"""
Automatic speaker voice-matching & emotion estimation for HindiDub.
Analyzes each dialogue segment of the original video audio (pitch F0,
energy, speaking rate, punctuation) to pick matching Hindi edge-tts
voices and prosody:
- Girl / Female -> hi-IN-SwaraNeural
- Child / Young -> hi-IN-SwaraNeural (higher pitch)
- Male          -> hi-IN-MadhurNeural
- Elder Male/Female -> deeper pitch + calmer pace
- Emotion shifts (excited/loud, calm/sad, question) -> rate/pitch/volume
"""

from __future__ import annotations

import numpy as np
import soundfile as sf

MALE_VOICE = "hi-IN-MadhurNeural"
FEMALE_VOICE = "hi-IN-SwaraNeural"


def _clamp(val: float, lo: float, hi: float) -> int:
    return int(round(max(lo, min(hi, val))))


def _fmt_pct(val: int) -> str:
    return f"+{val}%" if val >= 0 else f"{val}%"


def _fmt_hz(val: int) -> str:
    return f"+{val}Hz" if val >= 0 else f"{val}Hz"


def _estimate_f0(seg: np.ndarray, sr: int) -> float:
    """Estimate median voiced pitch (Hz) for a short mono audio clip."""
    if len(seg) < int(sr * 0.12):
        return 0.0
    try:
        import librosa
        # Downsample lightly for speed if > 16 kHz
        if sr > 16000:
            step = sr // 16000
            seg = seg[::step]
            sr = sr // step
        rms = float(np.sqrt(np.mean(seg ** 2) + 1e-12))
        if rms < 0.008:
            return 0.0
        f0 = librosa.yin(seg, fmin=65, fmax=420, sr=sr, frame_length=1024, hop_length=256)
        valid = f0[np.isfinite(f0) & (f0 > 70) & (f0 < 400)]
        if len(valid) < 3:
            return 0.0
        return float(np.median(valid))
    except Exception:
        return 0.0


def analyze_cues(orig_wav: str, cues: list[dict], fallback_voice: str = MALE_VOICE) -> list[dict]:
    """
    Return one profile dict per cue:
    {"voice": ..., "rate": "+0%", "pitch": "+0Hz", "volume": "+0%", "tag": "female|male|elder|child", "emotion": "..."}
    """
    try:
        audio, sr = sf.read(str(orig_wav), dtype="float32")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
    except Exception:
        return [
            {"voice": fallback_voice, "rate": "+0%", "pitch": "+0Hz", "volume": "+0%", "tag": "default", "emotion": "neutral"}
            for _ in cues
        ]

    # Measure RMS energy across all cues for relative loudness/emotion
    rms_list: list[float] = []
    segs: list[np.ndarray] = []
    n = len(audio)
    for c in cues:
        a = max(0, min(int(c["start"] * sr), n))
        b = max(a, min(int(c["end"] * sr), n))
        seg = audio[a:b]
        segs.append(seg)
        rms_list.append(float(np.sqrt(np.mean(seg ** 2) + 1e-12)) if len(seg) > 0 else 1e-6)

    med_db = float(20.0 * np.log10(max(np.median(rms_list), 1e-6))) if rms_list else -30.0
    counts = {"male": 0, "female": 0, "elder": 0, "child": 0}
    profiles: list[dict] = []

    for c, seg, rms in zip(cues, segs, rms_list):
        txt = c.get("text", "").strip()
        dur = max(0.3, float(c["end"]) - float(c["start"]))
        cps = len(txt) / dur
        db_rel = float(20.0 * np.log10(max(rms, 1e-6)) - med_db)
        f0 = _estimate_f0(seg, sr)

        rate_adj = 0.0
        pitch_adj = 0.0
        vol_adj = 0.0
        emotion = "neutral"

        # Gender / Age selection from pitch + speaking pace
        if f0 >= 245.0:
            voice = FEMALE_VOICE
            tag = "child"
            pitch_adj += 14.0
        elif f0 >= 165.0:
            voice = FEMALE_VOICE
            if cps < 7.5 and dur >= 1.8:
                tag = "elder"
                pitch_adj -= 10.0
                rate_adj -= 10.0
            else:
                tag = "female"
        elif f0 > 0.0:
            voice = MALE_VOICE
            if cps < 7.5 and dur >= 1.8:
                tag = "elder"
                pitch_adj -= 15.0
                rate_adj -= 12.0
            else:
                tag = "male"
        else:
            voice = fallback_voice
            tag = "female" if fallback_voice == FEMALE_VOICE else "male"

        counts[tag] = counts.get(tag, 0) + 1

        # Emotion prosody from energy + punctuation
        if "!" in txt or db_rel > 4.5:
            emotion = "excited"
            rate_adj += 6.0
            pitch_adj += 6.0
            vol_adj += 8.0
        elif ("..." in txt or "…" in txt) or db_rel < -4.5:
            emotion = "soft"
            rate_adj -= 8.0
            pitch_adj -= 4.0
            vol_adj -= 5.0
        elif "?" in txt:
            emotion = "question"
            pitch_adj += 4.0

        profiles.append({
            "voice": voice,
            "rate": _fmt_pct(_clamp(rate_adj, -20, 20)),
            "pitch": _fmt_hz(_clamp(pitch_adj, -25, 25)),
            "volume": _fmt_pct(_clamp(vol_adj, -15, 20)),
            "tag": tag,
            "emotion": emotion,
        })

    print(
        f"      Auto-voice match: {counts['male']} male, {counts['female']} female, "
        f"{counts['elder']} elder, {counts['child']} child",
        flush=True,
    )
    return profiles
