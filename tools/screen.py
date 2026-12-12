"""Screen the staging of a trusted film. Only write review files under build/."""
import argparse
import importlib.util
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

import pixkit
from music_map import map_take, read, write_report


class Visibility:
    """Track changed sprite pixels before and after later layers on the grid."""

    def __init__(self, fps):
        self.fps = fps
        self.pending = []
        self.runs = {}
        self.findings = []
        self.count = 0

    def watch(self, sprite, frame, x, y, paint):
        self.count += 1
        x0 = round(x - sprite.anchor[0])
        y0 = round(y - sprite.anchor[1])
        h, w = frame.shape[:2]
        box = (slice(max(0, y0), max(0, min(h, y0 + sprite.size))),
               slice(max(0, x0), max(0, min(w, x0 + sprite.size))))
        before = frame[box].copy()
        paint()
        after = frame[box]
        changed = (before != after).any(axis=2)
        point = (round(x), round(y - sprite.meta.get("ppu", 0)))
        # Keep the original drawing surface. A film can crop and scale it into a
        # panel, in which case the delivered coordinates no longer match the grid.
        self.pending.append((sprite.name, point, after, changed, after[changed]))

    def finish_frame(self, i):
        # One clip can drive several people. Warn only when all copies disappear.
        status = {}
        for name, point, surface, mask, pixels in self.pending:
            if len(pixels) and np.any(np.all(surface[mask] == pixels, axis=1)):
                status[name] = None
            elif name not in status:
                status[name] = ("covered" if len(pixels) else "hidden", point)
        self.pending.clear()
        for name in list(self.runs):
            if not status.get(name) or status[name][0] != self.runs[name]["kind"]:
                self.close(name, i)
        for name, result in status.items():
            if result and name not in self.runs:
                kind, (x, y) = result
                self.runs[name] = dict(kind=kind, clip=name, first=i, x=x, y=y)

    def close(self, name, end):
        run = self.runs.pop(name)
        frames = end - run["first"]
        if frames >= math.ceil(0.4 * self.fps):
            self.findings.append(dict(**run, frames=frames, t=round(run["first"] / self.fps, 4)))

    def finish(self, frames):
        for name in list(self.runs):
            self.close(name, frames)
        return self.findings


def title_check(frame, mask, seconds):
    """Estimate ink contrast at the standard title pixels on the opening plate."""
    if not mask.any():
        return None

    def luminance(rgb):
        c = np.asarray(rgb, dtype=float) / 255
        return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4) @ [.2126, .7152, .0722]

    ink = luminance(pixkit.INK)
    bg = luminance(frame[mask])
    low = (np.maximum(ink, bg) + .05) / (np.minimum(ink, bg) + .05) < 3
    if low.mean() < .1:
        return None
    y, x = np.nonzero(mask)
    return dict(kind="title", t=seconds, percent=round(low.mean() * 100),
                x=round(x[low].mean()), y=round(y[low].mean()))


def caption_checks(brief):
    # A reading cue, not a language verdict. Compare each row separately.
    start, end = brief["full"]["start"], brief["full"]["end"]
    for line in brief.get("lines", []):
        t, until = max(start, line["from"]), min(end, line["to"])
        if until <= t:
            continue
        for row in ("ja", "zh", "id"):
            text = line.get(row, "")
            units = sum(2 if "\u3040" <= c <= "\ud7af" else 1 for c in text if not c.isspace())
            if units > 18 * (until - t):
                yield dict(kind="caption", t=round(t - start, 4), seconds=round(until - t, 2), text=text)
                break


def stage(root, brief, analysis, destination):
    spec = importlib.util.spec_from_file_location("screened_film", root / "film.py")
    film = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(film)
    fps, grid = brief["fps"], brief["grid"]
    start, end = brief["full"]["start"], brief["full"]["end"]
    frames = round((end - start) * fps)
    if frames < 1:
        raise ValueError("The full window has no frames.")
    observer = Visibility(fps)
    masks = []
    findings = list(caption_checks(brief))

    # Only change this module's imported drawing functions. Keep the normal renderer intact.
    class WatchedSprite(pixkit.Sprite):
        def draw(self, f, i, x, y, occ=None, lift=0, grade=None, rim=None, reveal=1., bayer=None, light=None):
            draw = super().draw
            def paint():
                draw(f, i, x, y, occ, lift, grade, rim, reveal, bayer, light)
            if reveal <= 0 and bayer is not None:
                paint()
            else:
                observer.watch(self, f, x, y, paint)

    class SilentCaptions(pixkit.Captions):
        def draw(self, *args, **kwargs):
            pass

    def silent_title(*args, **kwargs):
        mask = pixkit.title_mask(*args, **kwargs)
        masks.append(mask)
        return np.zeros_like(mask)

    for key, value in list(vars(film).items()):
        if value is pixkit.Sprite:
            setattr(film, key, WatchedSprite)
        elif value is pixkit.Captions:
            setattr(film, key, SilentCaptions)
        elif value is pixkit.title_mask:
            setattr(film, key, silent_title)

    draw = film.make(dict(root=root, brief=brief, a=analysis, start=start, end=end, fps=fps, grid=grid))
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{grid}x{grid}", "-r", str(fps), "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-crf", "14", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           str(destination)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as pipe:
        for i in range(frames):
            t = i / fps
            frame = draw(i, t, start + t)
            if frame.shape != (grid, grid, 3) or frame.dtype != np.uint8:
                raise ValueError(f"Invalid frame at {t:.3f} s.")
            observer.finish_frame(i)
            if i == min(2 * fps, frames - 1) and masks:
                result = title_check(frame, masks[0], t)
                if result:
                    findings.append(result)
            pipe.stdin.write(frame.tobytes())
    if pipe.returncode:
        raise RuntimeError(f"FFmpeg exited with code {pipe.returncode}")
    findings.extend(observer.finish(frames))
    return dict(frames=frames, draws=observer.count, standardTitle=bool(masks),
                findings=sorted(findings, key=lambda item: item["t"]))


def screen(root):
    brief = read(root / "brief.json")
    take = root / "music" / (brief["take"] + ".mp3")
    analysis = read(take.with_suffix(".analysis.json"))
    music = map_take(take, brief.get("lyrics", ""))
    build = root / "build"
    build.mkdir(exist_ok=True)
    report = build / "screening.json"
    # Never advertise an old staging pass after an interrupted or failed new run.
    report.unlink(missing_ok=True)
    with TemporaryDirectory(dir=build) as tmp:
        video = Path(tmp) / "staging.mp4"
        data = stage(root, brief, analysis, video)
        video.replace(build / video.name)
    data.update(take=brief["take"], full=brief["full"], fps=brief["fps"],
                music={key: music[key] for key in ("sections", "rise", "warnings")})
    write_report(report, data)
    return data


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    result = screen(args.root)
    print(result["frames"], "frames,", result["draws"], "sprite draws.")
    if not result["draws"]:
        print("No standard sprite calls to check.")
    if not result["standardTitle"]:
        print("Check custom title art in the master.")
    for item in result["findings"]:
        print(f'{item["t"]:7.2f}s', item["kind"], item.get("clip", item.get("text", "")),
              str(item["frames"]) + " frames" if "frames" in item else "")
    print(f"http://127.0.0.1:5350/?film={args.root.resolve().name}&screen=1")


if __name__ == "__main__":
    main()
