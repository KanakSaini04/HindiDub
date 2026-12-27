"""
Automatic speaker locking (clustering), voice-matching & emotion estimation for HindiDub.
1. Extracts pitch (F0) and MFCC vocal embeddings per dialogue segment.
2. Clusters segments into consistent speakers (SPK_0, SPK_1, ...) using scikit-learn
   so each character stays locked to the same Hindi voice across the entire video.
3. Assigns gender/age voice per locked speaker cluster (female, child, male, elder).
4. Applies per-line emotion prosody (excited, soft, question) on top.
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


def _extract_features(seg: np.ndarray, sr: int) -> tuple[float, np.ndarray | None]:
    """Return (median_f0_hz, mfcc_embedding) for a mono dialogue clip."""
    if len(seg) < int(sr * 0.15):
        return 0.0, None
    try:
        import librosa
        if sr > 16000:
            step = sr // 16000
            seg = seg[::step]
            sr = sr // step
        rms = float(np.sqrt(np.mean(seg ** 2) + 1e-12))
        if rms < 0.008:
            return 0.0, None
        f0 = librosa.yin(seg, fmin=65, fmax=420, sr=sr, frame_length=1024, hop_length=256)
        valid = f0[np.isfinite(f0) & (f0 > 70) & (f0 < 400)]
        med_f0 = float(np.median(valid)) if len(valid) >= 3 else 0.0

        mfcc = librosa.feature.mfcc(y=seg, sr=sr, n_mfcc=13)
        emb = np.concatenate([np.mean(mfcc, axis=1), np.std(mfcc, axis=1)]).astype(np.float32)
        if med_f0 > 0:
            # Give normalized pitch weight so male/female rarely merge into one cluster
            emb = np.concatenate([emb, np.array([med_f0 / 40.0], dtype=np.float32)])
        else:
            emb = np.concatenate([emb, np.array([0.0], dtype=np.float32)])
        return med_f0, emb
    except Exception:
        return 0.0, None


def _cluster_speakers(embeddings: list[np.ndarray | None]) -> list[int]:
    """Cluster valid voice embeddings into consistent speaker IDs (0, 1, 2, ...)."""
    valid_idx = [i for i, e in enumerate(embeddings) if e is not None]
    if len(valid_idx) < 3:
        return [0] * len(embeddings)
    try:
        from sklearn.cluster import AgglomerativeClustering
        from sklearn.preprocessing import StandardScaler

        X = np.vstack([embeddings[i] for i in valid_idx])
        X = StandardScaler().fit_transform(X)
        # Cosine distance grouping keeps similar speakers locked while splitting distinct voices
        clustering = AgglomerativeClustering(
            n_clusters=None,
            metric="cosine",
            linkage="average",
            distance_threshold=0.58,
        )
        labels = clustering.fit_predict(X)
        out = [-1] * len(embeddings)
        for idx, lbl in zip(valid_idx, labels):
            out[idx] = int(lbl)
        return out
    except Exception:
        return [0] * len(embeddings)


def _assign_cluster_profile(f0_vals: list[float], cps_vals: list[float], dur_vals: list[float], fallback_voice: str) -> tuple[str, str, float, float]:
    """Determine locked (voice, tag, base_pitch_hz, base_rate_pct) for one speaker cluster."""
    valid_f0 = [v for v in f0_vals if v > 0]
    med_f0 = float(np.median(valid_f0)) if valid_f0 else 0.0
    med_cps = float(np.median(cps_vals)) if cps_vals else 10.0
    med_dur = float(np.median(dur_vals)) if dur_vals else 1.5

    if med_f0 >= 245.0:
        return FEMALE_VOICE, "child", 14.0, 0.0
    if med_f0 >= 165.0:
        if med_cps < 7.5 and med_dur >= 1.8:
            return FEMALE_VOICE, "elder", -10.0, -10.0
        return FEMALE_VOICE, "female", 0.0, 0.0
    if med_f0 > 0.0:
        if med_cps < 7.5 and med_dur >= 1.8:
            return MALE_VOICE, "elder", -15.0, -12.0
        return MALE_VOICE, "male", 0.0, 0.0
    return fallback_voice, ("female" if fallback_voice == FEMALE_VOICE else "male"), 0.0, 0.0


def analyze_cues(orig_wav: str, cues: list[dict], fallback_voice: str = MALE_VOICE) -> list[dict]:
    """
    Return one profile dict per cue with locked speaker_id + per-line emotion prosody:
    {"speaker_id": "SPK_0", "voice": ..., "rate": "+0%", "pitch": "+0Hz", "volume": "+0%", "tag": "...", "emotion": "..."}
    """
    try:
        audio, sr = sf.read(str(orig_wav), dtype="float32")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
    except Exception:
        return [
            {
                "speaker_id": "SPK_0", "voice": fallback_voice,
                "rate": "+0%", "pitch": "+0Hz", "volume": "+0%",
                "tag": "default", "emotion": "neutral",
            }
            for _ in cues
        ]

    n = len(audio)
    f0_list: list[float] = []
    emb_list: list[np.ndarray | None] = []
    rms_list: list[float] = []
    cps_list: list[float] = []
    dur_list: list[float] = []

    for c in cues:
        a = max(0, min(int(c["start"] * sr), n))
        b = max(a, min(int(c["end"] * sr), n))
        seg = audio[a:b]
        dur = max(0.3, float(c["end"]) - float(c["start"]))
        txt = c.get("text", "").strip()
        f0, emb = _extract_features(seg, sr)
        f0_list.append(f0)
        emb_list.append(emb)
        rms_list.append(float(np.sqrt(np.mean(seg ** 2) + 1e-12)) if len(seg) > 0 else 1e-6)
        cps_list.append(len(txt) / dur)
        dur_list.append(dur)

    cluster_ids = _cluster_speakers(emb_list)
    med_db = float(20.0 * np.log10(max(np.median(rms_list), 1e-6))) if rms_list else -30.0

    # Group stats by cluster so each speaker gets ONE locked voice across the whole video
    by_cluster: dict[int, list[int]] = {}
    for i, cid in enumerate(cluster_ids):
        by_cluster.setdefault(cid, []).append(i)

    locked_map: dict[int, tuple[str, str, float, float]] = {}
    for cid, idxs in by_cluster.items():
        if cid == -1:
            continue
        locked_map[cid] = _assign_cluster_profile(
            [f0_list[i] for i in idxs],
            [cps_list[i] for i in idxs],
            [dur_list[i] for i in idxs],
            fallback_voice,
        )

    counts = {"male": 0, "female": 0, "elder": 0, "child": 0}
    profiles: list[dict] = []

    for i, c in enumerate(cues):
        cid = cluster_ids[i]
        if cid in locked_map:
            voice, tag, base_pitch, base_rate = locked_map[cid]
            spk_id = f"SPK_{cid}"
        else:
            voice, tag, base_pitch, base_rate = _assign_cluster_profile(
                [f0_list[i]], [cps_list[i]], [dur_list[i]], fallback_voice
            )
            spk_id = "SPK_UNK"

        counts[tag] = counts.get(tag, 0) + 1
        txt = c.get("text", "").strip()
        db_rel = float(20.0 * np.log10(max(rms_list[i], 1e-6)) - med_db)

        rate_adj = base_rate
        pitch_adj = base_pitch
        vol_adj = 0.0
        emotion = "neutral"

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
            "speaker_id": spk_id,
            "voice": voice,
            "rate": _fmt_pct(_clamp(rate_adj, -20, 20)),
            "pitch": _fmt_hz(_clamp(pitch_adj, -25, 25)),
            "volume": _fmt_pct(_clamp(vol_adj, -15, 20)),
            "tag": tag,
            "emotion": emotion,
        })

    n_spks = len(locked_map) or 1
    print(
        f"      Speaker locking: {n_spks} speaker(s) locked | "
        f"{counts['male']} male, {counts['female']} female, "
        f"{counts['elder']} elder, {counts['child']} child",
        flush=True,
    )
    return profiles
