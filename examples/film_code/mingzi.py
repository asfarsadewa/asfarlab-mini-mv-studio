# 名字: seven builders pour a tower in Shenzhen, 2006 to 2009. They press their names into the roof and ride home standing.
import numpy as np
from PIL import Image
from pixkit import INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, ease, path_length, title_mask
from studio_paths import font_path

# Scene starts. Each scene runs to the next start.
SCENES = [(0.0, "gongdi_2006"), (26.1, "gongdi_2008"), (50.3, "gongdi_2009"), (59.5, "louding"), (79.4, "huoche"), (94.6, "dawn")]
MIX = 0.35
B = [f"b{n}" for n in range(1, 8)]

# One grade for plate light, used on the sprites of that plate.
GRADE = {"gongdi_2006": (1.0, 0.96, 0.9), "gongdi_2008": (0.9, 0.9, 0.93), "gongdi_2009": (0.55, 0.58, 0.78),
         "louding": (0.62, 0.66, 0.84), "huoche": (0.82, 0.74, 0.6)}

# 2006: the builders carry along the yard. They start behind the fence and end behind the booth.
CARRY = [(168, 288), (226, 264), (282, 254)]
CARRY_AT = [(B[0], 1.5), (B[1], 4.5), (B[2], 7.5), (B[3], 10.5), (B[0], 13.5), (B[1], 16.5), (B[2], 19.5)]
WATCH_06 = [(B[5], 234, 270, "idle", 0.0), (B[6], 250, 252, "idle", 0.7)]

# 2008: four walk back from behind the booth and join three who stand. All face the camera on the chorus.
ROW_08 = [(178, 278), (190, 273), (202, 269), (214, 266), (226, 262), (236, 257), (246, 254)]
BACK_08 = [(284, 256), (240, 259)]
WALK_08 = {0: 26.4, 1: 27.2, 2: 28.0, 3: 28.8}

# 2009: they stand outside the shut gate. The guard stands in front of the booth.
ROW_09 = [(172, 307), (184, 305), (196, 302), (208, 300), (220, 297), (232, 295), (244, 292)]
GUARD = (268, 290)

# The roof: each builder leaves the stair door and kneels at the edge of the wet square.
DOOR = (140, 197)
KNEEL = [(117, 234), (196, 210), (133, 226), (216, 218), (149, 218), (236, 226), (165, 209)]
# The mark of each name lies in the square, in front of the hands.
MARK = [(124, 243), (191, 221), (140, 235), (210, 229), (156, 227), (229, 236), (170, 219)]

# The train: they stand in the aisle, close together.
AISLE = [(110 + 28 * n, 281 - 0.26 * 28 * n) for n in range(7)]

FOOT = {}


def clearance(plate, pts):
    """Stop the render if a path or a spot lies inside the footprint of a solid object."""
    for x, y in pts:
        for cx, cy, rx, ry in FOOT.get(plate, []):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1:
                raise SystemExit(f"{plate}: the point {x:.0f},{y:.0f} lies inside a footprint at {cx},{cy}")


def make(ctx):
    G, brief, root = ctx["grid"], ctx["brief"], ctx["root"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    caps = Captions(brief["lines"], paper, top_font=(font_path("msyh.ttc"), 14))
    title = title_mask(brief, G)
    import json
    for plate, objs in json.loads((root / "occluders.json").read_text()).items():
        FOOT[plate] = [o["footprint"] for o in objs if "footprint" in o]

    def load(name):
        return np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()

    plates = {n: load(n) for n in GRADE}
    occ = {n: Occlusion(root, n) for n in GRADE}
    # The plate paper is a little lighter than the brief paper. Read it from the corner of each plate.
    ground = {n: (p != p[0, 0]).any(-1) for n, p in plates.items()}

    spr = {}

    def S(hero, clip):
        key = f"{hero}_{clip}"
        if key not in spr:
            spr[key] = Sprite(root, key, hero=hero)
        return spr[key]

    guard = Sprite(root, "guard_idle", hero="guard")

    # Check every path and spot before the first frame.
    clearance("gongdi_2006", [along(CARRY, u / 40) for u in range(41)] + [(x, y) for _, x, y, _, _ in WATCH_06])
    for n, t0 in WALK_08.items():
        clearance("gongdi_2008", [along(BACK_08 + [ROW_08[n]], u / 30) for u in range(31)])
    clearance("gongdi_2008", ROW_08)
    clearance("louding", [along([DOOR, k], u / 20) for k in KNEEL for u in range(21)])

    # The marks of the names: a few short dark strokes each, fixed by a seed.
    rng = np.random.default_rng(7)
    strokes = []
    for mx, my in MARK:
        s = []
        for _ in range(5):
            x, y = mx + int(rng.integers(-3, 3)), my + int(rng.integers(-2, 2))
            dx, dy = [(1, 0), (0, 1), (1, 1), (1, -1)][int(rng.integers(0, 4))]
            n = int(rng.integers(2, 4))
            s += [(x + dx * k, y + dy * k) for k in range(n)]
        strokes.append(s)

    # Birds cross the sky of the site scenes.
    birds = [(rng.uniform(0, 26), rng.uniform(40, 110), rng.uniform(14, 22)) for _ in range(5)]

    def person(f, plate, sp, i, x, y, reveal=1.0, shadow=True):
        g = GRADE.get(plate)
        if shadow:
            r = 3 if plate.startswith("gongdi") else 5 if plate == "louding" else 9
            contact_shadow(f, x, y, r, max(r // 2, 1), 0.7, bayer, ground[plate], offset=2, occ=occ[plate])
        sp.draw(f, i, x, y, occ=occ[plate], grade=g, reveal=reveal, bayer=bayer)

    def draw_birds(f, T, t0):
        for k, (start, h, speed) in enumerate(birds):
            x = -10 + (T - t0 - start * 0.6) * speed
            if not 0 <= x < G - 3:
                continue
            y = int(h + 3 * np.sin(T * 1.3 + k))
            up = int(T * 6 + k) % 2
            f[y, int(x) + 1] = INK
            f[y - up, int(x)] = INK
            f[y - up, int(x) + 2] = INK

    def site_06(T):
        f = plates["gongdi_2006"].copy()
        draw_birds(f, T, 0)
        items = []
        speed = S(B[0], "carry_ur").speed()
        L = path_length(CARRY)
        for hero, t0 in CARRY_AT:
            u = (T - t0) * speed / L
            if 0 <= u <= 1:
                x, y = along(CARRY, u)
                rev = min(ease(u * L / 8), ease((1 - u) * L / 10))
                items.append((y, hero, "carry_ur", T - t0, x, rev))
        for hero, x, y, clip, off in WATCH_06:
            clip = "sad" if T > 18.6 else clip
            items.append((y, hero, clip, T + off, x, 1.0))
        for y, hero, clip, t, x, rev in sorted(items, key=lambda a: a[0]):
            sp = S(hero, clip)
            person(f, "gongdi_2006", sp, sp.index(t), x, y, rev, shadow=rev > 0.9)
        return f

    def site_08(T):
        f = plates["gongdi_2008"].copy()
        draw_birds(f, T, 26.1)
        items = []
        walk = S(B[0], "walk_dl")
        for n in range(7):
            hero = B[n]
            if n in WALK_08:
                path = BACK_08 + [ROW_08[n]]
                L = path_length(path)
                u = (T - WALK_08[n]) * walk.speed() / L
                if u < 1:
                    if u < 0:
                        continue
                    x, y = along(path, u)
                    items.append((y, hero, "walk_dl", T - WALK_08[n], x, ease(u * L / 6)))
                    continue
            x, y = ROW_08[n]
            clip = "sad" if T > 42.1 + 0.3 * n else "idle"
            items.append((y, hero, clip, T + 0.4 * n, x, 1.0))
        for y, hero, clip, t, x, rev in sorted(items, key=lambda a: a[0]):
            sp = S(hero, clip)
            person(f, "gongdi_2008", sp, sp.index(t), x, y, rev, shadow=rev > 0.9)
        return f

    def site_09(T):
        f = plates["gongdi_2009"].copy()
        # A few lit windows go dark and come back, as people move inside.
        lit = (f[..., 0].astype(int) > 200) & (f[..., 2].astype(int) < 150)
        win = lit & ground["gongdi_2009"] & (np.arange(G)[:, None] < 190)
        rows = np.arange(G)[:, None] // 6 + np.arange(G)[None, :] // 9
        off = win & (((rows * 7 + int(T * 1.5)) % 23) == 0)
        f[off] = (f[off] * 0.55).astype(np.uint8)
        items = [(GUARD[1], guard, GUARD[0], T)]
        for n in range(7):
            clip = "sad" if T > 56.1 + 0.2 * n else "idle"
            items.append((ROW_09[n][1], S(B[n], clip), ROW_09[n][0], T + 0.5 * n))
        for y, sp, x, t in sorted(items, key=lambda a: a[0]):
            person(f, "gongdi_2009", sp, sp.index(t), x, y)
        return f

    def kneel_index(sp, t):
        # Play the kneel once. Then rock in the last frames, so the body never freezes.
        i = int(max(t, 0) * sp.fps)
        if i < sp.n:
            return i
        span = min(12, sp.n - 1)
        k = (i - sp.n) % (2 * span)
        return sp.n - 1 - (k if k < span else 2 * span - k)

    def marks(f, T, t_of):
        for n, s in enumerate(strokes):
            a = ease((T - t_of(n)) / 2.5)
            if a <= 0:
                continue
            for x, y in s:
                if bayer[y, x] < a:
                    f[y, x] = (f[y, x] * 0.45).astype(np.uint8)

    def roof_walk(n):
        return "walk_r" if KNEEL[n][0] > DOOR[0] + 20 else "walk_dl14"

    def kneel_at(n):
        return 59.8 + 0.75 * n + path_length([DOOR, KNEEL[n]]) / S(B[n], roof_walk(n)).speed()

    def roof(T):
        f = plates["louding"].copy()
        marks(f, T, lambda n: kneel_at(n) + 1.5)
        items = []
        for n in range(7):
            hero, t0 = B[n], 59.8 + 0.75 * n
            if T < t0:
                continue
            k = KNEEL[n]
            clip = roof_walk(n)
            L = path_length([DOOR, k])
            u = (T - t0) * S(hero, clip).speed() / L
            if u < 1:
                x, y = along([DOOR, k], u)
                items.append((y, S(hero, clip), S(hero, clip).index(T - t0), x, ease((T - t0) / 0.5)))
            else:
                sp = S(hero, "kneel")
                items.append((k[1], sp, kneel_index(sp, T - kneel_at(n)), k[0], 1.0))
        for y, sp, i, x, rev in sorted(items, key=lambda a: a[0]):
            person(f, "louding", sp, i, x, y, rev, shadow=rev > 0.9)
        return f

    def train(T):
        f = plates["huoche"].copy()
        # Lights of the night pass the windows, from front to back.
        dark = (f[..., 2] > f[..., 0] + 10) & (f.sum(-1) < 200) & (np.arange(G)[:, None] < 260)
        xx = np.arange(G)[None, :] + np.zeros((G, 1))
        for k in range(3):
            band = (T * 90 + k * 140) % 520 - 80
            lit = dark & (np.abs(xx - band) < 6)
            f[lit] = np.clip(f[lit].astype(np.int32) + (60, 50, 20), 0, 255).astype(np.uint8)
        items = []
        for n in range(7):
            x, y = AISLE[n]
            clip = "sad34" if T > 85.8 + 0.25 * n else "stand"
            items.append((y, S(B[n], clip), x, T + 0.6 * n))
        for y, sp, x, t in sorted(items, key=lambda a: a[0]):
            person(f, "huoche", sp, sp.index(t), x, y)
        return f

    def dawn(T):
        f = plates["louding"].copy().astype(np.float32)
        u = ease((T - 94.6) / 16)
        # The light warms as the sun comes up.
        isle = ground["louding"]
        f[isle] = f[isle] * (1 + 0.18 * u * np.array([1.0, 0.75, 0.35], np.float32))
        f = np.clip(f, 0, 255).astype(np.uint8)
        marks(f, T, lambda n: 0)
        return f

    SCENE = {"gongdi_2006": site_06, "gongdi_2008": site_08, "gongdi_2009": site_09, "louding": roof, "huoche": train, "dawn": dawn}

    def scene_at(T):
        k = max(n for n, (s, _) in enumerate(SCENES) if T >= s)
        return k

    def draw(i, t, T):
        k = scene_at(T)
        f = SCENE[SCENES[k][1]](T)
        # A Bayer dissolve joins two scenes. It runs from MIX before the cut to MIX after it.
        for j in (k, k + 1):
            if 0 < j < len(SCENES) and abs(T - SCENES[j][0]) < MIX:
                u = (T - SCENES[j][0] + MIX) / (2 * MIX)
                other = SCENE[SCENES[j - 1 if j == k else j][1]](T)
                m = bayer >= u if j == k else bayer < u
                f[m] = other[m]
        # The title opens the film.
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
