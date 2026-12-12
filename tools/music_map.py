"""Find listening cues in existing takes. No network, generation or edits to a brief."""
import argparse
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
from secrets import SystemRandom
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import unicodedata


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_report(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as fp:
        fp.write(body)
    Path(fp.name).replace(path)


def letters(text):
    # Match across differences in punctuation, accents and word boundaries.
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if c.isalnum())


def align(lyrics, words, beats):
    """Map the song in order, including repeated refrains. Never consult timed captions or hit."""
    lines, sections, script = [], [], ""
    for raw in lyrics.splitlines():
        tag = re.match(r"\s*\[([^\]]+)\]", raw)
        if tag:
            sections.append((tag[1], len(script)))
        text = re.sub(r"\[[^\]]+\]", "", raw).strip()
        key = letters(text)
        if key:
            lines.append((text, len(script), len(script) + len(key)))
            script += key

    spoken = [w for w in words if w.get("type") == "word" and w.get("start") is not None]
    chars = [(ch, i) for i, w in enumerate(spoken) for ch in letters(w["text"])]
    transcript = "".join(ch for ch, _ in chars)
    if not script or not transcript:
        return [], []
    blocks = SequenceMatcher(None, script, transcript, autojunk=False).get_matching_blocks()
    match = {i + k: j + k for i, j, n in blocks for k in range(n)}

    # A stronger repeat can pull the whole alignment past the first performance.
    # Repair the section once so the hook and individual lines use the same words.
    starts = {}
    for (_, start), (_, end) in zip(sections, sections[1:] + [("", len(script))]):
        size = end - start
        prior = match.get(start - 1)
        if size < 8 or prior is None or not all(
                match.get(start - k) == prior + 1 - k for k in range(1, 5)):
            continue
        hits = [p for p in range(start, end) if p in match]
        if not hits or match[hits[-1]] - prior <= 1.5 * size:
            continue
        offset = prior + 1
        local = SequenceMatcher(None, script[start:end], transcript[offset:offset + size], autojunk=False)
        blocks = local.get_matching_blocks()
        if local.ratio() >= 2 / 3 and any(i <= 3 and j <= 3 and n >= 4 for i, j, n in blocks):
            for p in hits:
                del match[p]
            match.update({start + i + k: offset + j + k for i, j, n in blocks for k in range(n)})
            starts[start] = offset

    def locate(start, end):
        hits = [p for p in range(start, end) if p in match]
        ratio = len(hits) / (end - start)
        if not hits or hits[0] - start > 3 or (ratio < 0.55 and start not in starts):
            return None, ratio, ""
        first = chars[starts.get(start, match[hits[0]])][1]
        last = chars[match[hits[-1]]][1]
        heard = " ".join(w["text"] for w in spoken[first:last + 1])
        return spoken[first]["start"], ratio, heard

    cues = []
    for i, (name, start) in enumerate(sections):
        end = sections[i + 1][1] if i + 1 < len(sections) else len(script)
        if end == start:
            continue  # Instrumental labels do not establish an onset.
        word, score, _ = locate(start, min(start + 32, end))
        beat = min(beats, key=lambda b: abs(b - word)) if beats and word is not None else None
        chorus = bool(re.search(r"\bchorus\b", name, re.I) and not re.search(r"\bpre\b", name, re.I))
        cues.append(dict(name=name, chorus=chorus, word=word, beat=beat, match=round(score, 2)))

    rows = []
    for text, start, end in lines:
        word, ratio, heard = locate(start, end)
        rows.append(dict(text=text, word=word, heard=heard, match=round(ratio, 2),
                         check=word is None or ratio < .75 or letters(text) != letters(heard)))
    # A take can continue singing after the last written line, e.g. a repeated
    # chorus or an improvised coda. Give that extra audio its own replay button.
    if match:
        tail = chars[max(match.values())][1] + 1
        extra = " ".join(w["text"] for w in spoken[tail:])
        if len(letters(extra)) >= 4:
            rows.append(dict(text="", word=spoken[tail]["start"], heard=extra, match=0,
                             check=True, extra=True))
    return cues, rows


def map_take(path, lyrics):
    analysis = path.with_suffix(".analysis.json")
    transcript = path.with_suffix(".words.json")
    a = read(analysis) if analysis.exists() else {}
    w = read(transcript) if transcript.exists() else {}
    warnings = []
    if not a:
        warnings.append("No beat analysis. Run analyse.py for this take.")
    if lyrics.strip() and not w.get("words"):
        warnings.append("No timed words. Check the recording by ear.")
    cues, lines = align(lyrics, w.get("words", []), a.get("beats", []))
    duration = a.get("duration") or w.get("audio_duration_secs")
    if not duration:
        duration = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "csv=p=0", str(path)], text=True))
    receipt = path.with_suffix(".json")
    digest = read(receipt).get("sha256") if receipt.exists() else None
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest and actual != digest:
        raise ValueError(f"{path.name} differs from its receipt. Check the source recording.")
    return dict(take=path.stem, sha256=actual, duration=round(duration, 3), tempo=a.get("tempo"),
                rise=a.get("rise_at"), sections=cues, lines=lines, warnings=warnings)


def listening_copies(paths, build):
    # A video reader may only accept a file with a picture stream. Keep the MP3
    # packets intact and strip metadata that could identify the takes.
    with TemporaryDirectory(dir=build) as tmp:
        for number, path in enumerate(paths, 1):
            out = Path(tmp) / f"listen-{number}.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=5",
                "-i", str(path), "-map", "0:v", "-map", "1:a:0", "-map_metadata", "-1",
                "-c:v", "libx264", "-tune", "zerolatency", "-c:a", "copy", "-shortest",
                "-movflags", "+faststart", str(out)], check=True)
        for out in Path(tmp).glob("listen-*.mp4"):
            out.replace(build / out.name)


def build(root, blind=False):
    brief = read(root / "brief.json")
    music = root / "music"
    # Ignore temporary MP3s, abandoned experiments and files from another project.
    names = set(brief.get("takes", {}))
    if brief.get("take"):
        names.add(brief["take"])
    paths = sorted(p for p in music.glob("*.mp3") if p.stem in names)
    if not paths:
        raise ValueError("No recordings match the takes in the brief.")
    dest = root / "build/music_map.json"
    # Keep numbers stable when someone prints the text report after a blind pass.
    order = [] if blind or not dest.exists() else [t["take"] for t in read(dest)["takes"]]
    if sorted(order) == [p.stem for p in paths]:
        paths.sort(key=lambda p: order.index(p.stem))
    else:
        SystemRandom().shuffle(paths)
    takes = [map_take(p, brief.get("lyrics", "")) for p in paths]
    if blind:
        dest.parent.mkdir(exist_ok=True)
        listening_copies(paths, dest.parent)
    write_report(dest, dict(title=brief["title"], lyrics=brief.get("lyrics", ""), takes=takes))
    return takes


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--blind", action="store_true", help="Make numbered copies for a video reader. Hide take names in the log.")
    args = parser.parse_args()
    try:
        takes = build(args.root, args.blind)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    for number, take in enumerate(takes, 1):
        if args.blind:
            print(args.root / "build" / f"listen-{number}.mp4")
            continue
        print(number, take["take"], take["duration"], "seconds,", take["tempo"] or "unknown", "BPM")
        for warning in take["warnings"]:
            print(" ", warning)
        for cue in take["sections"]:
            print(" ", cue["name"], "word", cue["word"], "beat", cue["beat"])
        print("  Transcript differences to hear:", sum(line["check"] for line in take["lines"]))
    print(f"http://127.0.0.1:5350/tools/review/listen.html?film={args.root.resolve().name}")


if __name__ == "__main__":
    main()
