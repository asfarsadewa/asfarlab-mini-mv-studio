# Boncengan. Klaten, 2006 to 2018. Pak Sur takes his daughter Ayu to school on the same road for twelve years.
# The riders and the motorbike are baked as one model (props/bake_rides.py). The road clips are baked at heading 49 and flipped here.
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from pixkit import Sprite, Occlusion, Captions, bayer_field, contact_shadow, ease, along, path_length, text_mask, title_mask, font_path

INK = np.array((24, 22, 28), np.uint8)
FADE = 0.5
# Scene starts in song time: plate, grade for people and vehicles, year label.
SCENES = [
    (0.0, "dalan_2006", (1.02, 0.95, 0.87), "2006"),
    (25.77, "dalan_2012", (1.0, 1.0, 1.0), "2012"),
    (44.57, "dalan_2012", (0.95, 0.97, 1.0), "2016"),
    (57.57, "halte", (0.64, 0.68, 0.9), "2018"),
    (76.97, "dalan_2018", (0.88, 0.9, 0.96), None),
]
LABEL_FOR = 4.6
# Close-ups: start, end, ride clip at 33 pixels per unit, three times the road scale.
INSERTS = [(22.56, 25.0, "r2006"), (38.64, 41.7, "r2012"), (48.14, 50.95, "r2016"), (89.76, 92.8, "alone")]
# Spots on the village road.
YARD, BUMP0, BUMP1, GATE_STOP, EARLY_STOP = 62, 160, 176, 258, 226
# Into the gate, a walker moves up and right at a screen slope of 0.46, square to the road and the wall.
KID_PATH = [(292, 294), (250, 272), (270, 263), (292, 253)]
AYU_PATH = [(230, 266), (250, 275), (270, 266), (292, 256)]
PAK_SPOT = (232, 270)
LAMP = (204, 236, 46, (1.3, 1.08, 0.78))


def road_y(x):
    # The centre line of the village road, measured on a zoomed plate grid.
    return 169 + 0.542 * (x - 60)


def kerb_y(x):
    # The far kerb of the main road at the bus stop.
    return 220 + 0.15 * (x - 14)


def pchip(keys, t):
    """Smooth position through (time, x) keys. The motion stops at the first and last key and at each hold."""
    ts = np.array([k[0] for k in keys], float)
    xs = np.array([k[1] for k in keys], float)
    if t <= ts[0]:
        return xs[0]
    if t >= ts[-1]:
        return xs[-1]
    d = np.diff(xs) / np.diff(ts)
    m = np.zeros(len(xs))
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            m[i] = 2 / (1 / d[i - 1] + 1 / d[i])
    i = int(np.searchsorted(ts, t) - 1)
    h = ts[i + 1] - ts[i]
    u = (t - ts[i]) / h
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    return h00 * xs[i] + h10 * h * m[i] + h01 * xs[i + 1] + h11 * h * m[i + 1]


class Ride:
    """One baked vehicle clip: drive bob, brake dive and idle shake."""

    def __init__(self, root, name, flip):
        d = root / "props" / name
        meta = json.loads((d / "meta.json").read_text())
        n = meta["groups"]["idle"][1]
        self.frames = [np.asarray(Image.open(d / f"f_{k:04d}.png").convert("RGBA")) for k in range(n)]
        self.size = meta["size"]
        ax, ay = meta["anchor"]
        if flip:
            self.frames = [fr[:, ::-1] for fr in self.frames]
            ax = self.size - ax
        self.anchor = (ax, ay)
        self.groups = meta["groups"]

    def frame(self, state, t):
        lo, hi = self.groups[state]
        if state == "brake":
            return lo + min(int(t * 10), hi - lo - 1)
        return lo + int(t * 8) % (hi - lo)


def make(ctx):
    G, brief, root = ctx["grid"], ctx["brief"], Path(ctx["root"])
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    beats = np.array(ctx["a"]["beats"])
    full = ctx["start"] <= 0.5 and ctx["end"] >= brief["full"]["end"] - 0.5
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G, x=18, y=20)
    labels = {s[3]: text_mask(s[3], G, 18, 22) for s in SCENES if s[3]}
    occluders = json.loads((root / "occluders.json").read_text())

    plates, occ, island, feet = {}, {}, {}, {}
    for _, name, _, _ in SCENES:
        if name in plates:
            continue
        p = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        plates[name] = p
        occ[name] = Occlusion(root, name)
        # The island is everything that the paper around the frame does not reach.
        # The snapped plate keeps its own paper colour, so the test reads the corner pixel.
        pale = Image.fromarray((np.abs(p.astype(int) - p[0, 0].astype(int)).max(axis=2) < 14).astype(np.uint8) * 255)
        ImageDraw.floodfill(pale, (0, 0), 128)
        island[name] = np.asarray(pale) != 128
        feet[name] = [o["footprint"] for o in occluders.get(name, []) if "footprint" in o]

    rides = {}

    def ride(name, ppu, heading):
        key = f"{name}_{ppu}_{heading}"
        if key not in rides:
            rides[key] = Ride(root, key, flip=heading == 49)
        return rides[key]

    sprites = {}

    def spr(cast, job):
        key = (cast, job)
        if key not in sprites:
            if not (root / cast / "sprites" / f"{job}.json").exists():
                if full:
                    raise SystemExit(f"The sprite {cast}/{job} is not baked.")
                sprites[key] = None
            else:
                sprites[key] = Sprite(root, job, cast)
        return sprites[key]

    def clear(who, plate, x, y):
        if not island[plate][int(round(y)), int(round(x))]:
            raise SystemExit(f"{who} stands off the island at {x:.0f}, {y:.0f} on {plate}")
        for cx, cy, rx, ry in feet[plate]:
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1:
                raise SystemExit(f"{who} stands inside a footprint at {x:.0f}, {y:.0f} on {plate}")

    def beat(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    def blit(f, rgba, x, y, anchor, grade, block=None, reveal=1.0, inverse=False, light=None, cut=None):
        """Draw an RGBA image with its anchor at x, y. block hides pixels behind nearer objects. cut keeps the image on the island."""
        h, w = rgba.shape[:2]
        x0, y0 = int(round(x - anchor[0])), int(round(y - anchor[1]))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + w, f.shape[1]), min(y0 + h, f.shape[0])
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = rgba[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        mask = part[..., 3] > 0
        if reveal < 1:
            b = bayer_field(max(f.shape[:2]))[ay0:ay1, ax0:ax1]
            mask &= (b >= reveal) if inverse else (b < reveal)
        if block is not None:
            mask &= ~block[ay0:ay1, ax0:ax1]
        if cut is not None:
            mask &= cut[ay0:ay1, ax0:ax1]
        rgb = part[..., :3].astype(np.float32) * np.array(grade, np.float32)
        if light is not None:
            cx, cy, r, warm = light
            yy, xx = np.mgrid[ay0:ay1, ax0:ax1]
            near = np.hypot(xx - cx, (yy - cy) * 1.6) < r
            rgb[near] = part[..., :3][near] * np.array(warm, np.float32)
        f[ay0:ay1, ax0:ax1][mask] = np.clip(rgb[mask], 0, 255).astype(np.uint8)

    def vehicle(f, plate, g, r, state, t, x, y, reveal=1.0, inverse=False, lift=0, light=None, shadow=(14, 4)):
        block = occ[plate].blocks(y)
        if reveal >= 1 or not inverse:
            contact_shadow(f, x, y, shadow[0], shadow[1], 0.55 * (reveal if not inverse else 1), bayer, island[plate], occ=occ[plate])
        blit(f, r.frames[r.frame(state, t)], x, y - lift, r.anchor, g, block, reveal, inverse, light, island[plate])

    def person(f, plate, g, cast, job, t, x, y, reveal=1.0, mode="loop", light=None):
        s = spr(cast, job)
        if s is None:
            return
        clear(f"{cast} {job}", plate, x, y)
        o = occ[plate]
        contact_shadow(f, x, y, 4, 2, 0.5 * reveal, bayer, island[plate], occ=o)
        s.draw(f, s.index(t % (s.n / s.fps), mode), x, y, occ=o, grade=g, reveal=reveal, bayer=bayer, light=light)

    def walker(f, plate, g, cast, jobs, path, t0, T, fade_out=0.8, light=None):
        """Walk a polyline at the pace of the legs. Each leg of the path has its own baked view."""
        s = spr(cast, jobs[0])
        if s is None or T < t0:
            return
        v = s.speed()
        legs = [float(np.hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(path, path[1:])]
        d = (T - t0) * v
        total = sum(legs)
        if d > total:
            return
        for k, n in enumerate(legs):
            if d <= n or k == len(legs) - 1:
                a, b = path[k], path[k + 1]
                u = min(d / n, 1)
                x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
                job = jobs[min(k, len(jobs) - 1)]
                break
            d -= n
        left = (total - (T - t0) * v) / v
        reveal = min(ease((T - t0) / 0.6), ease(left / fade_out))
        person(f, plate, g, cast, job, T - t0, x, y, reveal, light=light)

    def birds(f, plate, T, flights):
        for t0, (x0, y0), (x1, y1) in flights:
            u = (T - t0) / 9.0
            if 0 <= u <= 1:
                x, y = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u - 6 * np.sin(u * np.pi)
                xi, yi = int(x), int(y)
                if 1 <= xi < G - 2 and 1 <= yi < G - 1:
                    up = int(T * 6) % 2
                    f[yi, xi - 1:xi + 2] = (244, 244, 236)
                    f[yi - up, xi - 1] = f[yi - up, xi + 1] = (244, 244, 236)

    def rain(f, plate, T, count, colour):
        rng = np.random.default_rng(7)
        xs, ys, sp = rng.uniform(0, G, count), rng.uniform(0, G, count), rng.uniform(150, 210, count)
        for x, y, s in zip(xs, ys, sp):
            yy = (y + T * s) % G
            xx = int((x - T * s * 0.25) % G)
            for k in range(3):
                yi = int(yy) + k
                if 0 <= yi < G and island[plate][yi, xx]:
                    f[yi, xx] = colour

    def road_ride(f, plate, g, clip, keys, stops, T, hero=True, swap=None):
        x = pchip(keys, T)
        y = road_y(x)
        v = (pchip(keys, T + 0.05) - pchip(keys, T - 0.05)) / 0.1
        lift = 1 if BUMP0 + 3 < x < BUMP1 - 3 and int(T * 8) % 2 == 0 else 0
        stopped = [s for s in stops if s <= T]
        if abs(v) > 1.0:
            state, t = "drive", T
        elif stopped and T - stopped[-1] < 0.6:
            state, t = "brake", T - stopped[-1]
        else:
            state, t = "idle", T
        if hero:
            clear(clip, plate, x, y)
            vehicle(f, plate, g, ride(clip, 11, 49), state, t, x, y, lift=lift)
        return x, y, state, t, lift

    # Scenes, in song time. Each returns the frame and the hero ride for a close-up.
    def scene_2006(T, hero=True):
        plate, g = "dalan_2006", SCENES[0][2]
        f = plates[plate].copy()
        birds(f, plate, T, [(2.0, (60, 240), (200, 200)), (11.0, (300, 160), (170, 215)), (19.5, (40, 262), (150, 236))])
        walker(f, plate, g, "k1", ["k1_ul", "k1_ur", "k1_ur"], KID_PATH, 11.4, T)
        walker(f, plate, g, "k2", ["k2_ul", "k2_ur", "k2_ur"], KID_PATH, 12.6, T)
        keys = [(12.6, YARD), (17.4, BUMP0), (19.6, BUMP1), (24.4, GATE_STOP)]
        hold = road_ride(f, plate, g, "r2006", keys, [24.4], T, hero)
        return f, ("r2006", hold)

    def scene_2012(T, hero=True):
        plate, g = "dalan_2012", SCENES[1][2]
        f = plates[plate].copy()
        birds(f, plate, T, [(27.0, (290, 170), (150, 215)), (35.5, (50, 250), (190, 205))])
        walker(f, plate, g, "s3", ["s3_ul", "s3_ur", "s3_ur"], KID_PATH, 32.8, T)
        walker(f, plate, g, "s2", ["s2_ul", "s2_ur", "s2_ur"], KID_PATH, 34.6, T)
        keys = [(31.4, YARD), (36.6, BUMP0), (38.8, BUMP1), (43.4, GATE_STOP)]
        hold = road_ride(f, plate, g, "r2012", keys, [43.4], T, hero)
        return f, ("r2012", hold)

    def scene_2016(T, hero=True):
        plate, g = "dalan_2012", SCENES[2][2]
        f = plates[plate].copy()
        walker(f, plate, g, "s1", ["s1_ul", "s1_ur", "s1_ur"], KID_PATH, 49.6, T)
        walker(f, plate, g, "s2", ["s2_ul", "s2_ur", "s2_ur"], KID_PATH, 50.8, T)
        keys = [(44.0, 112), (46.2, BUMP0), (47.8, BUMP1), (51.1, EARLY_STOP)]
        swap = 51.36
        if T < swap + 0.3:
            k = ease((T - swap) / 0.3)
            x = pchip(keys, T)
            y = road_y(x)
            st = road_ride(f, plate, g, "r2016", keys, [51.1], T, hero=False)
            if hero:
                vehicle(f, plate, g, ride("r2016", 11, 49), st[2], st[3], x, y, reveal=k, inverse=True, lift=st[4])
        if T >= swap:
            k = ease((T - swap) / 0.3)
            x, y = EARLY_STOP, road_y(EARLY_STOP)
            vehicle(f, plate, g, ride("alone", 11, 49), "idle", T, x, y, reveal=k)
            # Ayu gets off before the gate and walks on alone.
            walk0 = 51.9
            if T < walk0:
                person(f, plate, g, "ayu16", "a_idle", T - swap, *AYU_PATH[0], reveal=k)
            else:
                walker(f, plate, g, "ayu16", ["a_walk_dr", "a_walk", "a_walk"], AYU_PATH, walk0, T)
        x = pchip(keys, T)
        return f, ("r2016", (x, road_y(x), "drive" if T < 51.1 else "idle", T, 0))

    def scene_halte(T, hero=True):
        plate, g = "halte", SCENES[3][2]
        f = plates[plate].copy()
        rain(f, plate, T, 40, (150, 160, 190))
        # The night minibus waits ahead, then leaves for the city.
        bus = ride("bus", 15, 71)
        bx = pchip([(64.4, 250), (68.6, 430)], T)
        bv = pchip([(64.4, 250), (68.6, 430)], T + 0.05) - bx
        # The lamp pool would split the long bus into a lit half and a dark half, so the bus takes one warmer grade.
        vehicle(f, plate, (0.78, 0.76, 0.86), bus, "drive" if bv > 0.05 else "idle", T, bx, kerb_y(bx) + 9, shadow=(34, 7))
        stop, swap = 60.3, 60.96
        keys = [(56.8, -20), (stop, 150)]
        if T < swap + 0.3:
            x = pchip(keys, T)
            v = pchip(keys, T + 0.05) - pchip(keys, T - 0.05)
            state, t = ("drive", T) if v > 0.1 else (("brake", T - stop) if T - stop < 0.6 else ("idle", T))
            vehicle(f, plate, g, ride("r2018", 15, 159), state, t, x, kerb_y(x) + 6,
                    reveal=ease((T - swap) / 0.3), inverse=True, light=LAMP)
        if T >= swap:
            k = ease((T - swap) / 0.3)
            akeys = [(70.4, 150), (74.6, 420)]
            x = pchip(akeys, T)
            v = pchip(akeys, T + 0.05) - x
            vehicle(f, plate, g, ride("alone", 15, 159), "drive" if v > 0.05 else "idle", T, x, kerb_y(x) + 6, reveal=k, light=LAMP)
            # Ayu lets go, steps off and walks to the minibus.
            walk0 = 61.5
            if T < walk0:
                person(f, plate, g, "ayu18", "b_idle", T - swap, 164, kerb_y(164) + 10, reveal=k, light=LAMP)
            else:
                walker(f, plate, g, "ayu18", ["b_walk"], [(164, kerb_y(164) + 10), (204, kerb_y(204) + 11)], walk0, T, fade_out=0.6, light=LAMP)
        return f, None

    def scene_2018(T, hero=True):
        plate, g = "dalan_2018", SCENES[4][2]
        f = plates[plate].copy()
        rain(f, plate, T, 16, (196, 200, 210))
        birds(f, plate, T, [(80.0, (290, 165), (160, 212)), (101.0, (60, 245), (200, 200))])
        walker(f, plate, g, "s1", ["s1_ul", "s1_ur", "s1_ur"], KID_PATH, 96.0, T)
        walker(f, plate, g, "s2", ["s2_ul", "s2_ur", "s2_ur"], KID_PATH, 97.6, T)
        walker(f, plate, g, "s3", ["s3_ul", "s3_ur", "s3_ur"], KID_PATH, 99.6, T)
        walker(f, plate, g, "s1", ["s1_ul", "s1_ur", "s1_ur"], KID_PATH, 103.2, T)
        keys = [(83.4, YARD), (93.0, BUMP0), (95.4, BUMP1), (99.0, EARLY_STOP)]
        swap = 99.4
        hold = None
        if T < swap + 0.4:
            x = pchip(keys, T)
            st = road_ride(f, plate, g, "alone", keys, [99.0], T, hero=False)
            if hero:
                vehicle(f, plate, g, ride("alone", 11, 49), st[2], st[3], x, road_y(x), reveal=ease((T - swap) / 0.4), inverse=True, lift=st[4])
            hold = ("alone", st)
        if T >= swap:
            # He stops where she used to get off, and stands by the empty seat.
            k = ease((T - swap) / 0.4)
            vehicle(f, plate, g, ride("bike", 11, 49), "brake", 1.0, EARLY_STOP, road_y(EARLY_STOP), reveal=k)
            t = T - swap
            job = "p_idle" if t < 1.8 else ("p_look" if t < 5.0 else "p_sad")
            person(f, plate, g, "pak", job, t, *PAK_SPOT, reveal=k)
        return f, hold

    BUILDERS = [scene_2006, scene_2012, scene_2016, scene_halte, scene_2018]

    def scene_at(T):
        k = 0
        for i, s in enumerate(SCENES):
            if T >= s[0]:
                k = i
        return k

    def insert(f, T, clip, hold):
        """A close-up: the wide frame cropped around the ride and tripled, with the ride drawn again at 33 pixels per unit."""
        x, y, state, t, lift = hold
        k = scene_at(T)
        plate, g = SCENES[k][1], SCENES[k][2]
        Z, W = 3, G // 3
        cx = int(np.clip(x - W / 2, 0, G - W))
        cy = int(np.clip(y - W * 0.62, 0, G - W))

        def zoom(a):
            return a[cy:cy + W, cx:cx + W].repeat(Z, 0).repeat(Z, 1)

        z = zoom(f).copy()
        block, ground = zoom(occ[plate].blocks(y)), zoom(island[plate])
        zx, zy = (x - cx) * Z, (y - cy) * Z
        yy, xx = np.mgrid[0:G, 0:G]
        fall = 1 - np.hypot((xx - zx - 6) / 40, (yy - zy) / 11)
        sh = (fall > 0) & (bayer < 0.55 * np.clip(fall * 2, 0, 1)) & ground & ~block
        z[sh] = (z[sh] * 0.5).astype(np.uint8)
        r = ride(clip, 33, 49)
        blit(z, r.frames[r.frame(state, t)], zx, zy - lift * Z, r.anchor, g, block)
        return z

    def draw(i, t, T):
        k = scene_at(T)
        ins = next((c for c in INSERTS if c[0] <= T < c[1]), None)
        f, hold = BUILDERS[k](T, hero=ins is None)
        if ins and hold:
            f = insert(f, T, ins[2], hold[1])
        t0 = SCENES[k][0]
        if k > 0 and T < t0 + FADE:
            # The old scene stays alive under the dissolve.
            old, _ = BUILDERS[k - 1](T)
            f = np.where((bayer < (T - t0) / FADE)[..., None], f, old).astype(np.uint8)
        label = SCENES[k][3]
        if label and k > 0:
            a = ease((T - t0 - 0.4) / 0.6) * (1 - ease((T - t0 - LABEL_FOR) / 0.6))
            if a > 0:
                f[labels[label] & (bayer < a)] = INK
        if T < 9.0:
            a = 1 - ease((T - 8.4) / 0.6)
            f[title & (bayer < a)] = INK
        elif T < 14.0:
            a = ease((T - 9.0) / 0.6) * (1 - ease((T - 13.4) / 0.6))
            f[labels["2006"] & (bayer < a)] = INK
        caps.draw(f, T)
        if T < 0.6:
            f[bayer > T / 0.6] = paper
        left = ctx["end"] - T
        if left < 1.2:
            f[bayer > left / 1.2] = paper
        return f

    return draw
