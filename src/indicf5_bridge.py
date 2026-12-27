#!/usr/bin/env python3
"""
HindiDub -> Audio_System IndicF5 Read-Only Bridge.
Runs using C:\\Paper_cut\\.venv\\Scripts\\python.exe.
Reads locked Hindi speaker seeds strictly READ-ONLY from:
  C:\\Paper_cut\\Audio_System\\1-Voice_Engine\\seeds\\
Never modifies, moves, or deletes anything inside C:\\Paper_cut.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import soundfile as sf
import torch

import os

_DEFAULT_SEEDS = Path(__file__).resolve().parent.parent / "seeds"
_FALLBACK_SEEDS = Path(r"C:\Paper_cut\Audio_System\1-Voice_Engine\seeds")
SEEDS_DIR = Path(os.environ.get("HINDIDUB_SEEDS_DIR", str(_DEFAULT_SEEDS if _DEFAULT_SEEDS.exists() else _FALLBACK_SEEDS)))
REGISTRY_PATH = SEEDS_DIR / "seed_registry.json"


def _pad_and_fade(wav: np.ndarray, sr: int, pad_sec: float = 0.08, fade_ms: float = 20.0) -> np.ndarray:
    """Fix IndicF5 edge-cutoff bug with clean padding and raised-cosine fades."""
    wav = np.asarray(wav, dtype=np.float32).squeeze()
    if wav.ndim > 1:
        wav = wav.mean(axis=-1)
    if wav.size == 0:
        return np.zeros(int(sr * 0.2), dtype=np.float32)
    wav = wav - float(np.mean(wav))
    fade_n = min(int(sr * fade_ms / 1000.0), max(1, len(wav) // 4))
    if fade_n > 1:
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_n, dtype=np.float32)))
        wav[:fade_n] *= ramp
        wav[-fade_n:] *= ramp[::-1]
    pad = np.zeros(int(sr * pad_sec), dtype=np.float32)
    return np.concatenate([pad, wav, pad])


def _load_indicf5():
    """Load ai4bharat/IndicF5 with the verified F5-TTS v0 Windows compatibility shim."""
    import f5_tts.infer.utils_infer as _uinf
    from importlib.resources import files as _res_files

    _orig_load_model = _uinf.load_model

    def _indicf5_load_model(
        model_cls,
        model_cfg,
        ckpt_path="",
        mel_spec_type=_uinf.mel_spec_type,
        vocab_file="",
        ode_method=_uinf.ode_method,
        use_ema=True,
        device=_uinf.device,
    ):
        if ckpt_path:
            return _orig_load_model(
                model_cls, model_cfg, ckpt_path, mel_spec_type, vocab_file, ode_method, use_ema, device
            )
        if not vocab_file:
            vocab_file = str(_res_files("f5_tts").joinpath("infer/examples/vocab.txt"))
        vocab_char_map, vocab_size = _uinf.get_tokenizer(vocab_file, "custom")
        v0_cfg = dict(model_cfg)
        v0_cfg.setdefault("text_mask_padding", False)
        v0_cfg.setdefault("pe_attn_head", 1)
        return _uinf.CFM(
            transformer=model_cls(**v0_cfg, text_num_embeds=vocab_size, mel_dim=_uinf.n_mel_channels),
            mel_spec_kwargs=dict(
                n_fft=_uinf.n_fft,
                hop_length=_uinf.hop_length,
                win_length=_uinf.win_length,
                n_mel_channels=_uinf.n_mel_channels,
                target_sample_rate=_uinf.target_sample_rate,
                mel_spec_type=mel_spec_type,
            ),
            odeint_kwargs=dict(method=ode_method),
            vocab_char_map=vocab_char_map,
        ).to(device)

    _uinf.load_model = _indicf5_load_model
    torch.compile = lambda fn, *a, **kw: fn

    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file as _st_load
    from transformers import AutoModel

    print("[IndicF5] Loading model (read-only Audio_System seeds)...", flush=True)
    t0 = time.perf_counter()
    model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True)
    ckpt_path = hf_hub_download("ai4bharat/IndicF5", "model.safetensors")
    raw_sd = _st_load(ckpt_path)
    clean_sd = {k.replace("._orig_mod.", "."): v for k, v in raw_sd.items()}
    model.load_state_dict(clean_sd, strict=False)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)
    print(f"[IndicF5] Ready on {device} in {time.perf_counter() - t0:.1f}s", flush=True)
    return model


def _pick_speaker_name(tag: str, emotion: str, orig_voice: str) -> str:
    is_female = "Swara" in orig_voice
    if tag == "child":
        return "Rani"
    if tag == "female":
        return "Sunita"
    if tag == "elder":
        return "Sunita" if is_female else "Sanjay"
    if emotion == "excited":
        return "Aman"
    if emotion == "soft":
        return "Rohit"
    if emotion == "question":
        return "Nikhil"
    return "Rohit"


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: indicf5_bridge.py <jobs.json>", file=sys.stderr)
        return 1

    jobs_path = Path(sys.argv[1])
    payload = json.loads(jobs_path.read_text(encoding="utf-8"))
    items = payload.get("items", [])
    if not items:
        return 0

    speakers = {}
    if REGISTRY_PATH.exists():
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8-sig"))
        speakers = registry.get("speakers", {})
    model = _load_indicf5()

    total = len(items)
    for idx, item in enumerate(items, start=1):
        out_wav = Path(item["out_wav"])
        if out_wav.exists() and out_wav.stat().st_size > 2000:
            print(f"      TTS {idx}/{total}", flush=True)
            continue

        text = str(item.get("text", "")).strip()
        if not text:
            continue

        custom_ref = item.get("ref_audio")
        custom_text = str(item.get("ref_text", "")).strip()
        if custom_ref and Path(custom_ref).exists() and custom_text:
            ref_wav = Path(custom_ref)
            ref_text = custom_text
            spk_name = str(item.get("speaker_id") or "CLONE")
        else:
            spk_name = item.get("speaker") or _pick_speaker_name(
                str(item.get("tag", "male")),
                str(item.get("emotion", "neutral")),
                str(item.get("voice", "")),
            )
            spk = speakers.get(spk_name) or speakers.get("Rohit")
            if not spk:
                print(f"[WARN] No seed available for item {idx}, skipping", flush=True)
                continue
            ref_wav = SEEDS_DIR / spk["seed_wav"]
            ref_text = spk["ref_text"]

            if not ref_wav.exists():
                print(f"[WARN] Missing seed {ref_wav}, falling back to Rohit", flush=True)
                spk = speakers["Rohit"]
                ref_wav = SEEDS_DIR / spk["seed_wav"]
                ref_text = spk["ref_text"]

        audio = model(text, ref_audio_path=str(ref_wav), ref_text=ref_text)
        sr_in = 24000
        if isinstance(audio, tuple) and len(audio) == 2:
            audio, sr_in = audio
        wav_raw = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio)
        is_int16 = wav_raw.dtype == np.int16
        wav_np = wav_raw.astype(np.float32).squeeze()
        if is_int16 or (wav_np.size and float(np.max(np.abs(wav_np))) > 2.0):
            wav_np = wav_np / 32768.0

        wav_out = _pad_and_fade(wav_np, sr_in)
        peak_ceiling = float(10.0 ** (-1.5 / 20.0))
        cur_peak = float(np.max(np.abs(wav_out))) if wav_out.size else 0.0
        if cur_peak > peak_ceiling:
            wav_out *= (peak_ceiling / cur_peak)

        out_wav.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out_wav), wav_out, sr_in, subtype="PCM_16")
        print(f"      TTS {idx}/{total} [{spk_name}]", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
