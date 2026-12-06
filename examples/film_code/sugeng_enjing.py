# Sugeng Enjing. Sleman, 2015 to 2024. Every morning Mbah Darmi sends a red flower to the family group.
# One visual idea: the message itself. A small chat bubble with the red flower leaves her phone and crosses the paper.
# omah: her porch and yard. pulo_telu: three small night islands, Jakarta, Batam and Taipei. pawon: her empty kitchen.
import numpy as np
from pathlib import Path
from PIL import Image
from pixkit import (Occlusion, Sprite, contact_shadow, ease, along, path_length, text_mask, title_mask,
                    bayer_field, Captions, font_path, INK)

# Scene edges sit on beats.
SCENES = [(0.0, "omah", 2015), (54.53, "pulo_telu", None), (62.7, "omah", 2024), (70.33, "pulo_telu", None), (89.43, "pawon", None)]
DISSOLVE = 0.5

# Measured on 4x and 5x zoom grids of each plate.
BENCH = (143, 214)          # Feet row of the porch floor in front of the left bench.
STAND = (147, 217)
YARD = (122, 247)           # Where she sweeps.
TREE = (90, 251)            # Under the guava, right of the trunk.
BULB = (167, 186)
KIDS = {"jkt": (62, 242), "btm": (175, 245), "tpe": (300, 247)}
PHONE = (160, 225, 177, 235)  # The phone on the kitchen table: x0, y0, x1, y1.
SCREEN = (196, 226, 250)
TICK_GREY, TICK_BLUE = (150, 150, 156), (60, 150, 235)
BUBBLE = (250, 248, 242)


def make(ctx):
    root, brief, G = Path(ctx["root"]), ctx["brief"], ctx["grid"]
    bayer = bayer_field(G)
    paper = np.array(brief["paper"], np.uint8)

    plates, island, occl = {}, {}, {}
    for name in ("omah", "pulo_telu", "pawon"):
        p = np.asarray(Image.open(root / "plates" / f"{name}-360.png").convert("RGB")).astype(np.float32)
        plates[name] = p
        # The snapped plate keeps its own paper colour. Take it from the corner.
        island[name] = np.abs(p - p[2, 2]).max(axis=2) > 8
        occl[name] = Occlusion(root, name)

    cache = {}

    def spr(cast, name):
        if (cast, name) not in cache:
            cache[(cast, name)] = Sprite(root, name, hero=cast)
        return cache[(cast, name)]

    # The red flower icon, cut from its prop sheet and shrunk to 9 pixels.
    k = Image.open(root / "props" / "kembang.png").convert("RGBA")
    k = k.crop(k.getbbox()).resize((9, 9), Image.LANCZOS)
    flower = np.asarray(k).astype(np.float32)
    flower_a = flower[..., 3] > 110

    # The guava photo: a crop of the real tree on the omah plate.
    gx0, gy0 = 30, 150
    guava = plates["omah"][gy0:gy0 + 70, gx0:gx0 + 90]
    guava = np.asarray(Image.fromarray(guava.astype(np.uint8)).resize((11, 8), Image.LANCZOS)).astype(np.float32)

    caps = Captions(brief["lines"], brief["paper"], mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)
    years = {y: text_mask(str(y), G, 18, 22) for y in (2015, 2024)}

    def grade_of(scene, year, T):
        if scene == "omah" and year == 2015:
            # Pre-dawn blue. The sun comes up through the chorus.
            u = ease((T - 30) / 22)
            return np.array([0.6 + 0.38 * u, 0.66 + 0.3 * u, 0.9 + 0.04 * u], np.float32)
        if scene == "omah":
            return np.array([0.8, 0.82, 0.88], np.float32)
        if scene == "pulo_telu":
            return np.array([0.86, 0.9, 1.02], np.float32)
        return np.array([0.94, 0.95, 1.0], np.float32)

    def base(scene, year, T):
        p = plates[scene]
        g = grade_of(scene, year, T)
        out = p.copy()
        m = island[scene]
        out[m] = p[m] * g
        if scene == "omah" and year == 2015:
            # The porch bulb lights a warm pool until the sun is up.
            on = 1 - ease((T - 40) / 8)
            if on > 0:
                yy, xx = np.mgrid[0:G, 0:G]
                near = (np.hypot(xx - BULB[0], (yy - BULB[1]) * 1.4) + bayer * 10 < 40) & m & (bayer < on)
                out[near] = p[near] * np.array([1.08, 0.98, 0.8], np.float32)
        return out, g

    def light_for(scene, year, T, x, y):
        if scene == "omah" and year == 2015 and T < 48 and np.hypot(x - BULB[0], (y - BULB[1]) * 1.4) < 46:
            return (BULB[0], BULB[1] + 10, 40, (1.08, 0.98, 0.8))
        return None

    def person(f, scene, year, T, cast, name, t, x, y, mode="loop", reveal=1.0, shadow=True, first=0):
        s = spr(cast, name)
        i = s.index(t, mode, first)
        g = grade_of(scene, year, T)
        if shadow:
            contact_shadow(f, x, y, 5 if cast == "darmi" else 3, 1.6, 0.6 * reveal, bayer, island[scene], occ=occl[scene])
        s.draw(f, i, x, y, occ=occl[scene], grade=g, reveal=reveal, bayer=bayer, light=light_for(scene, year, T, x, y))
        return s, i

    def glow(f, x, y, k=1.0):
        """The phone screen in a hand: two pixels of cool light."""
        if k <= 0:
            return
        for dx in (0, 1):
            xi, yi = int(round(x)) + dx, int(round(y))
            if 0 <= xi < G and 0 <= yi < G and bayer[yi, xi] < k:
                f[yi, xi] = SCREEN

    def bubble(f, cx, cy, kind, a=1.0, ticks=0):
        """A chat bubble, 15 by 13 pixels, with a tail at the lower left. kind: flower, voice, photo, text.
        It draws on a padded canvas, so a bubble can fly past the frame edge."""
        if a <= 0:
            return
        P = 48
        if not (-P + 10 < cx < G + P - 10 and -P + 10 < cy < G + P - 10):
            return
        big = np.zeros((G + 2 * P, G + 2 * P, 3), np.uint8)
        big[P:P + G, P:P + G] = f
        bb = np.pad(bayer, P, mode="wrap")
        _bubble(big, bb, cx + P, cy + P, kind, a, ticks)
        f[:] = big[P:P + G, P:P + G]

    def _bubble(f, bayer, cx, cy, kind, a, ticks):
        G = f.shape[0]
        x0, y0 = int(round(cx)) - 7, int(round(cy)) - 6
        w, h = 15, 12
        for yy in range(y0 - 1, y0 + h + 3):
            for xx in range(x0 - 1, x0 + w + 1):
                if not (0 <= xx < G and 0 <= yy < G) or bayer[yy, xx] >= a:
                    continue
                inside = x0 <= xx < x0 + w and y0 <= yy < y0 + h
                corner = (xx in (x0, x0 + w - 1)) and (yy in (y0, y0 + h - 1))
                tail = yy >= y0 + h and xx - x0 <= 3 - (yy - y0 - h) and xx >= x0
                border = (not inside and not tail) and (x0 - 1 <= xx <= x0 + w and y0 - 1 <= yy <= y0 + h)
                if (inside and not corner) or tail:
                    f[yy, xx] = BUBBLE
                elif border and not (xx in (x0 - 1, x0 + w) and yy in (y0 - 1, y0 + h)):
                    f[yy, xx] = INK
        ix, iy = x0 + 3, y0 + 1
        if kind == "flower":
            region = f[iy:iy + 9, ix:ix + 9]
            m = flower_a[:region.shape[0], :region.shape[1]] & (bayer[iy:iy + 9, ix:ix + 9] < a)
            region[m] = flower[:region.shape[0], :region.shape[1], :3][m]
        elif kind == "voice":
            for j, hgt in enumerate((2, 5, 3, 7, 4, 6, 2, 4)):
                xx = x0 + 3 + j
                for yy in range(y0 + 6 - hgt // 2, y0 + 6 + (hgt + 1) // 2):
                    if bayer[yy, xx] < a:
                        f[yy, xx] = (70, 150, 90)
        elif kind == "photo":
            region = f[y0 + 2:y0 + 10, x0 + 2:x0 + 13]
            m = bayer[y0 + 2:y0 + 10, x0 + 2:x0 + 13] < a
            region[m] = guava[:region.shape[0], :region.shape[1]][m]
        elif kind == "text":
            for j, wl in enumerate((10, 7, 9)):
                yy = y0 + 3 + j * 3
                for xx in range(x0 + 3, x0 + 3 + wl):
                    if bayer[yy, xx] < a:
                        f[yy, xx] = (150, 148, 156)
        if ticks:
            colour = TICK_BLUE if ticks == 2 else TICK_GREY
            for k2 in (0, 3):
                tx, ty = x0 + w - 6 + k2, y0 + h - 3
                for dx, dy in ((0, 0), (1, 1), (2, 0), (3, -1)):
                    xx, yy = tx + dx, ty + dy
                    if 0 <= xx < G and 0 <= yy < G and bayer[yy, xx] < a:
                        f[yy, xx] = colour

    def fly(t0, t1, p0, p1, T, arc=-30):
        """Position and visibility of a bubble on its way from p0 to p1 between t0 and t1."""
        u = ease((T - t0) / (t1 - t0))
        x = p0[0] + (p1[0] - p0[0]) * u
        y = p0[1] + (p1[1] - p0[1]) * u + arc * 4 * u * (1 - u)
        return x, y

    # ---- Scenes ----

    def scene_omah_2015(f, T):
        x, y = BENCH
        g = None
        if T < 27.48:
            person(f, "omah", 2015, T, "darmi", "d_sit", T, x, y, "pingpong")
            # She types slowly with one finger. The screen stays lit.
            glow(f, x + 1, y - 10, 1.0 if T > 9.6 else ease(T / 3))
        else:
            # The switch from the bench to standing is a short Bayer dissolve.
            k = ease((T - 27.48) / 0.4)
            if k < 1:
                person(f, "omah", 2015, T, "darmi", "d_sit", T, x, y, "pingpong", reveal=1 - k, shadow=False)
            if T < 36.0:
                person(f, "omah", 2015, T, "darmi", "d_phone", T - 27.48, *STAND, "pingpong", reveal=k)
                glow(f, STAND[0] + 2, STAND[1] - 14, k)
            else:
                walker_2015(f, T)
        # The first flower of the morning.
        if 23.12 <= T < 36:
            p0 = (x + 1, y - 18)
            hover = (182, 110)
            bx, by = fly(23.12, 26.2, p0, hover, T, arc=-12)
            a = ease((T - 23.12) / 0.4) * (1 - ease((T - 33.8) / 1.6))
            ticks = 2 if T >= 29.7 else (1 if T >= 26.2 else 0)
            bubble(f, bx, by + (np.sin(T * 2.2) if T > 26.2 else 0), "flower", a, ticks)
        # The second flower, sent from under the guava tree.
        if 50.4 <= T < 54.6:
            bx, by = fly(50.4, 54.0, (TREE[0] + 2, TREE[1] - 28), (150, 96), T, arc=-10)
            bubble(f, bx, by, "flower", ease((T - 50.4) / 0.4) * (1 - ease((T - 53.6) / 0.6)), 2 if T > 52.4 else 1)

    # Her walk in the chorus: down the step to the yard, a sweep, then on to the guava tree.
    LEG1 = [STAND, (138, 230), YARD]
    LEG2 = [YARD, (104, 250), TREE]

    def walker_2015(f, T):
        walk = spr("darmi", "d_walk_dl")
        v = walk.speed()
        d1 = path_length(LEG1) / v
        t1 = 36.0
        if T < t1 + d1:
            x, y = along(LEG1, (T - t1) / d1)
            person(f, "omah", 2015, T, "darmi", "d_walk_dl", T - t1, x, y)
            return
        t2 = 44.7
        if T < t2:
            person(f, "omah", 2015, T, "darmi", "d_sweep", T - t1 - d1, *YARD, "pingpong")
            return
        d2 = path_length(LEG2) / v
        if T < t2 + d2:
            x, y = along(LEG2, (T - t2) / d2)
            person(f, "omah", 2015, T, "darmi", "d_walk_dl", T - t2, x, y)
            return
        t3 = t2 + d2
        if T < 49.9:
            person(f, "omah", 2015, T, "darmi", "d_sad", T - t3, *TREE, "pingpong")
            return
        k = ease((T - 49.9) / 0.4)
        if k < 1:
            person(f, "omah", 2015, T, "darmi", "d_sad", T - t3, *TREE, "pingpong", reveal=1 - k, shadow=False)
        person(f, "omah", 2015, T, "darmi", "d_phone", T - 49.9, *TREE, "pingpong", reveal=k)
        glow(f, TREE[0] + 2, TREE[1] - 14, k)

    def scene_omah_2024(f, T):
        # The same porch. Nobody sits on the bench. No flower flies.
        # Two guava leaves fall in the still morning.
        for n, (lx, t0) in enumerate(((84, 63.4), (106, 66.1))):
            u = (T - t0) / 3.2
            if 0 <= u < 1:
                yy = int(196 + u * 50)
                xx = int(lx + 3 * np.sin(u * 7 + n))
                if 0 <= xx < G and 0 <= yy < G:
                    f[yy, xx] = (96, 120, 52)
                    if xx + 1 < G:
                        f[yy, xx + 1] = (70, 92, 40)

    def kids(f, T, final):
        for n, (c, (x, y)) in enumerate(KIDS.items()):
            if not final:
                person(f, "pulo_telu", None, T, c, f"{c}_phone", T - 54.53 + n * 0.37, x, y, "pingpong")
                glow(f, x + 1, y - 10)
            else:
                # They look at a quiet group. Then all three answer at once.
                if T < 75.5:
                    person(f, "pulo_telu", None, T, c, f"{c}_idle", T - 70.33 + n * 0.41, x, y, "pingpong")
                else:
                    k = ease((T - 75.5 - n * 0.3) / 0.4)
                    if k < 1:
                        person(f, "pulo_telu", None, T, c, f"{c}_idle", T - 70.33 + n * 0.41, x, y, "pingpong", reveal=1 - k, shadow=False)
                    person(f, "pulo_telu", None, T, c, f"{c}_phone", T - 75.5 + n * 0.37, x, y, "pingpong", reveal=k)
                    glow(f, x + 1, y - 10, k)

    def scene_pulo_rap(f, T):
        kids(f, T, False)
        # Each city name brings the flower to that child.
        for n, ((c, (x, y)), t0) in enumerate(zip(KIDS.items(), (54.76, 55.48, 55.88))):
            head = (x + 1, y - 26)
            if T >= t0:
                bx, by = fly(t0, t0 + 0.9, (-10, 120 + n * 6), head, T, arc=-20)
                kind = "flower" if T < 59.14 + n * 0.2 else ("voice" if T < 61.06 + n * 0.2 else "photo")
                bubble(f, bx, by, kind, 1.0, 2)

    def scene_pulo_final(f, T):
        kids(f, T, True)
        # Saiki kabeh podho mbales: three replies leave at once, toward home.
        if T >= 84.48:
            for n, (c, (x, y)) in enumerate(KIDS.items()):
                bx, by = fly(84.48 + n * 0.12, 87.6 + n * 0.12, (x + 1, y - 26), (-24, 96 + n * 10), T, arc=-24)
                bubble(f, bx, by, "text", 1.0, 1)

    def scene_pawon(f, T):
        # The replies arrive in the empty kitchen. The phone lights up each time. Nobody picks it up.
        arrivals = [(89.6, "text"), (90.4, "text"), (91.2, "text"), (93.3, "flower"), (94.4, "flower"), (95.5, "flower")]
        px, py = (PHONE[0] + PHONE[2]) / 2, PHONE[1] - 4
        lit = 0.0
        stack = 0
        for n, (t0, kind) in enumerate(arrivals):
            if T < t0:
                continue
            slot = (px + 12 + (n % 2) * 4, py - 16 - n * 11)
            bx, by = fly(t0, t0 + 1.0, (G + 20, 150 + n * 4), slot, T, arc=-14)
            bubble(f, bx, by + np.sin(T * 1.7 + n) * 0.6, kind, 1.0 - ease((T - 108.2) / 2.0))
            lit = max(lit, 1 - (T - t0 - 1.0) / 2.5) if T > t0 + 1.0 else lit
            stack += 1
        # Hape-ne Simbok isih murup: the screen keeps waking.
        if T >= 101.64:
            lit = max(lit, 0.5 + 0.5 * np.cos((T - 101.64) * 2.4))
        if lit > 0:
            x0, y0, x1, y1 = PHONE
            region = f[y0:y1, x0:x1]
            dark = region.mean(axis=2) < 70
            m = dark & (bayer[y0:y1, x0:x1] < lit)
            region[m] = SCREEN

    def draw_scene(scene, year, T):
        out, _ = base(scene, year, T)
        f = np.clip(out, 0, 255).astype(np.uint8)
        if scene == "omah" and year == 2015:
            scene_omah_2015(f, T)
        elif scene == "omah":
            scene_omah_2024(f, T)
        elif scene == "pulo_telu" and T < 70:
            scene_pulo_rap(f, T)
        elif scene == "pulo_telu":
            scene_pulo_final(f, T)
        else:
            scene_pawon(f, T)
        return f

    def scene_at(T):
        n = 0
        for j, (t0, _, _) in enumerate(SCENES):
            if T >= t0:
                n = j
        return n

    def draw(i, t, T):
        n = scene_at(T)
        t0, scene, year = SCENES[n]
        f = draw_scene(scene, year, T)
        if n > 0 and T < t0 + DISSOLVE:
            _, pscene, pyear = SCENES[n - 1]
            old = draw_scene(pscene, pyear, T)
            k = ease((T - t0) / DISSOLVE)
            f = np.where((bayer < k)[..., None], f, old).astype(np.uint8)
        # The title and the place, then the year of each morning.
        if T < 9.0:
            m = title & (bayer < 1 - ease((T - 8.4) / 0.6))
            f[m] = INK
        for y0, yr in ((9.6, 2015), (62.7, 2024)):
            if y0 <= T < y0 + 4.6:
                m = years[yr] & (bayer < ease((T - y0) / 0.4) * (1 - ease((T - y0 - 4.0) / 0.6)))
                f[m] = INK
        caps.draw(f, T)
        # Open from paper and close to paper.
        k = min(ease(T / 1.0), 1 - ease((T - (ctx["end"] - 1.2)) / 1.2))
        if k < 1:
            f = np.where((bayer < k)[..., None], f, paper).astype(np.uint8)
        return f

    return draw
