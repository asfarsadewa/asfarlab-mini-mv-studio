# Linha Direta: Tras-os-Montes, 1988. Dona Lurdes runs the manual telephone exchange of a granite mountain village.
# Every Sunday night Ti Rosa, who cannot read, comes to call her son Manel in Paris, and Lurdes puts the call through.
# The exchange goes automatic. The switchboard leaves on an ox cart, and a phone box stands in the square. On the last
# night Lurdes paints the number on a card and guides Rosa's finger through the dial. On the next Sunday Rosa dials alone.
# The plates never move. A mid shot is a locked camera on part of a plate, scaled with nearest pixels.
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, title_mask
from studio_paths import font_path

# Stage spots in plate pixels. The square plates share one layout. So do the two room plates.
DOOR_FROM, DOOR = (232, 292), (112, 242)
AT_BOX, BESIDE_BOX = (272, 298), (252, 296)
WATCH, CART_WATCH, BOX_WATCH = (104, 240), (196, 262), (236, 286)
BOARD, BENCH, BOOTH, ROOM_MID = (164, 262), (242, 255), (114, 247), (176, 266)
ROOM_FROM = (150, 292)

MID_BENCH = (186, 190, 302, 266, 3)
MID_BOARD = (122, 186, 238, 262, 3)
MID_BOOTH = (58, 170, 174, 246, 3)
MID_BOX = (212, 232, 328, 308, 3)


class Lyrics(Captions):
    """Three caption rows: the sung Portuguese, then Simplified Chinese, then Bahasa Indonesia."""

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
        b = beats[np.argmin(np.abs(beats - t))]
        return float(b) if abs(b - t) < 1.0 else t

    T_ROOM, T_SIT, T_MEMORY, T_CORDS = beat(9.2), beat(14.0), beat(18.4), beat(22.8)
    T_CALL, T_CRY, T_LETTER, T_CARD = beat(31.6), beat(36.8), beat(41.3), beat(46.0)
    T_HIT, T_ARRIVE, T_GUIDE, T_LINE, T_WIDE = brief["hit"], beat(57.0), beat(60.0), beat(64.8), beat(67.6)
    T_CART, T_CORDS_CUT, T_BOX, T_NAME = beat(68.8), beat(73.8), beat(78.4), beat(83.0)
    T_BRIDGE, T_ALONE_MID, T_FINAL = beat(87.6), beat(92.4), beat(96.9)
    T_DIAL, T_TALK, T_WITHOUT = beat(102.5), beat(106.3), beat(110.9)

    def plate(name):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        d[is_paper] = paper
        occ = Occlusion(root, name) if shapes.get(name) else None
        return {"name": name, "day": d, "paper": is_paper, "occ": occ}

    P = {n: plate(n) for n in ["square_night", "square_cart", "square_box", "square_box_night", "exchange", "exchange_empty"]}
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

    # --- Sunday night. Rosa crosses the square to the lit door of the exchange. ---
    def arrival(T):
        pl = P["square_night"]
        f = pl["day"].copy()
        draw_all(f, [walk("rosa", "s_walk_in", DOOR_FROM, DOOR, 1.0, T_ROOM, T, fade_in=0.6, fade_out=0.6)], pl)
        return f

    # --- The exchange. Lurdes works the board, standing. Rosa waits on the bench, then takes the call in the booth. ---
    def exchange(T):
        pl = P["exchange"]
        f = pl["day"].copy()
        people = []
        if T < T_LETTER:
            people.append(stand("lurdes", "x_work", BOARD, T, T_ROOM))
        if T < T_SIT:
            people.append(walk("rosa", "x_walk", ROOM_FROM, BENCH, T_ROOM, T_SIT, T, fade_in=0.5))
        elif T < T_CALL:
            people.append(stand("rosa", "x_sit", BENCH, T, T_SIT))
        elif T < T_CRY:
            people.append(stand("rosa", "x_phone", BOOTH, T, T_CALL))
        elif T < T_LETTER:
            people.append(stand("rosa", "x_sad", BOOTH, T, T_CRY))
        else:
            people.append(stand("lurdes", "x_sad", ROOM_MID, T, T_LETTER))
        draw_all(f, people, pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    def mid_box(T):
        if T_MEMORY <= T < T_CORDS:
            return MID_BENCH
        if T_CORDS <= T < T_CALL:
            return MID_BOARD
        if T_CRY <= T < T_LETTER:
            return MID_BOOTH
        if T_GUIDE <= T < T_WIDE or T_TALK <= T < T_WITHOUT:
            return MID_BOX
        if T_NAME <= T < T_BRIDGE:
            return MID_BOX
        if T_ALONE_MID <= T < T_FINAL:
            return MID_BENCH
        return None

    # --- The card. Lurdes paints the number in large digits, one digit at a time, on the paper. ---
    ROWS = ["00 33 1", "42 78 9"]
    digit_font = ImageFont.truetype(font_path("msgothic.ttc"), 24)

    def card(T):
        f = np.empty((G, G, 3), np.uint8)
        f[:] = paper
        w, h = 236, 132
        x0, y0 = (G - w) // 2, 64
        f[y0 + 4:y0 + h + 4, x0 + 4:x0 + w + 4] = (214, 205, 190)
        f[y0:y0 + h, x0:x0 + w] = (242, 234, 214)
        chars = sum(len(r.replace(" ", "")) for r in ROWS)
        shown = int(np.clip((T - T_CARD) / max(T_HIT - 0.8 - T_CARD, 0.1), 0, 1) * chars + 0.999)
        im = Image.new("L", (w // 2, h // 2), 0)
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        left = shown
        for k, row in enumerate(ROWS):
            text = ""
            for c in row:
                if c != " ":
                    if left <= 0:
                        break
                    left -= 1
                text += c
            tw = digit_font.getlength(row)
            d.text(((w // 2 - tw) // 2, 6 + 30 * k), text, font=digit_font, fill=255)
        ink = np.asarray(im).repeat(2, axis=0).repeat(2, axis=1) > 0
        region = f[y0:y0 + h, x0:x0 + w]
        region[ink] = (30, 26, 34)
        return f

    # --- The last night. The two women walk to the new phone box. Lurdes guides Rosa's finger through the dial. ---
    def last_night(T):
        pl = P["square_box_night"]
        f = pl["day"].copy()
        if T < T_ARRIVE:
            people = [walk("rosa", "s_walk", DOOR, AT_BOX, T_HIT, T_ARRIVE, T),
                      walk("lurdes", "s_walk", (DOOR[0] - 10, DOOR[1] - 2), BESIDE_BOX, T_HIT, T_ARRIVE, T)]
        elif T < T_LINE:
            people = [stand("rosa", "s_dial", AT_BOX, T, T_ARRIVE), stand("lurdes", "s_offer", BESIDE_BOX, T, T_ARRIVE)]
        else:
            people = [stand("rosa", "s_phone", AT_BOX, T, T_LINE), stand("lurdes", "s_idle", BESIDE_BOX, T, T_LINE)]
        draw_all(f, people, pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- The switchboard leaves on an ox cart. ---
    def cart(T):
        pl = P["square_cart"]
        f = pl["day"].copy()
        draw_all(f, [stand("lurdes", "s_sad", CART_WATCH, T, T_CART)], pl)
        return f

    # --- The empty room. Cut cords on the floor. Later she sits alone on the bench. ---
    def empty(T):
        pl = P["exchange_empty"]
        f = pl["day"].copy()
        if T < T_BOX:
            p = stand("lurdes", "x_sad", ROOM_MID, T, T_CORDS_CUT)
        else:
            p = stand("lurdes", "x_sit", BENCH, T, T_BRIDGE)
        draw_all(f, [p], pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- The new phone box by day. It does not know her name. ---
    def box_day(T):
        pl = P["square_box"]
        f = pl["day"].copy()
        draw_all(f, [stand("lurdes", "s_idle", BOX_WATCH, T, T_BOX)], pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    # --- The next Sunday. Rosa walks to the box alone and dials. Lurdes watches from her door, then goes in. ---
    def sunday(T):
        pl = P["square_box_night"]
        f = pl["day"].copy()
        if T < T_DIAL:
            rosa = walk("rosa", "s_walk", DOOR, AT_BOX, T_FINAL, T_DIAL, T)
        elif T < T_TALK:
            rosa = stand("rosa", "s_dial", AT_BOX, T, T_DIAL)
        else:
            rosa = stand("rosa", "s_phone", AT_BOX, T, T_TALK)
        gone = float(np.clip((T_WITHOUT + 1.6 - T) / 1.6, 0, 1))
        draw_all(f, [rosa, stand("lurdes", "s_idle", WATCH, T, T_FINAL, rev=gone)], pl)
        box = mid_box(T)
        return reframe(f, box) if box else f

    title = title_mask(brief, G)
    state = {"last": None, "scene": None, "at": 0.0}
    SCENES = [(T_ROOM, "arrival", arrival), (T_CARD, "exchange", exchange), (T_HIT, "card", card), (T_CART, "last_night", last_night),
              (T_CORDS_CUT, "cart", cart), (T_BOX, "empty", empty), (T_BRIDGE, "box_day", box_day),
              (T_FINAL, "empty", empty)]

    def scene_at(T):
        for end, name, fn in SCENES:
            if T < end:
                return name, fn
        return "sunday", sunday

    def draw(i, t, T):
        name, builder = scene_at(T)
        f = builder(T)
        key = (name, mid_box(T))
        if key != state["scene"]:
            state["scene"], state["at"] = key, T
        u = (T - state["at"]) / 0.2
        if u < 1 and state["last"] is not None:
            hide = bayer > u
            f[hide] = state["last"][hide]
        if 1.0 <= T < 6.2:
            keep = title & (bayer < min(1, (T - 1.0) / 0.3, (6.2 - T) / 0.3))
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
