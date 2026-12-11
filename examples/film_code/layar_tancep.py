# Layar Tancep: Klaten, 1984 to 1989. Pak Wardi and four helpers run a travelling open-air cinema.
# Television comes to the villages. The crowd thins, the helpers leave, and on the last night one child watches to the end.
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from pixkit import INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, disc, ease, path_length, title_mask  # noqa: E402
from studio_paths import font_path  # noqa: E402

# Scene windows in song time: (scene, plate, start, end).
SCENES = [("malam1", "sawah", 0.0, 53.0), ("kampung", "kampung", 53.0, 63.3), ("malam2", "sawah", 63.3, 73.0),
          ("sepi", "sawah_sepi", 73.0, 116.0), ("subuh", "subuh", 116.0, 999.0)]
NIGHT = (0.42, 0.48, 0.74)
PEOPLE = {"night": (0.94, 0.95, 1.1), "subuh": (1.0, 0.95, 0.96)}  # Lighter than the plate, so people read at night.
SCREEN = (142, 103, 255, 176)
LENS = (246, 208)
PROJECTOR_ON = 17.0
LANE = [(126, 262), (173, 225), (226, 190), (283, 150)]


def close(m):
    # Fills the one-pixel gaps that the cloth texture leaves in a mask.
    d = m.copy()
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        d |= np.roll(np.roll(m, dx, axis=1), dy, axis=0)
    e = d.copy()
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        e &= np.roll(np.roll(d, dx, axis=1), dy, axis=0)
    return e


def make(ctx):
    root, brief, G = Path(ctx["root"]), ctx["brief"], ctx["grid"]
    beats = np.array(ctx["a"]["beats"])
    paper = np.array(brief["paper"], np.uint8)  # The title halo colour.
    bay = bayer_field(G)
    yy, xx = np.mgrid[0:G, 0:G]

    plates, ground, occ, lamps, screen_px, windows, raw = {}, {}, {}, {}, {}, {}, {}
    for _, name, _, _ in SCENES:
        if name in plates:
            continue
        p = np.asarray(Image.open(root / "plates" / f"{name}-360.png").convert("RGB")).astype(np.float32)
        # The plates carry their own paper colour. Compare with a corner pixel. Do not compare with the brief paper.
        isle = np.abs(p - p[2, 2]).sum(axis=2) > 24
        ground[name] = isle
        occ[name] = Occlusion(root, name)
        r, g, b = p[..., 0], p[..., 1], p[..., 2]
        lamps[name] = isle & (r > 190) & (g > 140) & (b < 150) & (r - b > 70)
        x0, y0, x1, y1 = SCREEN
        cloth = isle & (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1) & (p.mean(axis=2) > 110)
        screen_px[name] = close(cloth)
        raw[name] = p.copy()
        windows[name] = isle & (g > r + 15) & (b > r + 8) & (b > 70)
        if name != "subuh":
            q = p.copy()
            q[isle] = p[isle] * np.array(NIGHT, np.float32)
            q[lamps[name]] = p[lamps[name]]
            p = q
        plates[name] = np.clip(p, 0, 255).astype(np.uint8)

    beam = Image.new("L", (G, G), 0)
    x0, y0, x1, y1 = SCREEN
    ImageDraw.Draw(beam).polygon([LENS, (x0, y1), (x0, y0), (x1, y0), (x1, y1)], fill=255)
    beam = np.asarray(beam) > 0

    def beat(t, k=0):
        later = beats[beats >= t]
        return float(later[min(k, len(later) - 1)]) if len(later) else t

    CAST = {}
    for c, ns in {"wardi": ["wa_crank", "wa_joget", "wa_sad", "wa_idle", "wa_walk_k"],
                  "h1": ["h1_pull", "h1_dance", "h1_carry_k", "h1_idle", "h1_out"],
                  "h2": ["h2_pull", "h2_dance", "h2_carry_k", "h2_idle", "h2_out"],
                  "h3": ["h3_carry", "h3_idle", "h3_dance", "h3_carry_k"], "h4": ["h4_carry", "h4_idle", "h4_dance", "h4_carry_k"],
                  "w1": ["w1_watch", "w1_dance"], "m1": ["m1_watch", "m1_dance"], "w2": ["w2_watch", "w2_dance"],
                  "boy": ["bo_watch", "bo_dance"], "ibu": ["ib_watch"], "mbah": ["mb_watch"],
                  "anak": ["an_walk", "an_watch", "an_dance", "an_sleep"]}.items():
        for n in ns:
            CAST[n] = c

    class Lazy(dict):
        # Loads a sprite on first use, so a scene can render before the other scenes bake.
        def __missing__(self, n):
            self[n] = Sprite(root, n, CAST[n])
            return self[n]

    S = Lazy()

    title = title_mask(brief, G, x=18, y=12)
    halo = np.zeros_like(title)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        halo |= np.roll(np.roll(title, dx, axis=1), dy, axis=0)
    halo &= ~title
    caps = Captions(brief["lines"], brief["paper"], mid_font=(font_path("msyh.ttc"), 13))

    # ---- people. Each call queues one draw; draw order runs from the back row to the front row. ----
    def queue(q, plate, name, T, t0, x, y, mode="loop", speed=1.0, first=0, reveal=1.0):
        q.append((y, ("still", plate, name, T, t0, x, y, mode, speed, first, reveal)))

    def walk(q, plate, name, T, t0, path, speed=1.0, reveal_in=0.0, fade_out=0.0):
        s = S[name]
        dur = path_length(path) / (s.speed() * speed)
        u = (T - t0) / dur
        if u < 0 or u > 1:
            return
        x, y = along(path, u)
        r = 1.0
        if reveal_in:
            r = min(r, ease(u / reveal_in))
        if fade_out:
            r = min(r, ease((1 - u) / fade_out))
        q.append((y, ("walk", plate, name, (T - t0) * speed, x, y, r)))

    def flush(f, q, plate, grade):
        for _, item in sorted(q, key=lambda kv: kv[0]):
            o = occ[plate]
            if item[0] == "still":
                _, _, name, T, t0, x, y, mode, speed, first, reveal = item
                s = S[name]
                i = s.index((T - t0) * speed, mode, first)
            else:
                _, _, name, clock, x, y, reveal = item
                s = S[name]
                i = s.index(clock)
            if reveal <= 0:
                continue
            contact_shadow(f, x, y, 6, 2, 0.5 * reveal, bay, ground[plate], occ=o)
            s.draw(f, i, x, y, occ=o, grade=grade, reveal=reveal, bayer=bay)

    # ---- light ----
    def projector(f, plate, T, on, strength=1.0):
        if not on:
            return
        flick = 0.88 + 0.12 * np.sin(T * 23.0) * np.sin(T * 7.3)
        # The lit cloth keeps its own weave and patches. The light scales the unlit plate pixels.
        m = screen_px[plate]
        sc = f.copy()
        sc[m] = np.clip(raw[plate][m] * np.array((0.96, 0.98, 1.04)) * flick, 0, 255).astype(np.uint8)
        # Moving pictures: soft grey shapes that drift across the screen.
        x0, y0, x1, y1 = SCREEN
        for k in range(3):
            cx = x0 + (x1 - x0) * ((0.2 + 0.3 * k + T * (0.031 + 0.012 * k)) % 1.0)
            cy = y0 + 20 + 30 * k + 6 * np.sin(T * 0.7 + k)
            disc(sc, cx, cy, 9 + 4 * k, 0.55, (120, 122, 132), bay)
        f[screen_px[plate]] = sc[screen_px[plate]]
        # The beam: a faint Bayer cone from the lens to the screen.
        # The beam gets fainter as the crowd thins.
        m = beam & ~screen_px[plate] & (bay < 0.16 * flick * strength)
        f[m] = (f[m] + (255 - f[m].astype(np.int32)) * 0.35 * strength).astype(np.uint8)

    def tv_windows(f, plate, T, on):
        if not on:
            return
        m = windows[plate]
        k = 0.85 + 0.15 * np.sin(T * 11.0 + xx[m] * 0.05)
        f[m] = np.clip(np.stack([90 * k, 150 * k, 240 * k], axis=1), 0, 255).astype(np.uint8)

    # ---- scenes ----
    CROWD = {"w1": (98, 204), "m1": (128, 202), "ibu": (96, 224), "mbah": (124, 222), "boy": (178, 220), "w2": (214, 202)}
    WATCH = {"w1": "w1_watch", "m1": "m1_watch", "ibu": "ib_watch", "mbah": "mb_watch", "boy": "bo_watch", "w2": "w2_watch"}
    DANCE = {"w1": "w1_dance", "m1": "m1_dance", "boy": "bo_dance", "w2": "w2_dance"}
    H1, H2 = (106, 183), (298, 194)
    H3_PATH, H4_PATH = [(96, 202), (150, 232)], [(96, 204), (136, 250)]

    def malam1(f, T):
        plate = "sawah"
        projector(f, plate, T, T >= PROJECTOR_ON)
        q = []
        c0 = 36.64
        for k, (who, (x, y)) in enumerate(CROWD.items()):
            if T >= c0 and who in DANCE:
                d0 = beat(c0, k)
                if T >= d0:
                    queue(q, plate, DANCE[who], T, d0, x, y)
                    continue
            queue(q, plate, WATCH[who], T, 0, x, y, first=k * 23)
        for name, pos, dance, k in (("h1", H1, "h1_dance", 1), ("h2", H2, "h2_dance", 3)):
            if T < PROJECTOR_ON:
                queue(q, plate, f"{name}_pull", T, 0, *pos, mode="pingpong", first=k * 11)
            elif T < beat(c0, k):
                queue(q, plate, f"{name}_idle", T, PROJECTOR_ON, *pos, first=k * 9)
            else:
                queue(q, plate, dance, T, beat(c0, k), *pos)
        for name, path, t0, k in (("h3", H3_PATH, 2.0, 0), ("h4", H4_PATH, 6.5, 2)):
            s = S[f"{name}_carry"]
            end = t0 + path_length(path) / s.speed()
            if T < end:
                walk(q, plate, f"{name}_carry", T, t0, path, reveal_in=0.25)
            elif T < beat(c0, k):
                queue(q, plate, f"{name}_idle", T, end, *path[-1], first=k * 7)
            else:
                queue(q, plate, f"{name}_dance", T, beat(c0, k), *path[-1])
        queue(q, plate, "wa_idle" if T < PROJECTOR_ON else "wa_crank", T, 0 if T < PROJECTOR_ON else PROJECTOR_ON, 292, 240)
        flush(f, q, plate, PEOPLE["night"])

    def kampung(f, T):
        plate = "kampung"
        tv_windows(f, plate, T, T >= 60.18)
        q = []
        for k, name in enumerate(("h1", "h2", "h3", "h4")):
            walk(q, plate, f"{name}_carry_k", T, 53.0 + 0.9 * k, LANE, speed=1.4, reveal_in=0.1, fade_out=0.2)
        walk(q, plate, "wa_walk_k", T, 56.8, LANE, speed=1.2, reveal_in=0.1, fade_out=0.2)
        flush(f, q, plate, PEOPLE["night"])

    def malam2(f, T):
        plate = "sawah"
        projector(f, plate, T, True, 0.75)
        q = []
        for k, who in enumerate(("ibu", "mbah", "boy")):
            queue(q, plate, WATCH[who], T, 0, *CROWD[who], first=k * 31)
        queue(q, plate, "h1_idle", T, 63.3, *H1)
        queue(q, plate, "h2_idle", T, 63.3, *H2, first=13)
        queue(q, plate, "wa_crank", T, 63.3, 292, 240)
        flush(f, q, plate, PEOPLE["night"])

    def sepi(f, T):
        plate = "sawah_sepi"
        projector(f, plate, T, True, 0.5)
        q = []
        # The last two helpers leave the show, one after the other.
        for name, pos, t0, path in (("h1", H1, 76.0, [H1, (72, 222), (52, 246)]), ("h2", H2, 81.0, [H2, (262, 222), (248, 232)])):
            if T < t0:
                queue(q, plate, f"{name}_idle", T, 73.0, *pos)
            else:
                walk(q, plate, f"{name}_out", T, t0, path, fade_out=0.35)
        # The one child comes, sits on the last mat, then dances alone in the light.
        mat = (196, 205)
        s = S["an_walk"]
        path = [(122, 252), mat]
        t0 = 84.5
        arrive = t0 + path_length(path) / s.speed()
        if T < arrive:
            walk(q, plate, "an_walk", T, t0, path, reveal_in=0.25)
        elif T < beat(98.78):
            queue(q, plate, "an_watch", T, arrive, *mat)
        else:
            queue(q, plate, "an_dance", T, beat(98.78), *mat)
        if T < beat(107.42):
            queue(q, plate, "wa_crank", T, 73.0, 292, 240)
        else:
            queue(q, plate, "wa_joget", T, beat(107.42), 292, 240)
        flush(f, q, plate, PEOPLE["night"])

    def subuh(f, T):
        plate = "subuh"
        q = []
        queue(q, plate, "an_sleep", T, 116.0, 196, 205, mode="pingpong")
        queue(q, plate, "wa_sad", T, 116.0, 226, 222, mode="pingpong")  # On the grass. The dark machine hides his jacket on the deck.
        flush(f, q, plate, PEOPLE["subuh"])

    DRAW = {"malam1": malam1, "kampung": kampung, "malam2": malam2, "sepi": sepi, "subuh": subuh}

    def frame_of(k, T):
        scene, plate, _, _ = SCENES[k]
        f = plates[plate].copy()
        DRAW[scene](f, T)
        return f

    def draw(i, t, T):
        cur = next(k for k, (_, _, a, b) in enumerate(SCENES) if a <= T < b or k == len(SCENES) - 1)
        a = SCENES[cur][2]
        f = frame_of(cur, T)
        d = 1.2 if SCENES[cur][0] == "subuh" else 0.5
        if cur > 0 and T < a + d:
            prev = frame_of(cur - 1, T)
            keep = bay >= ease((T - a) / d)
            f[keep] = prev[keep]
        if T < 11.0:
            alpha = ease((T - 0.6) / 1.2) * ease((11.0 - T) / 1.4)
            show = bay < alpha
            f[halo & show] = paper
            f[title & show] = INK
        caps.draw(f, T)
        return f

    return draw
