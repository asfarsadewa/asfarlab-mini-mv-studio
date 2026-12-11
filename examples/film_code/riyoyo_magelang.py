# Riyoyo ing Magelang. Magelang, 28 March 1830, the second day of Lebaran.
# A young attendant holds the horse of Pangeran Diponegoro. The prince goes into the Residency to talk, and the Dutch arrest him.
# Scenes: the dawn prayer in the camp, the road to the town gate, the Residency yard, the carriage in the rain, the empty yard.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, ease, title_mask
from studio_paths import font_path

SCENES = [("kemah", 0.0, 17.24), ("dalan", 17.24, 34.44), ("latar", 34.44, 80.16), ("dalan_udan", 80.16, 94.40), ("latar_sepi", 94.40, 999.0)]
FADE = 0.3  # Half the length of the Bayer dissolve between two scenes.
# Sprite colour per scene: dawn, day, day, rain at dusk, evening.
GRADE = {"kemah": (0.97, 0.94, 0.92), "dalan": (1.0, 1.0, 1.0), "latar": (1.0, 1.0, 1.0), "dalan_udan": (0.84, 0.87, 0.95), "latar_sepi": (0.68, 0.71, 0.84)}
ROAD = [(56.0, 248.0), (258.0, 148.0)]  # The road on dalan, from the front left to the arch of the town gate.
DOOR = (207, 140, 226, 166)  # The double door of the Residency on latar: x0, y0, x1, y1.
LAMP = (237, 151)  # The veranda lamp on latar_sepi.


class Prop:
    """A baked horse or carriage: 8 walk frames and 1 stand frame, from tools/bake_horse.py."""

    def __init__(self, root, name):
        d = Path(root) / "props" / name
        self.meta = json.loads((d / "meta.json").read_text())
        self.frames = [np.asarray(Image.open(d / f"f_{i:04d}.png").convert("RGBA")) for i in range(9)]
        self.size, self.anchor, self.ppu = self.meta["size"], self.meta["anchor"], self.meta["ppu"]

    def draw(self, f, i, x, y, occ, grade, bayer, reveal=1.0):
        G = f.shape[0]
        fr = self.frames[i]
        x0, y0 = int(round(x - self.anchor[0])), int(round(y - self.anchor[1]))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + self.size, G), min(y0 + self.size, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = fr[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        mask = part[..., 3] > 0
        if reveal < 1:
            mask &= bayer[ay0:ay1, ax0:ax1] < reveal
        if occ is not None:
            mask &= ~occ.blocks(y)[ay0:ay1, ax0:ax1]
        rgb = part[..., :3].astype(np.float32) * np.array(grade, np.float32)
        f[ay0:ay1, ax0:ax1][mask] = np.clip(rgb[mask], 0, 255).astype(np.uint8)


def make(ctx):
    root, brief, G = Path(ctx["root"]), ctx["brief"], ctx["grid"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    rng = np.random.default_rng(1830)

    plates, ground, occ = {}, {}, {}
    for name, _, _ in SCENES:
        im = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB"))
        plates[name] = im
        # Each plate has its own paper colour. Compare with its corner pixel.
        ground[name] = np.abs(im.astype(np.int16) - im[0, 0].astype(np.int16)).sum(-1) > 24
        occ[name] = Occlusion(root, name)

    S = {}
    for cast in ("gusti", "kock", "serdadu", "abdi", "f1", "f2", "f3"):
        for name in json.loads((root / cast / "jobs.json").read_text()):
            if (root / cast / "sprites" / f"{name}.json").exists():
                S[name] = Sprite(root, name, hero=cast)
    P = {d.name: Prop(root, d.name) for d in (root / "props").iterdir() if (d / "meta.json").exists()}

    captions = Captions(brief["lines"], brief["paper"], mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)

    def person(items, name, T, x, y, s, mode="loop", first=0, reveal=1.0, rate=1.0):
        """Queue one person for depth-sorted drawing. T is the clip time in seconds."""
        if name not in S or reveal <= 0:
            return
        spr = S[name]
        if mode == "tail":
            # Rock gently inside the last part of a clip, such as the kneeling end of the kneel clip.
            a = int(spr.n * 0.62)
            span = max(spr.n - 1 - a, 1)
            k = int(max(T, 0) * spr.fps * 0.5) % (2 * span)
            i = a + (k if k < span else 2 * span - k)
        else:
            i = spr.index(T * rate, mode, first)
        r = 0.42 * 2.14 * spr.meta.get("ppu", 9) * 0.5

        def go(f):
            contact_shadow(f, x, y, r, r * 0.4, 0.55 * reveal, bayer, ground[s], offset=2, occ=occ[s])
            spr.draw(f, i, x, y, occ[s], grade=grade_now(s, T_now[0]), reveal=reveal, bayer=bayer)
        items.append((y, go))

    def prop(items, name, i, x, y, s, reveal=1.0, rider=None):
        if name not in P or reveal <= 0:
            return
        pr = P[name]

        def go(f):
            r = 0.42 * 2.6 * pr.ppu * 0.5
            contact_shadow(f, x, y, r * 1.6, r * 0.5, 0.55 * reveal, bayer, ground[s], offset=3, occ=occ[s])
            pr.draw(f, i, x, y, occ[s], grade_now(s, T_now[0]), bayer, reveal)
            if rider:
                rider(f)
        items.append((y, go))

    T_now = [0.0]

    def grade_now(s, T):
        g = np.array(GRADE[s], np.float32)
        if s == "latar":
            # Three hours pass while the door stays shut. The light goes to late afternoon.
            g = g * (1 - (1 - np.array([0.93, 0.87, 0.83])) * ease((T - 57.0) / 10.0))
        return tuple(g)

    def gait(T, rate=9.0):
        return int(T * rate) % 8

    def stamp(T, period=3.1, phase=0.0):
        """A waiting horse shifts its weight now and then. It plays 3 walk frames in place."""
        u = (T + phase) % period
        return int(u * 9) if u < 0.33 else 8

    def walk_line(a, b, d):
        """The point at distance d along the line from a to b. d is clamped to the line."""
        L = float(np.hypot(b[0] - a[0], b[1] - a[1]))
        u = float(np.clip(d / L, 0, 1))
        return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, L

    # ---------- Scene 1: the dawn prayer of Lebaran in the camp ----------
    def kemah(f, T, items):
        s = "kemah"
        g = (158, 168)
        row = [(164, 185), (178, 178), (192, 171)]
        if T < 5.2:
            person(items, "g_idle_ul", T, *g, s)
            for k, p in enumerate(row):
                person(items, f"f{k + 1}_idle_ul", T + k * 0.7, *p, s)
        else:
            person(items, "g_pray", T - 5.2, *g, s, mode="hold")
            for k, p in enumerate(row):
                # Each follower starts a moment after the prince.
                lag = (0.25, 0.4, 0.15)[k]
                if T < 5.2 + lag:
                    person(items, f"f{k + 1}_idle_ul", T, *p, s)
                else:
                    person(items, f"f{k + 1}_pray", T - 5.2 - lag, *p, s, mode="hold")
        # The attendant keeps the horse at the edge of the camp.
        prop(items, "jaran_9_315", stamp(T, 3.7, 1.0), 254, 191, s)
        person(items, "a_hold", T, 238, 201, s)
        # Birds cross the dawn sky.
        for k in range(4):
            bx = 40 + (T - 1.0 - k * 0.9) * 16
            by = 70 + k * 6 + 2 * np.sin(T * 3 + k)
            if 0 < bx < G and T > 1:
                xi, yi = int(bx), int(by)
                wing = int(T * 6 + k) % 2
                f[yi, xi] = (70, 64, 70)
                f[yi - wing, xi - 1] = f[yi - wing, xi + 1] = (70, 64, 70)

    # ---------- Scene 2: the road to the town gate ----------
    def dalan(f, T, items):
        s = "dalan"
        lead = S.get("a_lead_ur")
        v = lead.speed() if lead else 14.0
        L = float(np.hypot(ROAD[1][0] - ROAD[0][0], ROAD[1][1] - ROAD[0][1]))
        t_arrive = 32.2
        d0 = v * (T - (t_arrive - L / v))
        ux, uy = (ROAD[1][0] - ROAD[0][0]) / L, (ROAD[1][1] - ROAD[0][1]) / L

        def at(d, side=0.0):
            # side moves the walker across the road. The road normal points to the front right.
            x, y, _ = walk_line(ROAD[0], ROAD[1], d)
            # The painted road bends toward the camera. Push the line down, and less near the arch.
            y += 10 * (1 - float(np.clip(d / L, 0, 1)))
            return x - uy * side, y + ux * side

        def fade(d):
            return min(ease((d + 6) / 12), ease((L - d) / 14))

        def walker(name, d, side, clip_speed):
            x, y = at(d, side)
            person(items, name, T, x, y, s, rate=v / max(clip_speed, 1e-3), reveal=fade(d))

        walker("a_lead_ur", d0, 0, v)
        # The horse walks behind the attendant. The prince rides it.
        dh = d0 - 20
        hx, hy = at(dh, 3)
        rider = S.get("g_ride")

        def ride(f2, hx=hx, hy=hy, dh=dh):
            if rider:
                rider.draw(f2, rider.index(T), hx + RIDE[0], hy + RIDE[1], None, grade=GRADE[s], reveal=fade(dh), bayer=bayer)
        prop(items, "jaran_8_135", gait(T), hx, hy, s, reveal=fade(dh), rider=ride)
        for k, (back, side) in enumerate([(44, -5), (54, 6), (66, -1)]):
            w = S.get(f"f{k + 1}_walk_ur")
            walker(f"f{k + 1}_walk_ur", d0 - back, side, w.speed() if w else v)

    # ---------- Scene 3: the Residency yard ----------
    def latar(f, T, items):
        s = "latar"
        # The door opens for the prince. It shuts behind him at 63.4 s.
        u_open = ease((T - 45.2) / 0.8) * (1 - ease((T - 63.4) / 0.8))
        if u_open > 0:
            x0, y0, x1, y1 = DOOR
            m = bayer[y0:y1, x0:x1] < u_open
            f[y0:y1, x0:x1][m] = (34, 28, 30)
        # The guard of honour stands on the veranda.
        for gx in (198, 243):
            person(items, "s_idle_dr", T + gx * 0.01, gx, 171, s)
        # The prince walks from the gate to the foot of the steps, waits, then climbs to the door.
        A = (226, 198)
        walk = S.get("g_walk_ul")
        vg = walk.speed() if walk else 14.0
        start = (272, 222)
        t0 = 35.0
        x, y, L = walk_line(start, A, vg * (T - t0))
        arrived = t0 + L / vg
        if T < t0:
            person(items, "g_idle_ul", T, *start, s, reveal=ease((T - 34.44) / 0.6))
        elif T < arrived:
            person(items, "g_walk_ul", T - t0, x, y, s)
        elif T < 51.6:
            person(items, "g_idle_ul", T - arrived, *A, s)
        else:
            up = S.get("g_walk_u")
            vu = up.speed() if up else 10.0
            x, y, Lu = walk_line(A, (221, 167), vu * (T - 51.6))
            gone = 1 - ease((T - 51.6 - Lu / vu + 0.6) / 1.0)
            person(items, "g_walk_u", T - 51.6, x, y, s, reveal=gone)
        # General de Kock waits at the door. He smiles and holds out his hand, then he goes in with the prince.
        if 45.3 < T < 56.5:
            rv = ease((T - 45.3) / 0.8) * (1 - ease((T - 55.0) / 1.2))
            if T < 51.3:
                person(items, "k_greet", T - 45.3, 213, 166, s, mode="hold", reveal=rv)
            else:
                person(items, "k_idle", T - 51.3, 213, 166, s, reveal=rv)
        # The followers walk in behind the prince. They kneel when the soldiers come.
        offs = [(15, 8), (27, 4), (22, 15)]
        for k, (ox, oy) in enumerate(offs):
            n = f"f{k + 1}"
            st = (start[0] + ox, start[1] + oy)
            en = (A[0] + ox, A[1] + oy)
            tk = t0 + 0.5 + k * 0.4
            x, y, L2 = walk_line(st, en, vg * (T - tk))
            arr = tk + L2 / vg
            if T < tk:
                person(items, f"{n}_idle_ul", T, *st, s, reveal=ease((T - 34.44) / 0.6))
            elif T < arr:
                person(items, f"{n}_walk_ul", T - tk, x, y, s)
            elif T < 68.68 + k * 0.3:
                person(items, f"{n}_idle_ul", T - arr, *en, s)
            elif T < 74.68 + k * 0.3:
                person(items, f"{n}_kneel", T - 68.68 - k * 0.3, *en, s, mode="hold")
            else:
                person(items, f"{n}_kneel", T - 74.68 - k * 0.3, *en, s, mode="tail")
        # The attendant leads the horse in and waits by the flagpole.
        lead = S.get("a_lead_ul")
        va = lead.speed() if lead else 14.0
        # The attendant comes in after the prince and the followers reach the steps.
        a0, a1 = (250, 238), (170, 205)
        ta = 41.0
        x, y, La = walk_line(a0, a1, va * (T - ta))
        arr_a = ta + La / va
        # The horse follows a little behind and to the far side, so it does not hide the attendant.
        hx, hy, _ = walk_line(a0, a1, va * (T - ta) - 16)
        hx, hy = hx + 5, hy - 8
        if T < arr_a:
            rv = ease((T - ta) / 0.8)
            person(items, "a_lead_ul", T - ta, x, y, s, reveal=rv)
            prop(items, "jaran_9_225", gait(T - ta), hx, hy, s, reveal=rv)
        else:
            person(items, "a_hold", T - arr_a, x, y, s)
            restless = 60.16 < T < 62.8 or 71.5 < T < 74.2
            i = gait(T, 11) if restless else stamp(T, 4.3)
            jit = int(np.sin(T * 9)) if restless else 0
            prop(items, "jaran_9_225", i, hx + jit, hy, s)
        # The soldiers march out at the chorus and stand by the kneeling followers.
        if T > 68.4:
            m = S.get("s_march_dl")
            vm = m.speed() if m else 14.0
            for k in range(3):
                st = (292 + 12 * k, 186 - 6 * k)
                en = (264 + 12 * k, 202 - 6 * k)
                tk = 68.68 + k * 0.35
                x, y, Lm = walk_line(st, en, vm * (T - tk))
                arr = tk + Lm / vm
                rv = ease((T - tk + 0.3) / 0.6)
                if T < arr:
                    person(items, "s_march_dl", max(T - tk, 0), x, y, s, reveal=rv)
                else:
                    person(items, "s_idle_dl", T - arr, *en, s)

    # ---------- Scene 4: the black carriage leaves in the rain ----------
    def dalan_udan(f, T, items):
        s = "dalan_udan"
        L = float(np.hypot(ROAD[1][0] - ROAD[0][0], ROAD[1][1] - ROAD[0][1]))
        ux, uy = (ROAD[1][0] - ROAD[0][0]) / L, (ROAD[1][1] - ROAD[0][1]) / L

        def at(d, side=0.0):
            x, y, _ = walk_line(ROAD[0], ROAD[1], d)
            # The painted road bends toward the camera. Push the line down, and less near the arch.
            y += 10 * (1 - float(np.clip(d / L, 0, 1)))
            return x - uy * side, y + ux * side

        def fade(d):
            return min(ease((d + 4) / 14), ease((L - d) / 16))
        # Distance from the arch, down the road.
        vc = 20.0
        dc = vc * (T - 80.6)
        cx, cy = at(L - dc)
        prop(items, "kreto_8_315", gait(T, 10), cx, cy, s, reveal=fade(L - dc))
        m = S.get("s_march_dl8")
        vm = m.speed() if m else vc
        for k, (ahead, side) in enumerate([(30, -5), (40, 5)]):
            d = L - dc - ahead
            x, y = at(d, side)
            person(items, "s_march_dl8", T, x, y, s, rate=vc / max(vm, 1e-3), reveal=fade(d))
        # The attendant follows with the horse. He stops when the carriage is far ahead.
        lead = S.get("a_lead_dl")
        va = lead.speed() if lead else 14.0
        t_stop = 88.78
        da = va * (min(T, t_stop) - 81.6)
        ax, ay = at(L - da)
        hx, hy = at(L - da + 18, 3)
        rv = fade(L - da + 18)
        if T < t_stop:
            person(items, "a_lead_dl", max(T - 81.6, 0), ax, ay, s, reveal=fade(L - da))
            prop(items, "jaran_8_315", gait(max(T - 81.6, 0)), hx, hy, s, reveal=rv)
        else:
            person(items, "a_hold8", T - t_stop, ax, ay, s)
            prop(items, "jaran_8_315", stamp(T, 3.3), hx, hy, s)

    def rain(f, T, amount):
        """Thin streaks fall to the left. Each drop keeps its own column and phase."""
        n = int(170 * amount)
        if n <= 0:
            return
        k = np.arange(n)
        y = ((k * 53.17 + T * 240) % (G + 40) - 20).astype(int)
        x = ((k * 97.31 - y * 0.4) % G).astype(int)
        drop = np.array((196, 204, 218), np.float32)
        for j in range(4):
            yy, xx = y + j, x - j // 2
            ok = (yy >= 0) & (yy < G) & (xx >= 0) & (xx < G)
            f[yy[ok], xx[ok]] = (f[yy[ok], xx[ok]] * 0.45 + drop * 0.55).astype(np.uint8)

    # ---------- Scene 5: the empty yard in the evening ----------
    def latar_sepi(f, T, items):
        s = "latar_sepi"
        # The veranda lamp flickers.
        lx, ly = LAMP
        glow = 7 + 1.5 * np.sin(T * 7.3) + np.sin(T * 13.1)
        yy, xx = np.mgrid[ly - 14:ly + 15, lx - 14:lx + 15]
        dist = np.hypot(xx - lx, yy - ly)
        m = (dist + bayer[ly - 14:ly + 15, lx - 14:lx + 15] * 6 < glow + 4) & ground[s][ly - 14:ly + 15, lx - 14:lx + 15]
        part = f[ly - 14:ly + 15, lx - 14:lx + 15]
        part[m] = np.clip(part[m] * np.array([1.25, 1.12, 0.92]), 0, 255).astype(np.uint8)
        # A soldier still guards the shut door.
        person(items, "s_idle_dr", T, 198, 171, s)
        # The attendant stays with the horse. He kneels on the line about the return of the prince.
        a = (200, 214)
        if T < 102.98:
            person(items, "a_hold", T, *a, s)
        elif T < 108.98:
            person(items, "a_kneel", T - 102.98, *a, s, mode="hold")
        else:
            person(items, "a_kneel", T - 108.98, *a, s, mode="tail")
        prop(items, "jaran_9_315", stamp(T, 4.1), 216, 205, s)

    SCENE_FN = {"kemah": kemah, "dalan": dalan, "latar": latar, "dalan_udan": dalan_udan, "latar_sepi": latar_sepi}

    def scene_frame(name, T):
        f = plates[name].copy()
        if name == "latar":
            # The light goes to late afternoon on the plate too.
            k = ease((T - 57.0) / 10.0)
            isle = ground[name]
            f[isle] = (f[isle] * (1 - (1 - np.array([0.93, 0.87, 0.83])) * k)).astype(np.uint8)
        items = []
        SCENE_FN[name](f, T, items)
        for _, go in sorted(items, key=lambda it: it[0]):
            go(f)
        if name == "dalan_udan":
            rain(f, T, 1.0)
        if name == "latar_sepi":
            rain(f, T, 0.5 * (1 - ease((T - 94.4) / 6.0)))
        return f

    def draw(i, t, T):
        T_now[0] = T
        # A short Bayer dissolve joins two scenes. Each scene draws once per frame, so the frozen check stays true.
        cut = next((k for k in range(1, len(SCENES)) if abs(T - SCENES[k][1]) < FADE), None)
        if cut is None:
            f = scene_frame(next(n for n, a, b in SCENES if a <= T < b), T)
        else:
            fa, fb = scene_frame(SCENES[cut - 1][0], T), scene_frame(SCENES[cut][0], T)
            u = ease((T - SCENES[cut][1] + FADE) / (2 * FADE))
            f = np.where((bayer < u)[..., None], fb, fa)
        # The title shows over the dawn camp.
        u = ease((T - 0.8) / 1.0) * (1 - ease((T - 9.6) / 1.4))
        if u > 0:
            f[title & (bayer < u)] = INK
        # The film fades to paper at the end of the song.
        end = ease((T - 120.4) / 2.4)
        if end > 0:
            f[bayer < end] = paper
        captions.draw(f, T)
        return f

    return draw


RIDE = (0, -9)  # Where the rider sits on the horse, from the horse anchor. Set from the baked frames.
