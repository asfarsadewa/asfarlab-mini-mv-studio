# Rawa Pening. Central Java, long ago. A boy with sores comes to a village feast. The village drives him out.
# Only a poor widow feeds him. He plants a stick in the yard and dares the village to pull it out. No one can.
# He pulls it out himself. Water comes up from the hole and drowns the village.
# He told the widow to sit in her rice mortar. She floats on the new lake. At dawn the lake is clear.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import Sprite, Occlusion, Captions, contact_shadow, bayer_field, ease, title_mask, font_path, along, path_length, INK

G = 360

# The village yard, read from the plate grid.
DANCERS = {"v1": (118, 200), "v2": (200, 178), "v3": (160, 182), "v4": (222, 196)}
BOY_IN = [(176, 256), (156, 230)]          # The boy walks up into the yard.
BOY_OUT = [(156, 230), (196, 266)]         # He leaves to the front.
STICK = (150, 218)                         # He plants the stick here.
PULL = {"v1": (139, 214), "v2": (161, 212)}  # Two villagers try to pull the stick.
BOY_AT = (157, 226)                        # He stays on this spot through the stick scene.
WATCH = {"v3": (196, 196), "v4": (224, 200)}
# The widow's yard.
MBOK_AT = (225, 201)
BOY_G = (256, 216)
MORTAR_WALK = [(225, 201), (196, 222), (173, 234)]
MORTAR_SEAT = (173, 234)
TOP = [(10, 222), (180, 281), (353, 204), (352, 186), (300, 150), (40, 150)]   # The top face of the yard island.
LOG = [(126, 224), (150, 218), (198, 206), (208, 203), (212, 212), (219, 214), (219, 240), (180, 246), (140, 253), (126, 248)]
# The drowned village and the clear lake. The mortar drifts along these paths.
DRIFT = [(50, 176), (150, 179), (214, 168)]
DAWN = [(104, 178), (176, 182)]
WOOD = np.array([92, 60, 34], np.uint8)


class Lazy:
    """Loads a sprite on first use, so a window renders with only its own scene baked."""

    def __init__(self, load):
        self.load, self.obj = load, None

    def __getattr__(self, k):
        if self.obj is None:
            self.obj = self.load()
        return getattr(self.obj, k)


def poly_mask(pts):
    from PIL import ImageDraw
    im = Image.new("L", (G, G), 0)
    ImageDraw.Draw(im).polygon([tuple(p) for p in pts], fill=1)
    return np.asarray(im).astype(bool)


def make(ctx):
    root = Path(ctx["root"])
    brief = ctx["brief"]
    beats = np.array(json.loads((root / "music" / "take_a.analysis.json").read_text())["beats"])
    bayer = bayer_field(G)

    def snap(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    E1, E2, E3, E4, E5, E6 = snap(27.6), snap(34.86), snap(53.68), snap(67.2), snap(79.3), snap(98.6)
    SHOTS = [(0.0, "deso"), (E1, "gubug"), (E2, "deso"), (E3, "deso"), (E4, "gubug"), (E5, "rowo"), (E6, "rowo_pening")]

    names = ("deso", "gubug", "rowo", "rowo_pening")
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in names}
    paper = plates["deso"][2, 2].copy()
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {k: Occlusion(root, k) for k in ("deso", "gubug")}
    S = lambda hero, name: Lazy(lambda: Sprite(root, name, hero))
    dance = {c: S(c, f"{c}_dance") for c in DANCERS}
    idle = {c: S(c, f"{c}_idle") for c in DANCERS}
    v1_accuse, pull = S("v1", "v1_accuse"), {c: S(c, f"{c}_pull") for c in PULL}
    b_in, b_out, b_idle, b_crouch = S("bocah", "b_walk_in"), S("bocah", "b_walk_out"), S("bocah", "b_idle"), S("bocah", "b_crouch")
    b_point, b_pull = S("bocah", "b_point"), S("bocah", "b_pull")
    b_idle_g, b_eat, b_point_g = S("bocah", "b_idle_g"), S("bocah", "b_eat"), S("bocah", "b_point_g")
    m_offer, m_idle, m_walk, m_lesung, m_drift = (S("mbok", n) for n in ("m_offer", "m_idle", "m_walk", "m_lesung", "m_drift"))
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)

    # The floods follow the ANU water method, as in Damar. Each pixel has the flood progress at which the water
    # reaches it. Shallow water is a dithered mirror of rippling water tones over the ground. Deep water hides
    # the ground. Foam marks the moving edge. A slow wobble keeps the edge from reading as a straight wipe.
    yy, xx = np.mgrid[0:G, 0:G]
    rng = np.random.default_rng(3)
    wob = np.sin(xx / 23.0 + yy / 41.0) * np.sin(xx / 37.0 - yy / 19.0)
    noise = rng.random((G, G)) * 0.012
    speck = rng.random((G, G))
    # Water tones come from the drowned plate, dark to light.
    pool = plates["rowo"][150:230, 30:180].reshape(-1, 3).astype(np.int32)
    lum = pool.sum(axis=1)
    pool = pool[(lum > np.percentile(lum, 5)) & (lum < np.percentile(lum, 70))]
    order = np.argsort(pool.sum(axis=1))
    MIRROR = np.array([pool[order[int(q * (len(order) - 1))]] for q in (0.1, 0.4, 0.7, 0.97)], np.uint8)
    FOAM = np.clip(MIRROR[3].astype(np.int32) + 70, 0, 255).astype(np.uint8)
    SHALLOW = 0.07
    tile = np.array([[np.sin(x / 64 * 6.283 * 3 + np.sin(y / 64 * 6.283 * 2) * 1.2) * 0.45
                      + np.sin((x + y) / 64 * 6.283 * 4 + np.cos(x / 64 * 6.283) * 1.4) * 0.35
                      + np.sin((y - x) / 64 * 6.283 * 7) * 0.2 for x in range(64)] for y in range(64)])

    def ripple(T):
        tick = int(T * 10)
        return tile[(yy - (tick >> 1)) % 64, (xx + tick) % 64]

    # The village: the water spreads out from the stick hole. Only the island top changes, so only it shows the mirror.
    dist = np.hypot(xx - STICK[0], (yy - STICK[1]) * 1.7)
    FLOOD_V = dist / 200.0 + wob * 0.025 + noise
    top_v = (np.abs(plates["deso"].astype(np.int32) - plates["rowo"].astype(np.int32)).sum(axis=2) > 40) & ground["deso"]
    # The widow's yard fills from its front edge. The log stays dry because it floats.
    top, log = poly_mask(TOP), poly_mask(LOG)
    # The traced outline holds some yard ground at its corners. Keep only the wood dry: drop pixels in the
    # common yard colours. The pale end grain at the left matches the yard, so the left end stays by position.
    gp = plates["gubug"].astype(np.int32)
    ring = poly_mask([(110, 215), (230, 195), (235, 255), (115, 265)]) & ~log
    cols, counts = np.unique(gp[ring].reshape(-1, 3), axis=0, return_counts=True)
    yard_cols = cols[np.argsort(-counts)][:8]
    near_yard = np.min(np.abs(gp[:, :, None, :] - yard_cols[None, None]).sum(-1), axis=2) == 0
    log = (log & ~near_yard) | (log & (xx < 142) & (yy > 221))
    FLOOD_Y = np.where(top & ~log, np.clip(281 - yy, 0, None) / 86.0 * 0.9 + wob * 0.07 + noise, 9.0)

    # The mortar prop for the lake. Its front wall is drawn over the widow.
    src = Image.open(root / "props" / "lesung.png").convert("RGBA")
    pw = 60
    ph = round(src.height * pw / src.width)
    prop = np.asarray(src.resize((pw, ph), Image.NEAREST))
    py_, px_ = np.mgrid[0:ph, 0:pw]
    # The near rim of the trough runs from the low left end to the high right end of the log.
    sx, sy = px_ * src.width / pw, py_ * src.height / ph
    near = sy > 355 - 265 * (sx - 110) / 680
    seat = (round(450 * pw / src.width), round(250 * ph / src.height))   # Where the widow's feet go in the trough.

    def beat_at(t):
        earlier = beats[beats <= t]
        return float(earlier[-1]) if len(earlier) else t

    def pulse(T, rate=5.0):
        past = beats[beats <= T]
        return float(np.exp(-(T - past[-1]) * rate)) if len(past) else 0.0

    def walk_path(sprite, path, t0, T):
        u = (T - t0) * sprite.speed() / path_length(path)
        return along(path, u), sprite.index(T - t0), u >= 1

    def person(f, sprite, i, x, y, o_, g, shadow=(5, 2), reveal=1.0):
        if reveal >= 1:
            contact_shadow(f, x, y, shadow[0], shadow[1], 0.6, bayer, g, occ=o_)
        sprite.draw(f, i, x, y, occ=o_, reveal=reveal, bayer=bayer)

    def stamp(f, mask_part, x0, y0):
        a = prop[..., 3] > 127
        m = a & mask_part
        ys, xs = np.nonzero(m)
        X, Y = xs + x0, ys + y0
        ok = (X >= 0) & (X < G) & (Y >= 0) & (Y < G)
        f[Y[ok], X[ok]] = prop[ys[ok], xs[ok], :3]

    def mortar(f, T, path, t0, t1, sprite):
        # The widow sits in the mortar. It drifts slowly and dips a pixel on each beat.
        (x, y) = along(path, ease((T - t0) / (t1 - t0)))
        y += round(pulse(T))
        x0, y0 = int(round(x)) - seat[0], int(round(y)) - seat[1]
        stamp(f, ~near, x0, y0)
        sprite.draw(f, sprite.index(T - t0, "pingpong"), int(round(x)), int(round(y)), bayer=bayer)
        stamp(f, near, x0, y0)

    def water(f, T, fmap, p, deep_src, surface):
        """Draws the water at flood progress p. deep_src is the drowned plate, or None for open water tones."""
        wet = fmap <= p
        deep = wet & (p - fmap > SHALLOW)
        r = ripple(T)
        idx = np.clip((1.5 + r * 1.7 + (bayer - 0.5) * 0.8).astype(int), 0, 3)
        if deep_src is not None:
            f[deep] = deep_src[deep]
        else:
            dark = np.clip(idx - 1, 0, 3)
            f[deep] = MIRROR[dark][deep]
        shallow = wet & ~deep & surface
        cover = (bayer < 0.28 + (p - fmap) / SHALLOW * 0.72) & shallow
        f[cover] = MIRROR[idx][cover]
        f[wet & (p - fmap < 0.012) & surface] = FOAM
        tick = int(T * 10)
        f[deep & surface & (r > 0.8) & (np.roll(speck, tick >> 2, axis=0) > 0.85)] = FOAM

    def flood(f, T):
        # Water spreads from the stick hole. Returns the flood progress.
        p = 1.05 * ease((T - 63.8) / 3.3)
        if p > 0:
            water(f, T, FLOOD_V, p, plates["rowo"], top_v)
        return p

    def drowned(p, x, y):
        """1 while a person stands dry, falling to 0 as the water at the feet deepens."""
        return 1.0 - ease((p - FLOOD_V[y, x]) / SHALLOW) if p > 0 else 1.0

    def village(f, T):
        f[:] = plates["deso"]
        g, o_ = ground["deso"], occ["deso"]
        people = []   # (feet y, draw call)
        if T < E1:
            # The feast. The village dances. The boy walks in, and the headman's man drives him out.
            for c, (x, y) in DANCERS.items():
                if c == "v1" and 15.0 <= T < 24.5:
                    people.append((y, lambda c=c, x=x, y=y: person(f, v1_accuse, v1_accuse.index(T - 15.0, "pingpong"), x, y, o_, g)))
                else:
                    # The song opens on a beat, so the intro dancers start mid-step. A start at 0.4 s would hold frame 0.
                    i = dance[c].index(T + 0.4 * (list(DANCERS).index(c) + 1), "loop")
                    people.append((y, lambda c=c, x=x, y=y, i=i: person(f, dance[c], i, x, y, o_, g)))
            if T >= 11.3:
                (x, y), i, done = walk_path(b_in, BOY_IN, 11.3, T)
                if not done:
                    people.append((y, lambda x=x, y=y, i=i: person(f, b_in, i, int(x), int(y), o_, g, (4, 2))))
                elif T < 24.0:
                    people.append((BOY_IN[1][1], lambda: person(f, b_idle, b_idle.index(T - 11.3, "pingpong"), *BOY_IN[1], o_, g, (4, 2))))
                else:
                    (x, y), i, done = walk_path(b_out, BOY_OUT, 24.0, T)
                    fade = 1.0 - ease((T - 25.6) / 1.2)
                    if fade > 0:
                        people.append((y, lambda x=x, y=y, i=i, fade=fade: person(f, b_out, i, int(x), int(y), o_, g, (4, 2), fade)))
        elif T < E3:
            # The chorus. The whole village dances koplo on the beat.
            for c, (x, y) in DANCERS.items():
                i = dance[c].index(T - beat_at(E2) + 0.4 * list(DANCERS).index(c), "loop")
                people.append((y, lambda c=c, x=x, y=y, i=i: person(f, dance[c], i, x, y, o_, g)))
        else:
            # The stick. He plants it, the village fails to pull it out, and he pulls it out himself.
            p = flood(f, T)
            if 55.0 <= T < 62.9:
                x, y = STICK
                f[y - 14:y + 1, x] = WOOD
            for c, (x, y) in PULL.items():
                spr, t0 = (pull[c], 58.5) if 58.5 <= T < 61.6 else (idle[c], E3)
                fade = drowned(p, x, y)
                if fade > 0:
                    people.append((y, lambda c=c, x=x, y=y, spr=spr, t0=t0, fade=fade: person(f, spr, spr.index(T - t0, "pingpong"), x, y, o_, g, reveal=fade)))
            for c, (x, y) in WATCH.items():
                fade = drowned(p, x, y)
                if fade > 0:
                    people.append((y, lambda c=c, x=x, y=y, fade=fade: person(f, idle[c], idle[c].index(T - E3 + 0.7, "pingpong"), x, y, o_, g, reveal=fade)))
            bx, by = BOY_AT
            if T < 56.0:
                spr, t0 = b_crouch, E3
            elif T < 62.0:
                spr, t0 = (b_point, 56.0) if T < 58.5 else (b_idle, 58.5)
            else:
                spr, t0 = b_pull, 62.0
            fade = 1.0 - ease((T - 64.2) / 1.2)
            if fade > 0:
                people.append((by, lambda spr=spr, t0=t0, bx=bx, by=by, fade=fade: person(f, spr, spr.index(T - t0, "pingpong"), bx, by, o_, g, (4, 2), fade)))
        for _, draw_ in sorted(people, key=lambda p: p[0]):
            draw_()

    def yard(f, T, second):
        f[:] = plates["gubug"]
        g, o_ = ground["gubug"], occ["gubug"]
        if not second:
            # The widow gives the boy rice. He eats on the ground.
            spr, t0 = (m_offer, 28.6) if 28.6 <= T < 31.4 else (m_idle, E1)
            person(f, spr, spr.index(T - t0, "pingpong"), *MBOK_AT, o_, g, (6, 2))
            spr, t0 = (b_eat, 29.8) if T >= 29.8 else (b_idle_g, E1)
            person(f, spr, spr.index(T - t0, "pingpong"), *BOY_G, o_, g, (5, 2))
            return
        # The boy points at the mortar. She walks to it and sits in it. He is gone. The water comes.
        p = 1.02 * ease((T - 73.5) / 5.4)
        if p > 0:
            water(f, T, FLOOD_Y, p, None, top & ~log)
        if T < 69.0:
            person(f, m_idle, m_idle.index(T - E4, "pingpong"), *MBOK_AT, o_, g, (6, 2))
        else:
            (x, y), i, done = walk_path(m_walk, MORTAR_WALK, 69.0, T)
            if not done:
                person(f, m_walk, i, int(x), int(y), o_, g, (6, 2))
            else:
                t_sit = 69.0 + path_length(MORTAR_WALK) / m_walk.speed()
                m_lesung.draw(f, m_lesung.index(T - t_sit, "pingpong"), *MORTAR_SEAT, occ=o_, bayer=bayer)
        fade = 1.0 - ease((T - 71.0) / 2.0)
        if fade > 0:
            spr, t0 = (b_point_g, E4) if T < 70.4 else (b_idle_g, 70.4)
            person(f, spr, spr.index(T - t0, "pingpong"), *BOY_G, o_, g, (5, 2), fade)

    def draw(i, t_, T):
        f = np.zeros((G, G, 3), np.uint8)
        plate = "deso"
        for s, key in SHOTS:
            if T >= s:
                plate = key
        if plate == "deso":
            village(f, T)
        elif plate == "gubug":
            yard(f, T, second=T >= E4)
        elif plate == "rowo":
            f[:] = plates["rowo"]
            mortar(f, T, DRIFT, E5, E6, m_drift)
        else:
            f[:] = plates["rowo_pening"]
            mortar(f, T, DAWN, E6, E6 + 13.0, m_drift)
        f[~ground[plate]] = paper
        if T < 9.0:
            al = ease((T - 0.6) / 1.0) * (1 - ease((T - 7.8) / 1.0))
            f[title & (bayer < al)] = INK
        caps.draw(f, T)
        return f

    return draw
