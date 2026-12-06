# Ringin. Magelang, 1988. Pak Darno cuts hair under the banyan at the market crossing.
# His regulars wait on the bench. In the break the whole corner dances. An officer paints a red cross on the trunk.
# The regulars go to the new barbershop. He snips at the empty chair and waits. The saw takes the tree.
# He plants a sapling by the stump, hangs his small mirror on it, and sits down to wait.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import Sprite, Occlusion, Captions, contact_shadow, bayer_field, ease, title_mask, font_path, along, disc, INK

G = 360

# Shots: (start, plate).
SHOTS = [(0.0, "ringin"), (67.9, "pangkas"), (76.0, "ringin_cet"), (100.1, "tunggak"), (104.0, "koco"), (108.1, "tunggak_bibit")]

# The banyan corner, read from the plate grid.
CHAIR = (142, 224)      # The customer's feet at the old chair. He faces the mirror.
BARBER = (176, 236)     # Darno beside the chair, facing left to the head.
BENCH_A = (52, 228)     # Two seats on the bench.
BENCH_B = (76, 229)
ROAD_IN = (318, 262)    # The road at the right edge.
TRUNK = (104, 228)      # The officer paints the trunk from here.
CROSS = (84, 124, 112, 204)  # The box of the red cross on the trunk.
# The stump.
PLANT = (108, 240)      # Darno kneels here to plant the sapling.
CHAIR_T = (146, 226)    # Darno sits in his chair beside the sapling.
# The new barbershop.
P_CHAIR1 = (150, 240)
P_CHAIR2 = (220, 252)
P_BARBER = (250, 266)
P_BENCH = (58, 254)
# The close-up.
GLINT = (204, 181)


def make(ctx):
    root = Path(ctx["root"])
    brief = ctx["brief"]
    beats = np.array(json.loads((root / "music" / "take_d.analysis.json").read_text())["beats"])
    bayer = bayer_field(G)
    names = ("ringin", "ringin_cet", "pangkas", "tunggak", "tunggak_bibit", "koco")
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in names}
    paper = plates["ringin"][2, 2].copy()
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {k: Occlusion(root, k) for k in ("ringin", "ringin_cet", "pangkas", "tunggak", "tunggak_bibit")}
    S = lambda hero, name: Sprite(root, name, hero)
    d = {n: S("darno", f"d_{n}") for n in ("walk", "cut", "idle", "samba", "sit", "sad", "kneel", "sit_c")}
    b = {n: S("bocah", f"b_{n}") for n in ("sit", "walk", "party")}
    k = {n: S("becak", f"k_{n}") for n in ("sit", "disco", "sit_p")}
    p = {n: S("pakdhe", f"p_{n}") for n in ("sit", "bossa", "sit_p")}
    m = {n: S("mas", f"m_{n}") for n in ("idle", "samba", "groove", "sit_p")}
    o = {n: S("petugas", f"o_{n}") for n in ("walk", "paint", "out")}
    tk = S("tukang", "t_cut")
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)
    # A thin paper halo keeps the title legible over the canopy.
    halo = title.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            halo |= np.roll(np.roll(title, dy, axis=0), dx, axis=1)
    # The red cross: the pixels where the marked plate differs from the clean one, inside the box on the trunk.
    x0, y0, x1, y1 = CROSS
    diff = np.abs(plates["ringin_cet"].astype(np.int32) - plates["ringin"].astype(np.int32)).sum(axis=2) > 30
    cross = np.zeros((G, G), bool)
    cross[y0:y1, x0:x1] = diff[y0:y1, x0:x1]

    def beat_at(t):
        """The last beat at or before t, so that a move keeps the beat and never waits on frame 0."""
        earlier = beats[beats <= t]
        return float(earlier[-1]) if len(earlier) else t

    def walk(sprite, start, end, t0, T):
        dist = float(np.hypot(end[0] - start[0], end[1] - start[1]))
        u = (T - t0) * sprite.speed() / dist
        return along([start, end], u), sprite.index(T - t0), u >= 1

    def person(f, sprite, i, x, y, o_, g, shadow=(8, 3), lift=0):
        """A person with a contact shadow. Lift raises a person who sits on a seat above the floor."""
        if not lift:
            contact_shadow(f, x, y, shadow[0], shadow[1], 0.6, bayer, g, occ=o_)
        sprite.draw(f, i, x, y, occ=o_, lift=lift)

    def corner(f, T, key):
        """The banyan corner, before the tree falls."""
        f[:] = plates[key]
        g, o_ = ground[key], occ[key]
        if key == "ringin" and T >= 62.5:
            # The cross shows stroke by stroke while the officer paints.
            u = ease((T - 62.5) / 2.0)
            m_ = cross & (bayer < u)
            f[m_] = plates["ringin_cet"][m_]
        if T < 44.3:
            # Morning. The regulars wait on the bench. Darno walks in and cuts the schoolboy's hair.
            person(f, p["sit"], p["sit"].index(T, "pingpong"), *BENCH_A, o_, g)
            person(f, k["sit"], k["sit"].index(T + 1.3, "pingpong"), *BENCH_B, o_, g)
            if T >= 6.0:
                person(f, b["sit"], b["sit"].index(T - 6.0, "pingpong"), *CHAIR, o_, g, (6, 2), lift=7)
            if T < 30.0:
                person(f, m["idle"], m["idle"].index(T, "pingpong"), 236, 246, o_, g)
            else:
                person(f, m["groove"], m["groove"].index(T - 30.0, "loop"), 236, 246, o_, g)
            (x, y), i, done = walk(d["walk"], ROAD_IN, BARBER, 0.0, T)
            if not done:
                person(f, d["walk"], i, x, y, o_, g)
            elif T < 6.0:
                person(f, d["idle"], d["idle"].index(T, "pingpong"), *BARBER, o_, g)
            else:
                person(f, d["cut"], d["cut"].index(T - 6.0, "loop"), *BARBER, o_, g)
        elif T < 58.0:
            # The break. The whole corner dances from the same beat. Each dancer is half a beat apart in the step.
            s = 44.3
            person(f, p["bossa"], p["bossa"].index(T - beat_at(s), "loop"), 62, 238, o_, g)
            person(f, k["disco"], k["disco"].index(T - beat_at(s) + 0.5, "loop"), 98, 248, o_, g)
            person(f, b["party"], b["party"].index(T - beat_at(s) + 1.0, "loop"), 132, 256, o_, g, (6, 2))
            person(f, d["samba"], d["samba"].index(T - beat_at(s), "loop"), 178, 244, o_, g)
            person(f, m["samba"], m["samba"].index(T - beat_at(s) + 1.5, "loop"), 222, 252, o_, g)
        elif T < 67.9:
            # The officer walks in and paints the cross. Darno stands and watches.
            person(f, d["idle"], d["idle"].index(T - 58.0, "pingpong"), 178, 244, o_, g)
            (x, y), i, done = walk(o["walk"], ROAD_IN, TRUNK, 58.3, T)
            if not done:
                person(f, o["walk"], i, x, y, o_, g)
            elif T < 65.0:
                person(f, o["paint"], o["paint"].index(T - 58.3, "loop"), *TRUNK, o_, g)
            else:
                (x, y), i, done = walk(o["out"], TRUNK, (330, 290), 65.0, T)
                if not done:
                    person(f, o["out"], i, x, y, o_, g)
        elif T < 96.0:
            # The chair is empty. He snips at the air, then waits on the bench. A boy walks past on the road.
            if T < 78.1:
                person(f, d["cut"], d["cut"].index(T - 76.0, "loop"), *BARBER, o_, g)
            else:
                person(f, d["sit"], d["sit"].index(T - 78.1, "pingpong"), *BENCH_B, o_, g)
            if T >= 85.0:
                (x, y), i, done = walk(b["walk"], (150, 300), (340, 300), 85.0, T)
                if not done:
                    person(f, b["walk"], i, x, y, o_, g, (6, 2))
        else:
            # The saw runs. The ground shakes on the beat. He stands by the trunk.
            person(f, d["sad"], d["sad"].index(T - 96.0, "pingpong"), 170, 244, o_, g)
            past = beats[beats <= T]
            if len(past) and T - past[-1] < 0.08:
                f[:] = np.roll(f, 1 if int(past[-1] * 2) % 2 else -1, axis=1)

    def shop(f, T):
        """The new barbershop. The regulars sit in the chrome chairs."""
        f[:] = plates["pangkas"]
        g, o_ = ground["pangkas"], occ["pangkas"]
        person(f, p["sit_p"], p["sit_p"].index(T - 67.9, "pingpong"), *P_BENCH, o_, g)
        person(f, k["sit_p"], k["sit_p"].index(T - 67.9, "pingpong"), *P_CHAIR1, o_, g, lift=14)
        person(f, m["sit_p"], m["sit_p"].index(T - 67.4, "pingpong"), *P_CHAIR2, o_, g, lift=14)
        person(f, tk, tk.index(T - 67.9, "loop"), *P_BARBER, o_, g)

    def stump(f, T, key):
        f[:] = plates[key]
        g, o_ = ground[key], occ[key]
        if key == "tunggak":
            person(f, d["kneel"], d["kneel"].index(T - 100.1, "pingpong"), *PLANT, o_, g)
        else:
            person(f, d["sit_c"], d["sit_c"].index(T - 108.1, "pingpong"), *CHAIR_T, o_, g, lift=7)

    def close_up(f, T):
        f[:] = plates["koco"]
        # The small mirror catches the sun on each beat.
        past = beats[beats <= T]
        k_ = float(np.exp(-(T - past[-1]) * 6)) if len(past) else 0
        disc(f, GLINT[0], GLINT[1], 3, 0.9 * k_, (255, 250, 230), bayer)

    def draw(i, t_, T):
        f = np.zeros((G, G, 3), np.uint8)
        plate = "ringin"
        for s, key in SHOTS:
            if T >= s:
                plate = key
        if plate in ("ringin", "ringin_cet"):
            corner(f, T, plate)
        elif plate == "pangkas":
            shop(f, T)
        elif plate == "koco":
            close_up(f, T)
        else:
            stump(f, T, plate)
        f[~ground[plate]] = paper
        if T < 8.0:
            al = ease((T - 0.6) / 1.0) * (1 - ease((T - 6.8) / 1.0))
            f[halo & (bayer < al)] = paper
            f[title & (bayer < al)] = INK
        caps.draw(f, T)
        return f

    return draw
