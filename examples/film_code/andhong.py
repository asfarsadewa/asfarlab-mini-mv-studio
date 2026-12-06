# Andhong: Pak Kromo drives his horse cart on the Jatinom road, 1983 to 1991. The minibuses come. He walks home beside Jalu.
import json
import numpy as np
from PIL import Image
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, ease, title_mask
from studio_paths import font_path

SCENES = [(0.0, "d83"), (47.32, "d91"), (64.48, "pasar"), (77.38, "dusk"), (94.46, "kandhang")]
PLATE = {"d83": "dalan_1983", "d91": "dalan_1991", "pasar": "pasar", "dusk": "dalan_1991", "kandhang": "kandhang"}
MIX = 0.35
# One grade per scene for the plate light. Sprites and vehicles use the same grade.
GRADE = {"d83": (1.0, 0.96, 0.88), "d91": (0.98, 0.95, 0.9), "pasar": (1.0, 0.95, 0.86), "dusk": (0.9, 0.7, 0.52), "kandhang": (0.56, 0.56, 0.76)}
PLATE_TINT = {"dusk": (0.92, 0.74, 0.58)}

# The road runs from the village at the back left to the front right. C gives the row of its middle.
SLOPE = 0.43


def C(x, lane=0.0):
    return 153 + SLOPE * (x - 20) + lane


OUT, BACK, COLT_OUT, COLT_BACK = 6, -6, 13, -10
ROAD_X = (18, 306)
STEP = float(np.hypot(1, SLOPE))
TROT = 16.0  # grid pixels per second, a slow walk of the horse
LEGS = 8.0  # trot frames per second
STALL_X = 228

# The market: an asphalt strip along the front right edge.
def A(x, lane=0.0):
    return 297 - 0.327 * (x - 150) + lane


PARK = (150, 268)
BENCH = (135, 214)  # the floor under the seat of the bench
JALU = (252, 236)
LAMP = (200, 184)


class Vehicle:
    """A baked vehicle clip: frames f_*.png and meta.json. The anchor is the middle of the vehicle on the ground."""

    def __init__(self, root, name):
        d = root / "props" / name
        self.meta = json.loads((d / "meta.json").read_text())
        self.frames = [np.asarray(Image.open(p).convert("RGBA")) for p in sorted(d.glob("f_*.png"))]
        self.anchor = self.meta["anchor"]
        self.ppu = self.meta["ppu"]

    def group(self, name):
        return self.meta["groups"][name]

    def draw(self, f, i, x, y, occ, grade, bayer, reveal=1.0):
        fr = self.frames[i]
        G = f.shape[0]
        s = fr.shape[0]
        x0, y0 = int(round(x - self.anchor[0])), int(round(y - self.anchor[1]))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + s, G), min(y0 + s, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = fr[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        mask = part[..., 3] > 128
        if reveal < 1:
            mask &= bayer[ay0:ay1, ax0:ax1] < reveal
        mask &= ~occ.blocks(y)[ay0:ay1, ax0:ax1]
        rgb = part[..., :3].astype(np.float32) * np.array(grade, np.float32)
        f[ay0:ay1, ax0:ax1][mask] = np.clip(rgb[mask], 0, 255).astype(np.uint8)


def make(ctx):
    G, brief, root = ctx["grid"], ctx["brief"], ctx["root"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)

    plates = {}
    for s, p in PLATE.items():
        im = np.asarray(Image.open(root / f"plates/{p}-360.png").convert("RGB")).astype(np.float32)
        if s in PLATE_TINT:
            # Tint the island only. The paper stays paper.
            isle = (im != paper).any(-1)
            im[isle] = im[isle] * np.array(PLATE_TINT[s], np.float32)
        plates[s] = np.clip(im, 0, 255).astype(np.uint8)
    occ = {s: Occlusion(root, p) for s, p in PLATE.items()}
    ground = {s: (np.asarray(Image.open(root / f"plates/{p}-360.png").convert("RGB")) != paper).any(-1) for s, p in PLATE.items()}

    V = {n: Vehicle(root, n) for n in ["full_10_47", "alone_10_47", "alone_10_227", "alone_11_60", "empty_10_47",
                                      "colt_10_47", "colt_10_227", "colt_11_123", "colt_11_303", "jalu_18_250"]}
    walk = Sprite(root, "k_walk_dr", hero="kromo")
    sit = Sprite(root, "k_sit", hero="kromo")

    def edge_fade(x, lo, hi, d=16):
        return min(ease((x - lo) / d), ease((hi - x) / d))

    def trot(f, s, v, x, y, t, moving=True, reveal=1.0):
        veh = V[v]
        a, b = veh.group("walk")
        i = a + int(t * LEGS) % (b - a) if moving else veh.group("stand")[0]
        r = 0.42 * 5.6 * veh.ppu
        contact_shadow(f, x, y, r, r * 0.3, 0.6 * reveal, bayer, ground[s], offset=3, occ=occ[s])
        veh.draw(f, i, x, y, occ[s], GRADE[s], bayer, reveal)

    def colt(f, s, v, x, y, i, reveal=1.0):
        veh = V[v]
        r = 0.42 * 4.8 * veh.ppu
        contact_shadow(f, x, y, r, r * 0.32, 0.6 * reveal, bayer, ground[s], offset=3, occ=occ[s])
        veh.draw(f, i, x, y, occ[s], GRADE[s], bayer, reveal)

    def road_run(t, x0, x1, speed):
        """The x on the road after t seconds of a run from x0 toward x1. None before the start or after the end."""
        if t < 0:
            return None
        x = x0 + np.sign(x1 - x0) * t * speed / STEP
        if (x1 - x) * np.sign(x1 - x0) < 0:
            return None
        return float(x)

    def colt_pass(items, s, T, t0, out, lane_out, lane_back, ppu, speed=70.0):
        x = road_run(T - t0, ROAD_X[0], ROAD_X[1], speed) if out else road_run(T - t0, ROAD_X[1], ROAD_X[0], speed)
        if x is None:
            return
        v = f"colt_{ppu}_47" if out else f"colt_{ppu}_227"
        a, b = V[v].group("drive")
        i = a + int((T - t0) * 12) % (b - a)
        y = C(x, lane_out if out else lane_back)
        items.append((y, lambda f, x=x, y=y, v=v, i=i: colt(f, s, v, x, y, i, edge_fade(x, *ROAD_X))))

    def d83(T):
        f = plates["d83"].copy()
        items = []
        # Pass 1: the full cart goes to market. It stops at the stall, then goes on.
        t_stop = (STALL_X - ROAD_X[0]) * STEP / TROT
        t0 = 0.7
        if t0 <= T:
            if T - t0 < t_stop:
                x, moving = road_run(T - t0, ROAD_X[0], STALL_X, TROT), True
            elif T < 21.7:
                x, moving = STALL_X, False
            else:
                x, moving = road_run(T - 21.7, STALL_X, ROAD_X[1], TROT), True
            if x is not None:
                y = C(x, OUT)
                items.append((y, lambda f, x=x, y=y, m=moving: trot(f, "d83", "full_10_47", x, y, T, m, edge_fade(x, *ROAD_X))))
        # Pass 2: Kromo comes back alone.
        x = road_run(T - 27.8, ROAD_X[1], ROAD_X[0], TROT)
        if x is not None:
            y = C(x, BACK)
            items.append((y, lambda f, x=x, y=y: trot(f, "d83", "alone_10_227", x, y, T, True, edge_fade(x, *ROAD_X))))
        for _, fn in sorted(items, key=lambda a: a[0]):
            fn(f)
        return f

    def d91(T):
        f = plates["d91"].copy()
        items = []
        x = road_run(T - 47.0, ROAD_X[0], ROAD_X[1], TROT)
        if x is not None:
            y = C(x, OUT)
            items.append((y, lambda f, x=x, y=y: trot(f, "d91", "alone_10_47", x, y, T, True, edge_fade(x, *ROAD_X))))
        for t0, out in [(47.6, False), (49.6, True), (53.2, False), (60.4, False), (61.8, True)]:
            colt_pass(items, "d91", T, t0, out, COLT_OUT, COLT_BACK, 10)
        # One minibus stops at the stall for the market women, then drives on.
        v = V["colt_10_47"]
        t_in = (STALL_X + 12 - ROAD_X[0]) * STEP / 70.0
        t0 = 55.6 - t_in
        if t0 <= T < 64.6:
            if T < 55.6:
                x, i = road_run(T - t0, ROAD_X[0], ROAD_X[1], 70.0), v.group("drive")[0] + int((T - t0) * 12) % 8
            elif T < 56.2:
                x, i = STALL_X + 12, v.group("brake")[0] + min(int((T - 55.6) * 10), 5)
            elif T < 59.0:
                x, i = STALL_X + 12, v.group("idle")[0] + int(T * 12) % 4
            else:
                x = road_run(T - 59.0, STALL_X + 12, ROAD_X[1], min(70.0, 10 + (T - 59.0) * 40))
                i = v.group("drive")[0] + int(T * 12) % 8
            if x is not None:
                y = C(x, COLT_OUT)
                items.append((y, lambda f, x=x, y=y, i=i: colt(f, "d91", "colt_10_47", x, y, i, edge_fade(x, *ROAD_X))))
        for _, fn in sorted(items, key=lambda a: a[0]):
            fn(f)
        return f

    def pasar(T):
        f = plates["pasar"].copy()
        items = [(PARK[1], lambda f: trot(f, "pasar", "alone_11_60", PARK[0], PARK[1], T, False))]
        # The minibuses come and go on the asphalt. Nobody comes to the cart.
        lo, hi = 118, 346
        for t0, up in [(64.9, True), (67.4, False), (70.6, True), (73.2, True), (75.4, False)]:
            sp = 62.0
            dist = (T - t0) * sp / 1.05
            if not 0 <= dist <= hi - lo:
                continue
            x = lo + dist if up else hi - dist
            v = "colt_11_123" if up else "colt_11_303"
            y = A(x, -4 if up else 5)
            i = int((T - t0) * 12) % 8
            items.append((y, lambda f, x=x, y=y, v=v, i=i: colt(f, "pasar", v, x, y, i, edge_fade(x, lo, hi))))
        for _, fn in sorted(items, key=lambda a: a[0]):
            fn(f)
        return f

    def dusk(T):
        f = plates["dusk"].copy()
        items = []
        speed = walk.speed()
        # They come out from behind the big tree, pass the stall and leave the island. The busy road stays.
        x = road_run(T - 77.5, 165, ROAD_X[1], speed)
        if x is not None:
            y = C(x, OUT)
            fade = min(ease((T - 77.5) / 1.0), edge_fade(x, *ROAD_X))
            t = T - 77.5
            items.append((y, lambda f, x=x, y=y, t=t: trot(f, "dusk", "empty_10_47", x, y, t * speed / TROT, True, fade)))
            # Kromo walks beside the head of Jalu, on the near side.
            kx, ky = x + 18 * 1 / STEP - 3, C(x + 18 / STEP, OUT) + 7
            items.append((ky, lambda f, kx=kx, ky=ky, t=t: (
                contact_shadow(f, kx, ky, 3, 1, 0.7 * fade, bayer, ground["dusk"], offset=2, occ=occ["dusk"]),
                walk.draw(f, walk.index(t), kx, ky, occ=occ["dusk"], grade=GRADE["dusk"], reveal=fade, bayer=bayer))))
        for t0 in (80.6, 86.2, 89.4, 91.0, 92.8):
            colt_pass(items, "dusk", T, t0, False, COLT_OUT, COLT_BACK, 10)
        for _, fn in sorted(items, key=lambda a: a[0]):
            fn(f)
        return f

    def kandhang(T):
        f = plates["kandhang"].copy()
        # The oil lamp flickers.
        glow = (np.hypot(*(np.mgrid[0:G, 0:G] - np.array(LAMP)[::-1, None, None])) < 34) & ground["kandhang"]
        k = 0.92 + 0.08 * np.sin(T * 9.0) * np.sin(T * 3.7 + 1.0)
        f[glow] = np.clip(f[glow] * k, 0, 255).astype(np.uint8)
        # Jalu stands in the stable. He shifts his feet twice.
        jv = V["jalu_18_250"]
        moving = any(a <= T < a + 1.0 for a in (101.2, 108.6))
        i = jv.group("walk")[0] + int(T * LEGS) % 8 if moving else jv.group("stand")[0]
        jv.draw(f, i, JALU[0], JALU[1], occ["kandhang"], GRADE["kandhang"], bayer)
        contact_shadow(f, BENCH[0], BENCH[1], 6, 2, 0.6, bayer, ground["kandhang"], offset=2, occ=occ["kandhang"])
        sit.draw(f, sit.index(T - 94.46), BENCH[0], BENCH[1], occ=occ["kandhang"], grade=GRADE["kandhang"], bayer=bayer,
                 light=(LAMP[0], LAMP[1], 60, (0.95, 0.8, 0.6)))
        return f

    SCENE = {"d83": d83, "d91": d91, "pasar": pasar, "dusk": dusk, "kandhang": kandhang}

    def draw(i, t, T):
        k = max(n for n, (s, _) in enumerate(SCENES) if T >= s)
        f = SCENE[SCENES[k][1]](T)
        # A Bayer dissolve joins two scenes. It runs from MIX before the cut to MIX after it.
        for j in (k, k + 1):
            if 0 < j < len(SCENES) and abs(T - SCENES[j][0]) < MIX:
                u = (T - SCENES[j][0] + MIX) / (2 * MIX)
                other = SCENE[SCENES[j - 1 if j == k else j][1]](T)
                m = bayer >= u if j == k else bayer < u
                f[m] = other[m]
        a = min(ease((T - 1.0) / 1.2), ease((9.5 - T) / 1.2))
        if a > 0:
            f[title & (bayer < a)] = INK
        caps.draw(f, T)
        if T < 0.6:
            f[bayer > T / 0.6] = paper
        left = ctx["end"] - T
        if left < 1.2:
            f[bayer > left / 1.2] = paper
        return f

    return draw
