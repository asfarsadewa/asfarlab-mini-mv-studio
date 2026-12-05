# Dalan Pos, Version A: the north coast near Batang, 1809 and 2009. Darmo marries Rasmi in a fishing village.
# The regent's men take him and four friends to cut the new post road through the Alas Roban forest. He promises to be
# home for Riyoyo. He never comes home. Two hundred years later five young men from the same village sit in the Lebaran
# jam on the same road, now the Pantura highway. Bayu leaves flowers under the old tamarind. In the dusk the five men
# with hoes work the road again for one beat, then only the traffic.
import json
import numpy as np
from PIL import Image
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, title_mask
from studio_paths import font_path

# Stage spots in plate pixels, read from plate_grid.py over each plate.
# desa: the door stands at x 140..160, y 200..222, with a step to y 232. The yard spans x 120..320, y 225..280.
# A sandy path climbs from (265, 255) up to the right rim at (322, 232). The palms stand behind the path.
RASMI = (152, 233)
DARMO = (178, 240)
DARMO_PATH = [(178, 240), (210, 246), (240, 247)]
FRIENDS = [(262, 256), (279, 249), (296, 243), (311, 237)]
EXIT = (326, 231)
# alas: the road runs across the island, x 30..235, y 218..245. The tamarind trunk stands at x 245..275, base 250.
HOE_ROW = [(60, 232), (88, 233), (116, 232), (144, 233), (172, 232)]     # Darmo is the fourth.
DARMO_HOE = HOE_ROW[3]
DARMO_LEAVE = (180, 238)   # At dusk he has left the row.
DARMO_REST = (222, 246)
# pantura: the same road, now asphalt, kerbs at y 218 and 240. The back lane runs at y 228, the front lane at y 238.
# The tamarind trunk crosses the road at x 225..275. A guard rail runs along the front edge up to the trunk.
TRUCK = (95, 228)
VAN = (185, 228)
BIKES = [(44, 240), (72, 240), (100, 240), (128, 240), (156, 240)]
RIDERS = [("r1", (58, 233)), ("r2", (86, 233)), ("r3", (114, 233)), ("r4", (142, 233))]
BAYU_0 = (170, 233)
BAYU_PATH = [(170, 233), (200, 236), (221, 239)]
ROOTS = (221, 239)     # The roots cross the kerb here. The rail in front hides his shins.
GHOSTS = [("f1", (140, 232)), ("f2", (160, 233)), ("f3", (180, 232)), ("darmo", (200, 233)), ("f4", (216, 231))]

MID_DOOR = (115, 192, 229, 250, 3)
MID_ROW = (40, 196, 200, 250, 2)
MID_ROOT = (166, 196, 278, 254, 3)

DESA = (1.03, 1.00, 0.94)
GRIEF = (0.88, 0.86, 0.94)
ALAS = (1.00, 0.98, 0.92)
ALAS_DUSK = (1.04, 0.84, 0.74)
JAM = (1.04, 0.96, 0.86)
JAM_DUSK = (0.98, 0.80, 0.74)
NIGHT = (0.62, 0.66, 0.86)
GHOST = (0.80, 0.86, 1.05)


def ease(u):
    u = float(np.clip(u, 0, 1))
    return u * u * (3 - 2 * u)


def along(path, u):
    seg = [np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]
    d = u * sum(seg)
    for (a, b), n in zip(zip(path, path[1:]), seg):
        if d <= n:
            k = d / n if n else 0
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        d -= n
    return path[-1]


def make(ctx):
    G, brief, root, END = ctx["grid"], ctx["brief"], ctx["root"], ctx["end"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    caps = Captions(brief["lines"], paper, top_font=(font_path("msgothic.ttc"), 15),
                    low_font=(font_path("msgothic.ttc"), 12), mid_font=(font_path("msyh.ttc"), 13))
    L = [line["from"] for line in brief["lines"]]
    HIT = brief["hit"]
    rng = np.random.default_rng(11)

    # --- Plates ---
    def plate(name, grade):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        d = np.clip(d.astype(np.float32) * np.array(grade, np.float32), 0, 255).astype(np.uint8)
        d[is_paper] = paper
        return {"img": d, "paper": is_paper, "occ": Occlusion(root, name), "grade": grade}

    P = {"desa": plate("desa", DESA), "grief": plate("desa", GRIEF), "alas": plate("alas", ALAS),
         "alas_dusk": plate("alas", ALAS_DUSK), "jam": plate("pantura", JAM), "jam_dusk": plate("pantura", JAM_DUSK),
         "night": plate("pantura", NIGHT)}

    # --- People ---
    sprites = {}

    def S(folder, clip):
        if (folder, clip) not in sprites:
            sprites[(folder, clip)] = Sprite(root, clip, folder)
        return sprites[(folder, clip)]

    def hold(folder, clip, spot, T, t0, rev=1.0, grade=None):
        s = S(folder, clip)
        # t0 can lie ahead of T, as a phase offset. The clip loops, so the frame still runs from the clock.
        return (s, s.index((T - t0) % (s.n / s.fps), "loop"), spot[0], spot[1], rev, grade)

    def walk_time(folder, clip, path):
        s = S(folder, clip)
        p0, p1 = s.path(0), s.path(s.n - 1)
        stride = np.hypot(p1[0] - p0[0], p1[1] - p0[1])
        total = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))
        return total / stride * (s.n - 1) / s.fps

    def walk(folder, clip, path, T, t0, rev=1.0):
        """Walks the path at the speed of the clip. The frame runs from the clock, so a walker never holds a frame."""
        s = S(folder, clip)
        u = float(np.clip((T - t0) / walk_time(folder, clip, path), 0, 1))
        x, y = along(path, u)
        return (s, int(max(T - t0, 0) * s.fps) % s.n, x, y, rev, None)

    def walk_out(folder, clip, path, T, t0):
        """Walks to the plate edge. The walker dissolves before the rim, so no dot lands on the paper."""
        x = along(path, float(np.clip((T - t0) / walk_time(folder, clip, path), 0, 1)))[0]
        return walk(folder, clip, path, T, t0, rev=float(np.clip((EXIT[0] - 10 - x) / 20, 0, 1)))

    def draw_people(f, people, pl, shadow=True):
        for s, i, x, y, rev, grade in sorted(people, key=lambda p: p[3]):
            if rev <= 0:
                continue
            if shadow and rev >= 1:
                contact_shadow(f, x, y, 4, 2, 0.8, bayer, ~pl["paper"], 2, occ=pl["occ"])
            s.draw(f, i, x, y, occ=pl["occ"], bayer=bayer, reveal=rev, grade=grade or pl["grade"])

    # --- Props ---
    def load(name, w):
        im = Image.open(root / f"props/{name}.png").convert("RGBA")
        a = np.asarray(im.resize((w, round(im.height * w / im.width)), Image.NEAREST)).copy()
        a[..., 3] = (a[..., 3] > 128) * 255
        return a

    INSERT = {n: load(n, 300) for n in ("lawang", "kembang")}
    # One person stands 22 pixels tall, about 13 pixels to the metre.
    VEH = {"motor": load("motor", 25), "truk": load("truk", 78), "mobil": load("mobil", 62)}

    def graded(a, grade):
        out = a.copy()
        out[..., :3] = np.clip(a[..., :3] * np.array(grade, np.float32), 0, 255).astype(np.uint8)
        return out

    def stamp(f, a, x, base, block=None):
        """Draws a prop with its bottom middle at x, base. A nearer occluder hides it."""
        h, w = a.shape[:2]
        x0, y0 = int(round(x - w / 2)), int(round(base - h))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + w, G), min(y0 + h, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = a[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        m = part[..., 3] > 0
        if block is not None:
            m &= ~block[ay0:ay1, ax0:ax1]
        f[ay0:ay1, ax0:ax1][m] = part[..., :3][m]

    def insert(name, T, t0):
        out = np.empty((G, G, 3), np.uint8)
        out[:] = paper
        a = INSERT[name]
        h, w = a.shape[:2]
        x0, y0 = (G - w) // 2, 140 - h // 2 + int(round(2 * np.sin(T * 0.7)))
        solid = (a[..., 3] > 0) & (bayer[y0:y0 + h, x0:x0 + w] < (T - t0) / 1.0)
        out[y0:y0 + h, x0:x0 + w][solid] = a[..., :3][solid]
        return out

    # --- Life on the plates ---
    d = P["desa"]["img"].astype(int)
    sea = (d[..., 2] > d[..., 0] + 10) & (np.arange(G)[:, None] < 215)
    sy, sx = np.nonzero(sea)
    pick = rng.choice(len(sy), min(30, len(sy)), replace=False)
    GLINT = [(int(sx[k]), int(sy[k]), rng.uniform(0, 1)) for k in pick]

    def glints(f, T):
        for x, y, ph in GLINT:
            if (T * 0.8 + ph) % 1.0 < 0.2:
                f[y, x:x + 2] = (238, 238, 228)

    LEAVES = [(rng.uniform(220, 340), rng.uniform(170, 210), rng.uniform(0, 1)) for _ in range(10)]

    def leaves(f, T, pl, colour):
        for x, y, ph in LEAVES:
            age = (T * 0.15 + ph) % 1.0
            px, py = int(x - age * 40 + 4 * np.sin(T * 2.2 + ph * 7)), int(y + age * 80)
            if 0 <= px < G and 0 <= py < G and not pl["paper"][py, px]:
                f[py, px] = colour

    # --- Scenes ---
    def desa(T):
        """1809. Darmo stands with Rasmi at her door. His four friends wait on the path."""
        pl = P["desa"]
        f = pl["img"].copy()
        glints(f, T)
        people = []
        if T < L[1]:
            people.append(hold("darmo", "d_back", DARMO, T, 0.0))
        else:
            end = L[1] + walk_time("darmo", "d_walk", DARMO_PATH)
            people.append(walk("darmo", "d_walk", DARMO_PATH, T, L[1]) if T < end else hold("darmo", "d_back", DARMO_PATH[-1], T, end))
        people.append(hold("rasmi", "r_face", RASMI, T, 0.0))
        people += [hold(f"f{k + 1}", "x_idle", spot, T, 0.3 * k) for k, spot in enumerate(FRIENDS)]
        draw_people(f, people, pl)
        return f

    def leave(T):
        """They wave to each other. Then the five men walk out along the path."""
        pl = P["desa"]
        f = pl["img"].copy()
        glints(f, T)
        go = L[3] + 2.0
        people = [hold("rasmi", "r_wave", RASMI, T, L[3])]
        if T < go:
            people.append(hold("darmo", "d_wave", DARMO_PATH[-1], T, L[3]))
            people += [hold(f"f{k + 1}", "x_idle", spot, T, 0.3 * k) for k, spot in enumerate(FRIENDS)]
        else:
            people.append(walk_out("darmo", "d_out", [DARMO_PATH[-1], (290, 243), EXIT], T, go))
            for k, spot in enumerate(FRIENDS):
                t0 = go + 0.15 * k
                who = f"f{k + 1}"
                people.append(walk_out(who, "x_out", [spot, EXIT], T, t0) if T >= t0 else hold(who, "x_idle", spot, T, 0.3 * k))
        draw_people(f, people, pl)
        return f

    def wait(T, key, clip, t0):
        """Rasmi alone at the door."""
        pl = P[key]
        f = pl["img"].copy()
        glints(f, T)
        draw_people(f, [hold("rasmi", clip, RASMI, T, t0)], pl)
        return f

    def road(T, key="alas", fall=False):
        """Alas Roban. The five men hoe the new road. At dusk Darmo kneels under the tamarind and fades."""
        pl = P[key]
        f = pl["img"].copy()
        leaves(f, T, pl, (96, 120, 52))
        people = []
        for k, ((who, clip), spot) in enumerate(zip([("f1", "x_hoe"), ("f2", "x_hoe"), ("f3", "x_hoe"), ("darmo", "d_hoe"), ("f4", "x_hoe")], HOE_ROW)):
            if who == "darmo" and fall:
                continue
            people.append(hold(who, clip, spot, T, 0.37 * k))
        if fall:
            t0 = L[9]
            path = [DARMO_LEAVE, DARMO_REST]
            end = t0 + walk_time("darmo", "d_walk", path)
            if T < end:
                people.append(walk("darmo", "d_walk", path, T, t0))
            else:
                people.append(hold("darmo", "d_kneel", DARMO_REST, T, end, rev=1 - ease((T - (end + 0.8)) / 1.8)))
        draw_people(f, people, pl)
        return f

    def jam(T, key, bayu, ghosts=False):
        """2009. The Lebaran jam on Pantura. The vehicles creep. The riders wait by their motorbikes."""
        pl = P[key]
        f = pl["img"].copy()
        occ = pl["occ"]
        # The jam moves a little from the final chorus. The van drives in behind the tamarind.
        creep = max(T - L[16], 0) * 2.0
        block = pl["paper"]
        for name, (x, y) in (("truk", TRUCK), ("mobil", VAN)):
            stamp(f, graded(VEH[name], pl["grade"]), x + creep, y, block=occ.blocks(y) | block)
        people = []
        if ghosts:
            # The five men of 1809 hoe the road again for one beat, in the dusk.
            g = 0.75 * min(ease((T - 77.1) / 1.4), 1 - ease((T - 83.0) / 2.0))
            if g > 0:
                for k, (who, spot) in enumerate(GHOSTS):
                    people.append(hold(who, "d_hoe" if who == "darmo" else "x_hoe", spot, T, 0.37 * k, rev=g, grade=GHOST))
        people += [hold(r, "x_idle", spot, T, 0.4 * k) for k, (r, spot) in enumerate(RIDERS)]
        people.append(bayu)
        # The motorbikes stand in the front lane. They hide the feet of the people behind them.
        draw_people(f, [p for p in people if p[3] < BIKES[0][1]], pl)
        for x, y in BIKES:
            stamp(f, graded(VEH["motor"], pl["grade"]), x, y, block=occ.blocks(y) | block)
        draw_people(f, [p for p in people if p[3] >= BIKES[0][1]], pl)
        leaves(f, T, pl, (112, 128, 56))
        return f

    def bayu_at(T):
        t0 = L[10] + 2.0
        end = t0 + walk_time("bayu", "b_walk", BAYU_PATH)
        if T < t0:
            return hold("bayu", "b_face", BAYU_0, T, L[10])
        if T < end:
            return walk("bayu", "b_walk", BAYU_PATH, T, t0)
        if T < L[16]:
            return hold("bayu", "b_kneel", ROOTS, T, end)
        if T < L[20]:
            return hold("bayu", "b_face", ROOTS, T, L[16])
        back = BAYU_PATH[::-1]
        endb = L[20] + walk_time("bayu", "b_back", back)
        return walk("bayu", "b_back", back, T, L[20]) if T < endb else hold("bayu", "b_face", BAYU_0, T, endb)

    SCENES = [
        (L[1], "door", desa),
        (L[2], "to_path", desa),
        (L[3], "lawang", lambda T: insert("lawang", T, L[2])),
        (L[4], "leave", leave),
        (L[8], "road", lambda T: road(T)),
        (L[9], "riyoyo", lambda T: wait(T, "desa", "r_face", L[8])),
        (L[10], "fall", lambda T: road(T, "alas_dusk", fall=True)),
        (L[13], "jam", lambda T: jam(T, "jam", bayu_at(T))),
        (L[14], "kembang", lambda T: insert("kembang", T, L[13])),
        (brief["lines"][15]["to"], "weep", lambda T: wait(T, "grief", "r_sad", L[14])),
        # The breakdown after the bridge belongs to the ghosts.
        (L[16], "ghosts", lambda T: jam(T, "jam_dusk", bayu_at(T), ghosts=True)),
        (L[18], "final", lambda T: jam(T, "jam_dusk", bayu_at(T))),
        (L[19], "riyoyo_2", lambda T: wait(T, "desa", "r_face", L[18])),
        (L[20], "kembang_2", lambda T: insert("kembang", T, L[19])),
        (1e9, "home", lambda T: jam(T, "night", bayu_at(T))),
    ]

    def scene_at(T):
        start = 0.0
        for end, name, fn in SCENES:
            if T < end:
                return name, fn, start
            start = end
        return SCENES[-1][1], SCENES[-1][2], start

    def mid_box(name, T):
        if name == "door" and L[0] <= T:
            return MID_DOOR
        if name == "road" and HIT <= T < L[7]:
            return MID_ROW
        if name == "jam" and L[12] <= T:
            return MID_ROOT
        return None

    def panel(f, box):
        bx0, by0, bx1, by1, k = box
        crop = f[by0:by1, bx0:bx1].repeat(k, axis=0).repeat(k, axis=1)
        h, w = crop.shape[:2]
        out = np.empty_like(f)
        out[:] = paper
        ox, oy = (G - w) // 2, max(40, (290 - h) // 2)
        out[oy - 2:oy + h + 2, ox - 2:ox + w + 2] = (58, 48, 44)
        out[oy:oy + h, ox:ox + w] = crop
        return out

    title = title_mask(brief, G)
    state = {"last": None, "scene": None, "at": 0.0}

    def draw(i, t, T):
        name, builder, start = scene_at(T)
        f = builder(T)
        box = mid_box(name, T)
        if box:
            f = panel(f, box)
        key = (start, box)
        if key != state["scene"]:
            state["scene"], state["at"] = key, T
        u = (T - state["at"]) / 0.3
        if u < 1 and state["last"] is not None:
            hide = bayer > u
            f[hide] = state["last"][hide]
        if 0.4 <= T < 3.4:
            keep = title & (bayer < min(1, (T - 0.4) / 0.3, (3.4 - T) / 0.3))
            f[keep] = INK
        caps.draw(f, T)
        if T < 0.4:
            f[bayer > T / 0.4] = paper
        left = END - T
        if left < 1.5:
            f[bayer > left / 1.5] = paper
        state["last"] = np.array(f, np.uint8)
        return f.astype(np.uint8)

    return draw
