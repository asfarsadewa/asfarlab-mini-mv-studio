# Generates the Lyria takes named in a brief. Each run sends at most one paid request for each take.
# A complete take has audio and a receipt. The receipt carries the SHA-256 of the audio.
# An approved film never generates. A run only reports its takes.
# A local failure after a paid response keeps the response in music/.pending/<take>/.
# --recover finishes pending takes and writes receipts for audio that has none. --recover never sends a request.
# Usage: python tools/lyria.py mvs/<id> [--recover]
import base64, hashlib, json, math, os, shutil, subprocess, sys, time, urllib.error, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "lyria-3.5"
PROBE_TIMEOUT = 60
STOP = ("FAILED", "PENDING", "ORPHAN", "BUSY", "MISMATCH")


def request(prompt):
    body = json.dumps({"model": MODEL, "input": prompt, "response_format": {"type": "audio"}}).encode()
    headers = {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]}
    with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=300) as r:
        return json.load(r)


def ffprobe_ready():
    """True if ffprobe runs and exits cleanly. A file on PATH alone is not enough."""
    try:
        r = subprocess.run(["ffprobe", "-version"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def probe_seconds(path):
    """Returns the audio length, or 0 if ffprobe cannot read the file."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=PROBE_TIMEOUT)
        seconds = float(r.stdout) if r.returncode == 0 else 0.0
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0
    return seconds if math.isfinite(seconds) and seconds > 0 else 0.0


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_durable(path, data):
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def paths(root, name):
    music = root / "music"
    return music / f"{name}.mp3", music / f"{name}.json", music / ".pending" / name, music / f"{name}.lock"


def take(root, name, style, lyrics, approved=False, recover=False):
    """Holds a lock file for the take, so two runs cannot pay for the same take."""
    lock = paths(root, name)[3]
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return f"BUSY {name}: {lock} exists, so another run holds the take. If no run is active, delete the lock."
    try:
        os.write(fd, f"{os.getpid()} {time.strftime('%Y-%m-%d %H:%M:%S')}\n".encode())
        os.close(fd)
        return locked_take(root, name, style, lyrics, approved, recover)
    finally:
        lock.unlink(missing_ok=True)


def locked_take(root, name, style, lyrics, approved, recover):
    out, receipt, pending, _ = paths(root, name)
    attempts = sorted(p for p in pending.iterdir() if p.is_dir()) if pending.is_dir() else []
    if attempts:
        if recover:
            return publish(name, attempts[-1], out, receipt, "Recovered")
        return f"PENDING {name}: a paid response waits in {attempts[-1]}. Run with --recover. The tool does not send a new request."
    if out.exists() and receipt.exists():
        return check_pair(name, out, receipt)
    if out.exists():
        if recover:
            return adopt_orphan(name, out, receipt)
        if approved:
            return f"Skip {name}: the film is approved. The audio has no receipt."
        return (f"ORPHAN {name}: the audio has no receipt. The tool does not replace it. "
                f"Run with --recover to keep it. Delete it to make a new take.")
    if approved:
        return f"Skip {name}: the film is approved. The take does not exist. The tool does not generate it."
    if recover:
        return f"Skip {name}: the take has nothing to recover."

    prompt = f"{style}\n\nLyrics, sung exactly as written:\n{lyrics}"
    started = time.time()
    try:
        data = request(prompt)
    except urllib.error.HTTPError as e:
        return f"FAILED {name}: HTTP {e.code}: {e.read().decode(errors='replace')[:300]} The tool does not retry. Run again for a new request."
    except Exception as e:
        # A timeout is ambiguous. The service can finish the take and charge for it.
        return f"FAILED {name}: {str(e)[:300]} The tool does not retry. A new run can cost a second take."
    attempt = pending / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    try:
        attempt.mkdir(parents=True)
        saved = {"prompt": prompt, "seconds": round(time.time() - started, 1), "response": data}
        write_durable(attempt / "response.json", json.dumps(saved, ensure_ascii=False).encode("utf-8"))
    except Exception as e:
        return f"FAILED {name}: the tool cannot save the paid response: {str(e)[:300]} The tool does not send a new request."
    return publish(name, attempt, out, receipt, "Generated")


def check_pair(name, out, receipt):
    try:
        kept = json.loads(receipt.read_text(encoding="utf-8")).get("sha256")
    except (OSError, ValueError, AttributeError):
        return f"MISMATCH {name}: the tool cannot read the receipt. The tool does not replace the take."
    if kept and kept != sha256(out.read_bytes()):
        return f"MISMATCH {name}: the audio does not match the SHA-256 in its receipt. The tool does not replace the take."
    return f"Skip {name}: the take exists."


def publish(name, attempt, out, receipt, verb):
    """Turns a saved paid response into a take. It never sends a request. If it fails, the response stays for --recover."""
    temp_audio = out.with_name(f"{name}.{attempt.name}.tmp.mp3")
    temp_receipt = receipt.with_name(f"{name}.{attempt.name}.tmp.json")
    try:
        saved = json.loads((attempt / "response.json").read_text(encoding="utf-8"))
        data, prompt = saved["response"], saved["prompt"]
        blocks = [b for s in data.get("steps", []) for b in s.get("content", [])]
        audio = next((b for b in blocks if b.get("type") == "audio" and b.get("data")), None)
        if audio is None:
            raise RuntimeError(f"The response has no audio. Status {data.get('status')}. Text: {[b.get('text') for b in blocks]}.")
        sound = base64.b64decode(audio["data"], validate=True)
        digest = sha256(sound)
        if out.exists() and sha256(out.read_bytes()) != digest:
            raise RuntimeError(f"{out.name} holds other audio. Move it away first.")
        try:
            write_durable(temp_audio, sound)
            if probe_seconds(temp_audio) <= 0:
                raise RuntimeError("ffprobe cannot read the audio.")
            write_durable(temp_receipt, json.dumps({
                "model": MODEL, "prompt": prompt, "interactionId": data.get("id"), "mime": audio.get("mime_type"),
                "seconds": saved.get("seconds"), "text": [b.get("text") for b in blocks if b.get("type") == "text"],
                "sha256": digest, "promptSha256": sha256(prompt.encode("utf-8")),
            }, ensure_ascii=False, indent=2).encode("utf-8"))
            os.replace(temp_audio, out)
            os.replace(temp_receipt, receipt)  # The receipt arrives last, so it marks a complete take.
        finally:
            temp_audio.unlink(missing_ok=True)
            temp_receipt.unlink(missing_ok=True)
    except Exception as e:
        return f"PENDING {name}: {str(e)[:300]} The paid response stays in {attempt}. Fix the cause. Then run with --recover."
    shutil.rmtree(attempt, ignore_errors=True)
    for folder in (attempt.parent, attempt.parent.parent):
        try:
            folder.rmdir()
        except OSError:
            break
    return f"{verb} {name}."


def adopt_orphan(name, out, receipt):
    seconds = probe_seconds(out)
    if seconds <= 0:
        return f"ORPHAN {name}: ffprobe cannot read the audio. The tool keeps the audio and writes no receipt."
    temp = receipt.with_name(f"{name}.recover.tmp.json")
    try:
        write_durable(temp, json.dumps({
            "model": None, "prompt": None, "interactionId": None, "recovered": time.strftime("%Y-%m-%d %H:%M"),
            "note": "The tool wrote this receipt for audio that had none. The request that made the audio is unknown.",
            "sha256": sha256(out.read_bytes()), "audioSeconds": round(seconds, 2),
        }, ensure_ascii=False, indent=2).encode("utf-8"))
        os.replace(temp, receipt)
    finally:
        temp.unlink(missing_ok=True)
    return f"Recovered {name}: the tool kept the audio. The new receipt marks the request as unknown."


def main(argv):
    flags = [a for a in argv[1:] if a.startswith("--")]
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1 or set(flags) - {"--recover"}:
        sys.exit("Usage: python tools/lyria.py mvs/<id> [--recover]")
    recover = "--recover" in flags
    if not ffprobe_ready():
        # Without a working ffprobe each paid take fails its check.
        sys.exit("Put a working ffprobe on PATH before you run lyria.py. The command 'ffprobe -version' must succeed.")
    root = Path(args[0])
    brief = json.loads((root / "brief.json").read_text(encoding="utf-8"))
    approved = "approved" in brief
    if approved and not recover:
        print(f"The film is approved on {brief['approved']}. The tool does not generate takes.", flush=True)
    (root / "music").mkdir(exist_ok=True)
    with ThreadPoolExecutor() as pool:
        jobs = [pool.submit(take, root, n, s, brief["lyrics"], approved, recover) for n, s in brief["takes"].items()]
        results = [j.result() for j in jobs]
    print("\n".join(results))
    # A studio song runs about 1:30. Older films set their own limits in their briefs.
    low, high = brief.get("min_seconds", 75), brief.get("max_seconds", 110)
    short = False
    for name in brief["takes"]:
        path = root / "music" / f"{name}.mp3"
        if path.exists():
            seconds = probe_seconds(path)
            print(f"{name}: {seconds:.1f} s" + (f"  OUTSIDE: the song must run {low} to {high} s. Change the prompt and the lyrics." if not low <= seconds <= high else ""))
            short = short or not low <= seconds <= high
    return 1 if short or any(r.startswith(STOP) for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
