# Menara Wesi. Paris, 1889, and Solo, 2026.
# A gamelan troupe and the dancer Sarinah sail to the Paris fair, play in a model village under the iron tower,
# and lose Sarinah to the winter. In 2026 students write her name under an old photograph.
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pixkit import (INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, disc, ease, path_length,
                    text_mask, title_mask)
from studio_paths import font_path

PLATES = ["kapal", "kampung", "galeri", "pendopo", "kampung_salju"]

# Spots in grid pixels. Players sit in front of their instruments with their backs to the camera.
SHIP_SIT = [("p2", 130, 252), ("p3", 168, 260), ("p4", 206, 254), ("p5", 152, 236)]
SHIP_RAIL = (292, 236)
KARTA_SHIP = [(92, 226), (266, 238)]
VIL_PLAY = [("p2", 138, 217), ("p3", 162, 217), ("p4", 212, 217), ("p5", 233, 217)]
VIL_GONG = (252, 215)
VIL_DANCE = (186, 229)
SNOW_PLAY = [("p2", 140, 216), ("p3", 163, 216), ("p4", 208, 216), ("p5", 228, 216)]
SNOW_GONG = (247, 213)
SNOW_DANCE = (186, 232)
SCHOOL_PLAY = [("s1", 124, 212), ("s2", 150, 212), ("s3", 198, 212), ("s4", 232, 211)]
SCHOOL_DANCE = (170, 226)
GHOST = (206, 228)

TINT_A = (0.78, 0.86, 1.08)
TINT_B = (1.08, 0.92, 0.80)
DUSK = np.array([0.60, 0.54, 0.76], np.float32)
COLD = (0.86, 0.90, 1.06)


def make(ctx):
    G, brief, root, a = ctx["grid"], ctx["brief"], ctx["root"], ctx["a"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    beats = np.array(a["beats"])

    def beat(t):
        # The beat grid stops at 87.9 s. A later time stays raw.
        return float(beats[np.argmin(abs(beats - t))]) if t < beats[-1] else t

    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G, x=196, y=20)

    plates, ground, occ = {}, {}, {}
    for n in PLATES:
        p = np.asarray(Image.open(root / f"plates/{n}-360.png").convert("RGB")).copy()
        plates[n] = p
        near = np.abs(p.astype(int) - paper.astype(int)).sum(axis=2) < 40
        edge = np.zeros_like(near)
        edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
        reach = edge & near
        for _ in range(400):
            grown = reach.copy()
            grown[1:] |= reach[:-1]
            grown[:-1] |= reach[1:]
            grown[:, 1:] |= reach[:, :-1]
            grown[:, :-1] |= reach[:, 1:]
            grown &= near
            if (grown == reach).all():
                break
            reach = grown
        ground[n] = ~reach
        occ[n] = Occlusion(root, n)
    dusk = plates["kapal"].copy()
    dusk[ground["kapal"]] = (dusk[ground["kapal"]] * DUSK).astype(np.uint8)
    plates["dusk"], ground["dusk"], occ["dusk"] = dusk, ground["kapal"], occ["kapal"]

    def prop(name, width):
        im = Image.open(root / f"props/{name}.png").convert("RGBA")
        h = max(1, round(im.height * width / im.width))
        arr = np.asarray(im.resize((width, h), Image.NEAREST)).copy()
        # A thin part keeps a fringe of the key colour after scaling. Drop it.
        r, g, b = arr[..., 0].astype(int), arr[..., 1].astype(int), arr[..., 2].astype(int)
        arr[(r > 200) & (b > 200) & (g < 90), 3] = 0
        return arr

    def stamp(f, arr, x, y, reveal=1.0):
        h, w = arr.shape[:2]
        x0, y0 = int(x), int(y)
        sub = f[y0:y0 + h, x0:x0 + w]
        m = arr[:sub.shape[0], :sub.shape[1], 3] > 128
        if reveal < 1:
            m &= bayer[y0:y0 + sub.shape[0], x0:x0 + sub.shape[1]] < reveal
        sub[m] = arr[:sub.shape[0], :sub.shape[1], :3][m]

    mlati_s, mlati_l = prop("mlati", 14), prop("mlati", 92)
    foto, foto_s = prop("foto", 200), prop("foto", 16)

    sprites = {}

    def spr(cast, job):
        key = (cast, job)
        if key not in sprites:
            s = Sprite(root, job, cast)
            if cast == "sarinah":
                recolour_batik(s)
            sprites[key] = s
        return sprites[key]

    def loop(s, T, t0=0.0, speed=1.0):
        return s.index(((T - t0) * speed) % (s.n / s.fps))

    def person(f, s, i, x, y, plate, grade=None, reveal=1.0, light=None, shadow=True):
        o = occ[plate]
        if shadow and reveal > 0.3:
            contact_shadow(f, x, y, 7, 2, 0.5, bayer, ground[plate], occ=o)
        s.draw(f, i, x, y, occ=o, grade=grade, reveal=reveal, bayer=bayer, light=light)

    def walker(f, cast, job, path, T, t0, plate, grade=None, fade_in=0.0):
        s = spr(cast, job)
        u = (T - t0) * s.speed() / path_length(path)
        x, y = along(path, u)
        reveal = ease((T - t0) / fade_in) if fade_in else 1.0
        person(f, s, loop(s, T, t0), x, y, plate, grade, reveal)
        return u >= 1

    def lit(x, y):
        return (x, y - 18, 24, (1.18, 1.12, 1.06))

    # ---------- scenes ----------

    def ship(f, T, night):
        plate = "dusk" if night else "kapal"
        g = tuple(DUSK * 1.15) if night else None
        # Light on the sea band: a few sparkles on the blue water pixels.
        rng = np.random.default_rng(int(T * 4))
        p = plates[plate]
        for _ in range(14):
            x, y = int(rng.integers(30, 330)), int(rng.integers(250, 300))
            if int(p[y, x, 2]) > 120 and int(p[y, x, 2]) > int(p[y, x, 0]) + 40:
                f[y, x] = (235, 240, 250) if not night else (190, 190, 225)
        if not night:
            karta_walk(f, T, plate)
        for k, (cast, x, y) in enumerate(SHIP_SIT):
            s = spr(cast, f"{cast}_sit")
            person(f, s, loop(s, T, k * 0.37, 0.55 if night else 0.8), x, y, plate, g)
        if night:
            stamp(f, mlati_s, SHIP_RAIL[0] - 10, SHIP_RAIL[1] + 4)
            s = spr("karta", "k_sad")
            person(f, s, loop(s, T, 0.2), SHIP_RAIL[0], SHIP_RAIL[1], plate, g)
            return
        s = spr("sarinah", "d_rail")
        person(f, s, loop(s, T), *SHIP_RAIL, plate)

    def karta_walk(f, T, plate):
        # Karta walks behind the seated players, so the film draws him before them.
        t_walk = 4.4
        w = spr("karta", "k_walk")
        end_t = t_walk + path_length(KARTA_SHIP) / w.speed()
        if T < t_walk:
            s = spr("karta", "k_rail")
            person(f, s, loop(s, T, 0.6), *KARTA_SHIP[0], plate)
        elif T < end_t:
            walker(f, "karta", "k_walk", KARTA_SHIP, T, t_walk, plate)
        else:
            s = spr("karta", "k_rail")
            person(f, s, loop(s, T, end_t), *KARTA_SHIP[1], plate)

    def players(f, T, spots, gong, plate, mode, g=None, speed=1.0):
        for k, (cast, x, y) in enumerate(spots):
            s = spr(cast, f"{cast}_{mode}")
            person(f, s, loop(s, T, k * 0.29, speed), x, y, plate, g)
        s = spr("karta", "k_eat" if mode == "eat" else "k_gong")
        person(f, s, loop(s, T, 0.1, speed), *gong, plate, g)

    def village(f, T):
        plate = "kampung"
        eating = beat(54.36) <= T < beat(58.18)
        players(f, T, VIL_PLAY, VIL_GONG, plate, "eat" if eating else "play", speed=1.3 if T >= beat(60.36) else 1.0)
        # Sarinah dances at the front of the stage.
        job, speed = ("d_court2", 1.0) if T >= beat(35.84) else ("d_court", 1.0)
        if eating:
            job, speed = "d_court", 0.6
        s = spr("sarinah", job)
        person(f, s, loop(s, T, 19.16, speed), *VIL_DANCE, plate, light=lit(*VIL_DANCE))
        # The composer writes at the left fence.
        s = spr("composer", "c_draw")
        person(f, s, loop(s, T, 0.4), 42, 243, plate)
        # The crowd watches from the gravel. It points at the tower, then claps in the chorus.
        crowd = [("gent", "g", 62, 250, None, 0.0), ("lady", "l", 86, 254, None, 0.21),
                 ("gent", "g", 300, 250, TINT_A, 0.43), ("lady", "l", 320, 246, TINT_B, 0.11)]
        for cast, pre, x, y, tint, ph in crowd:
            if beat(27.94) <= T < beat(30.92) or eating:
                job = f"{pre}_point"
            elif T >= beat(35.84):
                job = f"{pre}_clap"
            else:
                job = f"{pre}_back"
            s = spr(cast, job)
            person(f, s, loop(s, T, ph), x, y, plate, tint)
        # Two visitors pay and walk in through the gap in the fence.
        t_in = beat(23.28)
        for cast, pre, path, tint in (("lady", "l", [(292, 284), (252, 264)], None),
                                      ("gent", "g", [(302, 287), (272, 272)], TINT_B)):
            if T < t_in:
                continue
            s_walk = spr(cast, f"{pre}_wu")
            t_end = t_in + path_length(path) / s_walk.speed()
            if T < t_end:
                walker(f, cast, f"{pre}_wu", path, T, t_in, plate, tint, fade_in=0.5)
            else:
                job = f"{pre}_clap" if T >= beat(35.84) else f"{pre}_back"
                s = spr(cast, job)
                person(f, s, loop(s, T, t_end), *path[-1], plate, tint)
        # The barker sells tickets at the gap.
        job = "b_point" if eating else "b_offer"
        s = spr("barker", job)
        person(f, s, loop(s, T, 0.3), 318, 274, plate)

    def galeri(f, T):
        plate = "galeri"
        for cx in (78, 250):
            for k in range(4):
                age = (T * 0.8 + k * 0.25) % 1.0
                disc(f, cx + age * 10, 168 - age * 40, 3 + age * 6, 0.55 * (1 - age), (236, 236, 240), bayer)
        t0 = beat(58.18)
        for cast, job, path, tint in (("gent", "g_wr", [(40, 238), (330, 238)], None),
                                      ("lady", "l_wl", [(250, 248), (20, 248)], None),
                                      ("composer", "c_walk", [(100, 230), (330, 230)], None),
                                      ("lady", "l_wr", [(150, 255), (340, 255)], TINT_A)):
            walker(f, cast, job, path, T, t0, plate, tint)

    def snow_village(f, T):
        plate = "kampung_salju"
        players(f, T, SNOW_PLAY, SNOW_GONG, plate, "play", COLD, speed=0.85 if T < beat(70.76) else 1.1)
        stamp(f, mlati_s, 222, 201)
        if T < beat(70.76):
            job = "d_cough" if beat(64.2) <= T < beat(65.8) else "d_court"
            t0, speed = 63.14, 0.75
        elif T < beat(76.0):
            job, t0, speed = "d_court2", 70.76, 1.0
        elif T < beat(77.6):
            job, t0, speed = "d_cough", 76.0, 1.0
        else:
            job, t0, speed = "d_kneel", 77.6, 1.0
        s = spr("sarinah", job)
        i = s.index(((T - t0) * speed) % (s.n / s.fps), "pingpong" if job == "d_kneel" else "loop")
        if job == "d_kneel":
            i = s.index((T - t0) % (2 * s.n / s.fps), "pingpong")
        person(f, s, i, *SNOW_DANCE, plate, COLD, light=lit(*SNOW_DANCE))
        for cast, pre, x, y, tint, ph in (("gent", "g", 62, 252, COLD, 0.1), ("lady", "l", 312, 252, COLD, 0.3)):
            job = f"{pre}_clap" if T >= beat(70.76) else f"{pre}_back"
            s = spr(cast, job)
            person(f, s, loop(s, T, ph), x, y, plate, tint)

    def school(f, T):
        plate = "pendopo"
        stamp(f, foto_s, 265, 172)
        stamp(f, mlati_s, 226, 196)
        for k, (cast, x, y) in enumerate(SCHOOL_PLAY):
            s = spr(cast, f"{cast}_play")
            person(f, s, loop(s, T, k * 0.31), x, y, plate)
        job = "s5_court2" if T >= 97.12 else "s5_court"
        s = spr("s5", job)
        person(f, s, loop(s, T, 90.4), *SCHOOL_DANCE, plate)
        # Sarinah dances beside the student for one line, then fades.
        if 96.6 <= T < 105.0:
            fade = min(ease((T - 96.6) / 1.4), 1 - ease((T - 103.2) / 1.8)) * 0.7
            s = spr("sarinah", "d_court2")
            person(f, s, loop(s, T, 90.4), *GHOST, plate, (1.08, 1.06, 1.16), reveal=fade, shadow=False)

    # ---------- inserts ----------

    def panel(src, x0, y0, w, h, scale, dx, dy):
        f = np.empty_like(src)
        f[:] = paper
        crop = np.repeat(np.repeat(src[y0:y0 + h, x0:x0 + w], scale, axis=0), scale, axis=1)
        H, W = crop.shape[:2]
        f[dy:dy + H, dx:dx + W] = crop
        f[dy - 1, dx - 1:dx + W + 1] = INK
        f[dy + H, dx - 1:dx + W + 1] = INK
        f[dy - 1:dy + H + 1, dx - 1] = INK
        f[dy - 1:dy + H + 1, dx + W] = INK
        return f

    type_font = ImageFont.truetype(font_path("msgothic.ttc"), 12)
    hand_font = ImageFont.truetype(font_path("segoesc.ttf"), 15)
    FX, FY = 80, 26
    fh = foto.shape[0]

    def line_mask(text, font, x, y):
        m = Image.new("L", (G, G), 0)
        d = ImageDraw.Draw(m)
        d.fontmode = "1"
        d.text((x, y), text, font=font, fill=255)
        return np.asarray(m) > 0

    typed = "Danseuses javanaises, 1889"
    name_mask = line_mask("Sarinah", hand_font, FX + 70, FY + fh - 30)

    def photo(f, T):
        f[:] = paper
        stamp(f, foto, FX, FY, reveal=ease((T - 84.42) / 0.8))
        k = int(np.clip((T - 85.2) / 1.3, 0, 1) * len(typed))
        if k:
            f[line_mask(typed[:k], type_font, FX + 22, FY + fh - 44)] = (70, 56, 44)
        if T > 86.8:
            edge = FX + 70 + (T - 86.8) / 1.6 * 70
            m = name_mask.copy()
            m[:, int(edge):] = False
            f[m] = (40, 36, 70)

    def draw(i, t, T):
        f = None
        if T < beat(19.16):
            f = plates["kapal"].copy()
            ship(f, T, False)
        elif T < beat(50.36):
            f = plates["kampung"].copy()
            village(f, T)
        elif T < beat(54.36):
            src = plates["kampung"].copy()
            village(src, T)
            f = panel(src, 111, 150, 150, 100, 2, 30, 36)
        elif T < beat(58.18):
            f = plates["kampung"].copy()
            village(f, T)
        elif T < beat(60.36):
            f = plates["galeri"].copy()
            galeri(f, T)
        elif T < beat(63.14):
            f = plates["kampung"].copy()
            village(f, T)
        elif T < beat(65.28) or beat(68.3) <= T < beat(79.74):
            f = plates["kampung_salju"].copy()
            snow_village(f, T)
        elif T < beat(68.3):
            # The close shot shows the gong alone, with the jasmine at the foot of its frame.
            src = plates["kampung_salju"].copy()
            f = panel(src, 196, 148, 80, 64, 3, 60, 40)
            stamp(f, mlati_l, 60 + (226 - 196) * 3 - 46, 40 + (206 - 148) * 3 - 10, reveal=ease((T - 65.6) / 0.8))
        elif T < 84.42:
            f = plates["dusk"].copy()
            ship(f, T, True)
        elif T < 90.4:
            f = np.empty((G, G, 3), np.uint8)
            photo(f, T)
        else:
            f = plates["pendopo"].copy()
            school(f, T)
        if beat(63.14) <= T < beat(79.74):
            snowfall(f, T)
        if T < 7.5:
            m = title & (bayer < 1 - ease((T - 6.0) / 1.5)) & (bayer < ease((T - 0.3) / 0.8))
            f[m] = INK
        caps.draw(f, T)
        if T < 0.6:
            f[bayer > T / 0.6] = paper
        left = ctx["end"] - T
        if left < 1.2:
            f[bayer > left / 1.2] = paper
        return f

    flakes = np.random.default_rng(7).random((90, 3))

    def snowfall(f, T):
        for fx, fy, ph in flakes:
            y = int((fy * G + T * (14 + ph * 10)) % G)
            x = int((fx * G + 6 * np.sin(T * 0.9 + ph * 6)) % G)
            if y < G - 62:
                f[y, x] = (226, 230, 246)

    return draw


def recolour_batik(s):
    """Sarinah's gold batik melts into the wooden stage. Turn the saturated gold below her waist into dark crimson.
    Skin has the same hue but less saturation, so it keeps its colour."""
    out = s.frames.copy()
    for k in range(s.n):
        fr = out[k]
        solid = fr[..., 3] > 0
        rows = np.nonzero(solid.any(axis=1))[0]
        if not len(rows):
            continue
        waist = rows[0] + int(0.45 * (rows[-1] - rows[0]))
        rgb = fr[..., :3].astype(np.float32) / 255
        mx, mn = rgb.max(axis=2), rgb.min(axis=2)
        sat = (mx - mn) / np.maximum(mx, 1e-6)
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        hue = np.degrees(np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)) % 360
        gold = solid & (hue > 22) & (hue < 45) & (sat > 0.53)
        gold[:waist] = False
        v = mx[gold]
        fr[gold, :3] = (np.stack([v * 0.78, v * 0.16, v * 0.22], axis=1) * 255).clip(0, 255).astype(np.uint8)
    s.frames = out
