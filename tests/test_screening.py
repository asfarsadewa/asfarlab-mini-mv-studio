"""Offline tests for the music map and the screening pass."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import music_map
import pixkit
import screen


def words(*pairs):
    return [dict(type="word", text=text, start=t) for t, text in pairs]


class Timing(unittest.TestCase):
    def test_repeated_hook_and_prechorus(self):
        lyric = "[Pre-chorus]\nGo home\n[Chorus]\nGo home\n[Bridge]\nWait here\n[Final chorus]\nGo home"
        transcript = words((4, "Go home"), (12, "Go home!"), (21, "Wait here"), (32, "Go home"))
        parts, rows = music_map.align(lyric, transcript, [4, 12.1, 21, 31.9])
        self.assertEqual([(c["word"], c["beat"]) for c in parts if c["chorus"]], [(12, 12.1), (32, 31.9)])
        self.assertFalse(any(r["check"] for r in rows))

    def test_no_words_or_instrumental(self):
        self.assertEqual(music_map.align("[Chorus]\nCome home", [], []), ([], []))
        self.assertEqual(music_map.align("[Intro]", words((1, "Noise")), []), ([], []))

    def test_first_refrain_and_extra_repeat_after_different_spelling(self):
        lyric = "[Verse]\nHold my hand\n[Chorus]\nSun in the sky tonight\nWait here by my window"
        transcript = words((2, "Hold my hand"), (9, "Son"), (10, "in the sky"),
                           (15, "Wait here by my window"), (23, "Sun in the sky tonight"),
                           (29, "Wait here by my window"))
        parts, rows = music_map.align(lyric, transcript, [9, 23])
        self.assertEqual(parts[1]["word"], 9)
        self.assertEqual(rows[1]["word"], 9)
        self.assertEqual(rows[1]["heard"], "Son in the sky")
        self.assertTrue(rows[1]["check"])
        self.assertEqual(rows[2]["word"], 15)
        self.assertTrue(rows[3]["extra"])
        self.assertEqual(rows[3]["word"], 23)

    def test_abstain_on_missing_line(self):
        lyrics = "[Verse]\nOne day\n[Bridge]\nXYZ XYZ\n[Chorus]\nCome home"
        parts, rows = music_map.align(lyrics, words((0, "One day"), (20, "Come home")), [])
        self.assertIsNone(parts[1]["word"])
        self.assertTrue(rows[1]["check"])
        self.assertEqual(parts[2]["word"], 20)
        self.assertIsNone(parts[2]["beat"])

    def test_different_word_boundaries(self):
        parts, rows = music_map.align("[Chorus]\n一滴水\nMúlih!", words((3, "一滴"), (4, "水"), (5, "Mu"), (6, "lih")), [])
        self.assertEqual(parts[0]["word"], 3)
        self.assertEqual([r["word"] for r in rows], [3, 5])
        self.assertFalse(any(r["check"] for r in rows))

    def test_build_reads_only_named_takes_and_checks_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = dict(title="Test", takes={"take_a": "", "take_b": ""}, lyrics="[Chorus]\nHome", hit=90)
            music_map.write_report(root / "brief.json", brief)
            p = root / "music/take_a.mp3"
            p.parent.mkdir()
            p.write_bytes(b"take")
            (p.parent / "take_c.tmp.mp3").write_bytes(b"partial")
            music_map.write_report(p.with_suffix(".words.json"), dict(words=words((4, "Home")), audio_duration_secs=10))
            take, = music_map.build(root)
            self.assertEqual(take["sections"][0]["word"], 4)
            self.assertTrue(take["warnings"])
            self.assertEqual(music_map.read(root / "brief.json"), brief)
            music_map.write_report(p.with_suffix(".json"), dict(sha256="wrong"))
            with self.assertRaisesRegex(ValueError, "receipt"):
                music_map.build(root)
            self.assertEqual(p.read_bytes(), b"take")

    def test_text_report_keeps_blind_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            names = ["take_a", "take_b"]
            music_map.write_report(root / "brief.json", dict(title="Test", takes=names))
            (root / "music").mkdir()
            for name in names:
                path = root / "music" / (name + ".mp3")
                path.write_bytes(name.encode())
                music_map.write_report(path.with_suffix(".analysis.json"), dict(duration=10))
            with patch.object(music_map, "listening_copies") as copies, \
                    patch.object(music_map.SystemRandom, "shuffle", side_effect=list.reverse) as shuffle:
                music_map.build(root, blind=True)
                report = music_map.build(root)
                self.assertEqual([t["take"] for t in report], list(reversed(names)))
                copies.assert_called_once()
                shuffle.assert_called_once()


class Visibility(unittest.TestCase):
    def setUp(self):
        self.observer = screen.Visibility(30)
        self.sprite = SimpleNamespace(name="hero/wave", anchor=[0, 0], meta={"ppu": 1}, size=2)

    def draw(self, status):
        frame = np.zeros((4, 4, 3), dtype=np.uint8)
        def paint():
            if status != "hidden":
                frame[1, 1] = 255
        self.observer.watch(self.sprite, frame, 1, 1, paint)
        if status == "covered":
            frame[:] = 0

    def test_entire_wave_hidden(self):
        for i in range(110):
            self.draw("visible" if i < 6 else "hidden")
            self.observer.finish_frame(i)
        run, = self.observer.finish(110)
        self.assertEqual((run["kind"], run["frames"], run["t"]), ("hidden", 104, .2))

    def test_later_layer_and_short_interruption(self):
        for i in range(24):
            self.draw("hidden" if i < 11 else "covered")
            self.observer.finish_frame(i)
        run, = self.observer.finish(24)
        self.assertEqual((run["kind"], run["frames"]), ("covered", 13))

    def test_visible_copy_and_gap_do_not_raise_alert(self):
        for i in range(25):
            self.draw("hidden")
            if i % 10 == 0:
                self.draw("visible")
            self.observer.finish_frame(i)
        self.assertEqual(self.observer.finish(25), [])

    def test_title_contrast(self):
        mask = np.ones((10, 10), bool)
        f = np.full((10, 10, 3), 240, np.uint8)
        self.assertIsNone(screen.title_check(f, mask, 2))
        f[:2] = pixkit.INK
        self.assertEqual(screen.title_check(f, mask, 2)["percent"], 20)

    def test_fast_translation_in_window(self):
        brief = {"full":{"start":10, "end":12}, "lines":[
            {"from":1, "to":1.1, "ja":"Outside the window"},
            {"from":10.5, "to":11, "ja":"one", "zh":"这是一个测试"}]}
        flag, = screen.caption_checks(brief)
        self.assertEqual(flag["t"], .5)
        self.assertEqual(flag["text"], "这是一个测试")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg")
class ScreeningSmoke(unittest.TestCase):
    def test_local_outputs_and_source_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            take = root / "music/take_a.mp3"
            take.parent.mkdir()
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(take)], check=True)
            music_map.write_report(take.with_suffix(".analysis.json"), dict(duration=2))
            brief = dict(title="Test", take="take_a", full=dict(start=.5, end=1.5), grid=32, fps=30, lines=[])
            music_map.write_report(root / "brief.json", brief)
            (root / "film.py").write_text("""
import numpy as np
from pixkit import Sprite, Captions
def make(ctx):
    class Actor(Sprite):
        def __init__(self):
            self.name, self.anchor, self.size, self.meta = "hero/test", [0, 0], 2, {}
            self.frames = np.full((1,2,2,4), 200, dtype=np.uint8)
            self.last = {}
    actor = Actor()
    class Wall:
        def blocks(self, *args):
            return np.ones((32,32), bool)
    caps = Captions.__new__(Captions)
    def draw(i,t,T):
        assert abs(T - t - .5) < 1e-6
        f = np.zeros((32,32,3), np.uint8)
        actor.draw(f, 0, 2, 2, occ=Wall(), reveal=0 if i < 5 else 1, bayer=np.zeros((32,32)))
        caps.draw(f,T)
        return f
    return draw
""", encoding="utf-8")
            def sources():
                return {p:hashlib.sha256(p.read_bytes()).digest() for p in root.rglob("*")
                        if p.is_file() and p.suffix != ".pyc" and "build" not in p.parts}
            before = sources()
            original = pixkit.Sprite
            music_map.build(root, blind=True)
            report = screen.screen(root)
            self.assertIs(pixkit.Sprite, original)
            self.assertEqual(sources(), before)
            self.assertEqual(report["findings"][0]["frames"], 25)
            def streams(filename):
                return json.loads(subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(root/"build"/filename)]))["streams"]
            stage, = streams("staging.mp4")
            self.assertEqual((stage["codec_type"], stage["nb_frames"]), ("video", "30"))
            self.assertEqual([s["codec_name"] for s in streams("listen-1.mp4")], ["h264", "mp3"])
            def audio_hash(path):
                return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path),
                                                "-map", "0:a:0", "-c:a", "copy", "-f", "hash", "-"])
            self.assertEqual(audio_hash(take), audio_hash(root / "build/listen-1.mp4"))


if __name__ == "__main__":
    unittest.main()
