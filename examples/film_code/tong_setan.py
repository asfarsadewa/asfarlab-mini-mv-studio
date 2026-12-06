# Tong Setan. Wiro rides the wall of a wooden barrel at a travelling night fair on the north coast of Java.
# 1979: the crowd leans over the rim and drops coins. 1989: the towns are smaller and his knees are weak. He teaches Jarot.
# 1999: they ride together, then Wiro stands on the rim and watches Jarot ride alone.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import (Captions, Occlusion, Sprite, bayer_field, contact_shadow, ease, along, path_length,
                    text_mask, title_mask)
from studio_paths import font_path

PLATES = ["tong_1979", "tong_1989", "tong_1999"]
# The barrel opening, read from the plate grid. The rider frames are baked with the barrel as a holdout,
# and this ellipse cuts them to the opening.
HOLE = (174, 160, 59, 19)
LAP = 1.5            # seconds per lap
NIGHT = (0.74, 0.78, 0.98)
DAWN = (0.92, 0.88, 0.9)

# Feet on the far walkway, just outside the opening.
def rim_far(x):
    cx, cy, rx, ry = HOLE
    return cy - ry * np.sqrt(max(1 - ((x - cx) / rx) ** 2, 0)) - 5


CROWD_1979 = [("c1", 142, 0.0), ("c2", 160, 0.3), ("c3", 178, 0.6), ("c5", 196, 0.15), ("c6", 214, 0.45)]
# Pale and pink tops read as bare skin at this size, so the later crowds wear strong colours.
CROWD_1989 = [("c1", 150, 0.2), ("c3", 176, 0.5), ("c6", 204, 0.1)]
CROWD_1999 = [("c5", 140, 0.4), ("c6", 208, 0.0)]
TOSSERS = {"c1", "c3", "c5"}
BARKER = (296, 281)
WIRO_DOOR = [(124, 257), (150, 263)]
WIRO_SIT = (150, 263)
JAROT_SWEEP = (98, 283)
JAROT_WATCH = (150, 273)     # on the ground in front of the barrel, back to the camera
WIRO_RIM = 174               # on the far walkway, facing the camera


def make(ctx):
    G, brief, root, a = ctx["grid"], ctx["brief"], Path(ctx["root"]), ctx["a"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    beats = np.array(a["beats"])

    def beat(t):
        # The beat grid ends at 104.27 s. A later time stays raw.
        return float(beats[np.argmin(abs(beats - t))]) if t < beats[-1] else t

    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G, x=18, y=20)
    years = {y: text_mask(y, G, 18, 22, 16) for y in ("1979", "1989", "1999")}

    plates, ground, occ = {}, {}, {}
    for n in PLATES:
        p = np.asarray(Image.open(root / f"plates/{n}-360.png").convert("RGB")).copy()
        # The ground is every pixel that the paper around the island does not reach.
        near = np.abs(p.astype(int) - paper.astype(int)).sum(axis=2) < 40
        reach = np.zeros_like(near)
        reach[0, :] = reach[-1, :] = reach[:, 0] = reach[:, -1] = True
        reach &= near
        while True:
            grown = reach.copy()
            grown[1:] |= reach[:-1]
            grown[:-1] |= reach[1:]
            grown[:, 1:] |= reach[:, :-1]
            grown[:, :-1] |= reach[:, 1:]
            grown &= near
            if (grown == reach).all():
                break
            reach = grown
        plates[n], ground[n], occ[n] = p, ~reach, Occlusion(root, n)

    yy, xx = np.mgrid[0:G, 0:G]
    cx, cy, rx, ry = HOLE
    hole = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 < 1

    # The rider frames: three rings around the wall, 48 steps each.
    rides = {}
    for who in ("wiro", "jarot"):
        d = root / f"props/{who}_wall"
        meta = json.loads((d / "meta.json").read_text())
        frames = {k: np.asarray(Image.open(d / f"{k}.png").convert("RGBA")) for k in meta["frames"]}
        rides[who] = (meta, frames)

    sprites = {}

    def spr(cast, job):
        key = (cast, job)
        if key not in sprites:
            s = Sprite(root, job, cast)
            if cast == "wiro":
                # The white singlet bakes as a pale pink, which reads as bare skin. Pale, low-colour pixels become white cloth.
                fr = s.frames.astype(np.int32)
                hi, lo = fr[..., :3].max(-1), fr[..., :3].min(-1)
                cloth = (fr[..., 3] > 0) & (lo > 88) & (hi - lo < 36)
                v = np.clip(hi[cloth] * 1.5 + 20, 0, 250)
                s.frames = s.frames.copy()
                s.frames[cloth, :3] = (v[:, None] * np.array([1.0, 0.98, 0.94])).astype(np.uint8)
            sprites[key] = s
        return sprites[key]

    # Check each standing spot and each path against the footprints of the plate.
    foot = [o["footprint"] for o in json.loads((root / "occluders.json").read_text())["tong_1979"] if "footprint" in o]

    def clear(x, y, who):
        for fx, fy, frx, fry in foot:
            if ((x - fx) / (frx + 3)) ** 2 + ((y - fy) / (fry + 2)) ** 2 < 1:
                raise SystemExit(f"{who} stands inside a footprint at {x:.0f}, {y:.0f}")
            if not ground["tong_1979"][int(y), int(x)]:
                raise SystemExit(f"{who} stands off the island at {x:.0f}, {y:.0f}")

    for i in range(21):
        clear(*along(WIRO_DOOR, i / 20), "Wiro")
    for name, (x, y) in (("Wiro sits", WIRO_SIT), ("Jarot sweeps", JAROT_SWEEP), ("Barker", BARKER), ("Jarot watches", JAROT_WATCH)):
        clear(x, y, name)

    def graded(p, g):
        return np.clip(p.astype(np.float32) * np.array(g, np.float32), 0, 255).astype(np.uint8)

    def base(plate, g):
        f = plates[plate].copy()
        m = ground[plate]
        f[m] = graded(f[m], g)
        return f

    def person(f, cast, job, t, x, y, plate, g, mode="loop", rim=False, reveal=1.0, speed=1.0):
        s = spr(cast, job)
        i = s.index(t * speed, mode)
        o = None if rim else occ[plate]
        if not rim:
            contact_shadow(f, x, y, 7, 2, 0.5, bayer, ground[plate], occ=o)
        s.draw(f, i, x, y, o, grade=g, reveal=reveal, bayer=bayer)

    def walk(f, cast, job, path, t, plate, g):
        s = spr(cast, job)
        u = min(t * s.speed() / path_length(path), 1.0)
        x, y = along(path, u)
        person(f, cast, job, t, x, y, plate, g)
        return u >= 1.0

    def rider(f, who, theta, ring, g, wobble=0.0):
        meta, frames = rides[who]
        s = int(round((theta % 360) / (360 / meta["steps"]))) % meta["steps"]
        fr = frames[f"{ring}_{s:03d}"]
        ax, ay = meta["anchor"]
        x0, y0 = int(round(cx - ax)), int(round(cy - ay + wobble))
        h, w = fr.shape[:2]
        ys, xs = slice(max(y0, 0), min(y0 + h, G)), slice(max(x0, 0), min(x0 + w, G))
        part = fr[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        m = (part[..., 3] > 128) & hole[ys, xs]
        rgb = graded(part[..., :3], g)
        f[ys, xs][m] = rgb[m]

    def riders(f, items, g):
        # The farther rider is drawn first.
        for who, theta, ring, wob in sorted(items, key=lambda r: -np.sin(np.radians(r[1]))):
            rider(f, who, theta, ring, g, wob)

    def lap(T, t0, offset=0.0, period=LAP):
        return offset + 360.0 * (T - t0) / period

    def climb(T, t0):
        # The rider rises from the low ring to the wall to the high ring.
        u = T - t0
        return "low" if u < 1.6 else ("wall" if u < 3.4 else "high")

    def coins(f, T, crowd, t0, t1, g):
        # Coins fall from the hands of the tossers into the barrel.
        if not (t0 <= T < t1 + 1.2):
            return
        rng = np.random.default_rng(7)
        for cast, x, ph in crowd:
            if cast not in TOSSERS:
                continue
            for k in range(6):
                start = t0 + ph + k * 0.55 + rng.uniform(0, 0.2)
                u = T - start
                if u < 0 or start > t1:
                    continue
                px = x + 4 + rng.uniform(-3, 3) + u * rng.uniform(-6, 6)
                py = rim_far(x) - 24 + 60 * u * u - 10 * u
                if py > cy + 12 or u > 1.2:
                    continue
                px, py = int(round(px)), int(round(py))
                if 0 <= px < G - 2 and 0 <= py < G - 1:
                    shine = (T * 9 + k) % 1 < 0.5
                    f[py, px:px + 2] = (250, 214, 110) if shine else (196, 150, 64)

    def crowd(f, T, people, plate, g, cheer_from, toss=None):
        for cast, x, ph in people:
            y = rim_far(x)
            if toss and cast in TOSSERS and toss[0] <= T < toss[1]:
                job = f"{cast}_toss"
            elif T >= cheer_from:
                jobs = [j for j in (f"{cast}_cheer", f"{cast}_clap") if (root / cast / "sprites" / f"{j}.json").exists()]
                job = jobs[int((T - cheer_from + ph * 4) // 4) % len(jobs)] if jobs else f"{cast}_idle"
            else:
                job = f"{cast}_idle"
            person(f, cast, job, T + ph, x, y, plate, g, rim=True)

    def year_label(f, y, T, t0, t1):
        k = ease((T - t0) / 0.6) * (1 - ease((T - t1) / 0.6))
        if k > 0:
            m = years[y] & (bayer < k)
            f[m] = (24, 22, 28)

    def barker(f, T, plate, g, active):
        job = ("b_point" if int(T / 2.2) % 2 else "b_offer") if active else "b_idle"
        person(f, "barker", job, T, *BARKER, plate, g)

    # Scenes, in song time.
    def scene_1979(T):
        plate, g = "tong_1979", NIGHT
        f = base(plate, g)
        barker(f, T, plate, g, 8.8 <= T < 26)
        crowd(f, T, CROWD_1979, plate, g, cheer_from=beat(8.76), toss=(21.6, 25.6))
        coins(f, T, CROWD_1979, 21.9, 25.2, g)
        if T >= 2.0:
            riders(f, [("wiro", lap(T, 2.0, 200), climb(T, 2.0), 0)], g)
        return f

    def scene_1989_quiet(T):
        # After the show. The barrel is empty. Wiro limps out of the door and sits. A boy sweeps the field.
        plate, g = "tong_1989", DAWN
        f = base(plate, g)
        t = T - 26.0
        if t < 2.6:
            done = walk(f, "wiro", "w_limp_r", WIRO_DOOR, t, plate, g)
        else:
            person(f, "wiro", "w_sit", t - 2.6, *WIRO_SIT, plate, g, mode="pingpong")
        person(f, "jarot", "j_idle_b", t + 1.3, *JAROT_SWEEP, plate, g)
        return f

    def scene_1989_show(T):
        plate, g = "tong_1989", NIGHT
        f = base(plate, g)
        rap = T >= 56.6
        barker(f, T, plate, g, rap)
        crowd(f, T, CROWD_1989, plate, g, cheer_from=beat(34.43))
        if T < 63.0:
            riders(f, [("wiro", lap(T, 34.0, 90, LAP * 1.1), "high" if T >= 43.8 else "wall", 0)], g)
        # The boy watches the barrel from the field, his back to the camera.
        person(f, "jarot", "j_idle_b", T - 34.4, *JAROT_WATCH, plate, g)
        return f

    def scene_lesson(T):
        # Dawn. The tent comes down. Then the first lesson: the boy rides low, Wiro rides behind him.
        plate, g = "tong_1989", DAWN
        f = base(plate, g)
        if T >= 65.0:
            th = lap(T, 65.0, 120, LAP * 1.6)
            wob = np.sin((T - 65) * 23) * 1.2
            riders(f, [("jarot", th, "low", wob), ("wiro", th - 60, "low", 0)], g)
        else:
            person(f, "wiro", "w_sad", T - 63.0, *WIRO_SIT, plate, g)
            person(f, "jarot", "j_sit_b", T - 63.0, WIRO_SIT[0] + 22, WIRO_SIT[1] + 4, plate, g)
        return f

    def scene_1999(T):
        plate, g = "tong_1999", NIGHT
        f = base(plate, g)
        crowd(f, T, CROWD_1999, plate, g, cheer_from=beat(67.18))
        alone = T >= 82.4
        th = lap(T, 67.2, 30)
        items = [("jarot", th, "high" if T >= 86.8 else "wall", 0)]
        if T < 81.4:
            items.append(("wiro", th - 150, "wall", 0))
        elif T < 82.4:
            items.append(("wiro", th - 150, "low", 0))
        riders(f, items, g)
        if T >= 81.6:
            # Wiro now stands on the far walkway and looks down at Jarot.
            reveal = ease((T - 81.6) / 0.8)
            job = "w_clap" if 104.0 <= T < 106.0 else "w_idle"
            person(f, "wiro", job, T - 81.6, WIRO_RIM, rim_far(WIRO_RIM), plate, g, rim=True, reveal=reveal)
        return f

    SCENES = [(0.0, 26.0, scene_1979), (26.0, 34.2, scene_1989_quiet), (34.2, 63.0, scene_1989_show),
              (63.0, 67.18, scene_lesson), (67.18, 200.0, scene_1999)]
    INSERTS = [(39.0, 43.0), (96.1, 101.4)]

    def scene_at(T):
        for t0, t1, fn in SCENES:
            if t0 <= T < t1:
                return t0, fn
        return SCENES[-1][0], SCENES[-1][2]

    def draw(i, t, T):
        t0, fn = scene_at(T)
        f = fn(T)
        # A short Bayer dissolve from the scene before.
        if T - t0 < 0.5 and t0 > 0:
            # The old scene keeps moving under the dissolve, so nobody freezes.
            _, prev = scene_at(t0 - 0.01)
            old = prev(T)
            m = bayer >= ease((T - t0) / 0.5)
            f[m] = old[m]
        for a0, a1 in INSERTS:
            if a0 <= T < a1:
                # A close view of the barrel, for the riders on the wall.
                crop = f[92:272, 84:264]
                f = np.asarray(Image.fromarray(crop).resize((G, G), Image.NEAREST)).copy()
        if T < 8.5:
            k = ease(T / 0.8) * (1 - ease((T - 7.4) / 1.0))
            m = title & (bayer < k)
            f[m] = (24, 22, 28)
        year_label(f, "1979", T, 9.0, 14.0)
        year_label(f, "1989", T, 26.4, 31.0)
        year_label(f, "1999", T, 67.4, 72.0)
        caps.draw(f, T)
        return f

    return draw
