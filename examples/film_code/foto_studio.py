# Foto Studio: Solo, 1991. Pak Har has run a small photo studio for thirty years. A one-hour photo lab opens across the
# street, and people take their own pictures. His customers stop coming. At Lebaran his grown children come home, and he
# takes the studio's last portrait, of his own family, and develops it by hand under the red bulb.
# The plates never move. A mid shot is a locked camera on part of a plate, scaled with nearest pixels.
# Each portrait fires a flash. The frame at the flash freezes into a black and white print that holds on the paper.
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, title_mask
from studio_paths import font_path

# Stage spots in plate pixels.
CAMERA_MAN = (205, 257)
CHAIR, STOOL = (277, 241), (301, 244)
BESIDE_CHAIR = (262, 236)
BEHIND_LEFT, BEHIND_RIGHT = (264, 233), (291, 233)
COUNTER = (176, 270)
DOOR = (130, 266)
CUST_FROM, CUST_TO = (112, 292), (268, 258)
BENCH = (252, 258)

SITTERS = (236, 172, 326, 252)    # The part of the frame that the camera sees: backdrop, chair and stool.
MID_DOOR = (76, 204, 192, 280, 3)
MID_FAMILY = (220, 176, 336, 252, 3)
TRAY = (204, 226)                 # Where the print develops on the darkroom bench.


class Lyrics(Captions):
    """Three caption rows: the sung Javanese, then Simplified Chinese, then Bahasa Indonesia."""

    def __init__(self, lines, paper):
        self.bars = []
        for line in lines:
            words = [line[key] for key in ("ja", "zh", "id")]
            for sung in (15, 14, 13, 12):
                fonts = [ImageFont.truetype(font_path(name), size) for name, size in
                         [("msgothic.ttc", sung), ("msyh.ttc", 14), ("msgothic.ttc", 12)]]
                width = round(max(font.getlength(s) for font, s in zip(fonts, words))) + 14
                if width <= 356:
                    break
            if width > 356:
                raise ValueError(f"Caption too wide: {words}")
            bar = Image.new("RGB", (width, 54), INK)
            draw = ImageDraw.Draw(bar)
            draw.fontmode = "1"
            for s, font, y, colour in zip(words, fonts, [2, 19, 38], [paper, (239, 219, 174), (220, 215, 208)]):
                draw.text(((width - font.getlength(s)) // 2, y), s, font=font, fill=tuple(int(v) for v in colour))
            self.bars.append((line["from"], line["to"], np.asarray(bar)))


def make(ctx):
    G, fps, brief, A, root = ctx["grid"], ctx["fps"], ctx["brief"], ctx["a"], ctx["root"]
    paper = np.array(brief["paper"], np.uint8)
    beats = np.array(A["beats"])
    bayer = bayer_field(G)
    caps = Lyrics(brief["lines"], paper)
    shapes = json.loads((root / "occluders.json").read_text(encoding="utf-8"))

    def beat(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    T_BRIDE, T_GIRL, T_STREET, T_SAD = beat(11.04), beat(20.2), beat(29.3), beat(43.0)
    T_DARK, T_HIT, T_WIFE, T_FAMILY = beat(47.6), brief["hit"], beat(65.2), beat(74.4)
    # The beat grid of this take ends before the coda, so the last two times are raw.
    T_CLOSE, T_FINAL, T_DEVELOP, T_CODA = beat(79.1), beat(83.7), 93.1, 97.4
    # Each flash: its time, and how long its print holds on the paper.
    FLASHES = [(15.66, 3.6), (26.78, 2.4), (57.90, 4.6), (86.28, 6.6)]

    def plate(name):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        d[is_paper] = paper
        occ = Occlusion(root, name) if shapes.get(name) else None
        return {"name": name, "day": d, "paper": is_paper, "occ": occ}

    P = {n: plate(n) for n in ["studio", "studio_eve", "street", "darkroom"]}
    sprites = {}

    def S(folder, name):
        if (folder, name) not in sprites:
            sprites[(folder, name)] = Sprite(root, name, folder)
        return sprites[(folder, name)]

    def draw_all(f, people, pl):
        """people: (y, sprite, frame, x, reveal). Back to front."""
        for y, s, i, x, rev in sorted(people, key=lambda p: p[0]):
            if rev <= 0:
                continue
            ppu = s.meta["ppu"]
            contact_shadow(f, x, y, max(2, ppu // 3), max(1, ppu // 8), 0.8, bayer, ~pl["paper"], 2, occ=pl["occ"])
            s.draw(f, i, x, y, occ=pl["occ"], bayer=bayer, reveal=rev)

    def loop(spr, T, t0, lag=0.0):
        return int(max(T - t0 + lag, 0) * spr.fps) % spr.n

    def stand(folder, clip, spot, T, t0, lag=0.0, rev=1.0):
        s = S(folder, clip)
        return (spot[1], s, loop(s, T, t0, lag), spot[0], rev)

    def walk(folder, clip, a, b, t0, t1, T, fade_in=0.0, fade_out=0.0):
        u = float(np.clip((T - t0) / (t1 - t0), 0, 1))
        spr = S(folder, clip)
        p0, p1 = spr.path(0), spr.path(spr.n - 1)
        stride = np.hypot(p1[0] - p0[0], p1[1] - p0[1])
        d = u * np.hypot(b[0] - a[0], b[1] - a[1])
        rev = 1.0
        if fade_in:
            rev = min(rev, (T - t0) / fade_in)
        if fade_out:
            rev = min(rev, (t1 - T) / fade_out)
        x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
        i = int(d / stride * (spr.n - 1)) % spr.n if stride >= 2 else loop(spr, T, t0)
        return (y, spr, i, x, float(np.clip(rev, 0, 1)))

    def reframe(f, box):
        x0, y0, x1, y1, k = box
        crop = f[y0:y1, x0:x1].repeat(k, axis=0).repeat(k, axis=1)
        h, w = crop.shape[:2]
        out = np.empty_like(f)
        out[:] = paper
        ox, oy = (G - w) // 2, max(40, (290 - h) // 2)
        out[oy - 2:oy + h + 2, ox - 2:ox + w + 2] = (58, 48, 44)
        out[oy:oy + h, ox:ox + w] = crop
        return out

    # --- The print. The sitters' part of the frame at the flash becomes a black and white print with a white border. ---
    prints = {}

    def make_print(src):
        x0, y0, x1, y1 = SITTERS
        g = src[y0:y1, x0:x1].astype(np.float32) @ np.array([0.30, 0.59, 0.11], np.float32)
        g = np.clip((g - 40) * 1.25, 0, 255)
        tone = np.stack([g * 1.04, g * 1.0, g * 0.9], axis=2)
        photo = np.clip(tone, 0, 255).astype(np.uint8)
        h, w = photo.shape[:2]
        card = np.empty((h + 10, w + 10, 3), np.uint8)
        card[:] = (246, 243, 234)
        card[5:5 + h, 5:5 + w] = photo
        return card

    def place_print(f, card, k, x, y, reveal=1.0):
        big = card.repeat(k, axis=0).repeat(k, axis=1)
        h, w = big.shape[:2]
        x0, y0 = int(x - w // 2), int(y)
        ys, xs = slice(max(y0, 0), min(y0 + h, G)), slice(max(x0, 0), min(x0 + w, G))
        part = big[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        mask = bayer[ys, xs] < reveal
        # A soft shadow under the print lifts it off the paper.
        sh = (slice(min(ys.start + 3, G), min(ys.stop + 3, G)), slice(min(xs.start + 3, G), min(xs.stop + 3, G)))
        f[sh][(bayer[sh] < reveal * 0.5)] = (200, 192, 180)
        f[ys, xs][mask] = part[mask]

    def flash_and_print(f, T):
        for t, hold in FLASHES:
            if t <= T and t not in prints:
                prints[t] = make_print(f)
            if t <= T < t + 0.3:
                # The flash: the whole frame burns white, then falls back.
                k = 1.0 - (T - t) / 0.3
                f[:] = np.clip(f.astype(np.float32) * (1 - 0.85 * k) + 255 * 0.85 * k, 0, 255).astype(np.uint8)
            elif t + 0.3 <= T < t + hold:
                rev = min((T - t - 0.3) / 0.35, (t + hold - T) / 0.35, 1.0)
                place_print(f, prints[t], 2, G // 2, 34, rev)

    # --- Scene 1: the street. Pak Har stands at his studio door. ---
    def street(T):
        pl = P["street"]
        f = pl["day"].copy()
        people = [stand("har", "st_idle" if T < T_SAD else "st_sad", DOOR, T, 0 if T < T_SAD else T_SAD)]
        for k, who in enumerate(("cust_a", "cust_b")):
            t0 = T_STREET + 0.4 + 4.6 * k
            if t0 <= T < t0 + 4.4:
                people.append(walk(who, "st_walk", CUST_FROM, CUST_TO, t0, t0 + 4.4, T, fade_in=0.4, fade_out=0.6))
        draw_all(f, people, pl)
        return reframe(f, MID_DOOR) if T_SAD <= T < T_DARK else f

    # --- Scenes 2, 5 and 6: the studio. The bride and groom, the schoolgirl, the empty chair, his wife at the counter. ---
    def studio(T):
        pl = P["studio"]
        f = pl["day"].copy()
        people = []
        if T < T_GIRL:
            people += [stand("bride", "s_sit", CHAIR, T, T_BRIDE), stand("groom", "s_idle", BESIDE_CHAIR, T, T_BRIDE),
                       stand("har", "s_idle", CAMERA_MAN, T, T_BRIDE)]
        elif T < T_STREET:
            people += [stand("grandchild", "s_sit", CHAIR, T, T_GIRL), stand("har", "s_idle", CAMERA_MAN, T, T_GIRL)]
        elif T < T_WIFE:
            people += [stand("har", "s_sad", CAMERA_MAN, T, T_HIT)]
        else:
            people += [stand("har", "s_idle", CAMERA_MAN, T, T_WIFE), stand("bu", "c_idle", COUNTER, T, T_WIFE)]
        draw_all(f, people, pl)
        return f

    # --- Scene 4: the darkroom. He keeps it clean, and later the last print develops in the tray. ---
    def darkroom(T):
        pl = P["darkroom"]
        f = pl["day"].copy()
        if T >= T_DEVELOP and 86.28 in prints:
            # The family print rises out of the white paper in the tray, as a print develops. He stands beside it.
            u = min((T - T_DEVELOP) / 3.0, 1.0)
            card = prints[86.28]
            faded = (card.astype(np.float32) * u + 246 * (1 - u)).astype(np.uint8)
            small = faded[::2, ::2]
            h, w = small.shape[:2]
            x0, y0 = TRAY[0] - w // 2, TRAY[1] - h // 2
            red = np.clip(small.astype(np.float32) * np.array((1.0, 0.45, 0.42)), 0, 255).astype(np.uint8)
            f[y0:y0 + h, x0:x0 + w] = red
        draw_all(f, [stand("har", "d_idle", BENCH, T, T_DARK)], pl)
        return f

    # --- Scenes 7 and 8: Lebaran evening. The family sits for the last portrait. Then he sits alone in the client chair. ---
    def evening(T):
        pl = P["studio_eve"]
        f = pl["day"].copy()
        if T < T_CODA:
            people = [stand("bu", "f_sit", CHAIR, T, T_FAMILY), stand("grandchild", "f_idle", STOOL, T, T_FAMILY, 0.3),
                      stand("daughter", "f_idle", BEHIND_LEFT, T, T_FAMILY, 0.6), stand("son", "f_idle", BEHIND_RIGHT, T, T_FAMILY, 0.9),
                      stand("har", "s_point" if T < T_FINAL else "s_idle", CAMERA_MAN, T, T_FAMILY)]
        else:
            people = [stand("har", "s_sit", CHAIR, T, T_CODA)]
        draw_all(f, people, pl)
        return reframe(f, MID_FAMILY) if T_CLOSE <= T < T_FINAL else f

    title = title_mask(brief, G)
    state = {"last": None, "scene": None, "at": 0.0}
    SCENES = [(T_BRIDE, "street", street), (T_STREET, "studio", studio), (T_DARK, "street", street),
              (T_HIT, "darkroom", darkroom), (T_FAMILY, "studio", studio), (T_DEVELOP, "evening", evening),
              (T_CODA, "darkroom", darkroom)]

    def scene_at(T):
        for end, name, fn in SCENES:
            if T < end:
                return name, fn
        return "evening", evening

    def draw(i, t, T):
        name, builder = scene_at(T)
        f = builder(T)
        mid = (T_SAD <= T < T_DARK) or (T_CLOSE <= T < T_FINAL)
        key = (name, mid, name == "studio" and T >= T_GIRL, name == "evening" and T >= T_CODA)
        if key != state["scene"]:
            state["scene"], state["at"] = key, T
        u = (T - state["at"]) / 0.2
        if u < 1 and state["last"] is not None:
            hide = bayer > u
            f[hide] = state["last"][hide]
        flash_and_print(f, T)
        if 1.0 <= T < 7.2:
            keep = title & (bayer < min(1, (T - 1.0) / 0.3, (7.2 - T) / 0.3))
            f[keep] = INK
        caps.draw(f, T)
        if T < 0.6:
            f[bayer > T / 0.6] = paper
        left = ctx["end"] - T
        if left < 1.2:
            f[bayer > left / 1.2] = paper
        state["last"] = np.array(f, np.uint8)
        return f.astype(np.uint8)

    return draw
