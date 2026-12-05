"""Offline safety tests for tools/lyria.py. They never send a request and never touch a real film.

Run from the repo root: python -m unittest tests.test_lyria
Based on an independent audit (findings F1 to F6). Fake audio lives in a temporary folder.
"""
import base64, importlib.util, json, os, subprocess, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).resolve().parent.parent / "tools" / "lyria.py"


def load():
    spec = importlib.util.spec_from_file_location("lyria_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def response(n, payload=b"OFFLINE_FAKE_MP3"):
    return {"id": f"mock-{n}", "status": "completed", "steps": [{"content": [
        {"type": "audio", "mime_type": "audio/mpeg", "data": base64.b64encode(payload).decode("ascii")}]}]}


class LyriaSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "film"
        (self.root / "music").mkdir(parents=True)
        self.lyria = load()
        self.calls = []
        self.lyria.request = self.fake
        self.lyria.probe_seconds = lambda _p: 95.0
        blocker = mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("A real request was attempted"))
        blocker.start()
        self.addCleanup(blocker.stop)
        self.addCleanup(self.tmp.cleanup)

    def fake(self, _prompt):
        self.calls.append(1)
        return response(len(self.calls))

    def run_take(self, name="take_a", **kw):
        return self.lyria.take(self.root, name, "style", "lyric", **kw)

    def music(self, rel):
        return self.root / "music" / rel

    def pending(self, name="take_a"):
        return self.music(f".pending/{name}")

    # Ordinary generation
    def test_one_request_makes_audio_and_receipt(self):
        self.assertEqual(self.run_take(), "Generated take_a.")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.music("take_a.mp3").read_bytes(), b"OFFLINE_FAKE_MP3")
        receipt = json.loads(self.music("take_a.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["interactionId"], "mock-1")
        self.assertEqual(receipt["sha256"], self.lyria.sha256(b"OFFLINE_FAKE_MP3"))
        self.assertFalse(self.music(".pending").exists())
        self.assertFalse(self.music("take_a.lock").exists())
        self.assertTrue(self.run_take().startswith("Skip"))
        self.assertEqual(len(self.calls), 1)

    # F1: a local failure after a paid response never sends a second request
    def test_unreadable_audio_stays_pending_then_recovers_offline(self):
        self.lyria.probe_seconds = lambda _p: 0.0
        self.assertTrue(self.run_take().startswith("PENDING"))
        self.assertTrue(self.pending().exists())
        self.assertFalse(self.music("take_a.mp3").exists())
        self.assertTrue(self.run_take().startswith("PENDING"))
        self.lyria.probe_seconds = lambda _p: 95.0
        self.assertEqual(self.run_take(recover=True), "Recovered take_a.")
        self.assertTrue(self.music("take_a.json").exists())
        self.assertEqual(len(self.calls), 1)

    def test_broken_ffprobe_after_response_does_not_request_again(self):
        self.lyria.probe_seconds = load().probe_seconds
        with mock.patch.object(subprocess, "run", side_effect=OSError("exec format error")):
            self.assertTrue(self.run_take().startswith("PENDING"))
        self.assertEqual(len(self.calls), 1)

    def test_audio_write_failure_keeps_response(self):
        real = self.lyria.write_durable
        def broken(path, data):
            if str(path).endswith(".tmp.mp3"):
                raise OSError("disk full")
            return real(path, data)
        self.lyria.write_durable = broken
        self.assertTrue(self.run_take().startswith("PENDING"))
        self.assertTrue(self.pending().exists())
        self.assertEqual(len(self.calls), 1)

    def test_response_save_failure_does_not_request_again(self):
        self.lyria.write_durable = mock.Mock(side_effect=OSError("read-only volume"))
        self.assertTrue(self.run_take().startswith("FAILED"))
        self.assertEqual(len(self.calls), 1)

    # F4: the receipt rename fails after the audio rename
    def test_receipt_rename_failure_recovers_without_request(self):
        real = os.replace
        def broken(src, dst):
            if str(src).endswith(".tmp.json"):
                raise OSError("rename failed")
            return real(src, dst)
        with mock.patch.object(os, "replace", side_effect=broken):
            self.assertTrue(self.run_take().startswith("PENDING"))
        self.assertTrue(self.music("take_a.mp3").exists())
        self.assertFalse(self.music("take_a.json").exists())
        self.assertTrue(self.run_take().startswith("PENDING"))
        self.assertEqual(self.run_take(recover=True), "Recovered take_a.")
        self.assertTrue(self.run_take().startswith("Skip"))
        self.assertEqual(len(self.calls), 1)

    def test_receipt_with_other_sha_is_a_mismatch(self):
        self.music("take_a.mp3").write_bytes(b"AUDIO")
        self.music("take_a.json").write_text(json.dumps({"sha256": "0" * 64}), encoding="utf-8")
        self.assertTrue(self.run_take().startswith("MISMATCH"))
        self.assertEqual(self.calls, [])

    def test_legacy_receipt_without_sha_is_complete(self):
        self.music("take_a.mp3").write_bytes(b"AUDIO")
        self.music("take_a.json").write_text(json.dumps({"interactionId": "old"}), encoding="utf-8")
        self.assertTrue(self.run_take().startswith("Skip"))
        self.assertEqual(self.calls, [])

    # F2: audio without a receipt is never replaced
    def test_orphan_audio_is_kept_and_recovered_offline(self):
        self.music("take_a.mp3").write_bytes(b"IRREPLACEABLE")
        self.assertTrue(self.run_take().startswith("ORPHAN"))
        self.assertTrue(self.run_take(recover=True).startswith("Recovered"))
        receipt = json.loads(self.music("take_a.json").read_text(encoding="utf-8"))
        self.assertIsNone(receipt["interactionId"])
        self.assertEqual(receipt["sha256"], self.lyria.sha256(b"IRREPLACEABLE"))
        self.assertEqual(self.music("take_a.mp3").read_bytes(), b"IRREPLACEABLE")
        self.assertEqual(self.calls, [])

    # F3: two runs on one take pay once
    def test_two_runs_on_one_take_pay_once(self):
        lock = threading.Lock()
        def slow(_prompt):
            with lock:
                self.calls.append(1)
            time.sleep(0.4)
            return response(len(self.calls))
        self.lyria.request = slow
        results = []
        threads = [threading.Thread(target=lambda: results.append(self.run_take())) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("Generated take_a.", results)

    def test_held_lock_blocks_the_take(self):
        self.music("take_a.lock").write_text("123\n")
        self.assertTrue(self.run_take().startswith("BUSY"))
        self.assertTrue(self.music("take_a.lock").exists())
        self.assertEqual(self.calls, [])

    # F5: an approved film never generates
    def test_approved_film_does_not_generate_missing_takes(self):
        self.music("take_d.mp3").write_bytes(b"APPROVED_TAKE_D")
        for name in ("take_a", "take_b", "take_c"):
            self.assertTrue(self.run_take(name, approved=True).startswith("Skip"))
        self.assertEqual(self.calls, [])

    def test_approved_audio_without_receipt_is_kept(self):
        self.music("take_a.mp3").write_bytes(b"OWNER_APPROVED")
        self.assertTrue(self.run_take(approved=True).startswith("Skip"))
        self.assertEqual(self.music("take_a.mp3").read_bytes(), b"OWNER_APPROVED")
        self.assertEqual(self.calls, [])

    # A failed request is not retried
    def test_network_failure_is_not_retried(self):
        def fails(_prompt):
            self.calls.append(1)
            raise TimeoutError("timed out")
        self.lyria.request = fails
        self.assertTrue(self.run_take().startswith("FAILED"))
        self.assertEqual(len(self.calls), 1)

    def test_http_failure_is_not_retried(self):
        def fails(_prompt):
            self.calls.append(1)
            raise urllib.error.HTTPError("u", 429, "busy", {}, None)
        self.lyria.request = fails
        self.assertTrue(self.run_take().startswith("FAILED"))
        self.assertEqual(len(self.calls), 1)


class ProbeAndPreflight(unittest.TestCase):
    def setUp(self):
        self.lyria = load()

    def probe(self, *args, **kw):
        with mock.patch.object(subprocess, "run", *args, **kw):
            return self.lyria.probe_seconds("x.mp3")

    # F6: the probe checks the exit code and the number
    def test_probe_rejects_bad_results(self):
        self.assertEqual(self.probe(return_value=subprocess.CompletedProcess([], 1, "120.0\n", "fatal")), 0.0)
        self.assertEqual(self.probe(return_value=subprocess.CompletedProcess([], 0, "nan\n", "")), 0.0)
        self.assertEqual(self.probe(return_value=subprocess.CompletedProcess([], 0, "inf\n", "")), 0.0)
        self.assertEqual(self.probe(return_value=subprocess.CompletedProcess([], 0, "N/A\n", "")), 0.0)
        self.assertEqual(self.probe(side_effect=subprocess.TimeoutExpired("ffprobe", 60)), 0.0)
        self.assertEqual(self.probe(return_value=subprocess.CompletedProcess([], 0, "93.5\n", "")), 93.5)

    def test_preflight_runs_ffprobe(self):
        with mock.patch.object(subprocess, "run", side_effect=OSError("missing")):
            self.assertFalse(self.lyria.ffprobe_ready())
        with mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            self.assertFalse(self.lyria.ffprobe_ready())
        with mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("ffprobe", 20)):
            self.assertFalse(self.lyria.ffprobe_ready())

    def brief(self, tmp, **extra):
        root = Path(tmp) / "film"
        root.mkdir()
        (root / "brief.json").write_text(json.dumps({"lyrics": "l", "takes": {"take_a": "s"}, **extra}), encoding="utf-8")
        return root

    def test_main_stops_before_a_request_if_ffprobe_fails(self):
        self.lyria.request = mock.Mock(side_effect=AssertionError("request sent"))
        self.lyria.ffprobe_ready = lambda: False
        with tempfile.TemporaryDirectory() as tmp:
            root = self.brief(tmp)
            with self.assertRaises(SystemExit):
                self.lyria.main(["lyria.py", str(root)])
        self.lyria.request.assert_not_called()

    def test_main_on_approved_film_sends_nothing(self):
        self.lyria.request = mock.Mock(side_effect=AssertionError("request sent"))
        self.lyria.ffprobe_ready = lambda: True
        with tempfile.TemporaryDirectory() as tmp:
            root = self.brief(tmp, approved="2026-11-15")
            self.assertEqual(self.lyria.main(["lyria.py", str(root)]), 0)
        self.lyria.request.assert_not_called()

    def test_main_rejects_unknown_flags(self):
        with self.assertRaises(SystemExit):
            self.lyria.main(["lyria.py", "mvs/x", "--retry"])


if __name__ == "__main__":
    unittest.main()
