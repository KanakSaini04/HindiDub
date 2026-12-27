import argparse, asyncio, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np
import soundfile as sf
from deep_translator import GoogleTranslator
import edge_tts

from audio_master import TARGET_SR as SR, master_mix, resample_hq, shape_voice_clip
from voice_match import analyze_cues

BASE = Path(__file__).resolve().parent.parent
WORK = BASE / "work"
OUT = BASE / "output"
INDICF5_PY = Path(os.environ.get("HINDIDUB_INDICF5_PY", r"C:\Paper_cut\.venv\Scripts\python.exe"))
if not INDICF5_PY.exists():
    INDICF5_PY = Path(sys.executable)
INDICF5_BRIDGE = BASE / "src" / "indicf5_bridge.py"


def run(cmd, check=True):
    return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+', "_", s).strip()[:60] or "video"


def ts_to_sec(ts):
    h, m, s = ts.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def sec_to_ts(sec):
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_srt(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    blocks = re.split(r"\r?\n\r?\n+", text.strip())
    cues = []
    for b in blocks:
        lines = [l.strip() for l in b.splitlines() if l.strip()]
        if len(lines) < 2:
            continue
        m = re.search(r"(\d+:\d+:\d+[.,]\d+)\s*-->\s*(\d+:\d+:\d+[.,]\d+)", lines[0] if "-->" in lines[0] else lines[1])
        if not m:
            continue
        start_idx = 1 if "-->" in lines[0] else 2
        cues.append({"start": ts_to_sec(m.group(1)), "end": ts_to_sec(m.group(2)), "lines": lines[start_idx:]})
    return cues


def clean_text(t):
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\[[^\]]*\]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def clean_and_merge(raw):
    out, prev = [], set()
    for c in raw:
        lines = [clean_text(l) for l in c["lines"]]
        lines = [l for l in lines if l]
        new = [l for l in lines if l not in prev]
        if lines:
            prev = set(lines)
        txt = " ".join(new).strip()
        if txt and c["end"] > c["start"]:
            out.append({"start": c["start"], "end": c["end"], "text": txt})
    for a, b in zip(out, out[1:]):
        if a["end"] > b["start"]:
            a["end"] = max(a["start"] + 0.2, b["start"])
    merged = []
    for c in out:
        if merged:
            p = merged[-1]
            joined = p["text"] + " " + c["text"]
            if (not re.search(r"[.?!\u0964\u2026]$", p["text"]) and c["start"] - p["end"] <= 0.8
                    and c["end"] - p["start"] <= 7.0 and len(joined) <= 140):
                p["text"], p["end"] = joined, c["end"]
                continue
        merged.append(dict(c))
    return merged


def write_srt(cues, path):
    lines = []
    for i, c in enumerate(cues, 1):
        lines.append(f"{i}\n{sec_to_ts(c['start'])} --> {sec_to_ts(c['end'])}\n{c['text']}\n")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def get_duration(media_path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)])
    return float(r.stdout.strip())


def _extract_yt_id(url):
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/live/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def prepare_input(inp):
    is_url = inp.startswith(("http://", "https://"))
    if is_url:
        vid_guess = _extract_yt_id(inp)
        cached_video = (WORK / vid_guess / "video.mp4") if vid_guess else None
        if cached_video and cached_video.exists() and cached_video.stat().st_size > 10000:
            wdir = WORK / vid_guess
            print(f"[1/5] Using cached video: {vid_guess}", flush=True)
            return wdir, cached_video, wdir / "source.srt", safe_name(vid_guess)
        print("[1/5] Fetching video info...", flush=True)
        res = run([sys.executable, "-m", "yt_dlp", "--dump-single-json", "--no-playlist", inp], check=False)
        if res.returncode != 0:
            msg = (res.stderr or res.stdout or "").strip().splitlines()
            tail = msg[-1] if msg else "yt-dlp failed"
            raise RuntimeError(f"Could not fetch video info: {tail}")
        info = json.loads(res.stdout)
        vid = info.get("id") or vid_guess or hashlib.md5(inp.encode()).hexdigest()[:10]
        name = safe_name(info.get("title") or vid)
        wdir = WORK / vid
        wdir.mkdir(parents=True, exist_ok=True)
        video = wdir / "video.mp4"
        if not video.exists():
            print("[1/5] Downloading video...")
            subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
                            "--merge-output-format", "mp4", "-o", str(video), inp], check=True)
        srt = wdir / "source.srt"
        if not srt.exists():
            print("[1/5] Checking YouTube captions...")
            subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "--skip-download", "--write-subs", "--write-auto-subs",
                            "--sub-langs", "zh.*,en.*,ja.*,ko.*,all", "--convert-subs", "srt", "-o", str(wdir / "sub"), inp],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            found = sorted(wdir.glob("sub*.srt"), key=lambda p: p.stat().st_size, reverse=True)
            if found:
                shutil.copy(found[0], srt)
                print(f"      Using captions: {found[0].name}")
        return wdir, video, srt, name
    else:
        src = Path(inp).resolve()
        if not src.exists():
            sys.exit(f"File not found: {src}")
        vid = hashlib.md5(str(src).encode()).hexdigest()[:10]
        wdir = WORK / vid
        wdir.mkdir(parents=True, exist_ok=True)
        return wdir, src, wdir / "source.srt", safe_name(src.stem)


def _add_nvidia_dll_dirs():
    """Expose pip-installed nvidia/*/bin DLLs (cuBLAS/cuDNN) to ctranslate2 on Windows."""
    import site
    roots = list(site.getsitepackages()) + [site.getusersitepackages()]
    for root in roots:
        nvidia_dir = Path(root) / "nvidia"
        if not nvidia_dir.is_dir():
            continue
        for bin_dir in nvidia_dir.glob("*/bin"):
            if bin_dir.is_dir():
                b = str(bin_dir)
                if b not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(b)
                    except OSError:
                        pass


def transcribe_if_needed(video, srt, model_name="large-v3-turbo"):
    if srt.exists() and srt.stat().st_size > 20:
        return
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    _add_nvidia_dll_dirs()
    import ctranslate2
    from faster_whisper import WhisperModel
    # Decode via FFmpeg -> 16 kHz mono float32 numpy array (bypasses PyAV metadata_errors incompatibility)
    tmp_16k = srt.with_name("whisper_16k.wav")
    run(["ffmpeg", "-y", "-i", str(video), "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp_16k)])
    audio_16k, _ = sf.read(str(tmp_16k), dtype="float32")
    if audio_16k.ndim > 1:
        audio_16k = np.mean(audio_16k, axis=1)
    try:
        tmp_16k.unlink()
    except OSError:
        pass

    use_cuda = ctranslate2.get_cuda_device_count() > 0
    attempts = []
    for name in (model_name, "medium"):
        if use_cuda:
            attempts.append((name, "cuda", "int8_float16"))
        attempts.append((name, "cpu", "int8"))

    segs = info = None
    last_exc = None
    for name, device, ctype in attempts:
        try:
            print(f"[1/5] No captions found — running faster-whisper ({name}, {device})...", flush=True)
            model = WhisperModel(name, device=device, compute_type=ctype)
            segs_gen, info = model.transcribe(audio_16k, vad_filter=True, beam_size=5)
            segs = list(segs_gen)
            break
        except Exception as exc:
            last_exc = exc
            print(f"      Whisper ({name}, {device}) failed ({exc}); trying fallback...", flush=True)
    if segs is None:
        raise RuntimeError(f"Could not run faster-whisper: {last_exc}")
    if getattr(info, "language", None):
        print(f"      Detected language: {info.language}", flush=True)
    cues = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segs if s.text.strip()]
    write_srt(cues, srt)


def _has_devanagari(text):
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def _translate_gtx(text):
    import urllib.parse, urllib.request
    q = urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": "hi", "dt": "t", "q": text})
    url = f"https://translate.googleapis.com/translate_a/single?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return "".join(part[0] for part in data[0] if part and part[0]).strip()


def translate_cues(cues, cache_json):
    if cache_json.exists():
        cached = json.loads(cache_json.read_text(encoding="utf-8"))
        if cached and any(_has_devanagari(c.get("text", "")) for c in cached):
            print("[2/5] Using cached Hindi translation.")
            return cached
        print("[2/5] Cached translation had no Hindi text — re-translating...", flush=True)
    print(f"[2/5] Translating {len(cues)} lines to Hindi...", flush=True)
    tr = GoogleTranslator(source="auto", target="hi")
    out, batch_size = [], 20
    failed = 0
    for i in range(0, len(cues), batch_size):
        chunk = cues[i:i + batch_size]
        texts = [c["text"] for c in chunk]
        translated = None
        for _ in range(2):
            try:
                res = tr.translate("\n<<<SEP>>>\n".join(texts))
                parts = [p.strip() for p in res.split("<<<SEP>>>")]
                if len(parts) == len(chunk) and any(_has_devanagari(p) for p in parts):
                    translated = parts
                    break
            except Exception as exc:
                print(f"      Batch translate error: {exc}", flush=True)
                time.sleep(1.0)
        if translated is None:
            translated = []
            for t in texts:
                hi = None
                try:
                    cand = _translate_gtx(t)
                    if cand and _has_devanagari(cand):
                        hi = cand
                except Exception as exc:
                    print(f"      GTX translate error: {exc}", flush=True)
                if not hi:
                    for _ in range(2):
                        try:
                            cand = tr.translate(t)
                            if cand and _has_devanagari(cand):
                                hi = cand
                                break
                        except Exception as exc:
                            print(f"      Line translate error: {exc}", flush=True)
                            time.sleep(1.0)
                if not hi:
                    failed += 1
                    hi = t
                translated.append(hi)
        for c, hi in zip(chunk, translated):
            out.append({"start": c["start"], "end": c["end"], "text": hi})
        print(f"      Translated {min(i + batch_size, len(cues))}/{len(cues)}", flush=True)
    print()
    if out and not any(_has_devanagari(c["text"]) for c in out):
        raise RuntimeError("Hindi translation failed (no Hindi text returned). Check your internet connection and try again.")
    if failed:
        print(f"      Warning: {failed}/{len(out)} line(s) could not be translated to Hindi.", flush=True)
    cache_json.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


async def gen_tts_all(cues, tts_dir, voice, profiles=None):
    tts_dir.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(4)
    done = 0

    async def one(idx, text, prof):
        nonlocal done
        mp3 = tts_dir / f"{idx:05d}.mp3"
        if mp3.exists() and mp3.stat().st_size > 200:
            done += 1
            return
        v = prof["voice"] if prof else voice
        rate = prof.get("rate", "+0%") if prof else "+0%"
        pitch = prof.get("pitch", "+0Hz") if prof else "+0Hz"
        vol = prof.get("volume", "+0%") if prof else "+0%"
        async with sem:
            for attempt in range(4):
                try:
                    await edge_tts.Communicate(text, v, rate=rate, pitch=pitch, volume=vol).save(str(mp3))
                    break
                except Exception:
                    await asyncio.sleep(1.5 * (attempt + 1))
        done += 1
        if done % 10 == 0 or done == len(cues):
            print(f"      TTS {done}/{len(cues)}", flush=True)

    await asyncio.gather(*(one(i, c["text"], profiles[i] if profiles else None) for i, c in enumerate(cues)))
    print()


def build_speaker_refs(source_audio, src_cues, profiles, refs_dir):
    """Extract the cleanest solo reference clip per locked speaker for zero-shot IndicF5 cloning."""
    refs_dir.mkdir(parents=True, exist_ok=True)
    audio, sr = sf.read(str(source_audio), dtype="float32")
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    by_spk = {}
    for i, c in enumerate(src_cues):
        p = profiles[i] if profiles and i < len(profiles) else {}
        spk_id = p.get("speaker_id", "SPK_0")
        s_idx = max(0, int(c["start"] * sr))
        e_idx = min(len(audio), int(c["end"] * sr))
        seg = audio[s_idx:e_idx]
        dur = (e_idx - s_idx) / max(1, sr)
        if dur < 1.2 or seg.size < int(sr * 1.0):
            continue
        rms = float(np.sqrt(np.mean(seg * seg) + 1e-12))
        dur_score = max(0.2, 1.0 - abs(min(dur, 9.0) - 5.5) / 6.0)
        score = rms * dur_score
        if spk_id not in by_spk or score > by_spk[spk_id][0]:
            by_spk[spk_id] = (score, seg[:int(sr * 9.0)], c["text"].strip())
    refs = {}
    for spk_id, (_, seg, txt) in by_spk.items():
        if not txt:
            continue
        seg24 = resample_hq(seg, sr, 24000) if sr != 24000 else seg
        fade_n = min(int(24000 * 0.02), max(1, len(seg24) // 8))
        if fade_n > 1:
            ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_n, dtype=np.float32)))
            seg24[:fade_n] *= ramp
            seg24[-fade_n:] *= ramp[::-1]
        peak = float(np.max(np.abs(seg24))) if seg24.size else 0.0
        if peak > 0.9:
            seg24 = seg24 * (0.88 / peak)
        ref_wav = refs_dir / f"{spk_id}.wav"
        sf.write(str(ref_wav), seg24, 24000, subtype="PCM_16")
        refs[spk_id] = {"ref_audio": str(ref_wav), "ref_text": txt}
    print(f"      Prepared {len(refs)} character voice sample(s) for cloning.", flush=True)
    return refs


def gen_tts_indicf5(cues, tts_dir, profiles, speaker_refs=None):
    """Generate Hindi lines using IndicF5 (locked Audio_System seeds or cloned character voices)."""
    if not INDICF5_PY.exists() or not INDICF5_BRIDGE.exists():
        raise RuntimeError(f"IndicF5 bridge not available ({INDICF5_PY} / {INDICF5_BRIDGE})")
    raw_dir = tts_dir / "indicf5_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for i, c in enumerate(cues):
        p = profiles[i] if profiles else {}
        spk_id = p.get("speaker_id", "SPK_0")
        job = {
            "text": c["text"],
            "out_wav": str(raw_dir / f"{i:05d}.wav"),
            "tag": p.get("tag", "male"),
            "emotion": p.get("emotion", "neutral"),
            "voice": p.get("voice", ""),
            "speaker_id": spk_id,
        }
        if speaker_refs and spk_id in speaker_refs:
            job["ref_audio"] = speaker_refs[spk_id]["ref_audio"]
            job["ref_text"] = speaker_refs[spk_id]["ref_text"]
        jobs.append(job)
    jobs_file = tts_dir / "indicf5_jobs.json"
    jobs_file.write_text(json.dumps({"items": jobs}, ensure_ascii=False, indent=2), encoding="utf-8")
    proc = subprocess.Popen(
        [str(INDICF5_PY), "-u", str(INDICF5_BRIDGE), str(jobs_file)],
        cwd=str(BASE),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="", flush=True)
    if proc.wait() != 0:
        raise RuntimeError("IndicF5 bridge failed (check log above).")
    _fix_glitched_indicf5_clips(cues, raw_dir, profiles)


def _is_glitched_wav(wav_path):
    """Detect empty, clipped, or high-frequency screech glitches in an IndicF5 clip."""
    if not wav_path.exists() or wav_path.stat().st_size < 1000:
        return True
    try:
        sig, sr = sf.read(str(wav_path), dtype="float32")
    except Exception:
        return True
    if sig.ndim > 1:
        sig = np.mean(sig, axis=1)
    if sig.size < int(sr * 0.18):
        return True
    rms = float(np.sqrt(np.mean(sig * sig) + 1e-12))
    if rms < 0.005:
        return True
    zcr = float(np.mean(np.abs(np.diff(np.sign(sig))) > 0))
    return zcr > 0.32


def _fix_glitched_indicf5_clips(cues, raw_dir, profiles):
    """Regenerate 1-word or glitched IndicF5 clips cleanly using Edge-TTS."""
    bad = []
    for i, c in enumerate(cues):
        text = c["text"].strip()
        w = raw_dir / f"{i:05d}.wav"
        if len(text.split()) <= 1 or _is_glitched_wav(w):
            bad.append(i)
    if not bad:
        return
    print(f"      Auto-fixing {len(bad)} short/glitched IndicF5 line(s) with Edge-TTS...", flush=True)

    async def _regen_one(idx):
        p = profiles[idx] if profiles and idx < len(profiles) else {}
        voice = p.get("voice") or "hi-IN-MadhurNeural"
        mp3 = raw_dir / f"{idx:05d}_edge.mp3"
        wav = raw_dir / f"{idx:05d}.wav"
        await edge_tts.Communicate(
            cues[idx]["text"], voice,
            rate=p.get("rate", "+0%"),
            pitch=p.get("pitch", "+0Hz"),
            volume=p.get("volume", "+0%"),
        ).save(str(mp3))
        run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
        try:
            mp3.unlink()
        except OSError:
            pass

    async def _regen_all():
        await asyncio.gather(*(_regen_one(i) for i in bad))

    asyncio.run(_regen_all())


def _trim_silence(samples, sr, thresh_db=-42.0, pad_sec=0.04):
    """Trim leading/trailing dead air from TTS clips so speech starts and ends tightly."""
    mono = np.mean(samples, axis=1) if samples.ndim > 1 else samples
    if mono.size < int(sr * 0.1):
        return samples
    thresh = float(10.0 ** (thresh_db / 20.0))
    idx = np.where(np.abs(mono) > thresh)[0]
    if idx.size == 0:
        return samples
    pad = int(sr * pad_sec)
    s0 = max(0, int(idx[0]) - pad)
    e0 = min(len(samples), int(idx[-1]) + pad)
    return samples[s0:e0]


def _atempo_chain(ratio):
    """Build FFmpeg atempo filter chain supporting speed ratios > 2.0 safely."""
    parts = []
    r = float(ratio)
    while r > 2.0:
        parts.append("atempo=2.0")
        r /= 2.0
    if r > 1.02:
        parts.append(f"atempo={r:.3f}")
    return ",".join(parts)


def build_dub_wav(cues, tts_dir, total_dur, out_wav, intervals_json, use_indicf5=False):
    if out_wav.exists() and intervals_json.exists():
        print("[4/5] Using cached mastered Hindi voice track.")
        return [tuple(x) for x in json.loads(intervals_json.read_text(encoding="utf-8"))]

    print("[4/5] Aligning, shaping & syncing Hindi audio (44.1 kHz stereo)...")
    buf = np.zeros((int((total_dur + 2.0) * SR), 2), dtype=np.float32)
    wav_dir = tts_dir / ("wav_f5" if use_indicf5 else "wav")
    wav_dir.mkdir(exist_ok=True)
    src_dir = (tts_dir / "indicf5_raw") if use_indicf5 else tts_dir
    src_ext = ".wav" if use_indicf5 else ".mp3"
    voice_intervals = []
    for i, c in enumerate(cues):
        src_clip = src_dir / f"{i:05d}{src_ext}"
        if not src_clip.exists() or src_clip.stat().st_size < 200:
            continue
        is_last = (i == len(cues) - 1)
        start_t = c["start"]
        if is_last:
            prev_end = voice_intervals[-1][1] if voice_intervals else 0.0
            # Pull final line earlier (up to 1.2s, never overlapping previous line) so it finishes cleanly
            if total_dur - start_t < 2.5:
                start_t = max(prev_end + 0.08, start_t - 1.2)
            slot = max(0.5, total_dur - start_t - 0.05)
            max_tempo = 3.0
        else:
            slot = max(0.35, cues[i + 1]["start"] - start_t - 0.06)
            max_tempo = 2.25
        # First decode & trim dead air so we only speed up actual speech
        w_trim = wav_dir / f"{i:05d}_trim.wav"
        w = wav_dir / f"{i:05d}.wav"
        if not w.exists():
            run(["ffmpeg", "-y", "-i", str(src_clip), "-ar", str(SR), "-ac", "1", str(w_trim)])
            raw_s, raw_sr = sf.read(str(w_trim), dtype="float32")
            trimmed = _trim_silence(raw_s, raw_sr)
            sf.write(str(w_trim), trimmed, raw_sr, subtype="FLOAT")
            dur = len(trimmed) / max(1, raw_sr)
            tempo = min(max_tempo, max(1.0, dur / slot)) if dur > slot else 1.0
            flt = _atempo_chain(tempo)
            cmd = ["ffmpeg", "-y", "-i", str(w_trim), "-ar", str(SR), "-ac", "1"]
            if flt:
                cmd += ["-filter:a", flt]
            cmd.append(str(w))
            run(cmd)
            try:
                w_trim.unlink()
            except OSError:
                pass
        samples, file_sr = sf.read(str(w), dtype="float32")
        samples = resample_hq(samples, file_sr, SR)
        shaped = shape_voice_clip(samples, SR)
        max_len = int(slot * SR)
        if len(shaped) > max_len:
            shaped = shaped[:max_len].copy()
            fade_n = min(int(SR * 0.035), max(1, len(shaped) // 4))
            if fade_n > 1:
                ramp = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_n, dtype=np.float32)))
                shaped[-fade_n:] *= ramp[:, None] if shaped.ndim > 1 else ramp
        pos = int(start_t * SR)
        end = min(len(buf), pos + len(shaped))
        if end > pos:
            buf[pos:end] += shaped[:end - pos]
            voice_intervals.append((pos / SR, end / SR))

    peak = float(np.max(np.abs(buf))) if len(buf) else 0.0
    if peak > 0.98:
        buf *= (0.98 / peak)
    sf.write(str(out_wav), buf, SR, subtype="FLOAT")
    intervals_json.write_text(json.dumps(voice_intervals), encoding="utf-8")
    return voice_intervals


def extract_background(video, wdir, separate_vocals=False):
    raw_bg = wdir / "orig_audio.wav"
    if not raw_bg.exists():
        run(["ffmpeg", "-y", "-i", str(video), "-vn", "-ar", str(SR), "-ac", "2", str(raw_bg)])
    if not separate_vocals:
        return raw_bg
    inst_wav = wdir / "bg_instrumental.wav"
    if inst_wav.exists():
        print("[5/5] Using cached vocal-free background.")
        return inst_wav
    print("[5/5] Separating original vocals from music/SFX (audio-separator)...")
    sep_dir = wdir / "sep"
    sep_dir.mkdir(exist_ok=True)
    try:
        from audio_separator.separator import Separator
        sep = Separator(output_dir=str(sep_dir), output_format="WAV")
        sep.load_model("UVR-MDX-NET-Inst_HQ_3.onnx")
        outputs = sep.separate(str(raw_bg))
        vocals = next((sep_dir / f for f in outputs if "(vocals)" in f.lower() or ("vocal" in f.lower() and "no_vocal" not in f.lower())), None)
        if vocals and vocals.exists():
            shutil.copy(vocals, wdir / "vocals_only.wav")
        inst = next((sep_dir / f for f in outputs if "instrumental" in f.lower() or "no_vocals" in f.lower()), None)
        if inst and inst.exists():
            shutil.copy(inst, inst_wav)
            return inst_wav
    except Exception as e:
        print(f"      Vocal separation failed ({e}); falling back to ducked original audio.")
    return raw_bg


def parse_time_arg(val):
    """Parse seconds (e.g. '90') or HH:MM:SS / MM:SS (e.g. '01:30') to float seconds."""
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    parts = s.split(":")
    try:
        if len(parts) == 1:
            sec = float(parts[0])
        elif len(parts) == 2:
            sec = int(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 3:
            sec = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        else:
            raise ValueError()
    except ValueError:
        sys.exit(f"Invalid time format: {val!r} (use seconds like 90 or MM:SS like 01:30)")
    return max(0.0, sec)


def trim_video(video, wdir, start_sec, end_sec):
    """Trim source video into a dedicated clip work folder before dubbing."""
    tag = hashlib.md5(f"{start_sec}_{end_sec}".encode()).hexdigest()[:6]
    clip_dir = wdir / f"trim_{tag}"
    clip_dir.mkdir(parents=True, exist_ok=True)
    clip_mp4 = clip_dir / "clip.mp4"
    if not clip_mp4.exists():
        print(f"[1/5] Trimming video ({start_sec or 0:.1f}s -> {end_sec if end_sec is not None else 'end'})...", flush=True)
        cmd = ["ffmpeg", "-y"]
        if start_sec is not None and start_sec > 0:
            cmd += ["-ss", f"{start_sec:.3f}"]
        cmd += ["-i", str(video)]
        if end_sec is not None:
            dur = end_sec - (start_sec or 0.0)
            if dur <= 0.5:
                sys.exit("End time must be greater than start time.")
            cmd += ["-t", f"{dur:.3f}"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", str(clip_mp4)]
        run(cmd)
    return clip_dir, clip_mp4, clip_dir / "source.srt"


def main():
    ap = argparse.ArgumentParser(description="Free Hindi Video Dubber with Studio Mastering")
    ap.add_argument("input", help="YouTube URL or local video path")
    ap.add_argument("--voice", default="hi-IN-MadhurNeural", help="Default/fallback Edge-TTS Hindi voice")
    ap.add_argument("--engine", choices=["edge", "indicf5", "clone"], default="indicf5", help="Voice engine: indicf5 (default, clean Hindi seeds), edge (fast), or clone (experimental)")
    ap.add_argument("--no-auto-voice", action="store_true", help="Disable auto gender/age/emotion voice matching")
    ap.add_argument("--separate-vocals", action="store_true", default=True, help="Strip original speech with audio-separator (default: ON)")
    ap.add_argument("--keep-original-vocals", action="store_true", help="Skip vocal separation and mix over ducked original audio")
    ap.add_argument("--whisper-model", default="large-v3-turbo", help="Whisper model (default: large-v3-turbo, fallback: medium)")
    ap.add_argument("--start", default="", help="Optional trim start time (e.g. 00:30 or 30)")
    ap.add_argument("--end", default="", help="Optional trim end time (e.g. 02:00 or 120)")
    ap.add_argument("--bg-db", type=float, default=-2.0, help="Base background level in dB (default: -2.0)")
    ap.add_argument("--duck-db", type=float, default=-5.0, help="Background ducking during speech in dB (default: -5.0)")
    args = ap.parse_args()

    start_sec = parse_time_arg(args.start)
    end_sec = parse_time_arg(args.end)

    OUT.mkdir(parents=True, exist_ok=True)
    wdir, video, srt, name = prepare_input(args.input)
    if start_sec is not None or end_sec is not None:
        wdir, video, srt = trim_video(video, wdir, start_sec, end_sec)
        s_lbl = str(int(start_sec or 0))
        e_lbl = str(int(end_sec)) if end_sec is not None else "end"
        name = f"{name}_{s_lbl}s-{e_lbl}s"
    use_sep = args.separate_vocals and not args.keep_original_vocals
    raw_bg = extract_background(video, wdir, separate_vocals=False)

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as sep_pool:
        sep_future = sep_pool.submit(extract_background, video, wdir, True) if use_sep else None

        transcribe_if_needed(video, srt, model_name=args.whisper_model)

        cues = clean_and_merge(parse_srt(srt))
        if not cues:
            sys.exit("No subtitles found to translate.")

        hi_cues = translate_cues(cues, wdir / "hi_cues.json")
        subs_dir = OUT / "subtitles"
        subs_dir.mkdir(parents=True, exist_ok=True)
        hi_srt = subs_dir / f"{name}.hi.srt"
        write_srt(hi_cues, hi_srt)

        use_f5 = args.engine in ("indicf5", "clone")
        is_clone = args.engine == "clone"
        profiles = None
        if not args.no_auto_voice or use_f5:
            print("[3/5] Analyzing speaker gender, age & emotion...")
            profiles = analyze_cues(raw_bg, hi_cues, fallback_voice=args.voice)
            (wdir / "voice_profiles.json").write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")

        bg_ready = None
        if is_clone:
            bg_ready = sep_future.result() if sep_future else raw_bg
            sep_future = None
            vox_wav = wdir / "vocals_only.wav"
            ref_src = vox_wav if vox_wav.exists() else raw_bg
            print(f"[3/5] Cloning original character voices from {ref_src.name}...")
            speaker_refs = build_speaker_refs(ref_src, cues, profiles, wdir / "clone_refs")
            gen_tts_indicf5(hi_cues, wdir / "tts_clone", profiles, speaker_refs=speaker_refs)
            tts_used = wdir / "tts_clone"
        elif use_f5:
            print("[3/5] Generating Hindi voiceover (IndicF5 multi-character)...")
            gen_tts_indicf5(hi_cues, wdir / "tts", profiles)
            tts_used = wdir / "tts"
        else:
            mode_lbl = "auto-matched" if profiles else args.voice
            print(f"[3/5] Generating Hindi voiceover ({mode_lbl})...")
            asyncio.run(gen_tts_all(hi_cues, wdir / "tts", args.voice, profiles=profiles))
            tts_used = wdir / "tts"

        total_dur = get_duration(video)
        dub_name = "dub_hindi_clone_44k.wav" if is_clone else ("dub_hindi_f5_44k.wav" if use_f5 else "dub_hindi_44k.wav")
        iv_name = "voice_intervals_clone.json" if is_clone else ("voice_intervals_f5.json" if use_f5 else "voice_intervals.json")
        dub_wav = wdir / dub_name
        intervals_json = wdir / iv_name
        voice_intervals = build_dub_wav(hi_cues, tts_used, total_dur, dub_wav, intervals_json, use_indicf5=use_f5)

        bg_wav = sep_future.result() if sep_future else (bg_ready if bg_ready is not None else raw_bg)

    master_wav = wdir / "master_hindi.wav"
    print("[5/5] Mastering (-14.5 LUFS / -1.5 dBTP, ducking, glue)...")
    master_mix(bg_wav, dub_wav, voice_intervals, master_wav, bg_base_db=args.bg_db, duck_db=args.duck_db)

    final_mp4 = OUT / f"{name}_hindi.mp4"
    print(f"[5/5] Saving {final_mp4.name}...")
    subprocess.run([
        "ffmpeg", "-y", "-i", str(video), "-i", str(master_wav), "-i", str(hi_srt),
        "-map", "0:v:0", "-map", "1:a:0", "-map", "2:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-c:s", "mov_text", "-metadata:s:s:0", "language=hin",
        "-shortest",
        str(final_mp4)
    ], check=True)
    print(f"\nDONE!\nVideo: {final_mp4}\nSubs:  {hi_srt}")


if __name__ == "__main__":
    main()
