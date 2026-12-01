# Lori: Klaten, 1989. Pak Sarno drives the small steam cane train to the Gondang mill. Every harvest afternoon his wife
# Painem waits at the level crossing with a glass of hot sweet tea, and he steps down to take it. The mill buys trucks,
# and the lori is locked in the shed. On the last harvest there is no train, but Painem still waits at the crossing.
# Sarno walks the cold rails to her, so that she has someone to hand the tea to.
# The plates never move. A mid shot is a locked camera on part of a plate, scaled with nearest pixels.
# The loco and the cane wagon are baked 3D props. They run on the rail line in code and puff steam from the chimney.
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, title_mask
from studio_paths import font_path

# Stage spots in plate pixels. The three crossing plates share one layout.
PAINEM, SARNO = (138, 234), (166, 237)
RAIL_A, RAIL_B = (300, 294), (110, 207)   # The rail line, from the island front to beyond the road.
STOP = 216                                # The loco stops with its nose just short of the planks.
SHED_BACK, SHED_FRONT = (166, 228), (200, 238)
WALK_FROM = (262, 276)

MID_CROSS = (102, 184, 218, 260, 3)
MID_SHED = (110, 164, 226, 240, 3)
STEAM = (238, 236, 228)


class Lyrics(Captions):
    """Three caption rows: the sung Javanese, then Simplified Chinese, then Bahasa Indonesia."""

    def __init__(self, lines, paper):
        self.bars = []
        for line in lines:
            words = [line[key] for key in ("ja", "zh", "id")]
            for sung in (15, 14, 13, 12):
                fonts = [ImageFont.truetype(font_path(name), size) for name, size in
                         [("msgothic.ttc", sung), ("msyh.ttc", 14), ("msgothic.ttc", 12)]]
                width = round(max(font.getlength(s) for font, s in zip(fonts, words))) + 14
                if width <= 356:
                    break
            if width > 356:
                raise ValueError(f"Caption too wide: {words}")
            bar = Image.new("RGB", (width, 54), INK)
            draw = ImageDraw.Draw(bar)
            draw.fontmode = "1"
            for s, font, y, colour in zip(words, fonts, [2, 19, 38], [paper, (239, 219, 174), (220, 215, 208)]):
                draw.text(((width - font.getlength(s)) // 2, y), s, font=font, fill=tuple(int(v) for v in colour))
            self.bars.append((line["from"], line["to"], np.asarray(bar)))


def make(ctx):
    G, fps, brief, A, root = ctx["grid"], ctx["fps"], ctx["brief"], ctx["a"], ctx["root"]
    paper = np.array(brief["paper"], np.uint8)
    beats = np.array(A["beats"])
    bayer = bayer_field(G)
    caps = Lyrics(brief["lines"], paper)
    shapes = json.loads((root / "occluders.json").read_text(encoding="utf-8"))

    def beat(t):
        b = beats[np.argmin(np.abs(beats - t))]
        return float(b) if abs(b - t) < 1.0 else t

    T_ENTER, T_WAIT_MID, T_STOP, T_GLASS, T_THIRTY = 3.0, beat(14.0), beat(22.4), beat(26.4), beat(32.4)
    T_TRUCKS, T_LOCKED, T_SHED_MID, T_HIT = beat(38.5), beat(42.4), beat(45.9), brief["hit"]
    T_DUSK, T_DUSK_MID, T_LAST, T_STILL = beat(58.0), beat(60.8), beat(64.0), beat(70.4)
    T_RAILS, T_MEET, T_TEKO, T_CODA = beat(79.5), beat(88.8), beat(95.9), beat(105.0)

    def plate(name):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        d[is_paper] = paper
        occ = Occlusion(root, name) if shapes.get(name) else None
        return {"name": name, "day": d, "paper": is_paper, "occ": occ}

    P = {n: plate(n) for n in ["crossing", "crossing_dusk", "crossing_bare", "shed"]}
    sprites = {}

    def S(folder, name):
        if (folder, name) not in sprites:
            sprites[(folder, name)] = Sprite(root, name, folder)
        return sprites[(folder, name)]

    class Machine:
        def __init__(self, name):
            meta = json.loads((root / f"props/{name}.json").read_text())
            n, size = meta["count"], meta["size"]
            a = np.asarray(Image.open(root / f"props/{name}.png").convert("RGBA")).reshape(n, size, size, 4).copy()
            a[..., 3] = (a[..., 3] > 128) * 255
            self.frames, self.size, self.anchor, self.groups = a, size, meta["anchor"], meta["groups"]
            # The chimney tip is the highest solid pixel of the first frame.
            ys, xs = np.nonzero(a[0, ..., 3])
            top = ys.min()
            self.chimney = (float(xs[ys == top].mean() - self.anchor[0]), float(top - self.anchor[1]))

        def frame(self, state, t):
            a, b = self.groups[state]
            if state == "brake":
                return a + min(int(t * 12), b - a - 1)
            return a + int(t * (10 if state == "drive" else 8)) % (b - a)

        def draw(self, f, pl, k, x, y, alpha):
            if alpha <= 0:
                return
            rx, ry = self.size * 0.26, self.size * 0.06
            cx, cy = x, y - 1
            y0, y1, x0, x1 = int(max(cy - ry, 0)), int(min(cy + ry + 1, G)), int(max(cx - rx, 0)), int(min(cx + rx + 1, G))
            if y0 < y1 and x0 < x1:
                yy, xx = np.mgrid[y0:y1, x0:x1]
                m = (((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 < 1) & (bayer[y0:y1, x0:x1] < 0.55 * alpha) & ~pl["paper"][y0:y1, x0:x1]
                if pl["occ"] is not None:
                    m &= ~pl["occ"].blocks(y)[y0:y1, x0:x1]
                f[y0:y1, x0:x1][m] = (f[y0:y1, x0:x1][m] * 0.55).astype(np.uint8)
            a = self.frames[k]
            x0, y0 = int(round(x - self.anchor[0])), int(round(y - self.anchor[1]))
            ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + self.size, G), min(y0 + self.size, G)
            if ax0 >= ax1 or ay0 >= ay1:
                return
            part = a[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
            solid = (part[..., 3] > 0) & (bayer[ay0:ay1, ax0:ax1] < alpha) & ~pl["paper"][ay0:ay1, ax0:ax1]
            if pl["occ"] is not None:
                solid &= ~pl["occ"].blocks(y)[ay0:ay1, ax0:ax1]
            f[ay0:ay1, ax0:ax1][solid] = part[..., :3][solid]

    LOKO, WAGON = Machine("loko_225"), Machine("wagon_225")
    ux, uy = RAIL_B[0] - RAIL_A[0], RAIL_B[1] - RAIL_A[1]
    RAIL_LEN = float(np.hypot(ux, uy))
    ux, uy = ux / RAIL_LEN, uy / RAIL_LEN
    GAP = 50.0
    stop_s = (RAIL_A[0] - STOP) / -ux if ux else 0.0

    def rail(s):
        """The point at distance s along the rail line from RAIL_A."""
        return RAIL_A[0] + ux * s, RAIL_A[1] + uy * s

    def loco_s(T):
        """Distance of the loco along the line. It eases in to the stop, waits, then pulls away."""
        if T < T_STOP:
            u = float(np.clip((T - T_ENTER) / (T_STOP - T_ENTER), 0, 1))
            return stop_s * (1 - (1 - u) ** 2), "drive" if u < 0.86 else "brake", T - T_ENTER
        if T < T_THIRTY + 0.6:
            return stop_s, "idle", T - T_STOP
        u = (T - T_THIRTY - 0.6) / 5.0
        return stop_s + 120 * u * u, "drive", T - T_THIRTY

    def train(T):
        """Machines as draw items: (y, kind, payload)."""
        s, state, t = loco_s(T)
        alpha = float(np.clip((T - T_ENTER) / 0.8, 0, 1)) * float(np.clip((T_THIRTY + 5.0 - T) / 1.0, 0, 1))
        items = []
        for k, (mach, back) in enumerate(((LOKO, 0.0), (WAGON, GAP))):
            x, y = rail(s - back)
            items.append((y, "m", (mach, mach.frame(state, t + 0.3 * k), x, y, alpha)))
        return items, state, alpha, rail(s)

    def steam(f, T, state, alpha, head):
        """White puffs rise from the chimney while the engine works. A standing engine breathes a thin wisp."""
        cx, cy = head[0] + LOKO.chimney[0], head[1] + LOKO.chimney[1]
        n = 6 if state != "idle" else 2
        for k in range(n):
            age = ((T * (1.6 if state != "idle" else 0.6)) + k / n) % 1.0
            px = cx + age * (14 if state != "idle" else 4) - ux * age * 10
            py = cy - 3 - age * 22
            r = 2 + age * (6 if state != "idle" else 3)
            y0, y1, x0, x1 = int(max(py - r, 0)), int(min(py + r + 1, G)), int(max(px - r, 0)), int(min(px + r + 1, G))
            if y0 >= y1 or x0 >= x1:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            m = ((xx - px) ** 2 + (yy - py) ** 2 < r * r) & (bayer[y0:y1, x0:x1] < (1 - age) * 0.8 * alpha)
            f[y0:y1, x0:x1][m] = STEAM

    def person(folder, clip, spot, T, t0, rev=1.0):
        s = S(folder, clip)
        return (spot[1], "p", (s, int(max(T - t0, 0) * s.fps) % s.n, spot[0], spot[1], rev))

    def walk(folder, clip, a, b, t0, t1, T):
        u = float(np.clip((T - t0) / (t1 - t0), 0, 1))
        spr = S(folder, clip)
        p0, p1 = spr.path(0), spr.path(spr.n - 1)
        stride = np.hypot(p1[0] - p0[0], p1[1] - p0[1])
        d = u * np.hypot(b[0] - a[0], b[1] - a[1])
        x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
        i = int(d / stride * (spr.n - 1)) % spr.n if stride >= 2 else int(max(T - t0, 0) * spr.fps) % spr.n
        return (y, "p", (spr, i, x, y, 1.0))

    def draw_all(f, items, pl):
        for y, kind, it in sorted(items, key=lambda p: p[0]):
            if kind == "m":
                mach, k, x, my, alpha = it
                mach.draw(f, pl, k, x, my, alpha)
            else:
                s, i, x, py, rev = it
                if rev <= 0:
                    continue
                ppu = s.meta["ppu"]
                contact_shadow(f, x, py, max(2, ppu // 3), max(1, ppu // 8), 0.8, bayer, ~pl["paper"], 2, occ=pl["occ"])
                s.draw(f, i, x, py, occ=pl["occ"], bayer=bayer, reveal=rev)

    def reframe(f, box):
        x0, y0, x1, y1, k = box
        crop = f[y0:y1, x0:x1].repeat(k, axis=0).repeat(k, axis=1)
        h, w = crop.shape[:2]
        out = np.empty_like(f)
        out[:] = paper
        ox, oy = (G - w) // 2, max(40, (290 - h) // 2)
        out[oy - 2:oy + h + 2, ox - 2:ox + w + 2] = (58, 48, 44)
        out[oy:oy + h, ox:ox + w] = crop
        return out

    def mid_box(T):
        if T_WAIT_MID <= T < T_STOP or T_GLASS <= T < T_THIRTY:
            return MID_CROSS
        if T_SHED_MID <= T < T_HIT:
            return MID_SHED
        if T_DUSK_MID <= T < T_LAST or T_STILL <= T < T_RAILS or T_TEKO <= T < T_CODA:
            return MID_CROSS
        return None

    # --- The harvest afternoon. The lori crawls in on the cane line. Painem waits with the tea, and Sarno steps down. ---
    def harvest(T):
        pl = P["crossing"]
        f = pl["day"].copy()
        items, state, alpha, head = train(T)
        if T < T_STOP:
            items.append(person("painem", "p_idle", PAINEM, T, 0))
        elif T < T_THIRTY:
            items.append(person("painem", "p_offer", PAINEM, T, T_STOP))
            items.append(person("sarno", "s_offer", SARNO, T, T_STOP, rev=min(1.0, (T - T_STOP) / 0.5)))
        else:
            items.append(person("painem", "p_idle", PAINEM, T, T_THIRTY))
            items.append(person("sarno", "s_idle", SARNO, T, T_THIRTY, rev=max(0.0, 1 - (T - T_THIRTY) / 0.5)))
        draw_all(f, items, pl)
        if alpha > 0:
            steam(f, T, state, alpha, head)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- The mill yard. Trucks full of cane. The lori stands cold in the shed. ---
    def shed(T):
        pl = P["shed"]
        f = pl["day"].copy()
        if T < T_LOCKED:
            p = person("sarno", "s_front", SHED_FRONT, T, T_TRUCKS)
        else:
            p = person("sarno", "s_sad", SHED_BACK, T, T_LOCKED)
        draw_all(f, [p], pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- Dusk at the crossing. No train. She waits. ---
    def dusk(T):
        pl = P["crossing_dusk"]
        f = pl["day"].copy()
        draw_all(f, [person("painem", "p_idle", PAINEM, T, T_DUSK)], pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- The last harvest. The fields are cut. She still waits. He walks the cold rails to her and takes the tea. ---
    def last(T):
        pl = P["crossing_bare"]
        f = pl["day"].copy()
        if T < T_STILL:
            items = [person("painem", "p_idle", PAINEM, T, T_LAST)]
        elif T < T_MEET:
            items = [person("painem", "p_sad" if T < T_RAILS else "p_idle", PAINEM, T, T_STILL)]
        else:
            items = [person("painem", "p_offer", PAINEM, T, T_MEET), person("sarno", "s_offer", SARNO, T, T_MEET)]
        if T_RAILS <= T < T_MEET:
            items.append(walk("sarno", "s_walk", WALK_FROM, (SARNO[0] + 4, SARNO[1] + 1), T_RAILS, T_MEET, T))
        draw_all(f, items, pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- Coda. Dusk again. The two of them stand at the crossing together. ---
    def coda(T):
        pl = P["crossing_dusk"]
        f = pl["day"].copy()
        draw_all(f, [person("painem", "p_idle", PAINEM, T, T_CODA), person("sarno", "s_idle", SARNO, T, T_CODA)], pl)
        return f

    title = title_mask(brief, G)
    state = {"last": None, "scene": None, "at": 0.0}
    SCENES = [(T_TRUCKS, "harvest", harvest), (T_DUSK, "shed", shed), (T_LAST, "dusk", dusk), (T_CODA, "last", last)]

    def scene_at(T):
        for end, name, fn in SCENES:
            if T < end:
                return name, fn
        return "coda", coda

    def draw(i, t, T):
        name, builder = scene_at(T)
        f = builder(T)
        key = (name, mid_box(T))
        if key != state["scene"]:
            state["scene"], state["at"] = key, T
        u = (T - state["at"]) / 0.2
        if u < 1 and state["last"] is not None:
            hide = bayer > u
            f[hide] = state["last"][hide]
        if 1.0 <= T < 6.2:
            keep = title & (bayer < min(1, (T - 1.0) / 0.3, (6.2 - T) / 0.3))
            f[keep] = INK
        caps.draw(f, T)
        if T < 0.6:
            f[bayer > T / 0.6] = paper
        left = ctx["end"] - T
        if left < 1.2:
            f[bayer > left / 1.2] = paper
        state["last"] = np.array(f, np.uint8)
        return f.astype(np.uint8)

    return draw
