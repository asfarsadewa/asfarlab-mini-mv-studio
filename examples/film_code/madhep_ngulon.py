# Madhep Ngulon: Semarang and Suriname, 1904 to 2004. Ginah signs a five-year plantation contract for Suriname and
# leaves her baby son Karto with her mother. She never comes home. Every dusk she faces west, toward Java, and sings
# her lullaby. In Java, Karto grows old on a bamboo bench and faces west, where the ship went. The world is round, so
# each faces the other. In 2004 her great-granddaughter Sarni finds him and sings the lullaby. He knows the next line.
# Screen direction: in Java, west is screen right. In Suriname, west is screen left. So a cut between them puts mother
# and son face to face. The village plate is mirrored for this. The sun is drawn on the paper on the west side.
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pixkit import INK, Captions, Occlusion, Sprite, bayer_field, contact_shadow, title_mask
from studio_paths import font_path

# Stage spots in plate pixels. Read from plate_grid.py over each plate.
# The harbour. The quay spans x 40..200, y 205..250. The water fills the right half.
MBAH = (122, 238)
GINAH = (142, 234)
PIER = (180, 223)                      # Where the quay meets the pier. She walks here, toward the ship.
SHIP = [(286, 262), (312, 280), (350, 304)]    # The ship at the pier, then out to the west edge.
SHIP_H = 74
# The village, mirrored. The bench seat runs from (215, 236) to (268, 228). The rice fields lie to the right.
BENCH_K = (238, 247)
BENCH_S = (257, 243)
S_FROM = (176, 224)                    # Sarni comes from the house porch.
S_STAND = (272, 263)
S_VIA = (198, 272)                     # She passes in front of the bench, not through it. The seat front runs y 250..242.
# The cane yard. The barracks steps stand at x 205..225, y 212..226. The open west edge is on the left.
DOOR = (212, 230)
WEST_K = (104, 252)

MID_QUAY = (92, 196, 182, 256, 3)
MID_BENCH = (196, 196, 286, 256, 3)
MID_SARNI = (200, 214, 290, 274, 3)     # Lower, so Sarni at the bench corner stays in frame.
MID_WEST = (62, 204, 152, 264, 3)

DUSK = (1.06, 0.80, 0.70)
SKIN_DUSK = (1.04, 0.86, 0.76)
LATE = (0.86, 0.66, 0.66)
NIGHT = (0.52, 0.54, 0.72)
SUN = (238, 132, 70)
SUN_HOT = (252, 196, 120)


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
    G, brief, A, root = ctx["grid"], ctx["brief"], ctx["a"], ctx["root"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    caps = Lyrics(brief["lines"], paper)
    yy, xx = np.mgrid[0:G, 0:G]

    L = [line["from"] for line in brief["lines"]]       # L[0] is line 1.

    def plate(name, grade=None):
        d = np.asarray(Image.open(root / f"plates/{name}-360.png").convert("RGB")).copy()
        is_paper = (np.abs(d.astype(int) - paper.astype(int)).sum(axis=2) < 24) | (d.astype(int).sum(axis=2) > 720)
        if grade is not None:
            d = np.clip(d.astype(np.float32) * np.array(grade, np.float32), 0, 255).astype(np.uint8)
        d[is_paper] = paper
        return {"name": name, "day": d, "paper": is_paper, "occ": Occlusion(root, name)}

    P = {"harbour": plate("pelabuhan", DUSK), "village": plate("sawah", DUSK), "village_late": plate("sawah", LATE),
         "now": plate("sawah2000", DUSK), "now_late": plate("sawah2000", LATE),
         "cane": plate("kebon", DUSK), "cane_night": plate("kebon", NIGHT)}
    sprites = {}

    def S(folder, name):
        if (folder, name) not in sprites:
            sprites[(folder, name)] = Sprite(root, name, folder)
        return sprites[(folder, name)]

    def hold(folder, clip, spot, T, t0, mode="loop", rev=1.0):
        s = S(folder, clip)
        return (s, s.index(T - t0, mode), spot[0], spot[1], rev)

    def walk(folder, clip, a, b, t0, t1, T, rev=1.0):
        u = float(np.clip((T - t0) / (t1 - t0), 0, 1))
        spr = S(folder, clip)
        p0, p1 = spr.path(0), spr.path(spr.n - 1)
        stride = np.hypot(p1[0] - p0[0], p1[1] - p0[1])
        d = u * np.hypot(b[0] - a[0], b[1] - a[1])
        x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
        i = int(d / stride * (spr.n - 1)) % spr.n if stride >= 2 else spr.index(T - t0)
        return (spr, i, x, y, rev)

    def draw_person(f, p, pl, grade=SKIN_DUSK, shadow=True):
        s, i, x, y, rev = p
        if rev <= 0:
            return
        if shadow and rev >= 1:
            contact_shadow(f, x, y, 5, 2, 0.8, bayer, ~pl["paper"], 2, occ=pl["occ"])
        s.draw(f, i, x, y, occ=pl["occ"], bayer=bayer, reveal=rev, grade=grade)

    def draw_people(f, people, pl, grade=SKIN_DUSK, shadow=True):
        for p in sorted(people, key=lambda p: p[3]):
            draw_person(f, p, pl, grade, shadow)

    # --- The cut-outs, with a small cache. ---
    CUT = {n: np.asarray(Image.open(root / f"props/{n}.png").convert("RGBA")) for n in ("kapal", "bayi", "foto")}
    cache = {}

    def cutout(name, h, tilt=0.0, tint=None, flip=False):
        im0 = CUT[name]
        w = max(2, round(im0.shape[1] * h / im0.shape[0]))
        key = (name, h, w, int(round(tilt)), tint, flip)
        if key not in cache:
            im = Image.fromarray(im0)
            if flip:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            im = im.resize((w, h), Image.NEAREST)
            if key[3]:
                im = im.rotate(key[3], resample=Image.NEAREST, expand=True)
            a = np.asarray(im).copy()
            a[..., 3] = (a[..., 3] > 128) * 255
            if tint is not None:
                a[..., :3] = np.clip(a[..., :3] * np.array(tint, np.float32), 0, 255).astype(np.uint8)
            cache[key] = a
            if len(cache) > 300:
                cache.pop(next(iter(cache)))
        return cache[key]

    def place(f, a, x, cy, occ_mask=None, reveal=1.0, keep=None):
        """Puts a cut-out with its centre at (x, cy). Reveal below 1 dissolves it in Bayer steps."""
        h, w = a.shape[:2]
        left, top = int(round(x - w / 2)), int(round(cy - h / 2))
        ax0, ay0, ax1, ay1 = max(left, 0), max(top, 0), min(left + w, G), min(top + h, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = a[ay0 - top:ay1 - top, ax0 - left:ax1 - left]
        solid = part[..., 3] > 0
        if occ_mask is not None:
            solid &= ~occ_mask[ay0:ay1, ax0:ax1]
        if keep is not None:
            solid &= keep[ay0:ay1, ax0:ax1]
        if reveal < 1:
            solid &= bayer[ay0:ay1, ax0:ax1] < reveal
        f[ay0:ay1, ax0:ax1][solid] = part[..., :3][solid]

    def ease(u):
        u = float(np.clip(u, 0, 1))
        return u * u * (3 - 2 * u)

    def along(path, u):
        seg = [np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]
        d = u * sum(seg)
        for (a, b), n in zip(zip(path, path[1:]), seg):
            if d <= n:
                k = d / n
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
            d -= n
        return path[-1]

    def sun(f, mask, x, y, r=13, glow=1.0):
        """The setting sun, drawn only on the paper, so it sinks behind the island."""
        d = np.hypot(xx - x, yy - y)
        rim = (d <= r + 2) & (bayer < 0.5 * glow)
        f[rim & mask] = (np.array(SUN) * 0.5 + paper * 0.5).astype(np.uint8)
        f[(d <= r) & mask] = SUN
        f[(d <= r * 0.55) & mask & (bayer < 0.6)] = SUN_HOT

    # --- Scenes ---
    def harbour(T):
        pl = P["harbour"]
        f = pl["day"].copy()
        sun(f, pl["paper"], 318, 84 + 30 * ease((T - 10) / 24))
        people, ship = [], None
        ship_u = ease((T - 27.6) / 5.4)
        ship = (along(SHIP, ship_u), float(np.clip((SHIP[-1][0] - along(SHIP, ship_u)[0]) / 26, 0, 1)))
        baby_from, baby_to = None, None
        if T < L[1] + 1.0:
            people.append(hold("ginah", "g_carry", GINAH, T, 0.0))
            people.append(hold("mbah", "b_idle", MBAH, T, 0.0))
            baby = "ginah"
        elif T < L[1] + 2.8:
            # She gives the baby to her mother.
            people.append(hold("ginah", "g_idle", GINAH, T, L[1] + 1.0))
            people.append(hold("mbah", "b_carry", MBAH, T, L[1] + 1.0))
            baby = "pass"
        elif T < L[2]:
            people.append(hold("ginah", "g_idle", GINAH, T, L[1] + 1.0))
            people.append(hold("mbah", "b_carry", MBAH, T, L[1] + 1.0))
            baby = "mbah"
        else:
            people.append(hold("mbah", "b_carry", MBAH, T, L[1] + 1.0))
            baby = "mbah"
            if T < 26.6:
                people.append(walk("ginah", "g_walk", GINAH, PIER, L[2], 26.6, T,
                                   rev=float(np.clip((26.6 - T) / 0.8, 0, 1))))
        items = [("p", p[3], p) for p in people] + [("s", ship[0][1], ship)]
        for kind, _, item in sorted(items, key=lambda it: it[1]):
            if kind == "s":
                (gx, gy), rev = item
                if rev > 0:
                    a = cutout("kapal", SHIP_H, tint=DUSK, flip=True)
                    place(f, a, gx, gy - SHIP_H / 2 + 6, reveal=rev, keep=~pl["paper"])
            else:
                draw_person(f, item, pl)
        # The baby in her batik cloth.
        hands = {}
        for p in people:
            if p[0] is S("ginah", "g_carry") or p[0] is S("ginah", "g_idle"):
                hands["ginah"] = p[0].point(p[1], "right", p[2], p[3])
            if p[0] is S("mbah", "b_carry") or p[0] is S("mbah", "b_idle"):
                hands["mbah"] = p[0].point(p[1], "right", p[2], p[3])
        if baby == "pass":
            u = ease((T - (L[1] + 1.0)) / 1.8)
            (ax, ay), (bx, by) = hands["ginah"], hands["mbah"]
            bx_, by_ = ax + (bx - ax) * u, ay + (by - ay) * u - 3 * np.sin(np.pi * u)
        else:
            bx_, by_ = hands[baby]
        place(f, cutout("bayi", 6, tint=SKIN_DUSK), bx_, by_ + 1)
        return f

    def village(T, who, key="village"):
        if who in ("old", "ageing") and key == "village":
            key = "now"
        pl = P[key]
        f = pl["day"].copy()
        if who == "ageing":
            # Ninety years pass. The bamboo village becomes the edge of present-day Semarang.
            k = ease((T - (L[6] + 0.8)) / 2.6)
            f[bayer >= k] = P["village"]["day"][bayer >= k]
        set_u = ease((T - 30) / 97)
        sun(f, pl["paper"], 320, 76 + 64 * set_u)
        people = []
        if who == "young":
            people.append(hold("karto", "k_sit", BENCH_K, T, L[4]))
        elif who == "ageing":
            # The years pass on the bench. The young man fades into the old man.
            u = ease((T - (L[6] + 0.8)) / 2.6)
            people.append(hold("karto", "k_sit", BENCH_K, T, L[4], rev=1 - u))
            people.append(hold("karto_old", "o_sit", BENCH_K, T, L[6], rev=u))
        elif who == "old":
            people.append(hold("karto_old", "o_sit", BENCH_K, T, L[6]))
        elif who == "sarni":
            people.append(hold("karto_old", "o_sit", BENCH_K, T, L[6]))
            if T < 87.6:
                people.append(walk("sarni", "s_walk", S_FROM, S_VIA, L[14], 87.6, T,
                                   rev=float(np.clip((T - L[14]) / 0.5, 0, 1))))
            elif T < 90.2:
                people.append(walk("sarni", "s_walk", S_VIA, S_STAND, 87.6, 90.2, T))
            else:
                people.append(hold("sarni", "s_idle", S_STAND, T, 90.2))
        elif who == "together":
            people.append(hold("karto_old", "o_sit", BENCH_K, T, L[6]))
            people.append(hold("sarni", "s_sit", BENCH_S, T, L[17]))
        draw_people(f, people, pl, shadow=False)
        return f

    def cane(T, ghost=False, key="cane"):
        pl = P[key]
        f = pl["day"].copy()
        sun(f, pl["paper"], 40, 80 + 50 * ease((T - L[8]) / 30))
        if ghost:
            p = hold("ginah", "g_west", WEST_K, T, L[19], rev=0.45)
        elif T < 58.4:
            p = walk("ginah", "g_walk_k", DOOR, WEST_K, L[8], 58.4, T, rev=float(np.clip((T - L[8]) / 0.5, 0, 1)))
        elif T < 79.6:
            p = hold("ginah", "g_west", WEST_K, T, 58.4)
        else:
            # Over the long last note she is gone. The yard grows dark.
            p = hold("ginah", "g_west", WEST_K, T, 58.4, rev=1 - ease((T - 79.6) / 4.6))
        draw_person(f, p, pl, shadow=not ghost)
        return f

    def cane_fade(T):
        f = cane(T)
        g = cane(T, key="cane_night") if T >= 80.0 else f
        k = ease((T - 80.0) / 5.0)
        if k > 0:
            f[bayer < k] = g[bayer < k]
        return f

    def panel(f, box):
        """The insert frame: part of a plate, scaled with nearest pixels. Returns the frame and its origin."""
        bx0, by0, bx1, by1, k = box
        crop = f[by0:by1, bx0:bx1].repeat(k, axis=0).repeat(k, axis=1)
        h, w = crop.shape[:2]
        out = np.empty_like(f)
        out[:] = paper
        ox, oy = (G - w) // 2, max(40, (290 - h) // 2)
        out[oy - 2:oy + h + 2, ox - 2:ox + w + 2] = (58, 48, 44)
        out[oy:oy + h, ox:ox + w] = crop
        return out, ox, oy, w, h

    def split(T, left, right):
        """Two inserts side by side: the son on the left faces right, the mother on the right faces left.
        One sun sinks between them."""
        out = np.empty((G, G, 3), np.uint8)
        out[:] = paper
        sun(out, np.ones((G, G), bool), 180, 46 + 66 * ease((T - L[10]) / 20))
        for f, (bx0, by0), ox in ((left, (198, 198), 8), (right, (66, 204), 186)):
            crop = f[by0:by0 + 70, bx0:bx0 + 83].repeat(2, axis=0).repeat(2, axis=1)
            oy = 96
            out[oy - 2:oy + 142, ox - 2:ox + 168] = (58, 48, 44)
            out[oy:oy + 140, ox:ox + 166] = crop
        return out

    def insert_photo(T):
        out, ox, oy, w, h = panel(village(T, "sarni", "now_late"), MID_BENCH)
        a = cutout("foto", 150, tilt=2 * np.sin(T * 0.8), tint=(1.02, 0.94, 0.86))
        place(out, a, ox + w // 2, oy + h // 2 + 4 - 6 * ease((T - L[16]) / 3))
        keep = np.zeros((G, G), bool)
        keep[oy - 2:oy + h + 2, ox - 2:ox + w + 2] = True
        out[~keep] = paper
        return out

    SCENES = [
        (L[4], "harbour", harbour),
        (L[6], "young", lambda T: village(T, "young")),
        (L[8], "ageing", lambda T: village(T, "ageing" if T < L[7] else "old")),
        (L[10], "cane", lambda T: cane(T)),
        (L[11], "split", lambda T: split(T, village(T, "old"), cane(T))),
        (L[12], "son", lambda T: village(T, "old")),
        (L[14], "cane_fade", cane_fade),
        (L[16], "sarni", lambda T: village(T, "sarni", "now_late")),
        (L[17], "photo", insert_photo),
        (L[19], "together", lambda T: village(T, "together", "now_late")),
        (L[20], "split_end", lambda T: split(T, village(T, "together", "now_late"), cane(T, ghost=True, key="cane_night"))),
        (1e9, "end", lambda T: village(T, "together", "now_late")),
    ]

    def scene_at(T):
        start = 0.0
        for end, name, fn in SCENES:
            if T < end:
                return name, fn, start
            start = end
        return SCENES[-1][1], SCENES[-1][2], start

    def mid_box(name, T):
        if name == "harbour" and L[1] <= T < L[2]:
            return MID_QUAY
        if name == "young" and L[5] <= T < L[6]:
            return MID_BENCH
        if name == "cane" and L[9] <= T:
            return MID_WEST
        if name == "sarni" and L[15] <= T:
            return MID_SARNI
        if name == "together" and L[18] <= T:
            return MID_BENCH
        return None

    title = title_mask(brief, G)
    state = {"last": None, "scene": None, "at": 0.0}

    def draw(i, t, T):
        name, builder, start = scene_at(T)
        f = builder(T)
        box = mid_box(name, T)
        if box:
            f = panel(f, box)[0]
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
        left = ctx["end"] - T
        if left < 1.5:
            f[bayer > left / 1.5] = paper
        state["last"] = np.array(f, np.uint8)
        return f.astype(np.uint8)

    return draw
