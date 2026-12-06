# Piringan Hitam. Batavia, 1928 to 1930. Rasmini sells gramophone records at Pasar Baru.
# A song without words reaches her through the windows of a house in Kramat. Her shop sells its record.
# The police take every record. She keeps one and plays it at night for her brother, with a pillow over the horn.
# The film is black and white with tape, tube and radio sound. The close-up of the turning record opens and closes it.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import Sprite, Occlusion, Captions, contact_shadow, bayer_field, ease, title_mask, font_path, small_flame, along, INK

G = 360

# Shots: (start, plate).
SHOTS = [(0.0, "piring"), (8.2, "toko"), (25.0, "gedung"), (32.9, "toko"), (40.2, "piring"), (45.7, "toko"),
         (66.8, "toko_kosong"), (91.6, "kamar"), (121.0, "piring")]

# The record in the close-up, read from the plate grid.
REC = (170, 204)
LABEL = (20, 11)
# The shop.
GRAMO = (118, 200)
DOOR = (300, 272)
# The back room.
HORN = (192, 198, 216, 224)
LAMP = (271, 172)


def make(ctx):
    root = Path(ctx["root"])
    brief = ctx["brief"]
    beats = np.array(json.loads((root / "music" / "take_b.analysis.json").read_text())["beats"])
    bayer = bayer_field(G)
    names = ("piring", "toko", "toko_kosong", "gedung", "kamar")
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in names}
    paper = plates["toko"][2, 2].copy()
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {k: Occlusion(root, k) for k in ("toko", "toko_kosong", "kamar")}
    S = lambda hero, name: Sprite(root, name, hero)
    r = {n: S("rasmini", f"r_{n}") for n in ("idle", "crank", "offer", "fox", "sweep", "sad", "kneel", "sit", "listen")}
    a = {n: S("adik", f"a_{n}") for n in ("idle", "groove", "sit")}
    p = {n: S("polisi", f"p_{n}") for n in ("walk", "idle", "offer", "carry")}
    t = {n: S("tamu", f"t_{n}") for n in ("walk", "idle", "count", "out")}
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)
    yy, xx = np.mgrid[0:G, 0:G]
    # The warm window light of the Kramat house: bright, warm pixels on the plate.
    gp = plates["gedung"].astype(np.int32)
    windows = (gp[..., 0] > 190) & (gp[..., 0] - gp[..., 2] > 60) & (yy > 170) & (yy < 250)

    def walk(sprite, start, end, t0, T):
        """Walk from start to end at the pace of the legs, from time t0. Returns the point and the frame."""
        dist = float(np.hypot(end[0] - start[0], end[1] - start[1]))
        u = (T - t0) * sprite.speed() / dist
        return along([start, end], u), sprite.index(T - t0), u >= 1

    def person(f, sprite, i, x, y, o, g, shadow=(8, 3)):
        contact_shadow(f, x, y, shadow[0], shadow[1], 0.6, bayer, g, occ=o)
        sprite.draw(f, i, x, y, occ=o)

    def record(f, T, spin):
        """The record turns at 78 turns a minute. A dark mark on the label shows the turn."""
        cx, cy = REC
        ang = T * 2 * np.pi * 1.3 * spin
        for k in range(3):
            px = int(round(cx + np.cos(ang + k * 0.12) * (LABEL[0] - 6)))
            py = int(round(cy + np.sin(ang + k * 0.12) * (LABEL[1] - 4)))
            f[py:py + 2, px:px + 2] = (96, 70, 44)
        # A soft glint runs round the grooves.
        for k in range(14):
            g = ang * 0.5 + k * 0.03
            px = int(round(cx + np.cos(g) * 52))
            py = int(round(cy + np.sin(g) * 30))
            if spin and bayer[py, px] < 0.6:
                f[py, px] = (150, 140, 150)

    def shop(f, T, empty):
        key = "toko_kosong" if empty else "toko"
        f[:] = plates[key]
        g, o = ground[key], occ[key]
        if not empty:
            if T < 32.9:
                # Verse 1. She winds the gramophone. A customer comes in, pays and leaves.
                if T < 12.5:
                    person(f, r["crank"], r["crank"].index(T - 8.2, "pingpong"), 150, 244, o, g)
                elif T < 20.7:
                    person(f, r["offer"], r["offer"].index(T - 12.5, "pingpong"), 155, 246, o, g)
                else:
                    person(f, r["idle"], r["idle"].index(T - 20.7, "pingpong"), 155, 246, o, g)
                if T < 8.6:
                    pass
                elif T < 14.0:
                    (x, y), i, done = walk(t["walk"], DOOR, (205, 252), 8.6, T)
                    if done:
                        person(f, t["idle"], t["idle"].index(T - 8.6, "pingpong"), 205, 252, o, g)
                    else:
                        person(f, t["walk"], i, x, y, o, g)
                elif T < 20.7:
                    person(f, t["count"], t["count"].index(T - 14.0, "pingpong"), 205, 252, o, g)
                else:
                    (x, y), i, done = walk(t["out"], (205, 252), (320, 274), 20.7, T)
                    if not done:
                        person(f, t["out"], i, x, y, o, g)
            elif T < 52.4:
                # Chorus 1. The new record plays. She dances alone. Her brother dances by the gramophone.
                person(f, r["fox"], r["fox"].index(T - 32.9, "loop"), 175, 262, o, g)
                person(f, a["groove"], a["groove"].index(T - 32.9, "loop"), 222, 276, o, g, (6, 2))
            else:
                # The officer comes in with a letter. He takes the records.
                rs = r["idle"] if T < 62.1 else r["sad"]
                person(f, rs, rs.index(T - 52.4, "pingpong"), 165, 250, o, g)
                if T < 53.0:
                    pass
                elif T < 58.0:
                    (x, y), i, done = walk(p["walk"], DOOR, (228, 256), 53.0, T)
                    if done:
                        person(f, p["idle"], p["idle"].index(T - 53.0, "pingpong"), 228, 256, o, g)
                    else:
                        person(f, p["walk"], i, x, y, o, g)
                elif T < 62.1:
                    person(f, p["offer"], p["offer"].index(T - 58.0, "pingpong"), 228, 256, o, g)
                else:
                    # He carries the records out through the door.
                    (x, y), i, done = walk(p["carry"], (228, 256), DOOR, 62.1, T)
                    if not done:
                        person(f, p["carry"], i, x, y, o, g)
        else:
            # The empty shop. She sweeps the torn sleeves, then stands still. Her brother comes to her.
            if T < 74.9:
                person(f, r["sweep"], r["sweep"].index(T - 66.8, "loop"), 170, 262, o, g)
            elif T < 87.1:
                person(f, r["sad"], r["sad"].index(T - 74.9, "pingpong"), 165, 256, o, g)
            else:
                person(f, r["idle"], r["idle"].index(T - 87.1, "pingpong"), 165, 256, o, g)
                person(f, a["idle"], a["idle"].index(T - 87.1, "pingpong"), 196, 266, o, g, (6, 2))

    def street(f, T):
        """The Kramat house at night. The windows glow on the beat of the violin."""
        f[:] = plates["gedung"]
        g = ground["gedung"]
        past = beats[beats <= T]
        k = float(np.exp(-(T - past[-1]) * 5)) if len(past) else 0
        m = windows & (bayer < 0.35 * k)
        f[m] = np.clip(f[m].astype(np.int32) + 40, 0, 255).astype(np.uint8)
        person(f, r["listen"], r["listen"].index(T - 25.0, "pingpong"), 120, 300, None, g, (6, 2))

    def back_room(f, T):
        f[:] = plates["kamar"]
        g, o = ground["kamar"], occ["kamar"]
        small_flame(f, *LAMP, T, 5)
        # The pillow over the horn keeps the sound in the room.
        if T >= 97.0:
            x0, y0, x1, y1 = HORN
            m = (((xx - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2 + ((yy - (y0 + y1) / 2) / ((y1 - y0) / 2)) ** 2) < 1
            edge = m & ~np.roll(m, 1, axis=0)
            # Shade the lower half so the pillow reads as cloth.
            low = m & (yy > (y0 + y1) / 2 + 2) & (bayer < 0.5)
            f[m] = (226, 216, 196)
            f[low] = (196, 184, 164)
            f[edge] = (120, 108, 96)
        # Her brother sits on the bed. She kneels by the gramophone, then sits beside him.
        person(f, a["sit"], a["sit"].index(T - 91.6, "pingpong"), 112, 250, o, g, (6, 2))
        if T < 104.6:
            person(f, r["kneel"], r["kneel"].index(T - 91.6, "pingpong"), 238, 274, o, g)
        else:
            person(f, r["sit"], r["sit"].index(T - 104.6, "pingpong"), 136, 258, o, g)

    def close_up(f, T, spin):
        f[:] = plates["piring"]
        # The record slows to a stop at the end of the film.
        if T > 121.0:
            spin = max(0.0, 1 - (T - 121.0) / 8.0)
        record(f, T, spin)

    def draw(i, t_, T):
        f = np.zeros((G, G, 3), np.uint8)
        plate = "toko"
        for s, k in SHOTS:
            if T >= s:
                plate = k
        if plate == "piring":
            close_up(f, T, 1.0)
        elif plate in ("toko", "toko_kosong"):
            shop(f, T, plate == "toko_kosong")
        elif plate == "gedung":
            street(f, T)
        else:
            back_room(f, T)
        f[~ground[plate]] = paper
        if T < 8.0:
            # The title, on the paper above the record.
            al = ease((T - 0.6) / 1.0) * (1 - ease((T - 6.8) / 1.0))
            f[title & (bayer < al)] = INK
        caps.draw(f, T)
        return f

    return draw
