# Maja Pait. East Java, 1293. A farm woman of Daha. Soldiers take her son to defend Daha.
# The Yuan army and Wijaya's men take the town together, and the son dies at the gate.
# She clears the Tarik forest for the new capital. The only food there is the bitter maja fruit.
# At the coronation she tastes the fruit that gives the kingdom its name. She goes home and kneels at his grave.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import Sprite, Occlusion, Captions, contact_shadow, bayer_field, ease, title_mask, font_path, along, path_length, INK, small_flame

G = 360

# The farm, read from the plate grid.
COOK = (245, 215)                                   # The mother at the clay stove.
REAP = (148, 178)                                   # The son cuts rice by the path.
SON_OUT = [(148, 178), (160, 205), (170, 240), (178, 268)]
SOLDIER_IN = [(178, 268), (165, 222)]
SOLDIER_OUT = [(165, 222), (172, 245), (180, 270)]
HOME = [(178, 268), (184, 242)]                     # She comes home up the path.
GRAVE = (184, 242)                                  # She kneels by the grave.
# Daha. The Yuan soldiers come up from the junks. The son and a soldier of Daha hold the gate.
YUAN_A = [(135, 205), (160, 170)]
YUAN_B = (240, 164)
SON_GATE, GUARD = (195, 152), (150, 152)
FLAMES = [(110, 82, 7), (126, 78, 9), (146, 81, 6), (291, 108, 8), (309, 111, 6)]
# The Tarik clearing.
CHOP = (178, 197)
TREE = (120, 203)
DIG = (190, 245)
# The palace.
DANCER, NOBLE = (175, 195), (232, 202)
WATCH = (168, 236)
LEAVE = [(168, 236), (196, 264)]


class Lazy:
    """Loads a sprite on first use, so a window renders with only its own scene baked."""

    def __init__(self, load):
        self.load, self.obj = load, None

    def __getattr__(self, k):
        if self.obj is None:
            self.obj = self.load()
        return getattr(self.obj, k)


def make(ctx):
    root = Path(ctx["root"])
    brief = ctx["brief"]
    beats = np.array(json.loads((root / "music" / "take_b.analysis.json").read_text())["beats"])
    bayer = bayer_field(G)

    def snap(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    E1, E2, E3, E4 = snap(28.3), snap(43.1), snap(68.7), snap(95.2)
    SHOTS = [(0.0, "sawah"), (E1, "dhoho"), (E2, "tarik"), (E3, "kraton"), (E4, "sawah_sepi")]

    names = ("sawah", "sawah_sepi", "dhoho", "tarik", "kraton")
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in names}
    paper = plates["sawah"][2, 2].copy()
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {k: Occlusion(root, k) for k in names}
    S = lambda hero, name: Lazy(lambda: Sprite(root, name, hero))
    e = {n: S("emak", n) for n in ("e_cook", "e_sad", "e_chop", "e_walk_l", "e_pick", "e_eat", "e_idle_k", "e_eat_k", "e_walk_out", "e_walk_in", "e_kneel")}
    a = {n: S("anak", n) for n in ("a_reap", "a_walk", "a_fight", "a_death")}
    p_ = {n: S("prajurit", n) for n in ("p_walk_in", "p_point", "p_walk_out", "p_fight", "p_dig")}
    y_ = {n: S("yuan", n) for n in ("y_walk_ur", "y_strike", "y_stance")}
    dancer, noble = S("penari", "d_court"), S("ratu", "r_court")
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)

    def walk_path(sprite, path, t0, T):
        u = (T - t0) * sprite.speed() / path_length(path)
        return along(path, u), sprite.index(T - t0), u >= 1

    def arrive(sprite, path, t0):
        return t0 + path_length(path) / sprite.speed()

    def person(f, sprite, i, x, y, key, shadow=(5, 2), reveal=1.0):
        if reveal >= 1:
            contact_shadow(f, int(x), int(y), shadow[0], shadow[1], 0.6, bayer, ground[key], occ=occ[key])
        sprite.draw(f, i, int(x), int(y), occ=occ[key], reveal=reveal, bayer=bayer)

    def hold_end(sprite, t, tail=14):
        """Plays a clip once, then rocks gently over its last frames, so a held pose never freezes."""
        n = sprite.n
        i = sprite.index(t, "once")
        if i < n - 1:
            return i
        k = int((t - (n - 1) / sprite.fps) * sprite.fps) % (2 * tail)
        return n - 1 - (k if k < tail else 2 * tail - k)

    def farm(f, T):
        f[:] = plates["sawah"]
        people = []
        # The mother cooks. When the soldier comes, she stands and watches the path.
        if T < 17.0:
            people.append((COOK[1], lambda: person(f, e["e_cook"], e["e_cook"].index(T, "pingpong"), *COOK, "sawah")))
        else:
            people.append((COOK[1], lambda: person(f, e["e_sad"], e["e_sad"].index(T - 17.0, "pingpong"), *COOK, "sawah")))
        # The son cuts rice. The soldier takes him down the path.
        if T < 21.0:
            people.append((REAP[1], lambda: person(f, a["a_reap"], a["a_reap"].index(T, "loop"), *REAP, "sawah")))
        else:
            (x, y), i, done = walk_path(a["a_walk"], SON_OUT, 21.0, T)
            fade = 1.0 - ease((T - (arrive(a["a_walk"], SON_OUT, 21.0) - 1.0)) / 1.0)
            if fade > 0:
                people.append((y, lambda x=x, y=y, i=i, fade=fade: person(f, a["a_walk"], i, x, y, "sawah", reveal=fade)))
        if T >= 15.5:
            t_in = arrive(p_["p_walk_in"], SOLDIER_IN, 15.5)
            if T < t_in:
                (x, y), i, _ = walk_path(p_["p_walk_in"], SOLDIER_IN, 15.5, T)
                people.append((y, lambda x=x, y=y, i=i: person(f, p_["p_walk_in"], i, x, y, "sawah")))
            elif T < 22.5:
                people.append((SOLDIER_IN[1][1], lambda: person(f, p_["p_point"], p_["p_point"].index(T - t_in, "pingpong"), *SOLDIER_IN[1], "sawah")))
            else:
                (x, y), i, done = walk_path(p_["p_walk_out"], SOLDIER_OUT, 22.5, T)
                fade = 1.0 - ease((T - (arrive(p_["p_walk_out"], SOLDIER_OUT, 22.5) - 1.0)) / 1.0)
                if fade > 0:
                    people.append((y, lambda x=x, y=y, i=i, fade=fade: person(f, p_["p_walk_out"], i, x, y, "sawah", reveal=fade)))
        for _, d in sorted(people, key=lambda q: q[0]):
            d()

    def daha(f, T):
        f[:] = plates["dhoho"]
        # The burnt roofs still burn.
        for x, y, s in FLAMES:
            small_flame(f, x, y, T, s)
        people = []
        # Yuan A walks up from the junks, then strikes. Yuan B holds his stance by the wall. A walk would cross the cart.
        t_in = arrive(y_["y_walk_ur"], YUAN_A, E1)
        if T < t_in:
            (x, y), i, _ = walk_path(y_["y_walk_ur"], YUAN_A, E1, T)
            people.append((y, lambda x=x, y=y, i=i: person(f, y_["y_walk_ur"], i, x, y, "dhoho")))
        else:
            people.append((YUAN_A[-1][1], lambda: person(f, y_["y_strike"], y_["y_strike"].index(T - t_in, "pingpong"), *YUAN_A[-1], "dhoho")))
        stance = y_["y_stance"]
        t_b = E1 - 27.39157813181195  # The stance phase of the approved render.
        people.append((YUAN_B[1], lambda: person(f, stance, stance.index(T - t_b, "pingpong"), *YUAN_B, "dhoho")))
        people.append((GUARD[1], lambda: person(f, p_["p_fight"], p_["p_fight"].index(T - E1 + 0.5, "pingpong"), *GUARD, "dhoho")))
        # The son fights at the gate. On "Aku ora mulih" he falls, and he fades from the square.
        if T < 40.0:
            people.append((SON_GATE[1], lambda: person(f, a["a_fight"], a["a_fight"].index(T - E1, "pingpong"), *SON_GATE, "dhoho")))
        else:
            fade = 1.0 - ease((T - 41.6) / 1.2)
            if fade > 0:
                people.append((SON_GATE[1], lambda: person(f, a["a_death"], hold_end(a["a_death"], T - 40.0), *SON_GATE, "dhoho", reveal=fade)))
        for _, d in sorted(people, key=lambda q: q[0]):
            d()

    def clearing(f, T):
        f[:] = plates["tarik"]
        people = [(DIG[1], lambda: person(f, p_["p_dig"], p_["p_dig"].index(T - E2, "pingpong"), *DIG, "tarik"))]
        # She cuts the forest. Then she walks to a maja tree, picks a fruit and eats it.
        if T < 55.0:
            people.append((CHOP[1], lambda: person(f, e["e_chop"], e["e_chop"].index(T - E2, "loop"), *CHOP, "tarik")))
        else:
            path = [CHOP, TREE]
            t_at = arrive(e["e_walk_l"], path, 55.0)
            if T < t_at:
                (x, y), i, _ = walk_path(e["e_walk_l"], path, 55.0, T)
                people.append((y, lambda x=x, y=y, i=i: person(f, e["e_walk_l"], i, x, y, "tarik")))
            elif T < 59.3:
                people.append((TREE[1], lambda: person(f, e["e_pick"], e["e_pick"].index(T - t_at, "pingpong"), *TREE, "tarik")))
            else:
                people.append((TREE[1], lambda: person(f, e["e_eat"], e["e_eat"].index(T - 59.3, "pingpong"), *TREE, "tarik")))
        for _, d in sorted(people, key=lambda q: q[0]):
            d()

    def palace(f, T):
        f[:] = plates["kraton"]
        people = [(DANCER[1], lambda: person(f, dancer, dancer.index(T - E3, "loop"), *DANCER, "kraton")),
                  (NOBLE[1], lambda: person(f, noble, noble.index(T - E3 + 0.6, "loop"), *NOBLE, "kraton"))]
        # She watches the feast with the fruit. She tastes it. Then she leaves.
        if T < 75.5:
            people.append((WATCH[1], lambda: person(f, e["e_idle_k"], e["e_idle_k"].index(T - E3, "pingpong"), *WATCH, "kraton")))
        elif T < 81.0:
            people.append((WATCH[1], lambda: person(f, e["e_eat_k"], e["e_eat_k"].index(T - 75.5, "pingpong"), *WATCH, "kraton")))
        else:
            (x, y), i, _ = walk_path(e["e_walk_out"], LEAVE, 81.0, T)
            fade = 1.0 - ease((T - (arrive(e["e_walk_out"], LEAVE, 81.0) - 1.0)) / 1.0)
            if fade > 0:
                people.append((y, lambda x=x, y=y, i=i, fade=fade: person(f, e["e_walk_out"], i, x, y, "kraton", reveal=fade)))
        for _, d in sorted(people, key=lambda q: q[0]):
            d()

    def grave(f, T):
        f[:] = plates["sawah_sepi"]
        # She comes home up the path and kneels by the grave.
        t_at = arrive(e["e_walk_in"], HOME, E4)
        if T < t_at:
            (x, y), i, _ = walk_path(e["e_walk_in"], HOME, E4, T)
            person(f, e["e_walk_in"], i, x, y, "sawah_sepi")
        else:
            person(f, e["e_kneel"], hold_end(e["e_kneel"], T - t_at), *GRAVE, "sawah_sepi")

    def draw(i, t_, T):
        f = np.zeros((G, G, 3), np.uint8)
        plate = "sawah"
        for s, key in SHOTS:
            if T >= s:
                plate = key
        {"sawah": farm, "dhoho": daha, "tarik": clearing, "kraton": palace, "sawah_sepi": grave}[plate](f, T)
        f[~ground[plate]] = paper
        if T < 9.0:
            al = ease((T - 0.6) / 1.0) * (1 - ease((T - 7.8) / 1.0))
            f[title & (bayer < al)] = INK
        caps.draw(f, T)
        return f

    return draw
