# Banyu Sak Tetes, Gunungkidul 1997. A girl and her mother carry one can of water a day up from the cave river at Bribin.
# The cow is sold, the father leaves for work abroad, the pond cracks. The last drop goes to one chili plant. Then the rain comes.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import (INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, ease, path_length, title_mask)
from studio_paths import font_path


def make(ctx):
    root, brief, G, fps = Path(ctx["root"]), ctx["brief"], ctx["grid"], ctx["fps"]
    beats = np.array(ctx["a"]["beats"])
    bayer = bayer_field(G)
    paper = np.array(brief["paper"], np.uint8)
    rng = np.random.default_rng(7)

    def on_beat(t):
        return float(beats[np.argmin(abs(beats - t))])

    # Scene cuts sit on beats.
    CUTS = [("dawn", 0.0), ("guwo", on_beat(15.9)), ("climb", on_beat(21.2)), ("radio", on_beat(31.0)),
            ("chorus1", on_beat(43.4)), ("pasar", on_beat(60.5)), ("asat", on_beat(71.5)),
            ("dusk", on_beat(76.6)), ("rain", on_beat(90.9))]
    PLATE = {"dawn": "omah", "guwo": "guwo", "climb": "dalan", "radio": "omah", "chorus1": "dalan", "pasar": "pasar",
             "asat": "telaga_asat", "dusk": "omah", "rain": "telaga_asat"}

    plates = {n: np.asarray(Image.open(root / "plates" / f"{n}-360.png").convert("RGB"))
              for n in ("omah", "guwo", "dalan", "telaga_asat", "telaga_udan", "pasar")}
    ground = {n: np.abs(p.astype(int) - p[2, 2].astype(int)).sum(2) > 18 for n, p in plates.items()}  # The corner is paper.
    occs = {n: Occlusion(root, n) for n in plates}
    sprites = {}

    def sp(cast, job):
        key = f"{cast}_{job}"
        if key not in sprites:
            sprites[key] = Sprite(root, key, cast)
        return sprites[key]

    def cutout(path, height):
        im = Image.open(path).convert("RGBA")
        w = max(1, round(im.width * height / im.height))
        small = np.asarray(im.resize((w, height), Image.LANCZOS)).copy()
        small[..., 3] = np.where(small[..., 3] > 110, 255, 0)
        return small

    CAN = {15: cutout(root / "props/jerigen.png", 8), 14: cutout(root / "props/jerigen.png", 8),
           12: cutout(root / "props/jerigen.png", 7), 11: cutout(root / "props/jerigen.png", 6)}

    def frames_of(folder):
        meta = json.loads((root / "props" / folder / "meta.json").read_text())
        n = max(e for _, e in meta["groups"].values())
        return [np.asarray(Image.open(root / "props" / folder / f"f_{k:04d}.png").convert("RGBA")) for k in range(n)], meta

    COW, COW_META = frames_of("sapi_15_90")
    BUS, BUS_META = frames_of("bus_15_71")

    def blit(f, img, x, y, occ=None, feet=None, grade=None, reveal=1.0, dark=1.0):
        h, w = img.shape[:2]
        x0, y0 = int(round(x)), int(round(y))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + w, G), min(y0 + h, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = img[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        mask = part[..., 3] > 64
        if reveal < 1:
            mask &= bayer[ay0:ay1, ax0:ax1] < reveal
        if occ is not None:
            mask &= ~occ.blocks(feet)[ay0:ay1, ax0:ax1]
        rgb = part[..., :3].astype(np.float32) * dark
        if grade is not None:
            rgb = rgb * np.array(grade, np.float32)
        f[ay0:ay1, ax0:ax1][mask] = np.clip(rgb[mask], 0, 255).astype(np.uint8)

    # Everything that stands on the ground goes in a queue and draws from back to front.
    queue = []

    def later(y, fn):
        queue.append((y, len(queue), fn))

    def person(s, i, x, y, scene, can=None, hand="right", reveal=1.0, shadow=True):
        if reveal <= 0:
            return

        def go(f):
            occ, gr = occs[scene["plate"]], scene["grade"]
            if shadow:
                contact_shadow(f, x, y, 0.28 * s.meta["ppu"], 0.11 * s.meta["ppu"], 0.55 * reveal, bayer, ground[scene["plate"]], occ=occ)
            s.draw(f, i, x, y, occ=occ, grade=gr, reveal=reveal, bayer=bayer)
            if can is not None:
                hx, hy = s.point(i, hand, x, y)
                img = CAN[s.meta["ppu"]]
                blit(f, img, hx - img.shape[1] / 2, hy - 1, occ, y, gr, reveal)
        later(y, go)

    def walk(s, path, t, rate=1.0):
        """Position and frame on a path, t seconds after the start. The frame follows the distance, so feet do not slide."""
        d = min(max(t, 0) * s.speed() * rate, path_length(path))
        x, y = along(path, d / path_length(path))
        return x, y, int(d / s.speed() * s.fps) % s.n

    def walk_time(s, path, rate=1.0):
        return path_length(path) / (s.speed() * rate)

    def loop(s, t, mode="pingpong"):
        return s.index(t % (2 * s.n / s.fps), mode)

    def once(s, t, rest=0.55):
        """Play a clip once, then rock inside its last part, so the person never freezes."""
        k = int(max(t, 0) * s.fps)
        if k < s.n:
            return k
        lo = int(s.n * rest)
        span = max(s.n - 1 - lo, 1)
        k = (k - s.n) % (2 * span)
        return s.n - 1 - (k if k <= span else 2 * span - k)

    def rate_for(s, path, seconds):
        return float(np.clip(path_length(path) / (s.speed() * seconds), 1.0, 1.8))

    def mix(a, b, u):
        u = ease(u)
        return tuple(x + (y - x) * u for x, y in zip(a, b))

    # Scenes. Each one queues people for song time T, with t the time since its cut.
    def dawn(T, t, sc):
        sc["grade"] = mix((0.58, 0.62, 0.84), (0.86, 0.84, 0.92), t / 15)
        ib, su = sp("ibu", "walk_dl15"), sp("sumi", "walk_dl12")
        P = [(250, 177), (150, 211), (86, 233), (58, 262)]
        Q = [(206, 176), (146, 222), (94, 241), (66, 270)]
        ri, rs = rate_for(ib, P, 8.4), rate_for(su, Q, 7.0)
        for s, path, start, r, idle in ((ib, P, 6.8, ri, sp("ibu", "idle15")), (su, Q, 8.6, rs, sp("sumi", "idle12"))):
            if T < start:
                person(idle, loop(idle, T), path[0][0], path[0][1], sc, can=True)
                continue
            x, y, i = walk(s, path, T - start, r)
            gone = (T - start) * s.speed() * r / path_length(path)
            person(s, i, x, y, sc, can=True, reveal=1 - ease((gone - 0.86) / 0.14))

    def guwo(T, t, sc):
        sc["grade"] = (0.86, 0.9, 1.0)
        ib, su = sp("ibu", "walk_dr14"), sp("sumi", "walk_dr11")
        P = [(55, 196), (95, 227), (132, 243), (172, 233)]
        Q = [(30, 172), (70, 210), (110, 238), (146, 241)]
        for cast, s, path, arrive in (("ibu", ib, P, 3.7), ("sumi", su, Q, 4.5)):
            r = rate_for(s, path, arrive)
            dur = walk_time(s, path, r)
            if t < dur:
                x, y, i = walk(s, path, t, r)
                person(s, i, x, y, sc, can=True)
            else:
                k = sp(cast, "kneel14" if cast == "ibu" else "kneel11")
                person(k, once(k, t - dur), path[-1][0], path[-1][1], sc, can=True, hand="right")

    CLIMB = [(72, 258), (130, 228), (170, 203), (205, 175), (232, 148), (255, 118), (282, 85), (308, 58)]

    def climber(cast, s, u0, t, rate, sc, swap_at=None):
        L = path_length(CLIMB)
        d = u0 * L + max(t, 0) * s.speed() * rate
        u = d / L
        if u >= 1:
            return
        x, y = along(CLIMB, u)
        i = int(d / s.speed() * s.fps) % s.n
        hand = "left" if swap_at is not None and t > swap_at else "right"
        person(s, i, x, y, sc, can=True, hand=hand, reveal=1 - ease((u - 0.9) / 0.1))

    def climb(T, t, sc):
        sc["grade"] = (1.07, 1.0, 0.88)
        swap = 26.24 - sc["start"]
        climber("ibu", sp("ibu", "trudge_ur14"), 0.22, t, 1.15, sc, swap)
        climber("sumi", sp("sumi", "trudge_ur11"), 0.12, t, 1.25, sc, swap + 0.6)

    def radio(T, t, sc):
        sc["grade"] = (1.05, 1.0, 0.92)
        b = sp("bapak", "sit15")
        person(b, loop(b, t), 181, 161, sc, shadow=False)
        ib, su = sp("ibu", "walk_ur15"), sp("sumi", "walk_ur12")
        P = [(70, 242), (150, 214), (252, 177)]
        Q = [(66, 246), (150, 222), (223, 210)]
        for cast, s, path, start, idle in (("ibu", ib, P, 0.0, ("ibu", "idle15")), ("sumi", su, Q, 1.4, ("sumi", "idle12"))):
            r = rate_for(s, path, 6.4)
            dur = walk_time(s, path, r)
            if t < start:
                continue
            if t - start < dur:
                x, y, i = walk(s, path, t - start, r)
                person(s, i, x, y, sc, can=True)
            else:
                k = sp(*idle)
                x, y = path[-1]
                if cast == "ibu":
                    # She pours the can into the jar.
                    person(k, loop(k, t - start - dur), x, y, sc)
                    pour = ease((t - start - dur) / 0.8)
                    later(y + 0.1, lambda f, p=pour: pour_can(f, p, sc))
                else:
                    person(k, loop(k, t - start - dur), x, y, sc, can=True)
        sc["radio"] = True

    def pour_can(f, p, sc):
        img = np.rot90(CAN[15], -1) if p > 0.5 else CAN[15]
        blit(f, img, 262, 136 - 4 * p, occs["omah"], 180, sc["grade"])
        if p > 0.5:
            for k in range(4):
                yy = 142 + k + (int(sc["T"] * 20) % 2)
                if bayer[yy, 271] < 0.8:
                    f[yy, 271] = (150, 175, 200)

    def chorus1(T, t, sc):
        sc["grade"] = (1.02, 0.9, 0.76)
        line = [("pak", sp("pak", "trudge_ur14"), 0.34, 1.1), ("mbah", sp("mbah", "trudge_ur14"), 0.2, 1.05),
                ("ibu", sp("ibu", "trudge_ur14"), 0.08, 1.15), ("sumi", sp("sumi", "trudge_ur11"), 0.0, 1.25)]
        for cast, s, u0, r in line:
            climber(cast, s, u0, t, r, sc, (51.56 - sc["start"]) if cast in ("sumi", "ibu") else None)

    ROAD = lambda x: 196 + 0.2 * x  # The near lane of the road on pasar.

    def pasar(T, t, sc):
        sc["grade"] = (1.0, 0.96, 0.9)
        # The family on the left.
        for cast, job, x, y in (("ibu", "sad15", 84, 186), ("sumi", "sad12", 101, 191)):
            s = sp(cast, job)
            person(s, loop(s, t + x * 0.01), x, y, sc)
        # The buyer leads the cow away to the left. It passes in front of the girl.
        bl, lead = sp("blantik", "idle15"), sp("blantik", "lead_l15")
        go = 61.9
        path = [(166, 192), (100, 197), (8, 200)]
        if T < go:
            person(bl, loop(bl, t), 166, 192, sc)
            cow_at(200, 189, None, sc, T)
        else:
            L = path_length(path)
            d = (T - go) * lead.speed() * 1.3
            x, y, i = walk(lead, path, T - go, 1.3)
            person(lead, i, x, y, sc, reveal=1 - ease((40 - x) / 24))
            cx, cy = (200 - d, 189 + 3 * min(d / 34, 1)) if d < 34 else along(path, (d - 34) / L)
            cow_at(cx, cy, T - go, sc, T, reveal=1 - ease((34 - cx) / 24))
        # The father walks to the shelter, waves, and leaves on the minibus.
        b = sp("bapak", "idle15")
        bw, wave = sp("bapak", "walk_r15"), sp("bapak", "wave15")
        P = [(228, 198), (262, 228)]
        leave = 63.5
        if T < leave:
            person(b, loop(b, t), 228, 198, sc)
        else:
            dur = walk_time(bw, P, 1.0)
            board = 68.3
            fade = 1 - ease((T - board) / 0.7)
            if T - leave < dur:
                x, y, i = walk(bw, P, T - leave, 1.0)
                person(bw, i, x, y, sc)
            else:
                person(wave, loop(wave, T - leave - dur, "loop"), 262, 228, sc, reveal=fade)
        bus(T, sc)

    def cow_at(x, y, tw, sc, T, reveal=1.0):
        if reveal <= 0:
            return
        g = COW_META["groups"]
        k = g["stand"][0] if tw is None else g["walk"][0] + int(tw * 7) % (g["walk"][1] - g["walk"][0])
        if tw is None and int(T * 0.7) % 3 == 0:
            k = g["walk"][0] + int(T * 3) % 2  # A small shift of weight, so the cow is never still.
        img = COW[k]
        ax, ay = COW_META["anchor"]

        def go(f):
            contact_shadow(f, x, y, 9, 3, 0.55 * reveal, bayer, ground["pasar"], occ=occs["pasar"])
            blit(f, img, x - ax, y - ay, occs["pasar"], y, sc["grade"], reveal)
        later(y, go)

    def bus(T, sc):
        g = BUS_META["groups"]
        arrive, stop, depart = 65.6, 68.0, 69.6
        stop_x = 262
        if T < arrive:
            return
        if T < stop:
            u = ease((T - arrive) / (stop - arrive) * 0.5 + 0.5) * 2 - 1
            x = -70 + (stop_x + 70) * max(u, 0)
            k = g["brake"][0] + min(int((T - stop + 0.5) * 12), g["brake"][1] - g["brake"][0] - 1) if T > stop - 0.5 else g["drive"][0] + int(T * 12) % 8
        elif T < depart:
            x = stop_x
            k = g["idle"][0] + int(T * 8) % (g["idle"][1] - g["idle"][0])
        else:
            u = (T - depart) ** 2 * 35
            x = stop_x + u
            k = g["drive"][0] + int(T * 12) % 8
        y = ROAD(x) + 22
        img = BUS[k]
        ax, ay = BUS_META["anchor"]
        later(y, lambda f: blit(f, img, x - ax, y - ay, None, y, sc["grade"]))

    def asat(T, t, sc):
        sc["grade"] = (1.05, 0.95, 0.84)
        for cast, x, y in (("mbah", 112, 214), ("pak", 246, 204)):
            s = sp(cast, "sad14")
            person(s, loop(s, t + x * 0.02), x, y, sc)
        su, kn = sp("sumi", "sad11"), sp("sumi", "kneel11")
        if t < 1.0:
            person(su, loop(su, t), 168, 214, sc)
        else:
            person(kn, once(kn, t - 1.0), 168, 214, sc)

    def dusk(T, t, sc):
        morning = ease((T - 88.16) / 2.6)
        sc["grade"] = mix((0.8, 0.68, 0.78), (0.98, 0.9, 0.86), morning)
        ib = sp("ibu", "sit15")
        person(ib, loop(ib, t), 181, 161, sc, shadow=False)
        idle, w, cr, sad = sp("sumi", "idle12"), sp("sumi", "walk_dl12"), sp("sumi", "crouch12"), sp("sumi", "sad12")
        P = [(248, 181), (232, 197), (222, 211)]
        go = 80.9
        dur = walk_time(w, P, 1.0)
        if T < go:
            person(idle, loop(idle, t), 248, 181, sc)
        elif T < go + dur:
            x, y, i = walk(w, P, T - go, 1.0)
            person(w, i, x, y, sc)
        elif T < 85.98:
            k = once(cr, T - go - dur)
            person(cr, k, 222, 211, sc)
            drop(cr, k, T, sc)
        else:
            person(sad, loop(sad, T - 85.98), 222, 211, sc)

    def drop(s, k, T, sc):
        # The last drop leaves her hand on the lyric and falls on the chili plant.
        t0 = 83.6
        if not t0 <= T < t0 + 1.0:
            return
        hx, hy = s.point(k, "right", 222, 211)
        u = (T - t0) / 0.55
        if u < 1:
            x, y = int(hx + (204 - hx) * u), int(hy + (205 - hy) * u * u)
            later(300, lambda f: f.__setitem__((slice(y, y + 3), slice(x, x + 2)), (190, 225, 250)))
        else:
            r = int((u - 1) * 6) + 1
            later(300, lambda f: [f.__setitem__((204, 204 + d), (200, 225, 240)) for d in (-r, r) if 0 <= 204 + d < G])

    def rain(T, t, sc):
        wet = ease((T - 93.5) / 4.0)
        sc["grade"] = mix((0.72, 0.74, 0.84), (0.92, 0.94, 1.0), wet)
        sc["wet"] = wet
        hug = 102.42
        for cast, x, y in (("mbah", 112, 214), ("pak", 246, 204)):
            s = sp(cast, "look14" if T > 93.0 else "sad14")
            person(s, loop(s, t + x * 0.02), x, y, sc)
        if T < hug:
            for cast, job, x, y in (("ibu", "look14" if T > 93.6 else "sad14", 168, 227), ("sumi", "look11" if T > 93.3 else "sad11", 186, 229)):
                s = sp(cast, job)
                person(s, loop(s, t), x, y, sc)
        else:
            # The mother kneels beside the girl in the rain. The girl still looks up.
            a, b = sp("ibu", "kneel14"), sp("sumi", "look11")
            person(a, once(a, T - hug), 168, 227, sc)
            person(b, loop(b, t), 186, 229, sc)

    SCENES = {"dawn": dawn, "guwo": guwo, "climb": climb, "radio": radio, "chorus1": chorus1, "pasar": pasar,
              "asat": asat, "dusk": dusk, "rain": rain}

    title = title_mask(brief, G)
    caps = Captions(brief["lines"], brief["paper"], mid_font=(font_path("msyh.ttc"), 12))
    gold = rng.random((220, 3))
    drops = rng.random((260, 3))

    def scene_at(T):
        k = max(n for n, (_, s) in enumerate(CUTS) if s <= T)
        return k

    def render_scene(k, T):
        name, start = CUTS[k]
        sc = {"plate": PLATE[name], "start": start, "T": T, "grade": (1, 1, 1)}
        queue.clear()
        SCENES[name](T, T - start, sc)
        plate = plates[sc["plate"]].astype(np.float32)
        if sc.get("wet"):
            plate = plate * (1 - sc["wet"]) + plates["telaga_udan"].astype(np.float32) * sc["wet"]
            plate = np.where((bayer < sc["wet"])[..., None], plates["telaga_udan"], plates[sc["plate"]]).astype(np.float32)
        f = np.clip(plate * np.array(sc["grade"], np.float32), 0, 255).astype(np.uint8)
        paper_px = ~ground[sc["plate"]]
        f[paper_px] = paper
        for _, _, fn in sorted(queue, key=lambda q: (q[0], q[1])):
            fn(f)
        if sc.get("radio"):
            radio_waves(f, T)
        if name == "radio" and 37.72 <= T < 39.86:
            gold_rain(f, T, paper_px)
        if name == "rain":
            storm(f, T, sc)
        return f

    def radio_waves(f, T):
        # Small arcs over the porch radio while it speaks of Jakarta.
        if not 31.3 <= T < 39.9:
            return
        phase = int(T * 4) % 3
        for r in range(phase + 1):
            for dx in (-1, 0, 1):
                x, y = 214 + 4 + r * 2, 140 - r * 2 + dx
                f[y, x] = INK

    def gold_rain(f, T, paper_px):
        # Gold falls far away, on the paper outside the island.
        u = ease((T - 37.72) / 0.4) * (1 - ease((T - 39.4) / 0.46))
        for gx, gy, gs in gold:
            x = int(gx * (G - 1))
            y = int((gy * G + (T - 37.72) * (40 + 30 * gs)) % G)
            if paper_px[y, x] and bayer[y, x] < u:
                f[y:y + 2, x] = (226, 178, 62)

    def storm(f, T, sc):
        if 91.04 <= T < 91.32:
            k = 1 - (T - 91.04) / 0.28
            f[:] = np.clip(f.astype(np.float32) + 70 * k, 0, 255).astype(np.uint8)
        amount = ease((T - 92.97) / 1.2) * (1 - 0.6 * ease((T - 110.9) / 4.0))
        if amount <= 0:
            return
        n = int(len(drops) * amount)
        for dx, dy, ds in drops[:n]:
            x0 = int(dx * G)
            y0 = int((dy * G + T * (150 + 60 * ds)) % (G + 20)) - 10
            for k in range(5):
                x, y = x0 - k // 2, y0 + k
                if 0 <= x < G and 0 <= y < G:
                    f[y, x] = np.clip(f[y, x].astype(int) * 0.6 + np.array([190, 200, 215]) * 0.4, 0, 255).astype(np.uint8)

    def draw(i, t, T):
        k = scene_at(T)
        f = render_scene(k, T)
        start = CUTS[k][1]
        if k > 0 and T - start < 0.3:
            prev = render_scene(k - 1, T)
            keep = bayer >= (T - start) / 0.3
            f[keep] = prev[keep]
        if T < 10:
            a = ease(T / 0.8) * (1 - ease((T - 8.5) / 1.2))
            f[title & (bayer < a)] = INK
        caps.draw(f, T)
        return f

    return draw
