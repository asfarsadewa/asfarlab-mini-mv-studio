# Dalan Pos, Version B: Rasmi's door. Batang, 1809 to 2009. The film stays at one village door.
# Darmo leaves with four friends to cut the post road through Alas Roban. Every Riyoyo Rasmi waits at the door,
# and she grows old there. The house changes as the years pass. The road appears only in framed panels.
# In 2009 Bayu leaves flowers at the tamarind, then rides home to the same door for Lebaran.
# For one beat young Darmo walks up the path and stands with young Rasmi at the door.
import numpy as np
from PIL import Image
from pixkit import (INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, disc, ease, path_length,
                    text_mask, title_mask)
from studio_paths import font_path

# Village spots in plate pixels, read from plate_grid.py. The layout is the same on every village plate.
# The door stands at x 140..160 with a step or terrace to y 234. The path climbs from (262, 255) to the rim at (322, 232).
DOOR = (152, 234)            # The woman at the door.
FACING = (178, 240)          # The man who faces her.
DARMO_GO = (240, 247)
FRIENDS = [(262, 256), (279, 249), (296, 243), (311, 237)]
EXIT = (326, 231)
STEP_SIT = [(146, 240), (164, 241)]     # Feet on the ground below the lip of the step. They face each other.
PATH_IN = [(318, 234), (292, 244), (264, 254), (240, 253)]     # The motorbike rides in along the path to the yard.
BIKE_PARK = (240, 253)
BAYU_IN = [(230, 251), (178, 240)]
GHOST_IN = [(292, 244), (226, 246), (178, 240)]
PASS = [(120, 262), (200, 267), (262, 260), (292, 245), (326, 231)]       # Two friends ride out along the path at night.

# The road panels show the plates of Version A.
HOE_ROW = [(60, 232), (88, 233), (116, 232), (144, 233), (172, 232)]
FALL = [(200, 242), (222, 246)]
TRUCK, VAN = (95, 228), (185, 228)
BIKES = [(44, 240), (72, 240), (100, 240), (128, 240), (156, 240)]
RIDERS = [("r1", (58, 233)), ("r2", (86, 233)), ("r3", (114, 233)), ("r4", (142, 233))]
BAYU_ROAD = [(196, 236), (221, 239)]

# Framed panels: x0, y0, x1, y1, zoom.
MID_DOOR = (115, 192, 229, 250, 3)
P_ROW = (40, 196, 200, 250, 2)
P_FALL = (170, 196, 282, 254, 3)
P_JAM = (36, 190, 196, 250, 2)
P_ROOT = (166, 196, 278, 254, 3)

G1809 = (1.03, 1.00, 0.94)
G1830 = (1.00, 0.97, 0.92)
DUSK = (1.02, 0.82, 0.72)
NIGHT = (0.56, 0.60, 0.84)
G2009 = (1.04, 0.98, 0.90)
DUSK09 = (0.98, 0.74, 0.66)
NIGHT09 = (0.60, 0.64, 0.88)
ROAD = (1.00, 0.98, 0.92)
JAM = (1.04, 0.96, 0.86)
GHOST = (0.80, 0.86, 1.05)
LAMP = (255, 214, 140)


def make(ctx):
    G, brief, root, END = ctx["grid"], ctx["brief"], ctx["root"], ctx["end"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    caps = Captions(brief["lines"], paper, top_font=(font_path("msgothic.ttc"), 15),
                    low_font=(font_path("msgothic.ttc"), 12), mid_font=(font_path("msyh.ttc"), 13))
    L = [line["from"] for line in brief["lines"]]
    rng = np.random.default_rng(23)

    # --- Plates ---
    def plate(name, grade):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        d = np.clip(d.astype(np.float32) * np.array(grade, np.float32), 0, 255).astype(np.uint8)
        d[is_paper] = paper
        return {"img": d, "paper": is_paper, "occ": Occlusion(root, name), "grade": grade}

    P = {"1809": plate("desa", G1809), "1830": plate("desa_1830", G1830), "1860": plate("desa_1860", DUSK),
         "1860n": plate("desa_1860", NIGHT), "2009": plate("desa_2009", G2009), "2009d": plate("desa_2009", DUSK09),
         "2009n": plate("desa_2009", NIGHT09), "alas": plate("alas", ROAD), "alas_d": plate("alas", DUSK),
         "jam": plate("pantura", JAM)}

    # --- People ---
    sprites = {}

    def S(folder, clip):
        if (folder, clip) not in sprites:
            sprites[(folder, clip)] = Sprite(root, clip, folder)
        return sprites[(folder, clip)]

    def hold(folder, clip, spot, T, phase=0.0, rev=1.0, grade=None):
        """A looped clip at a spot. The phase offsets the loop, so the frame always runs from the clock."""
        s = S(folder, clip)
        return (s, s.index((T - phase) % (s.n / s.fps), "loop"), spot[0], spot[1], rev, grade)

    def walk_time(folder, clip, path):
        return path_length(path) / S(folder, clip).speed()

    def walk(folder, clip, path, T, t0, rev=1.0, grade=None):
        """Walks the path at the pace of the clip. The frame runs from the clock."""
        s = S(folder, clip)
        x, y = along(path, (T - t0) / walk_time(folder, clip, path))
        return (s, int(max(T - t0, 0) * s.fps) % s.n, x, y, rev, grade)

    def walk_out(folder, clip, path, T, t0):
        """Walks to the rim. The walker dissolves before the rim, so no dot lands on the paper."""
        x = along(path, (T - t0) / walk_time(folder, clip, path))[0]
        return walk(folder, clip, path, T, t0, rev=float(np.clip((EXIT[0] - 10 - x) / 20, 0, 1)))

    def draw_people(f, people, pl):
        for s, i, x, y, rev, grade in sorted(people, key=lambda p: p[3]):
            if rev <= 0:
                continue
            if rev >= 1:
                contact_shadow(f, x, y, 4, 2, 0.8, bayer, ~pl["paper"], 2, occ=pl["occ"])
            s.draw(f, i, x, y, occ=pl["occ"], bayer=bayer, reveal=rev, grade=grade or pl["grade"])

    # --- Props ---
    def load(name, w):
        im = Image.open(root / f"props/{name}.png").convert("RGBA")
        a = np.asarray(im.resize((w, round(im.height * w / im.width)), Image.NEAREST)).copy()
        a[..., 3] = (a[..., 3] > 128) * 255
        return a

    INSERT = {n: load(n, 300) for n in ("lawang", "kembang")}
    VEH = {"motor": load("motor", 25), "truk": load("truk", 78), "mobil": load("mobil", 62)}
    VEH["motor_l"] = VEH["motor"][:, ::-1].copy()

    def stamp(f, a, x, base, grade, block=None, rev=1.0):
        """Draws a prop with its bottom middle at x, base."""
        h, w = a.shape[:2]
        x0, y0 = int(round(x - w / 2)), int(round(base - h))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + w, G), min(y0 + h, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = a[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        m = part[..., 3] > 0
        if block is not None:
            m &= ~block[ay0:ay1, ax0:ax1]
        if rev < 1:
            m &= bayer[ay0:ay1, ax0:ax1] < rev
        rgb = np.clip(part[..., :3] * np.array(grade, np.float32), 0, 255).astype(np.uint8)
        f[ay0:ay1, ax0:ax1][m] = rgb[m]

    def park(f, pl):
        """Bayu's parked motorbike. Draw it after the people, because everyone in the yard stands behind it."""
        stamp(f, VEH["motor_l"], BIKE_PARK[0], BIKE_PARK[1], pl["grade"])

    def insert(name, T, t0):
        out = np.empty((G, G, 3), np.uint8)
        out[:] = paper
        a = INSERT[name]
        h, w = a.shape[:2]
        x0, y0 = (G - w) // 2, 140 - h // 2 + int(round(2 * np.sin(T * 0.7)))
        solid = (a[..., 3] > 0) & (bayer[y0:y0 + h, x0:x0 + w] < (T - t0) / 1.0)
        out[y0:y0 + h, x0:x0 + w][solid] = a[..., :3][solid]
        return out

    def ride(f, pl, folder, clip, path, T, t0, speed, left, rev=1.0):
        """A rider on a motorbike along a path. Returns True while the ride lasts."""
        u = (T - t0) * speed / path_length(path)
        x, y = along(path, u)
        stamp(f, VEH["motor_l" if left else "motor"], x, y, pl["grade"], block=pl["paper"], rev=rev)
        s = S(folder, clip)
        # The seated clip puts the hips at the height of a chair. The seat of the motorbike is at the same height.
        s.draw(f, s.index(T % (s.n / s.fps)), x + (1 if left else -1), y - 1, occ=pl["occ"], bayer=bayer,
               reveal=rev, grade=pl["grade"])
        return u < 1

    # --- Life on the plates ---
    d = P["1809"]["img"].astype(int)
    sea = (d[..., 2] > d[..., 0] + 10) & (np.arange(G)[:, None] < 215)
    sy, sx = np.nonzero(sea)
    pick = rng.choice(len(sy), min(30, len(sy)), replace=False)
    GLINT = [(int(sx[k]), int(sy[k]), rng.uniform(0, 1)) for k in pick]

    def glints(f, T, colour=(238, 238, 228)):
        for x, y, ph in GLINT:
            if (T * 0.8 + ph) % 1.0 < 0.2:
                f[y, x:x + 2] = colour

    FLIES = [(rng.uniform(60, 330), rng.uniform(150, 250), rng.uniform(0, 6.3)) for _ in range(9)]

    def fireflies(f, T, pl):
        """A few fireflies drift by the palms and the fence at night. Each one blinks slowly."""
        for x, y, ph in FLIES:
            px, py = int(x + 6 * np.sin(T * 0.4 + ph)), int(y + 4 * np.sin(T * 0.7 + 2 * ph))
            if np.sin(T * 1.3 + ph) > 0.3 and 0 <= px < G and 0 <= py < G and not pl["paper"][py, px]:
                f[py, px] = (236, 232, 150)

    def lamp(f, T):
        """An oil lamp by the door at night."""
        flick = 0.5 + 0.08 * np.sin(T * 9.0) + 0.05 * np.sin(T * 23.0)
        disc(f, 166, 214, 8, flick * 0.35, (150, 120, 84), bayer)
        disc(f, 166, 214, 2, 1.0, LAMP, bayer)

    def village(key, T, night=False):
        pl = P[key]
        f = pl["img"].copy()
        glints(f, T, (150, 160, 190) if night else (238, 238, 228))
        if night:
            lamp(f, T)
            fireflies(f, T, pl)
        return pl, f

    # --- Scenes ---
    def door_1809(T):
        """1809. Darmo stands with Rasmi at her door. His friends wait on the path."""
        pl, f = village("1809", T)
        people = [hold("darmo", "d_back", FACING, T), hold("rasmi", "r_face", DOOR, T)]
        people += [hold(f"f{k + 1}", "x_idle", spot, T, 0.3 * k) for k, spot in enumerate(FRIENDS)]
        draw_people(f, people, pl)
        return f

    def leave(T):
        """Darmo waves from the path. The five men walk out."""
        pl, f = village("1809", T)
        go = L[2] + 1.2
        people = [hold("rasmi", "r_wave", DOOR, T, L[2])]
        if T < go:
            people.append(hold("darmo", "d_wave", DARMO_GO, T, L[2]))
        else:
            people.append(walk_out("darmo", "d_out", [DARMO_GO, (290, 243), EXIT], T, go))
        for k, spot in enumerate(FRIENDS):
            t0 = go + 0.15 * k
            who = f"f{k + 1}"
            people.append(walk_out(who, "x_out", [spot, EXIT], T, t0) if T >= t0 else hold(who, "x_idle", spot, T, 0.3 * k))
        draw_people(f, people, pl)
        return f

    def wait(key, clip, folder="rasmi"):
        def build(T):
            pl, f = village(key, T)
            draw_people(f, [hold(folder, clip, DOOR, T)], pl)
            return f
        return build

    def road(T, key="alas", fall=False):
        """Alas Roban. The five men hoe the road. At dusk Darmo kneels at the tamarind and fades."""
        pl = P[key]
        f = pl["img"].copy()
        people = []
        for k, spot in enumerate(HOE_ROW):
            if k == 3 and fall:
                continue
            people.append(hold("darmo" if k == 3 else f"f{k + 1 - (k > 3)}", "d_hoe" if k == 3 else "x_hoe", spot, T, 0.37 * k))
        if fall:
            t0 = L[9]
            end = t0 + walk_time("darmo", "d_walk", FALL)
            if T < end:
                people.append(walk("darmo", "d_walk", FALL, T, t0))
            else:
                people.append(hold("darmo", "d_kneel", FALL[-1], T, end, rev=1 - ease((T - (end + 0.4)) / 1.2)))
        draw_people(f, people, pl)
        return f

    def jam(T, kneel=False):
        """2009. The Lebaran jam on Pantura. Bayu walks to the tamarind roots and kneels."""
        pl = P["jam"]
        f = pl["img"].copy()
        block = pl["paper"]
        for name, (x, y) in (("truk", TRUCK), ("mobil", VAN)):
            stamp(f, VEH[name], x + (T - L[10]) * 1.5, y, pl["grade"], block=pl["occ"].blocks(y) | block)
        people = [hold(r, "x_idle", spot, T, 0.4 * k) for k, (r, spot) in enumerate(RIDERS)]
        if not kneel:
            people.append(hold("bayu", "b_face", BAYU_ROAD[0], T))
        else:
            end = L[12] + walk_time("bayu", "b_walk", BAYU_ROAD)
            people.append(walk("bayu", "b_walk", BAYU_ROAD, T, L[12]) if T < end else hold("bayu", "b_kneel", BAYU_ROAD[-1], T, end))
        draw_people(f, [p for p in people if p[3] < BIKES[0][1]], pl)
        for x, y in BIKES:
            stamp(f, VEH["motor"], x, y, pl["grade"], block=pl["occ"].blocks(y) | block)
        draw_people(f, [p for p in people if p[3] >= BIKES[0][1]], pl)
        return f

    def old_night(T):
        """1860. Old Rasmi sits on the step by the lamp. Then the step is empty."""
        pl, f = village("1860n", T, night=True)
        draw_people(f, [hold("rasmi_old", "o_sit", STEP_SIT[0], T, rev=1 - ease((T - 62.5) / 2.5))], pl)
        return f

    def old_dusk(T):
        """1860. Old Rasmi weeps at the door at dusk."""
        pl, f = village("1860", T)
        draw_people(f, [hold("rasmi_old", "o_sad", DOOR, T)], pl)
        return f

    RIDE_SPEED = 26.0

    def arrive(T):
        """2009, Lebaran. Bayu rides in along the path and parks. His mother waits at the old door."""
        pl, f = village("2009", T)
        people = [hold("ibu", "i_wave" if T > L[16] + 3.2 else "i_face", DOOR, T, L[16] + 3.2)]
        draw_people(f, people, pl)
        ride(f, pl, "bayu", "b_ride", PATH_IN, T, L[16], RIDE_SPEED, left=True)
        return f

    def greet(T):
        """Bayu walks from the motorbike to the door."""
        pl, f = village("2009", T)
        end = L[17] + walk_time("bayu", "b_back", BAYU_IN)
        bayu = walk("bayu", "b_back", BAYU_IN, T, L[17]) if T < end else hold("bayu", "b_door", BAYU_IN[-1], T, end)
        wave_end = L[17] + 2.0
        draw_people(f, [hold("ibu", "i_wave" if T < wave_end else "i_face", DOOR, T, L[16] + 3.2), bayu], pl)
        park(f, pl)
        return f

    def ghosts(T):
        """Dusk. Bayu and his mother have gone in. Young Darmo walks up the path to young Rasmi at the door."""
        pl, f = village("2009d", T)
        t0 = L[20] + 0.4
        end = t0 + walk_time("darmo", "d_in", GHOST_IN)
        out = 1 - ease((T - 95.6) / 2.0)
        g = 0.8 * min(ease((T - L[20]) / 1.2), out)
        darmo_rev = 0.8 * min(ease((T - t0) / 1.0), out)
        darmo = walk("darmo", "d_in", GHOST_IN, T, t0, rev=darmo_rev, grade=GHOST) if T < end else \
            hold("darmo", "d_back", GHOST_IN[-1], T, end, rev=darmo_rev, grade=GHOST)
        draw_people(f, [hold("rasmi", "r_face", DOOR, T, rev=g, grade=GHOST), darmo], pl)
        park(f, pl)
        return f

    def outro(T):
        """Night. Bayu and his mother sit on the terrace by the lamp. Two friends ride out along the path."""
        pl, f = village("2009n", T, night=True)
        draw_people(f, [hold("ibu", "i_sit", STEP_SIT[0], T), hold("bayu", "b_sit", STEP_SIT[1], T, 1.1)], pl)
        park(f, pl)
        for k, who in enumerate(("r1", "r2")):
            # Each friend waits on his motorbike in the yard, then rides out. The second one starts 26 pixels back.
            t0 = 101.0 + 1.0 * k
            path = [(PASS[0][0] - 26 * k, PASS[0][1] + 2 * k)] + PASS[1:]
            x = along(path, (T - t0) * RIDE_SPEED / path_length(path))[0]
            ride(f, pl, who, "x_ride", path, T, t0, RIDE_SPEED, left=False, rev=float(np.clip((EXIT[0] - 10 - x) / 20, 0, 1)))
        return f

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

    def framed(fn, box):
        return lambda T: panel(fn(T), box)

    # Each scene runs until its end time. Year labels name the era of a village scene.
    SCENES = [
        (L[0], "door", door_1809, None),
        (L[1], "door_mid", framed(door_1809, MID_DOOR), None),
        (L[2], "lawang", lambda T: insert("lawang", T, L[1]), None),
        (19.2, "leave", leave, None),
        (L[6], "road", framed(road, P_ROW), None),
        (L[7], "riyoyo", wait("1809", "r_face"), "1810"),
        (L[8], "riyoyo_mid", framed(wait("1809", "r_face"), MID_DOOR), None),
        (L[9], "years", wait("1830", "r_sad"), "1830"),
        (L[10], "fall", framed(lambda T: road(T, "alas_d", fall=True), P_FALL), None),
        (L[12], "jam", framed(jam, P_JAM), "2009"),
        (L[13], "roots", framed(lambda T: jam(T, kneel=True), P_ROOT), None),
        (L[14], "kembang", lambda T: insert("kembang", T, L[13]), None),
        (60.22, "old", old_dusk, "1860"),
        (L[16], "old_night", old_night, None),
        (L[17], "arrive", arrive, "2009"),
        (L[18], "greet", framed(greet, MID_DOOR), None),
        (L[19], "together", greet, None),
        (L[20], "kembang_2", lambda T: insert("kembang", T, L[19]), None),
        (98.0, "ghosts", ghosts, None),
        (1e9, "outro", outro, None),
    ]
    YEAR = {}  # Year label masks, made once.

    def scene_at(T):
        start = 0.0
        for end, name, fn, year in SCENES:
            if T < end:
                return name, fn, start, year
            start = end
        return SCENES[-1][1], SCENES[-1][2], start, SCENES[-1][3]

    title = title_mask(brief, G)
    state = {"last": None, "scene": None, "at": 0.0}

    def draw(i, t, T):
        name, builder, start, year = scene_at(T)
        f = builder(T)
        if start != state["scene"]:
            state["scene"], state["at"] = start, T
        u = (T - state["at"]) / 0.3
        if u < 1 and state["last"] is not None:
            hide = bayer > u
            f[hide] = state["last"][hide]
        if year:
            if year not in YEAR:
                YEAR[year] = text_mask(year, G, 18, 22, 16)
            age = T - start
            keep = YEAR[year] & (bayer < min(1, age / 0.4, (3.0 - age) / 0.4))
            f[keep] = INK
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
