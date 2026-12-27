import os
import sys
import tempfile
import unittest
from pathlib import Path

# Add src/ directory to sys.path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np

from audio_master import (
    TARGET_SR,
    apply_cosine_fades,
    apply_ducking,
    carve_background,
    dynamic_deess,
    resample_hq,
    shape_voice_clip,
    to_stereo,
)
from dub import clean_and_merge, parse_srt, sec_to_ts, ts_to_sec
from voice_match import _clamp, _fmt_hz, _fmt_pct, analyze_cues


class TestDubUtils(unittest.TestCase):
    def test_timestamp_conversions(self) -> None:
        ts = "01:02:03,456"
        sec = ts_to_sec(ts)
        self.assertAlmostEqual(sec, 3723.456, places=3)
        res = sec_to_ts(sec)
        self.assertEqual(res, "01:02:03,456")

    def test_srt_parsing_and_merging(self) -> None:
        srt_content = (
            "1\n"
            "00:00:01,000 --> 00:00:03,000\n"
            "Hello world.\n\n"
            "2\n"
            "00:00:03,200 --> 00:00:05,000\n"
            "This is a test line.\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".srt", delete=False, encoding="utf-8") as tmp:
            tmp.write(srt_content)
            tmp_path = Path(tmp.name)

        try:
            cues = parse_srt(tmp_path)
            self.assertEqual(len(cues), 2)
            self.assertEqual(cues[0]["start"], 1.0)
            self.assertEqual(cues[0]["end"], 3.0)

            merged = clean_and_merge(cues)
            self.assertEqual(len(merged), 2)
            self.assertIn("Hello world", merged[0]["text"])
        finally:
            if tmp_path.exists():
                tmp_path.unlink()


class TestAudioMasterDSP(unittest.TestCase):
    def test_to_stereo(self) -> None:
        mono = np.zeros(100, dtype=np.float32)
        stereo = to_stereo(mono)
        self.assertEqual(stereo.shape, (100, 2))

    def test_resample_hq(self) -> None:
        arr = np.sin(np.linspace(0, 10, 16000), dtype=np.float32)
        resampled = resample_hq(arr, 16000, 44100)
        self.assertGreater(len(resampled), len(arr))

    def test_cosine_fades(self) -> None:
        arr = np.ones((44100, 2), dtype=np.float32)
        faded = apply_cosine_fades(arr, 44100, fade_in_ms=60.0, fade_out_ms=95.0)
        self.assertAlmostEqual(float(faded[0, 0]), 0.0, places=3)
        self.assertAlmostEqual(float(faded[-1, 0]), 0.0, places=3)
        self.assertAlmostEqual(float(faded[22050, 0]), 1.0, places=3)

    def test_dynamic_deess(self) -> None:
        sr = 44100
        t = np.linspace(0, 0.5, int(sr * 0.5), dtype=np.float32)
        sib = 0.8 * np.sin(2.0 * np.pi * 6500.0 * t)
        arr = np.column_stack([sib, sib])
        deessed = dynamic_deess(arr, sr, threshold_db=-30.5, max_red_db=8.0)
        self.assertEqual(deessed.shape, arr.shape)

    def test_shape_voice_clip(self) -> None:
        sr = TARGET_SR
        t = np.linspace(0, 0.2, int(sr * 0.2), dtype=np.float32)
        sig = 0.5 * np.sin(2.0 * np.pi * 220.0 * t)
        shaped = shape_voice_clip(sig, sr)
        self.assertEqual(shaped.shape, (len(t), 2))

    def test_carve_background(self) -> None:
        sr = TARGET_SR
        bg = np.ones((sr, 2), dtype=np.float32)
        carved = carve_background(bg, sr)
        self.assertEqual(carved.shape, (sr, 2))

    def test_apply_ducking(self) -> None:
        sr = 44100
        bg = np.ones((sr * 2, 2), dtype=np.float32)
        intervals = [(0.5, 1.5)]
        ducked = apply_ducking(bg, sr, intervals, duck_db=-12.0)
        self.assertEqual(ducked.shape, bg.shape)
        voice_sample_val = np.abs(ducked[int(sr * 1.0), 0])
        self.assertLess(voice_sample_val, 0.5)


class TestVoiceMatch(unittest.TestCase):
    def test_helper_formatters(self) -> None:
        self.assertEqual(_clamp(30, -20, 20), 20)
        self.assertEqual(_fmt_pct(10), "+10%")
        self.assertEqual(_fmt_pct(-5), "-5%")
        self.assertEqual(_fmt_hz(6), "+6Hz")
        self.assertEqual(_fmt_hz(-4), "-4Hz")

    def test_analyze_cues_fallback(self) -> None:
        cues = [{"start": 0.0, "end": 2.0, "text": "Hello world!"}]
        profiles = analyze_cues("non_existent_file.wav", cues)
        self.assertEqual(len(profiles), 1)
        self.assertIn("voice", profiles[0])
        self.assertIn("tag", profiles[0])


if __name__ == "__main__":
    unittest.main()
