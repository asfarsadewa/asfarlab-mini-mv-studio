# Awu: Mataram, about 929. Wungu carves a relief of his wife Sekar. Merapi buries the candi. Sekar walks east.
# Scenes cut on beats of take A (120 BPM, beats at .07). The plates stay still. Ash, smoke and the crater glow are drawn in code.
import sys
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from pixkit import Sprite, Occlusion, Captions, bayer_field, contact_shadow, ease, along, path_length, title_mask, disc, INK
from studio_paths import font_path

# Scene edges, all on beats.
E = [0, 27.07, 47.07, 59.07, 67.07, 75.07, 83.07, 95.07, 99.07, 111.07, 115.07]

# Positions in grid pixels, read from plate grids.
WUNGU = (165, 190)                        # In front of the relief slab, facing it.
SEKAR_IN = [(214, 171), (192, 188)]       # From the temple stair foot to the mat.
CHILD, MOTHER = (180, 212), (205, 207)    # Village yard, in front of the well.
CARRIER = [(248, 170), (150, 184), (106, 188)]  # Across the yard, behind the well, into the left house.
DANCER_A, DANCER_B, LOADER = (150, 206), (272, 204), (215, 207)
ROAD = [(318, 85), (262, 122), (212, 152), (182, 192), (138, 232), (112, 255)]  # Ridge road, volcano to the front left.
SUMMIT = {"candi": (178, 42), "candi_ash": (178, 42), "dalan": (290, 30), "candi_awu": (172, 40)}

GREEN, ASH, ROAD_GRADE = (1.0, 1.0, 1.0), (0.86, 0.86, 0.9), (0.86, 0.84, 0.86)
ASH_DOT = np.array([214, 211, 206], np.uint8)


def make(ctx):
    root, brief, G = ctx["root"], ctx["brief"], ctx["grid"]
    bayer = bayer_field(G)
    names = ["candi", "desa", "pendopo", "dalan", "candi_awu", "relief"]
    plates = {n: np.asarray(Image.open(root / "plates" / f"{n}-360.png").convert("RGB")) for n in names}
    # The candi under ashfall: the same plate, greyed and lightened.
    p = plates["candi"].astype(np.float32)
    grey = p.mean(axis=2, keepdims=True) * 0.9 + 30
    ash_candi = np.clip(0.12 * p + 0.88 * grey, 0, 255).astype(np.uint8)
    paper = plates["candi"][2, 2].copy()
    paper_mask = np.abs(p - p[2, 2]).sum(axis=2) <= 6
    ash_candi[paper_mask] = paper
    plates["candi_ash"] = ash_candi
    ground = {k: np.abs(v.astype(np.int32) - v[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, v in plates.items()}
    occ = {k: Occlusion(root, k) for k in names}
    occ["candi_ash"] = occ["candi"]
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G, y=6)  # High, so the place line clears the slab.
    halo = title.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        halo |= np.roll(title, (dy, dx), axis=(0, 1))

    cache = {}

    def spr(cast, name):
        if (cast, name) not in cache:
            cache[(cast, name)] = Sprite(root, name, cast)
        return cache[(cast, name)]

    rng = np.random.default_rng(929)
    N = 900
    ax, ay = rng.uniform(0, G, N), rng.uniform(0, G, N)
    av, aph, alive = rng.uniform(5, 11, N), rng.uniform(0, 6.28, N), rng.uniform(0, 1, N)
    smoke = rng.uniform(0, 1, (40, 3))

    def ashfall(f, key, T, density):
        """Grey ash drifts down and to the right. It shows on the island only."""
        if density <= 0:
            return
        y = ((ay + av * T) % G).astype(int)
        x = ((ax + 3 * np.sin(aph + T * 0.7 + y * 0.03)) % G).astype(int)
        on = (alive < density) & ground[key][y, x]
        f[y[on], x[on]] = ASH_DOT

    def plume(f, key, T, strength):
        """Bayer puffs rise from the summit and lean to the right."""
        if strength <= 0:
            return
        cx, cy = SUMMIT[key]
        for k in range(len(smoke)):
            u = (smoke[k, 0] + T * 0.06) % 1.0
            r = 3 + 11 * u
            px = cx + 30 * u * u + 4 * np.sin(smoke[k, 1] * 6 + T)
            py = cy - 6 - 46 * u
            disc(f, int(px), int(py), r, strength * (1 - u) * 0.75, (120, 116, 114), bayer)

    def glow(f, T, strength):
        cx, cy = SUMMIT["dalan"]
        beat = 0.75 + 0.25 * np.cos((T - 0.07) * np.pi * 2)
        disc(f, cx, cy + 4, 9, strength * beat, (196, 60, 34), bayer)
        disc(f, cx, cy + 4, 4, strength * beat, (240, 132, 52), bayer)

    def person(f, key, cast, name, i, x, y, grade, reveal=1.0, shadow=(7, 2)):
        if reveal <= 0:
            return
        o = occ[key]
        contact_shadow(f, int(x), int(y), shadow[0], shadow[1], 0.6 * reveal, bayer, ground[key], occ=o)
        spr(cast, name).draw(f, i, x, y, occ=o, grade=grade, reveal=reveal, bayer=bayer)

    def hold_end(s, t, tail=14):
        """Play a clip once, then rock over its last frames, so the person never freezes."""
        i = int(max(t, 0) * s.fps)
        if i < s.n:
            return i
        tail = min(tail, s.n - 1)
        k = (i - s.n) % (2 * tail)
        return s.n - 1 - (k if k < tail else 2 * tail - k)

    def walk(cast, name, path, t0, T, speed=1.0):
        """The point and frame of a walk along path that starts at t0, at the pace of the legs."""
        s = spr(cast, name)
        d = (T - t0) * s.speed() * speed
        u = d / path_length(path)
        return along(path, min(u, 1.0)), s.index((T - t0) * speed, "loop"), u

    # Scene 1: the green candi. Wungu carves. Sekar brings rice, then grinds stone dust on the mat.
    def candi(f, T):
        key = "candi"
        plume(f, key, T, ease((T - 18) / 6) * 0.35)
        w = spr("wungu", "w_carve")
        if 21.0 <= T < 23.0:
            person(f, key, "wungu", "w_idle", spr("wungu", "w_idle").index(T - 21.0, "pingpong"), *WUNGU, GREEN)
        else:
            person(f, key, "wungu", "w_carve", w.index(T, "loop"), *WUNGU, GREEN)
        if 19.0 <= T < 21.0:
            (x, y), i, u = walk("sekar", "s_walk_l", SEKAR_IN, 19.0, T, speed=max(1.0, path_length(SEKAR_IN) / (2.0 * spr("sekar", "s_walk_l").speed())))
            person(f, key, "sekar", "s_walk_l", i, x, y, GREEN, reveal=ease((T - 19.0) / 0.4))
        elif 21.0 <= T < 23.0:
            person(f, key, "sekar", "s_offer", hold_end(spr("sekar", "s_offer"), T - 21.0), *SEKAR_IN[-1], GREEN)
        elif T >= 23.0:
            person(f, key, "sekar", "s_kneel", hold_end(spr("sekar", "s_kneel"), T - 23.0), *SEKAR_IN[-1], GREEN)

    # Scene 2: the village in ashfall. A man carries his goods into a house. A child coughs, then crouches.
    def desa(f, T):
        key = "desa"
        ashfall(f, key, T, 0.55)
        if T < 41.0:
            person(f, key, "bocah", "b_cough", spr("bocah", "b_cough").index(T - E[1], "loop"), *CHILD, ASH, shadow=(5, 2))
        else:
            person(f, key, "bocah", "b_crouch", hold_end(spr("bocah", "b_crouch"), T - 41.0), *CHILD, ASH, shadow=(5, 2))
        person(f, key, "sekar", "s_sad_d", spr("sekar", "s_sad_d").index(T - E[1], "pingpong"), *MOTHER, ASH)
        if T >= 29.0:
            (x, y), i, u = walk("wong", "o_carry", CARRIER, 29.0, T)
            if u < 1.0:
                fade = ease((T - 29.0) / 0.4) * ease((1.0 - u) / 0.08)
                person(f, key, "wong", "o_carry", i, x, y, ASH, reveal=fade)

    # Scene 3: the court. Two dancers give a last dance. A man loads the gamelan cart on the lyric.
    def pendopo(f, T):
        key = "pendopo"
        ashfall(f, key, T, 0.3)
        person(f, key, "penari", "n_court", spr("penari", "n_court").index(T - E[2], "loop"), *DANCER_A, ASH)
        person(f, key, "putri", "p_court", spr("putri", "p_court").index(T - E[2] + 0.5, "loop"), *DANCER_B, ASH)
        if T < 55.0:
            person(f, key, "wong", "o_idle_p", spr("wong", "o_idle_p").index(T - E[2], "pingpong"), *LOADER, ASH)
        else:
            person(f, key, "wong", "o_load", spr("wong", "o_load").index(T - 55.0, "loop"), *LOADER, ASH)

    # The candi under ash. Wungu carves on alone. In the last scene he kneels at the slab.
    def candi_ash(f, T, kneel_at=None):
        key = "candi_ash"
        plume(f, key, T, 0.8)
        ashfall(f, key, T, 0.85 if kneel_at is None else 0.85 + 0.15 * ease((T - kneel_at) / 3))
        if kneel_at is not None and T >= kneel_at:
            person(f, key, "wungu", "w_kneel", hold_end(spr("wungu", "w_kneel"), T - kneel_at), *WUNGU, ASH)
        else:
            person(f, key, "wungu", "w_carve", spr("wungu", "w_carve").index(T, "loop"), *WUNGU, ASH)

    # The road east. The people walk in a line from the volcano to the front left.
    LINE = [("wong", "o_walk_r", 150), ("putri", "p_walk_r", 118), ("penari", "n_walk_r", 88), ("bocah", "b_walk_r", 60)]
    L = path_length(ROAD)

    def walker(f, key, cast, name, s0, t0, T):
        s = spr(cast, name)
        d = s0 + (T - t0) * s.speed()
        if d < 0 or d > L:
            return
        x, y = along(ROAD, d / L)
        fade = ease(d / 16) * ease((L - d) / 16)
        person(f, key, cast, name, s.index(T - t0 + s0 * 0.013, "loop"), x, y, ROAD_GRADE, reveal=fade, shadow=(6, 2))

    def dalan(f, T, t0, sekar_s0, line=True, glow_on=0.0, back_at=None):
        key = "dalan"
        plume(f, key, T, 0.9)
        if glow_on > 0:
            glow(f, T, glow_on)
        ashfall(f, key, T, 0.45)
        # Draw from the back of the line to the front, so nearer people cover farther ones.
        if back_at is not None and T >= back_at:
            s = spr("sekar", "s_walk_r")
            d0 = sekar_s0 + (back_at - t0) * s.speed()
            b = spr("sekar", "s_back_r")
            i = min(int((T - back_at) * b.fps), b.n - 1)
            if i < b.n - 1:
                p0, pi = b.path(0), b.path(i)
                d = d0 + float(np.hypot(pi[0] - p0[0], pi[1] - p0[1]))
                x, y = along(ROAD, min(d / L, 1.0))
                person(f, key, "sekar", "s_back_r", i, x, y, ROAD_GRADE, shadow=(6, 2))
            else:
                p0, pn = b.path(0), b.path(b.n - 1)
                d1 = d0 + float(np.hypot(pn[0] - p0[0], pn[1] - p0[1]))
                walker(f, key, "sekar", "s_walk_r", d1, back_at + (b.n - 1) / b.fps, T)
        else:
            walker(f, key, "sekar", "s_walk_r", sekar_s0, t0, T)
        if line:
            for cast, name, s0 in reversed(LINE):
                walker(f, key, cast, name, s0, t0, T)

    def candi_awu(f, T):
        key = "candi_awu"
        plume(f, key, T, 0.5)
        ashfall(f, key, T, 0.3)

    def relief(f, T):
        ashfall(f, "relief", T, 0.2 + 0.5 * ease((T - E[10]) / 8))

    def mix(a, b, u):
        return np.where((bayer < u)[..., None], b, a).astype(np.uint8)

    def scene(T):
        if T < E[1]:
            f = plates["candi"].copy(); candi(f, T)
        elif T < E[2]:
            f = plates["desa"].copy(); desa(f, T)
        elif T < E[3]:
            f = plates["pendopo"].copy(); pendopo(f, T)
        elif T < E[4]:
            f = plates["candi_ash"].copy(); candi_ash(f, T)
        elif T < E[5]:
            f = plates["dalan"].copy(); dalan(f, T, E[4], 34)
        elif T < E[6]:
            f = plates["candi_ash"].copy(); candi_ash(f, T)
        elif T < E[7]:
            f = plates["dalan"].copy(); dalan(f, T, E[6], 20, glow_on=ease((T - 89.0) / 2) * 0.8, back_at=91.0)
        elif T < E[8]:
            f = plates["candi_ash"].copy(); candi_ash(f, T, kneel_at=95.8)
            if T > 98.0:
                g = plates["candi_awu"].copy(); candi_awu(g, T)
                f = mix(f, g, ease((T - 98.0) / 1.07))
        elif T < E[9]:
            f = plates["candi_awu"].copy(); candi_awu(f, T)
        elif T < E[10]:
            f = plates["dalan"].copy(); dalan(f, T, E[9], 150, line=False, glow_on=0.4)
        else:
            f = plates["relief"].copy(); relief(f, T)
        return f

    def draw(i, t, T):
        f = scene(T)
        if T < 7.0:
            u = 1.0 - ease((T - 5.5) / 1.5)
            f[halo & (bayer < u)] = paper  # A one-pixel paper edge keeps the letters clear of the palms.
            f[title & (bayer < u)] = INK
        caps.draw(f, T)
        return f

    return draw
