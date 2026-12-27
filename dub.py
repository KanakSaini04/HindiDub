import argparse, asyncio, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np
import soundfile as sf
from deep_translator import GoogleTranslator
import edge_tts

from audio_master import TARGET_SR as SR, master_mix, resample_hq, shape_voice_clip
from voice_match import analyze_cues

BASE = Path(r"C:\HindiDub")
WORK = BASE / "work"
OUT = BASE / "output"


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


def prepare_input(inp):
    is_url = inp.startswith(("http://", "https://"))
    if is_url:
        print("[1/5] Fetching video info...")
        info = json.loads(run([sys.executable, "-m", "yt_dlp", "--dump-single-json", "--no-playlist", inp]).stdout)
        vid = info.get("id") or hashlib.md5(inp.encode()).hexdigest()[:10]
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


def transcribe_if_needed(video, srt):
    if srt.exists() and srt.stat().st_size > 20:
        return
    print("[1/5] No captions found — running faster-whisper (medium)...")
    import ctranslate2
    from faster_whisper import WhisperModel
    use_cuda = ctranslate2.get_cuda_device_count() > 0
    model = WhisperModel("medium", device="cuda" if use_cuda else "cpu", compute_type="int8_float16" if use_cuda else "int8")
    segs, _ = model.transcribe(str(video), vad_filter=True)
    cues = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segs if s.text.strip()]
    write_srt(cues, srt)


def translate_cues(cues, cache_json):
    if cache_json.exists():
        print("[2/5] Using cached Hindi translation.")
        return json.loads(cache_json.read_text(encoding="utf-8"))
    print(f"[2/5] Translating {len(cues)} lines to Hindi...")
    tr = GoogleTranslator(source="auto", target="hi")
    out, batch_size = [], 20
    for i in range(0, len(cues), batch_size):
        chunk = cues[i:i + batch_size]
        texts = [c["text"] for c in chunk]
        translated = None
        for _ in range(3):
            try:
                res = tr.translate("\n<<<SEP>>>\n".join(texts))
                parts = [p.strip() for p in res.split("<<<SEP>>>")]
                if len(parts) == len(chunk):
                    translated = parts
                    break
            except Exception:
                time.sleep(1.5)
        if translated is None:
            translated = []
            for t in texts:
                for _ in range(3):
                    try:
                        translated.append(tr.translate(t) or t)
                        break
                    except Exception:
                        time.sleep(1.0)
                else:
                    translated.append(t)
        for c, hi in zip(chunk, translated):
            out.append({"start": c["start"], "end": c["end"], "text": hi})
        print(f"      Translated {min(i + batch_size, len(cues))}/{len(cues)}", flush=True)
    print()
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


def build_dub_wav(cues, tts_dir, total_dur, out_wav, intervals_json):
    if out_wav.exists() and intervals_json.exists():
        print("[4/5] Using cached mastered Hindi voice track.")
        return [tuple(x) for x in json.loads(intervals_json.read_text(encoding="utf-8"))]

    print("[4/5] Aligning, shaping & syncing Hindi audio (44.1 kHz stereo)...")
    buf = np.zeros((int((total_dur + 2.0) * SR), 2), dtype=np.float32)
    wav_dir = tts_dir / "wav"
    wav_dir.mkdir(exist_ok=True)
    voice_intervals = []
    for i, c in enumerate(cues):
        mp3 = tts_dir / f"{i:05d}.mp3"
        if not mp3.exists() or mp3.stat().st_size < 200:
            continue
        slot = (cues[i + 1]["start"] - c["start"] - 0.05) if i + 1 < len(cues) else (total_dur - c["start"])
        slot = max(0.5, slot)
        dur = get_duration(mp3)
        tempo = min(1.35, max(1.0, dur / slot)) if dur > slot else 1.0
        w = wav_dir / f"{i:05d}.wav"
        if not w.exists():
            cmd = ["ffmpeg", "-y", "-i", str(mp3), "-ar", str(SR), "-ac", "1"]
            if tempo > 1.02:
                cmd += ["-filter:a", f"atempo={tempo:.3f}"]
            cmd.append(str(w))
            run(cmd)
        samples, file_sr = sf.read(str(w), dtype="float32")
        samples = resample_hq(samples, file_sr, SR)
        shaped = shape_voice_clip(samples, SR)
        pos = int(c["start"] * SR)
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
        sep.load_model()
        outputs = sep.separate(str(raw_bg))
        inst = next((sep_dir / f for f in outputs if "instrumental" in f.lower() or "no_vocals" in f.lower()), None)
        if inst and inst.exists():
            shutil.copy(inst, inst_wav)
            return inst_wav
    except Exception as e:
        print(f"      Vocal separation failed ({e}); falling back to ducked original audio.")
    return raw_bg


def main():
    ap = argparse.ArgumentParser(description="Free Hindi Video Dubber with Studio Mastering")
    ap.add_argument("input", help="YouTube URL or local video path")
    ap.add_argument("--voice", default="hi-IN-MadhurNeural", help="Default/fallback Edge-TTS Hindi voice")
    ap.add_argument("--no-auto-voice", action="store_true", help="Disable auto gender/age/emotion voice matching")
    ap.add_argument("--separate-vocals", action="store_true", help="Strip original speech with audio-separator (slower, cleanest dub)")
    ap.add_argument("--bg-db", type=float, default=-6.0, help="Base background level in dB (default: -6.0)")
    ap.add_argument("--duck-db", type=float, default=-12.0, help="Background ducking during speech in dB (default: -12.0)")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    wdir, video, srt, name = prepare_input(args.input)
    transcribe_if_needed(video, srt)

    cues = clean_and_merge(parse_srt(srt))
    if not cues:
        sys.exit("No subtitles found to translate.")

    hi_cues = translate_cues(cues, wdir / "hi_cues.json")
    hi_srt = OUT / f"{name}.hi.srt"
    write_srt(hi_cues, hi_srt)

    raw_bg = extract_background(video, wdir, separate_vocals=False)
    profiles = None
    if not args.no_auto_voice:
        print("[3/5] Analyzing speaker gender, age & emotion...")
        profiles = analyze_cues(raw_bg, hi_cues, fallback_voice=args.voice)
        (wdir / "voice_profiles.json").write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")

    mode_lbl = "auto-matched" if profiles else args.voice
    print(f"[3/5] Generating Hindi voiceover ({mode_lbl})...")
    asyncio.run(gen_tts_all(hi_cues, wdir / "tts", args.voice, profiles=profiles))

    total_dur = get_duration(video)
    dub_wav = wdir / "dub_hindi_44k.wav"
    voice_intervals = build_dub_wav(hi_cues, wdir / "tts", total_dur, dub_wav, wdir / "voice_intervals.json")

    bg_wav = extract_background(video, wdir, separate_vocals=args.separate_vocals) if args.separate_vocals else raw_bg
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
