"""
HindiDub Audio Mastering & DSP Module
Standalone port of proven DSP rules from Audio_System/3-Audio Processing:
- soxr HQ resampling to 44.1 kHz stereo float32
- 88 Hz HPF + 150-350 Hz de-mud + dynamic split-band de-esser (5.5-8.0 kHz)
- Speech-clarity presence lift (1.8-3.8 kHz) + cosine anti-click fades
- Voice-aware smooth ducking on background audio (50 ms attack / 220 ms release)
- Background low-mid / speech-band carving so Hindi speech stays clear
- Gentle stereo-linked master bus glue compressor (25 ms / 220 ms)
- Two-pass FFmpeg loudnorm (-14.5 LUFS, -1.5 dBTP true-peak ceiling)
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, sosfiltfilt

TARGET_SR = 44100


def resample_hq(audio: np.ndarray, src_sr: int, dst_sr: int = TARGET_SR) -> np.ndarray:
    """High-quality resampling via soxr (HQ)."""
    arr = np.asarray(audio, dtype=np.float32)
    if src_sr == dst_sr or len(arr) == 0:
        return arr
    return soxr.resample(arr, src_sr, dst_sr, quality="HQ").astype(np.float32)


def to_stereo(audio: np.ndarray) -> np.ndarray:
    """Convert mono or multi-channel float32 array to (N, 2) stereo."""
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        return np.column_stack([arr, arr])
    if arr.shape[1] == 1:
        return np.column_stack([arr[:, 0], arr[:, 0]])
    return arr[:, :2]


def apply_cosine_fades(audio: np.ndarray, sr: int, fade_in_ms: float = 60.0, fade_out_ms: float = 95.0) -> np.ndarray:
    """Raised-cosine anti-click fades at clip boundaries."""
    out = audio.copy()
    n = len(out)
    if n < 4:
        return out
    fi = min(int(sr * fade_in_ms / 1000.0), n // 4)
    fo = min(int(sr * fade_out_ms / 1000.0), n // 4)
    if fi > 1:
        ramp = (0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, fi, dtype=np.float32)))
        out[:fi] *= ramp[:, None] if out.ndim > 1 else ramp
    if fo > 1:
        ramp = (0.5 + 0.5 * np.cos(np.linspace(0.0, np.pi, fo, dtype=np.float32)))
        out[-fo:] *= ramp[:, None] if out.ndim > 1 else ramp
    return out


def dynamic_deess(audio: np.ndarray, sr: int, threshold_db: float = -30.5, max_red_db: float = 8.0) -> np.ndarray:
    """Dynamic split-band de-esser (5.5-8.0 kHz): reduces sibilance spikes only."""
    if len(audio) < 64 or sr <= 16500:
        return audio
    try:
        sos_bp = butter(2, [5500.0 / (sr * 0.5), 8000.0 / (sr * 0.5)], btype="bandpass", output="sos")
        sib = sosfiltfilt(sos_bp, audio, axis=0).astype(np.float32)
        win = max(8, int(sr * 0.015))
        sib_pow = np.mean(sib ** 2, axis=1) if sib.ndim > 1 else (sib ** 2)
        env_rms = np.sqrt(np.maximum(uniform_filter1d(sib_pow, size=win), 1e-12))
        env_db = 20.0 * np.log10(env_rms)
        over_db = np.maximum(0.0, env_db - threshold_db)
        red_db = np.minimum(max_red_db, over_db * 0.55)
        duck = (10.0 ** (-red_db / 20.0)).astype(np.float32)
        if audio.ndim > 1:
            return (audio - sib + sib * duck[:, None]).astype(np.float32)
        return (audio - sib + sib * duck).astype(np.float32)
    except Exception:
        return audio


def shape_voice_clip(audio: np.ndarray, sr: int = TARGET_SR) -> np.ndarray:
    """Clean Hindi voice segment: HPF, de-mud, cosine fades, de-esser, clarity lift."""
    x = to_stereo(audio)
    if len(x) < 64:
        return x
    nyq = sr * 0.5
    try:
        sos_hp = butter(3, 88.0 / nyq, btype="highpass", output="sos")
        x = sosfiltfilt(sos_hp, x, axis=0).astype(np.float32)
    except Exception:
        pass
    try:
        sos_mud = butter(2, [150.0 / nyq, 350.0 / nyq], btype="bandstop", output="sos")
        x = (0.48 * x + 0.52 * sosfiltfilt(sos_mud, x, axis=0)).astype(np.float32)
    except Exception:
        pass
    x = apply_cosine_fades(x, sr, fade_in_ms=60.0, fade_out_ms=95.0)
    x = dynamic_deess(x, sr, threshold_db=-30.5, max_red_db=8.0)
    try:
        sos_pres = butter(2, [1800.0 / nyq, 3800.0 / nyq], btype="bandpass", output="sos")
        x = (x + 0.15 * sosfiltfilt(sos_pres, x, axis=0)).astype(np.float32)
    except Exception:
        pass
    return x


def carve_background(bg: np.ndarray, sr: int = TARGET_SR) -> np.ndarray:
    """Carve low-mid & speech-presence bands from background so Hindi dub sits clearly."""
    x = to_stereo(bg)
    if len(x) < 64:
        return x
    nyq = sr * 0.5
    try:
        sos_mud = butter(2, [180.0 / nyq, 380.0 / nyq], btype="bandstop", output="sos")
        x = (0.55 * x + 0.45 * sosfiltfilt(sos_mud, x, axis=0)).astype(np.float32)
        sos_vp = butter(2, [1000.0 / nyq, 3500.0 / nyq], btype="bandstop", output="sos")
        x = (0.55 * x + 0.45 * sosfiltfilt(sos_vp, x, axis=0)).astype(np.float32)
    except Exception:
        pass
    return x


def apply_ducking(
    bg: np.ndarray,
    sr: int,
    voice_intervals: list[tuple[float, float]],
    duck_db: float = -12.0,
    attack_ms: float = 50.0,
    release_ms: float = 220.0,
) -> np.ndarray:
    """Smooth voice-aware ducking on background audio during Hindi speech intervals."""
    if len(bg) == 0 or not voice_intervals:
        return bg
    out = bg.copy()
    n = len(out)
    duck_lin = float(10.0 ** (duck_db / 20.0))
    target = np.ones(n, dtype=np.float32)
    for start_s, end_s in voice_intervals:
        a = max(0, min(int(start_s * sr), n))
        b = max(a, min(int(end_s * sr), n))
        if a < b:
            target[a:b] = np.minimum(target[a:b], duck_lin)

    atk_n = max(1, int(sr * attack_ms / 1000.0))
    rel_n = max(1, int(sr * release_ms / 1000.0))
    atk_c = float(np.exp(-1.0 / atk_n))
    rel_c = float(np.exp(-1.0 / rel_n))

    # Block-rate envelope (every 2 ms) for fast execution on long videos
    step = max(1, int(sr * 0.002))
    m = (n + step - 1) // step
    env = np.empty(m, dtype=np.float32)
    blk_atk_c = atk_c ** step
    blk_rel_c = rel_c ** step
    cur = 1.0
    for i in range(m):
        tg = float(target[min(i * step, n - 1)])
        if tg < cur:
            cur = tg + (cur - tg) * blk_atk_c
        else:
            cur = tg + (cur - tg) * blk_rel_c
        env[i] = cur

    x_blk = np.arange(m, dtype=np.float64) * step
    x_full = np.arange(n, dtype=np.float64)
    gain = np.interp(x_full, x_blk, env).astype(np.float32)
    out *= gain[:, None] if out.ndim > 1 else gain
    return out


def master_bus_glue(audio: np.ndarray, sr: int = TARGET_SR, threshold_db: float = -14.0, ratio: float = 1.6) -> np.ndarray:
    """Gentle stereo-linked master bus glue compressor (25 ms attack / 220 ms release)."""
    if len(audio) < 256:
        return audio
    block_n = max(1, int(sr * 0.005))
    n_blocks = int(np.ceil(len(audio) / block_n))
    pad = n_blocks * block_n - len(audio)
    peak = np.max(np.abs(audio), axis=1) if audio.ndim > 1 else np.abs(audio)
    p_pad = np.pad(peak, (0, pad), mode="edge") if pad > 0 else peak
    blk_rms = np.sqrt(np.mean(p_pad.reshape(n_blocks, block_n) ** 2, axis=1) + 1e-12)
    blk_db = 20.0 * np.log10(blk_rms)
    over = np.maximum(0.0, blk_db - threshold_db)
    target_gr_db = -over * (1.0 - 1.0 / ratio)

    atk_c = float(np.exp(-0.005 / 0.025))
    rel_c = float(np.exp(-0.005 / 0.220))
    gr_env = np.empty(n_blocks, dtype=np.float32)
    cur = 0.0
    for i in range(n_blocks):
        t = float(target_gr_db[i])
        cur = (atk_c * cur + (1.0 - atk_c) * t) if t < cur else (rel_c * cur + (1.0 - rel_c) * t)
        gr_env[i] = cur

    x_blk = np.arange(n_blocks, dtype=np.float64) * block_n + block_n * 0.5
    x_full = np.arange(len(audio), dtype=np.float64)
    gain_lin = (10.0 ** (np.interp(x_full, x_blk, gr_env) / 20.0)).astype(np.float32)
    return (audio * gain_lin[:, None]).astype(np.float32) if audio.ndim > 1 else (audio * gain_lin).astype(np.float32)


def loudnorm_two_pass(in_wav: Path, out_wav: Path, target_lufs: float = -14.5, target_tp: float = -1.5, target_lra: float = 11.0) -> None:
    """Two-pass FFmpeg BS.1770-4 loudnorm to hit exact LUFS and true-peak ceiling."""
    p1 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(in_wav),
            "-af", f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json",
            "-f", "null", "-",
        ],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, flags=re.S)
    if m:
        stats = json.loads(m.group(0))
        af = (
            f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:linear=true:print_format=summary"
        )
    else:
        af = f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}"

    subprocess.run(
        ["ffmpeg", "-y", "-i", str(in_wav), "-af", af, "-ar", str(TARGET_SR), "-ac", "2", str(out_wav)],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def master_mix(
    bg_wav: Path,
    dub_wav: Path,
    voice_intervals: list[tuple[float, float]],
    out_wav: Path,
    bg_base_db: float = -6.0,
    duck_db: float = -12.0,
) -> Path:
    """
    Combine background audio + Hindi voice track with ducking, EQ carving,
    master bus glue, 2.2s outro fade, and two-pass -14.5 LUFS / -1.5 dBTP mastering.
    """
    dub, dub_sr = sf.read(str(dub_wav), dtype="float32")
    dub = to_stereo(resample_hq(dub, dub_sr, TARGET_SR))

    bg, bg_sr = sf.read(str(bg_wav), dtype="float32")
    bg = to_stereo(resample_hq(bg, bg_sr, TARGET_SR))

    n = max(len(dub), len(bg))
    if len(dub) < n:
        dub = np.pad(dub, ((0, n - len(dub)), (0, 0)))
    if len(bg) < n:
        bg = np.pad(bg, ((0, n - len(bg)), (0, 0)))

    bg = carve_background(bg, TARGET_SR)
    bg *= float(10.0 ** (bg_base_db / 20.0))
    bg = apply_ducking(bg, TARGET_SR, voice_intervals, duck_db=duck_db, attack_ms=50.0, release_ms=220.0)

    mixed = (bg + dub).astype(np.float32)
    mixed = master_bus_glue(mixed, TARGET_SR, threshold_db=-14.0, ratio=1.6)

    # Gentle 2.2s raised-cosine outro fade (matches Audio_System master rule)
    fade_out_ms = min(2200.0, (len(mixed) / TARGET_SR) * 200.0)
    mixed = apply_cosine_fades(mixed, TARGET_SR, fade_in_ms=20.0, fade_out_ms=fade_out_ms)

    # Prevent float overflow before loudnorm pass
    peak = float(np.max(np.abs(mixed))) if len(mixed) else 0.0
    if peak > 0.98:
        mixed *= (0.98 / peak)

    pre_wav = out_wav.with_name(out_wav.stem + "_pre.wav")
    sf.write(str(pre_wav), mixed, TARGET_SR, subtype="FLOAT")
    loudnorm_two_pass(pre_wav, out_wav, target_lufs=-14.5, target_tp=-1.5, target_lra=11.0)
    try:
        pre_wav.unlink()
    except OSError:
        pass
    return out_wav
