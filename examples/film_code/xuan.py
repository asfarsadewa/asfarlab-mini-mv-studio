# 悬. Shanghai, 2010. Lao Zhou cleans the glass of a new tower from a plank on one rope.
# Each morning he writes 早 in the dust on the glass, then wipes it clean. On his last day a clerk inside answers.
# Plates: waimian (the tower at dawn), bangong (one office floor behind its glass wall), wuding (the roof at six).
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import (INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, ease, font_path,
                    path_length, text_mask, title_mask)

# Shots in song seconds.
SHOTS = [("tower", 0.0), ("office", 16.6), ("tower", 35.0), ("office", 50.2), ("roof", 54.6),
         ("office", 65.4), ("tower", 87.2), ("office", 93.0), ("dusk", 97.4)]

# The glass wall of the office plate, read from its grid. Mullions are the frame columns.
GLASS = [(150, 268), (331, 179), (331, 251), (152, 326)]
MULLIONS = [152, 169, 189, 209, 229, 249, 270, 290, 310, 330]
GLASS_ALPHA = 0.45

# The tower: the davit tip and the line Zhou hangs on.
DAVIT = (286, 148)
ZHOU_TOWER_X = 279

# The office: Zhou outside the glass, the clerk inside it.
ZHOU_AT = (272, 272)
YU_DESK, YU_GLASS = (200, 254), (236, 272)
MARK_ZHOU = (256, 238)
MARK_YU = (246, 244)
WORKERS = {"o1": (96, 278), "o2": (126, 292), "o3": (66, 262)}

# The roof: Zhou walks from the stair door to the davits. The crew stands at the edge.
DOOR, EDGE = (138, 196), (226, 240)
CREW = {"c1": (262, 232), "c2": (206, 232)}

PLANK = np.array((126, 88, 52), np.uint8)
ROPE = np.array((70, 66, 72), np.uint8)


def shot_at(T):
    name, t0 = SHOTS[0]
    for n, s in SHOTS:
        if T >= s:
            name, t0 = n, s
    return name, t0


def line(f, a, b, colour):
    """A 1-pixel line from a to b, such as a rope."""
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
    xs = np.round(np.linspace(a[0], b[0], n)).astype(int)
    ys = np.round(np.linspace(a[1], b[1], n)).astype(int)
    ok = (xs >= 0) & (xs < f.shape[1]) & (ys >= 0) & (ys < f.shape[0])
    f[ys[ok], xs[ok]] = colour


def walk_pace(spr, path, secs):
    """Seconds of clip per film second, so the legs match the ground. A pace outside 0.7 to 2.05 looks wrong."""
    pace = path_length(path) / spr.speed() / secs
    assert 0.7 <= pace <= 2.05, f"{spr.name}: the clip plays at {pace:.2f} times its speed"
    return pace


def make(ctx):
    root, brief, G = Path(ctx["root"]), ctx["brief"], ctx["grid"]
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)
    plates = {n: np.asarray(Image.open(root / "plates" / f"{n}-360.png").convert("RGB")) for n in ("waimian", "bangong", "wuding")}
    # The painted paper is a little lighter than the brief paper. Read it from the corner of each plate.
    ground = {n: (np.abs(p.astype(int) - p[2, 2].astype(int)).sum(axis=2) > 6) for n, p in plates.items()}
    roof_occ = Occlusion(root, "wuding")
    title = title_mask(brief, G)
    caps = Captions(brief["lines"], paper, top_font=(font_path("msyh.ttc"), 15))

    # The dusk plate: the tower in a low red light. Paper stays paper.
    dusk = plates["waimian"].astype(np.float32) * np.array([0.86, 0.66, 0.66], np.float32)
    dusk = np.where(ground["waimian"][..., None], dusk, plates["waimian"]).astype(np.uint8)

    # The glass layer of the office: 0 off the glass, GLASS_ALPHA on a pane, 1 on a mullion.
    m = Image.new("L", (G, G), 0)
    from PIL import ImageDraw
    ImageDraw.Draw(m).polygon(GLASS, fill=255)
    pane = np.asarray(m) > 0
    glass_a = np.where(pane, GLASS_ALPHA, 0.0).astype(np.float32)
    for x in MULLIONS:
        glass_a[:, x - 1:x + 1][pane[:, x - 1:x + 1]] = 1.0

    # 早 in the dust: the finger clears the dust, so the stroke shows darker glass.
    def glyph(cx, cy, size, mirror=False):
        g = text_mask("早", G, 0, 0, size)
        ys, xs = np.nonzero(g)
        g = g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        if mirror:
            g = g[:, ::-1]
        out = np.zeros((G, G), bool)
        h, w = g.shape
        y0, x0 = int(cy - h / 2), int(cx - w / 2)
        out[y0:y0 + h, x0:x0 + w] = g
        return out, y0, h

    zao_zhou, zz_y0, zz_h = glyph(*MARK_ZHOU, 14)
    zao_yu, zy_y0, zy_h = glyph(*MARK_YU, 14, mirror=True)
    yy, xx = np.mgrid[0:G, 0:G]
    dust = np.hypot((xx - MARK_ZHOU[0]) / 13.0, (yy - MARK_ZHOU[1]) / 13.0)
    fog = np.hypot((xx - MARK_YU[0]) / 13.0, (yy - MARK_YU[1]) / 13.0)

    S = {k: Sprite(root, k, "zhou") for k in ("zh_tiny", "zh_wipe", "zh_scrawl", "zh_walk_dr", "zh_crouch", "zh_idle")}
    Y = {k: Sprite(root, k, "yu") for k in ("yu_idle", "yu_walk_dr", "yu_breath")}
    O = {o: {k: Sprite(root, f"{o}_{k}", o) for k in ("idle", "laugh", "count")} for o in WORKERS}
    C = {c: {k: Sprite(root, f"{c}_{k}", c) for k in ("pull", "crouch", "idle")} for c in CREW}

    roof_path = [DOOR, EDGE]
    roof_walk = (54.8, 60.4)
    roof_pace = walk_pace(S["zh_walk_dr"], roof_path, roof_walk[1] - roof_walk[0])
    yu_path = [YU_DESK, YU_GLASS]
    yu_walk = (65.6, 67.7)
    yu_pace = walk_pace(Y["yu_walk_dr"], yu_path, yu_walk[1] - yu_walk[0])

    def reveal_rows(mask, y0, h, u):
        """Strokes appear from the top row down, as a hand writes."""
        return mask & (yy < y0 + h * float(np.clip(u, 0, 1)))

    def zhou_mark_state(T):
        # Each morning: written over the pre-chorus, wiped over the next line. On the last day it stays.
        if 25.8 <= T < 33.2:
            return ease((T - 26.2) / 3.2), 1 - ease((T - 30.8) / 2.2)
        if T >= 65.5:
            return ease((T - 65.6) / 1.9), 1.0
        return 0.0, 0.0

    def draw_marks(f, T):
        write, keep = zhou_mark_state(T)
        if write > 0 and keep > 0:
            # The pane holds a film of grey dust. His finger clears the strokes, so they show the glass.
            dm = (bayer < keep * np.clip((1 - dust) * 2.6, 0, 1)) & pane
            dm &= ~reveal_rows(zao_zhou, zz_y0, zz_h, write)
            f[dm] = (f[dm] * 0.3 + np.array([206, 200, 186]) * 0.7).astype(np.uint8)
        if T >= 67.8:
            # The clerk breathes on the glass. The fog fades in, then holds, faint.
            # Her finger clears the fog, so her strokes show the glass through it.
            mist = ease((T - 67.8) / 1.2)
            fm = (bayer < mist * np.clip((1 - fog) * 2.6, 0, 1)) & pane
            if T >= 74.3:
                fm &= ~reveal_rows(zao_yu, zy_y0, zy_h, (T - 74.4) / 2.0)
            f[fm] = (f[fm] * 0.35 + np.array([238, 240, 242]) * 0.65).astype(np.uint8)

    def through_glass(f, before):
        """Inside people sit behind the glass: blend them toward the plate by the glass layer."""
        a = glass_a[..., None]
        return (f.astype(np.float32) * (1 - a) + before.astype(np.float32) * a).astype(np.uint8)

    def hang(f, x, y, lean=0.0, top=None):
        """The plank under Zhou's feet, two short lines to a ring and the rope up."""
        f[y:y + 2, x - 7:x + 8] = PLANK
        f[y + 2, x - 7:x + 8] = INK
        ring = (x + lean, y - 34)
        line(f, (x - 7, y), ring, ROPE)
        line(f, (x + 7, y), ring, ROPE)
        # The rope fades out above the glass, so the island keeps its empty paper.
        n = 200
        rx = np.round(np.linspace(ring[0], x + lean * 4, n)).astype(int)
        ry = np.round(np.linspace(ring[1], 60, n)).astype(int)
        keep = bayer[ry, rx] < np.clip((ry - 120) / 60.0, 0, 1)
        f[ry[keep], rx[keep]] = ROPE

    def tower(f, T, base, empty=False):
        f[:] = base
        if T < 16.6:
            y, sway = 172 + 14 * ease(T / 16.6), 0.0
        elif T < 87.2 or empty:
            u = (T - 35.0) / 15.2 if not empty else 0.4
            y = 200 + 18 * ease(u)
            amp = 2.6 if not empty else 3.4 * (1 - 0.6 * ease((T - 97.4) / 12))
            sway = amp * np.sin(2 * np.pi * T / 3.4) * (ease((T - 38.8) / 1.5) if not empty else 1)
        else:
            y, sway = 226 + 6 * ease((T - 87.2) / 5.8), 1.4 * np.sin(2 * np.pi * T / 3.6)
        x = ZHOU_TOWER_X + sway
        xi, yi = int(round(x)), int(round(y))
        line(f, DAVIT, (xi, yi - 9), ROPE)
        f[yi, xi - 2:xi + 3] = PLANK
        if not empty:
            spr = S["zh_tiny"]
            spr.draw(f, spr.index(T, "loop"), x, yi)

    def office(f, T):
        f[:] = plates["bangong"]
        before = f.copy()
        # The workers face away from the glass. They laugh at their own talk on two lines.
        for o, (x, y) in WORKERS.items():
            laugh = (50.3 <= T < 54.6) or (79.2 <= T < 82.6)
            kind = "laugh" if laugh and o != "o2" else ("count" if o == "o1" else "idle")
            spr = O[o][kind]
            contact_shadow(f, x, y, 6, 2, 0.6, bayer, ground["bangong"])
            spr.draw(f, spr.index(T + 0.7 * list(WORKERS).index(o), "loop"), x, y)
        # The clerk: from the last day on, she leaves her desk and comes to the glass.
        if T >= 65.4:
            if T < yu_walk[0]:
                spr, p, i = Y["yu_idle"], YU_DESK, Y["yu_idle"].index(T, "loop")
            elif T < yu_walk[1]:
                u = (T - yu_walk[0]) / (yu_walk[1] - yu_walk[0])
                spr, p = Y["yu_walk_dr"], along(yu_path, u)
                i = spr.index((T - yu_walk[0]) * yu_pace, "loop")
            elif 67.8 <= T < 77.0:
                spr, p = Y["yu_breath"], YU_GLASS
                i = spr.index(T - 67.8, "loop")
            else:
                spr, p, i = Y["yu_idle"], YU_GLASS, Y["yu_idle"].index(T, "loop")
            contact_shadow(f, p[0], p[1], 6, 2, 0.6, bayer, ground["bangong"])
            spr.draw(f, i, p[0], p[1])
        f[:] = through_glass(f, before)
        draw_marks(f, T)
        # Zhou hangs outside the glass, in front of it.
        x, y = ZHOU_AT
        write_now = (25.8 <= T < 30.6) or (65.4 <= T < 67.8)
        spr = S["zh_scrawl"] if write_now else S["zh_wipe"]
        if T >= 77.0:
            spr = S["zh_wipe"] if T < 93.0 else S["zh_scrawl"]
        hang(f, x, y)
        spr.draw(f, spr.index(T, "pingpong" if spr is S["zh_scrawl"] else "loop"), x, y)

    def roof(f, T):
        f[:] = plates["wuding"]
        for c, (x, y) in CREW.items():
            kind = "pull" if c == "c1" and T < 61.2 else ("crouch" if c == "c2" and 56.9 <= T < 61.2 else "idle")
            spr = C[c][kind]
            contact_shadow(f, x, y, 6, 2, 0.6, bayer, ground["wuding"], occ=roof_occ)
            spr.draw(f, spr.index(T + (0.9 if c == "c2" else 0), "loop"), x, y, occ=roof_occ)
        if T < roof_walk[0]:
            spr, p, i = S["zh_idle"], DOOR, S["zh_idle"].index(T, "loop")
        elif T < roof_walk[1]:
            u = (T - roof_walk[0]) / (roof_walk[1] - roof_walk[0])
            spr, p = S["zh_walk_dr"], along(roof_path, u)
            i = spr.index((T - roof_walk[0]) * roof_pace, "loop")
        elif T < 62.6:
            spr, p, i = S["zh_crouch"], EDGE, S["zh_crouch"].index(T - roof_walk[1], "pingpong")
        else:
            spr, p, i = S["zh_idle"], EDGE, S["zh_idle"].index(T, "loop")
        contact_shadow(f, p[0], p[1], 6, 2, 0.6, bayer, ground["wuding"], occ=roof_occ)
        spr.draw(f, i, p[0], p[1], occ=roof_occ)

    def draw(i, t, T):
        f = np.empty((G, G, 3), np.uint8)
        name, _ = shot_at(T)
        if name == "tower":
            tower(f, T, plates["waimian"])
        elif name == "dusk":
            # His last day is over. The rope still hangs on the tower, and the wind still moves it.
            tower(f, T, dusk, empty=True)
        elif name == "office":
            office(f, T)
        else:
            roof(f, T)
        if T < 5.6:
            fade = 1 - ease((T - 4.6) / 1.0)
            tm = title & (bayer < fade)
            f[tm] = INK
        caps.draw(f, T)
        return f

    return draw
