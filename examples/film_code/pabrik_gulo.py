# Pabrik Gulo: Klaten, 1930 to 1933. A cane cutter works for the sugar mill, dances at the cembengan feast,
# loses the mill in the slump, sells the family gamelan for rice, and pulls the dead whistle by hand at dusk.
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from pixkit import INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, disc, ease, path_length, title_mask  # noqa: E402
from studio_paths import font_path  # noqa: E402

# Scene windows in song time. Each boundary sits on a lyric anchor.
SCENES = [("kebon", 0.0, 37.0), ("cembengan", 37.0, 62.4), ("tutup", 62.4, 75.97),
          ("omah", 75.97, 88.56), ("omah_kosong", 88.56, 100.8), ("senja", 100.8, 999.0)]
DISSOLVE = {"omah_kosong": 1.6}  # The gamelan fades out of the house while the trader carries it away.
GRADE = {"kebon": (1, 1, 1), "cembengan": (1, 1, 1), "tutup": (0.93, 0.91, 0.88),
         "omah": (1.02, 0.94, 0.84), "omah_kosong": (1.02, 0.94, 0.84), "senja": (1.08, 0.94, 0.88)}  # Lighter than the plate, so the people read against the dusk ground.
HOUSE = ("omah", "omah_kosong")
CHIMNEY = (257, 40)
WHISTLE = (277, 116)


def make(ctx):
    root, brief, G = Path(ctx["root"]), ctx["brief"], ctx["grid"]
    beats = np.array(ctx["a"]["beats"])
    paper = np.array(brief["paper"], np.uint8)
    bay = bayer_field(G)
    plates, ground, occ = {}, {}, {}
    for name, _, _ in SCENES:
        p = np.asarray(Image.open(root / "plates" / f"{name}-360.png").convert("RGB"))
        plates[name] = p
        ground[name] = np.abs(p.astype(int) - paper.astype(int)).sum(axis=2) > 30
        occ[name] = Occlusion(root, name) if (root / "occlusion" / f"{name}.png").exists() else None

    def sp(cast, name):
        return Sprite(root, name, cast)

    CAST = {n: c for c, ns in {
        "darmo": ["d_cut", "d_idle_c", "d_joget", "d_sad_t", "d_kneel", "d_pull", "d_sad_s", "d_idle_o", "d_sad_o"],
        "sum": ["s_idle_c", "s_dance", "s_sad_o", "s_kneel_o"], "bocah": ["b_idle_c", "b_crouch_t", "b_crouch_o"],
        "kuli": ["k_carry", "k_cut"], "tani": ["t_cut", "t_carry"], "wargi": ["w_dance", "w_village"],
        "niyaga": ["n_idle", "n_play"], "kendhang": ["g_idle", "g_drum"], "juragan": ["j_offer", "j_carry"]}.items() for n in ns}

    class Lazy(dict):
        # Loads a sprite on first use, so one scene can render before the other scenes bake.
        def __missing__(self, n):
            self[n] = sp(CAST[n], n)
            return self[n]

    S = Lazy()

    def beat(t):
        """The first beat at or after t, so a dance starts on the beat."""
        later = beats[beats >= t]
        return float(later[0]) if len(later) else t

    title = title_mask(brief, G, x=18, y=12)
    halo = np.zeros_like(title)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        halo |= np.roll(np.roll(title, dx, axis=1), dy, axis=0)
    halo &= ~title
    caps = Captions(brief["lines"], brief["paper"], mid_font=(font_path("msyh.ttc"), 13))

    def person(f, scene, name, T, t0, x, y, mode="loop", speed=1.0, first=0, reveal=1.0, lift=0):
        s = S[name]
        i = s.index((T - t0) * speed, mode, first)
        house = scene in HOUSE
        o = occ[scene]
        if reveal > 0:
            contact_shadow(f, x, y, 14 if house else 6, 4 if house else 2, 0.55 * reveal, bay, ground[scene], occ=o, lift=lift)
            s.draw(f, i, x, y - lift, occ=o, lift=lift, grade=GRADE[scene], reveal=reveal, bayer=bay)

    def walk(f, scene, name, T, t0, path, reveal_in=0.0, fade_out=0.0, speed=1.0):
        """Walk a path at the pace of the legs. Returns False before the start and after the end."""
        s = S[name]
        dur = path_length(path) / (s.speed() * speed)
        u = (T - t0) / dur
        if u < 0 or u > 1:
            return False
        x, y = along(path, u)
        r = 1.0
        if reveal_in:
            r = min(r, ease(u / reveal_in))
        if fade_out:
            r = min(r, ease((1 - u) / fade_out))
        i = s.index((T - t0) * speed, "loop")
        contact_shadow(f, x, y, 6, 2, 0.55 * r, bay, ground[scene], occ=occ[scene])
        s.draw(f, i, x, y, occ=occ[scene], grade=GRADE[scene], reveal=r, bayer=bay)
        return True

    def puffs(f, T, x, y, t0, t1, every, life, rise, drift, r0, r1, op, colour, seed):
        """Steam or smoke: Bayer discs that rise, drift to screen right, grow and thin out."""
        k0 = int(np.floor((max(T - life, t0) - t0) / every))
        k1 = int(np.floor((min(T, t1) - t0) / every))
        for k in range(max(k0, 0), k1 + 1):
            te = t0 + k * every
            a = T - te
            if a < 0 or a > life:
                continue
            u = a / life
            wob = np.sin(k * 2.3 + seed + a * 1.7) * 2.0 * u
            disc(f, x + drift * a + wob, y - rise * a, r0 + (r1 - r0) * u, op * (1 - u) ** 1.3, colour, bay)

    def birds(f, T, t0, y0, n, colour):
        for k in range(n):
            x = (T - t0) * (9 + k * 2) + 40 + k * 23
            if x > G - 20:
                continue
            y = y0 + k * 7 + np.sin(T * 1.3 + k) * 2
            up = int((T * 6 + k) % 2)
            xi, yi = int(x), int(y)
            for dx, dy in ((-2, -up), (-1, 0), (0, 0), (1, 0), (2, -up)):
                f[yi + dy, xi + dx] = colour

    def mill_smoke(f, T):
        puffs(f, T, CHIMNEY[0], CHIMNEY[1], -8, 999, 0.55, 6.0, 7, 5, 2, 10, 0.55, (128, 122, 120), 1)

    def whistle(f, T, t0, t1):
        # Steam on paper needs a grey body. A white core sits on top of it.
        puffs(f, T, WHISTLE[0], WHISTLE[1], t0, t1, 0.09, 1.8, 16, 9, 2.0, 8, 0.95, (196, 194, 190), 3)
        puffs(f, T, WHISTLE[0], WHISTLE[1] - 1, t0, t1, 0.09, 1.8, 16, 9, 1.0, 4.5, 0.95, (250, 250, 247), 3)

    # ---- scenes ----
    def kebon(f, T):
        mill_smoke(f, T)
        whistle(f, T, 4.2, 7.0)
        whistle(f, T, 25.36, 28.6)
        person(f, "kebon", "t_cut", T, 0, 160, 230, first=11)
        person(f, "kebon", "d_cut", T, 0, 226, 228)
        # The cane carrier walks out of the field to the mill door, twice.
        for t0 in (11.0, 23.5):
            walk(f, "kebon", "k_carry", T, t0, [(250, 234), (232, 214), (191, 188)], reveal_in=0.12, fade_out=0.2)

    def cembengan(f, T):
        mill_smoke(f, T)
        whistle(f, T, 37.4, 39.8)
        g0 = beat(50.66)
        person(f, "cembengan", "n_idle" if T < g0 else "n_play", T, 37 if T < g0 else g0, 142, 204)
        person(f, "cembengan", "g_idle" if T < g0 else "g_drum", T, 37 if T < g0 else g0, 151, 219)
        # The cane bride goes into the mill on the shoulders of the workers.
        walk(f, "cembengan", "k_carry", T, 43.6, [(226, 252), (206, 226), (187, 197)], reveal_in=0.1, fade_out=0.15)
        walk(f, "cembengan", "t_carry", T, 44.9, [(226, 252), (206, 226), (187, 197)], reveal_in=0.1, fade_out=0.15)
        w0 = beat(51.0)
        if T >= w0:
            person(f, "cembengan", "w_dance", T, w0, 186, 242)
        if T >= beat(51.4):
            person(f, "cembengan", "w_village", T, beat(51.4), 236, 246)
        d0 = beat(56.98)
        if T < d0:
            person(f, "cembengan", "d_idle_c", T, 37, 178, 221)
            person(f, "cembengan", "s_idle_c", T, 37, 201, 219, first=9)
        else:
            person(f, "cembengan", "d_joget", T, d0, 178, 221)
            person(f, "cembengan", "s_dance", T, d0, 201, 219)
        person(f, "cembengan", "b_idle_c", T, 37, 218, 231, first=5)

    def tutup(f, T):
        birds(f, T, 62.4, 60, 3, (60, 52, 54))
        person(f, "tutup", "b_crouch_t", T, 62.4, 182, 219, mode="pingpong")
        k0 = 68.02
        if T < k0:
            person(f, "tutup", "d_sad_t", T, 62.4, 206, 214, mode="pingpong")
        else:
            n = S["d_kneel"].n / S["d_kneel"].fps
            person(f, "tutup", "d_kneel", T, k0, 206, 214, mode="pingpong", speed=max(1.0, n / (75.97 - k0)))

    def omah(f, T, kosong):
        sc = "omah_kosong" if kosong else "omah"
        person(f, sc, "b_crouch_o", T, 75.97, 128, 252, mode="pingpong")
        if T < 94.84:
            person(f, sc, "s_sad_o", T, 75.97, 222, 214, mode="pingpong")
        else:
            person(f, sc, "s_kneel_o", T, 94.84, 222, 214, mode="pingpong")
        person(f, sc, "d_idle_o" if T < 82.24 else "d_sad_o", T, 75.97 if T < 82.24 else 82.24, 180, 252,
               mode="loop" if T < 82.24 else "pingpong")
        if T < 88.56:
            person(f, sc, "j_offer", T, 75.97, 244, 248, mode="pingpong")
        else:
            s = S["j_carry"]
            path = [(244, 248), (266, 260), (284, 270)]
            dur = path_length(path) / s.speed()
            u = min((T - 88.56) / dur, 1)
            x, y = along(path, u)
            r = ease((1 - u) / 0.35)
            if r > 0:
                i = s.index(T - 88.56)
                contact_shadow(f, x, y, 14, 4, 0.55 * r, bay, ground[sc])
                s.draw(f, i, x, y, grade=GRADE[sc], reveal=r, bayer=bay)

    def senja(f, T):
        birds(f, T, 104.0, 70, 4, (52, 36, 48))
        if T < 110.6:
            n = S["d_pull"].n / S["d_pull"].fps
            person(f, "senja", "d_pull", T, 100.8, 294, 232, mode="pingpong", speed=max(1.0, n / (110.6 - 100.8)))
        else:
            person(f, "senja", "d_sad_s", T, 110.6, 294, 232, mode="pingpong")
        r = ease((T - 113.8) / 2.0)
        person(f, "senja", "s_idle_c", T, 113.8, 236, 214, reveal=r)
        person(f, "senja", "b_idle_c", T, 113.8, 222, 217, first=7, reveal=r)

    DRAW = {"kebon": kebon, "cembengan": cembengan, "tutup": tutup, "senja": senja,
            "omah": lambda f, T: omah(f, T, False), "omah_kosong": lambda f, T: omah(f, T, True)}

    def frame_of(name, T):
        f = plates[name].copy()
        DRAW[name](f, T)
        return f

    def draw(i, t, T):
        cur = next(k for k, (n, a, b) in enumerate(SCENES) if a <= T < b or k == len(SCENES) - 1)
        name, a, b = SCENES[cur]
        f = frame_of(name, T)
        d = DISSOLVE.get(name, 0.5)
        if cur > 0 and T < a + d:
            # Bayer dissolve from the last scene into this one.
            prev = frame_of(SCENES[cur - 1][0], T)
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
