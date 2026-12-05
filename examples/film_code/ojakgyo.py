# Ojakgyo: Kaesong and Paju, 1950 to 2018. In spring 1950 Cheol marries Sun-ja in a Kaesong courtyard and puts a
# silver hairpin in her hair. The war takes him south, and the new border closes behind him. Every Chilseok he looks
# across the river from the Odusan observatory while the magpies of the legend make their bridge in the sky.
# In 2018 the lottery calls his name. He meets Sun-ja for eleven hours, puts the hairpin in her hair again, and their
# hands meet on the window of her bus. The film ends with the two of them young again, on the magpie bridge.
import numpy as np
from PIL import Image
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, title_mask
from studio_paths import font_path

# Stage spots in plate pixels, read from plate_grid.py over each plate.
# madang: the yard spans x 110..310, y 200..262. The wedding table spans x 145..212, y 210..242.
# The gate stands at x 76..118, y 214..278, and its occluder hides a walker behind it.
GROOM = (136, 240)
BRIDE = (222, 240)
GATE_PATH = [(136, 240), (121, 249), (100, 258)]
# gang: the bank in front of the broken footbridge.
BANK = (165, 262)
# odusan: the deck spans x 60..290, y 245..290. The middle binocular stands at x 170, base y 247.
SCOPE = (172, 256)
# madang_old: open yard.
YARD_OLD = (215, 236)
# hall: the floor in front of the middle table.
HALL_C, HALL_S, HALL_A = (180, 280), (205, 280), (230, 282)
# bus: the road runs y 220..260. The kerb runs y 262..295. Two trees stand at x 232..245 and 288..298.
ROAD_Y = 252
BUS_STOP_X = 200
KERB = (150, 288)

MID_WEDDING = (122, 198, 238, 254, 3)
MID_SKY = (126, 46, 242, 104, 3)
MID_SCOPE = (118, 198, 228, 262, 3)
MID_HALL = (130, 226, 250, 292, 2)

SPRING = (1.02, 0.98, 0.94)
SUMMER = (1.00, 0.98, 0.94)
DUSK = (1.04, 0.88, 0.80)
NIGHT = (0.52, 0.54, 0.70)
HALL = (1.02, 0.98, 0.94)
AUTUMN = (1.02, 0.97, 0.92)
MOON = (0.86, 0.88, 0.98)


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
    caps = Captions(brief["lines"], paper, top_font=(font_path("malgun.ttf"), 15),
                    low_font=(font_path("msgothic.ttc"), 12), mid_font=(font_path("msyh.ttc"), 13))
    L = [line["from"] for line in brief["lines"]]
    rng = np.random.default_rng(7)

    # --- Plates ---
    def plate(name, grade):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        d = np.clip(d.astype(np.float32) * np.array(grade, np.float32), 0, 255).astype(np.uint8)
        d[is_paper] = paper
        return {"img": d, "paper": is_paper, "occ": Occlusion(root, name), "grade": grade}

    P = {"wedding": plate("madang", SPRING), "gang": plate("gang", SUMMER), "deck": plate("odusan", DUSK),
         "deck_night": plate("odusan", NIGHT), "yard_old": plate("madang_old", NIGHT),
         "hall": plate("hall", HALL), "bus": plate("bus", AUTUMN)}

    # --- People ---
    sprites = {}

    def S(folder, clip):
        if (folder, clip) not in sprites:
            sprites[(folder, clip)] = Sprite(root, clip, folder)
        return sprites[(folder, clip)]

    def hold(folder, clip, spot, T, t0, rev=1.0):
        s = S(folder, clip)
        return (s, s.index(T - t0, "loop"), spot[0], spot[1], rev)

    def once(folder, clip, after, spot, T, t0, rev=1.0):
        """Plays a gesture once, then the idle loop. A person never holds the last frame."""
        s = S(folder, clip)
        if T - t0 < (s.n - 1) / s.fps:
            return (s, s.index(T - t0, "clamp"), spot[0], spot[1], rev)
        return hold(folder, after, spot, T, t0, rev)

    def walk_time(folder, clip, path):
        s = S(folder, clip)
        p0, p1 = s.path(0), s.path(s.n - 1)
        stride = np.hypot(p1[0] - p0[0], p1[1] - p0[1])
        total = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))
        return total / stride * (s.n - 1) / s.fps

    def walk(folder, clip, path, T, t0, rev=1.0):
        """Walks the path at the speed of the clip. The frame follows the distance, so the feet do not slide."""
        s = S(folder, clip)
        dur = walk_time(folder, clip, path)
        u = float(np.clip((T - t0) / dur, 0, 1))
        x, y = along(path, u)
        # The frame keeps running during a fade at either end, so the walker never holds one frame.
        i = int(max(T - t0, 0) * s.fps) % s.n
        return (s, i, x, y, rev)

    def draw_people(f, people, pl, shadow=True, grade=None):
        for s, i, x, y, rev in sorted(people, key=lambda p: p[3]):
            if rev <= 0:
                continue
            if shadow and rev >= 1:
                contact_shadow(f, x, y, 5, 2, 0.8, bayer, ~pl["paper"], 2, occ=pl["occ"])
            s.draw(f, i, x, y, occ=pl["occ"], bayer=bayer, reveal=rev, grade=grade or pl["grade"])

    # --- Inserts: painted close-ups on the paper ---
    def load_insert(name, w):
        im = Image.open(root / f"props/{name}.png").convert("RGBA")
        a = np.asarray(im.resize((w, round(im.height * w / im.width)), Image.NEAREST)).copy()
        a[..., 3] = (a[..., 3] > 128) * 255
        return a

    INSERT = {n: load_insert(n, 300) for n in ("binyeo_young", "binyeo_old", "chang")}

    def insert(name, T, t0):
        out = np.empty((G, G, 3), np.uint8)
        out[:] = paper
        a = INSERT[name]
        h, w = a.shape[:2]
        x0, y0 = (G - w) // 2, 140 - h // 2 + int(round(2 * np.sin(T * 0.7)))
        solid = (a[..., 3] > 0) & (bayer[y0:y0 + h, x0:x0 + w] < (T - t0) / 1.0)
        out[y0:y0 + h, x0:x0 + w][solid] = a[..., :3][solid]
        return out

    # --- Magpies ---
    def bird(name, w):
        a = load_insert(name, w)
        return a, a[:, ::-1].copy()

    WINGS = [bird("kkachi_up", 24), bird("kkachi_down", 24)]

    def stamp(f, a, x, y, reveal=1.0, block=None):
        h, w = a.shape[:2]
        x0, y0 = int(round(x - w / 2)), int(round(y - h / 2))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + w, G), min(y0 + h, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = a[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        m = part[..., 3] > 0
        if reveal < 1:
            m &= bayer[ay0:ay1, ax0:ax1] < reveal
        if block is not None:
            m &= ~block[ay0:ay1, ax0:ax1]
        f[ay0:ay1, ax0:ax1][m] = part[..., :3][m]

    def arc(x, base, amp):
        return base - amp * np.sin(np.pi * np.clip((x - 30) / 300, 0, 1))

    SLOTS = np.arange(36, 330, 13.0)
    ORDER = np.argsort(np.abs(SLOTS - 180))         # The bridge grows from the middle outwards.
    ARRIVE = {int(k): 64.0 + 0.3 * n for n, k in enumerate(ORDER)}
    START = [(380 + rng.uniform(0, 60), rng.uniform(20, 150)) for _ in SLOTS]
    PHASE = rng.uniform(0, 1, len(SLOTS))
    FLOCK = [(rng.uniform(0, 1), rng.uniform(30, 150), rng.uniform(26, 40), rng.uniform(0, 1)) for _ in range(9)]

    def flock(f, T, t0):
        """Magpies cross the night sky, right to left, in a loose flock."""
        for k, (start, y, speed, ph) in enumerate(FLOCK):
            x = 400 - ((T - t0) * speed + start * 440) % 440
            wing = int((T * 6 + ph) * 2) % 2
            stamp(f, WINGS[wing][0], x, y + 3 * np.sin(T * 2 + k), reveal=min(1.0, (T - t0) / 1.5))

    def magpie_bridge(f, T, base, amp, formed=False):
        """Each magpie flies from the right edge to its place in the arc. The bridge grows from the middle."""
        for k, x in enumerate(SLOTS):
            tx, ty = x, arc(x, base, amp) + 7
            u = 1.0 if formed else ease((T - ARRIVE[k]) / 3.2)
            if u <= 0:
                continue
            sx, sy = START[k]
            bx, by = sx + (tx - sx) * u, sy + (ty - sy) * u - 18 * np.sin(np.pi * u)
            rate = 6 if u < 1 else 1.6
            wing = int((T * rate + PHASE[k]) * 2) % 2
            stamp(f, WINGS[wing][0], bx, by + (0 if u < 1 else round(np.sin(T * 1.5 + k))))

    # --- Life on the plates ---
    PETALS = [(rng.uniform(50, 130), rng.uniform(120, 190), rng.uniform(0, 1)) for _ in range(14)]

    def petals(f, T):
        for x, y, ph in PETALS:
            age = (T * 0.12 + ph) % 1.0
            px, py = int(x + age * 70 + 3 * np.sin(T * 2 + ph * 9)), int(y + age * 90)
            if 0 <= px < G and 0 <= py < G and not P["wedding"]["paper"][py, px]:
                f[py, px] = (238, 196, 206)

    LEAVES = [(rng.uniform(210, 320), rng.uniform(190, 230), rng.uniform(0, 1)) for _ in range(10)]

    def leaves(f, T):
        for x, y, ph in LEAVES:
            age = (T * 0.18 + ph) % 1.0
            px, py = int(x - age * 30 + 4 * np.sin(T * 2.5 + ph * 7)), int(y + age * 75)
            if 0 <= px < G and 0 <= py < G and not P["bus"]["paper"][py, px]:
                f[py, px] = (222, 150, 48)

    g = P["gang"]["img"].astype(int)
    water = (g[..., 2] > g[..., 0] + 6) & (g.sum(axis=2) > 420)
    wy, wx = np.nonzero(water)
    pick = rng.choice(len(wy), 40, replace=False)
    GLINT = [(int(wx[k]), int(wy[k]), rng.uniform(0, 1)) for k in pick]

    def glints(f, T):
        for x, y, ph in GLINT:
            if (T * 0.8 + ph) % 1.0 < 0.18:
                f[y, x:x + 2] = (236, 236, 228)

    COACH_META = __import__("json").loads((root / "props/coach.json").read_text())
    CS = COACH_META["size"]
    COACH = np.asarray(Image.open(root / "props/coach.png").convert("RGBA")).reshape(COACH_META["count"], CS, CS, 4)
    CAX, CAY = COACH_META["anchor"]
    # The trees hide the coach. The paper hides it too, so it never drives off the edge of the plate.
    BUS_BLOCK = P["bus"]["occ"].blocks(ROAD_Y) | P["bus"]["paper"]

    # --- Scenes ---
    def wedding(T):
        """Spring 1950. They stand at the two ends of the wedding table. On the first line he offers the hairpin."""
        pl = P["wedding"]
        f = pl["img"].copy()
        petals(f, T)
        groom = once("cheol", "c_offer", "c_face", GROOM, T, L[0]) if T >= L[0] else hold("cheol", "c_face", GROOM, T, 0.0)
        draw_people(f, [groom, hold("sunja", "s_face", BRIDE, T, 0.0)], pl)
        return f

    def leaving(T):
        """He walks out behind the gate. She watches the gate."""
        pl = P["wedding"]
        f = pl["img"].copy()
        petals(f, T)
        t0 = L[2] + 0.4
        people = [hold("sunja", "s_face", BRIDE, T, L[2]) if T < t0 + 0.8 else hold("sunja", "s_sad", BRIDE, T, t0 + 0.8)]
        if T < t0:
            people.append(hold("cheol", "c_face", GROOM, T, L[2]))
        else:
            end = t0 + walk_time("cheol", "c_walk", GATE_PATH)
            people.append(walk("cheol", "c_walk", GATE_PATH, T, t0, rev=float(np.clip((end + 0.4 - T) / 0.6, 0, 1))))
        draw_people(f, people, pl)
        return f

    def river(T):
        pl = P["gang"]
        f = pl["img"].copy()
        glints(f, T)
        draw_people(f, [hold("cheol", "c_back", BANK, T, L[3])], pl)
        return f

    def deck(T, key, who, bridge=None):
        pl = P[key]
        f = pl["img"].copy()
        people = []
        if who == "young":
            people.append(hold("cheol", "c_scope", SCOPE, T, L[4]))
        elif who == "ageing":
            u = ease((T - 44.0) / 3.0)
            people.append(hold("cheol", "c_scope", SCOPE, T, L[4], rev=1 - u))
            people.append(hold("cheol_old", "o_scope", SCOPE, T, 44.0, rev=u))
        elif who == "old":
            people.append(hold("cheol_old", "o_scope", SCOPE, T, 44.0))
        elif who == "old_sad":
            # His name is not called again. He turns from the binoculars.
            people.append(hold("cheol_old", "o_scope", SCOPE, T, 44.0) if T < L[7] + 0.6 else
                          hold("cheol_old", "o_sad", SCOPE, T, L[7] + 0.6))
        if bridge == "flock":
            flock(f, T, L[8])
        elif bridge == "form":
            flock(f, T, L[8])
            magpie_bridge(f, T, 140, 50)
        elif bridge == "formed":
            magpie_bridge(f, T, 140, 50, formed=True)
        draw_people(f, people, pl)
        return f

    def yard_old(T):
        """Old Sun-ja in the empty courtyard, under the same bridge."""
        pl = P["yard_old"]
        f = pl["img"].copy()
        magpie_bridge(f, T, 95, 40, formed=True)
        draw_people(f, [hold("sunja_old", "so_back", YARD_OLD, T, L[12])], pl)
        return f

    def hall(T):
        """2018. They meet. On the next line he puts the hairpin in her hair. She weeps."""
        pl = P["hall"]
        f = pl["img"].copy()
        t_pin = L[15]
        people = [once("cheol_old", "o_offer", "o_face", HALL_C, T, t_pin) if T >= t_pin else hold("cheol_old", "o_face", HALL_C, T, L[14]),
                  hold("sunja_old", "so_face", HALL_S, T, L[14]) if T < t_pin + 1.5 else hold("sunja_old", "so_sad", HALL_S, T, t_pin + 1.5),
                  hold("adeul", "a_face", HALL_A, T, L[14])]
        draw_people(f, people, pl)
        return f

    def coach_at(T):
        """The coach waits, then drives off to the right behind the trees."""
        go = L[17]
        if T < go:
            return BUS_STOP_X, 14 + int(T * 8) % 4
        t = T - go
        return BUS_STOP_X + 0.5 * 34.0 * t * t, int(t * 8) % 8

    def kerb(T, who):
        pl = P["bus"]
        f = pl["img"].copy()
        x, frame = coach_at(T)
        if x < G + CS:
            stamp(f, COACH[frame], x - CAX + CS / 2, ROAD_Y - CAY + CS / 2, reveal=float(np.clip((330 - x) / 70, 0, 1)), block=BUS_BLOCK)
        leaves(f, T)
        person = hold("cheol_old", "o_scope", KERB, T, L[16]) if who == "wait" else hold("cheol_old", "o_sad", KERB, T, L[17])
        draw_people(f, [person], pl)
        return f

    def sky(T):
        """Young Cheol walks across the magpie bridge to young Sun-ja."""
        pl = P["deck_night"]
        f = pl["img"].copy()
        magpie_bridge(f, T, 140, 50, formed=True)
        t0 = L[19]
        path = [(x, arc(x, 140, 50)) for x in np.arange(60, 177, 4.0)]
        meet = t0 + walk_time("cheol", "c_bridge", path)
        her = (196, arc(196, 140, 50))
        people = [hold("sunja", "s_face", her, T, L[19], rev=ease((T - L[19]) / 2.0))]
        if T < meet:
            people.append(walk("cheol", "c_bridge", path, T, t0, rev=ease((T - L[19]) / 1.2)))
        else:
            people.append(hold("cheol", "c_face", path[-1], T, meet))
        # The couple stands on the paper sky, so the night grade would only dull them. Moonlight keeps them clear.
        draw_people(f, people, pl, shadow=False, grade=MOON)
        return f

    SCENES = [
        (L[1], "wedding", wedding),
        (L[2], "pin", lambda T: insert("binyeo_young", T, L[1])),
        (L[3], "leaving", leaving),
        (L[4], "river", river),
        (L[6], "deck", lambda T: deck(T, "deck", "young" if T < 44.0 else "ageing")),
        (L[8], "years", lambda T: deck(T, "deck", "old_sad")),
        (L[10], "flock", lambda T: deck(T, "deck_night", "old", "flock")),
        (L[12], "bridge", lambda T: deck(T, "deck_night", "old", "form")),
        (L[13], "yard_old", yard_old),
        (L[14], "bridge_open", lambda T: deck(T, "deck_night", "old", "formed")),
        (L[16], "hall", hall),
        (104.0, "kerb", lambda T: kerb(T, "wait")),
        (L[17], "hands", lambda T: insert("chang", T, 104.0)),
        (L[18], "leaves", lambda T: kerb(T, "gone")),
        (L[19], "pin_old", lambda T: insert("binyeo_old", T, L[18])),
        (1e9, "sky", sky),
    ]

    def scene_at(T):
        start = 0.0
        for end, name, fn in SCENES:
            if T < end:
                return name, fn, start
            start = end
        return SCENES[-1][1], SCENES[-1][2], start

    def mid_box(name, T):
        if name == "wedding" and L[0] <= T:
            return MID_WEDDING
        if name == "sky" and 126.0 <= T:
            return MID_SKY
        if name == "deck" and L[5] <= T:
            return MID_SCOPE
        if name == "hall" and L[15] <= T:
            return MID_HALL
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
