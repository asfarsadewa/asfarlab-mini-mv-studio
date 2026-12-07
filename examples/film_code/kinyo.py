# 金曜の最終 (Kinyo no Saishu). Osaka and Tokyo, 1988 to 1989.
# Yuki meets the Friday last train at Shin-Osaka. Kenji works later each week. One Friday he does not come.
import json
from pathlib import Path

import numpy as np
from PIL import Image

from pixkit import Sprite, Occlusion, Captions, bayer_field, contact_shadow, ease, along, path_length, title_mask, INK
from studio_paths import font_path

G = 360
# The platform. The near track has its doors at x 125 and x 183.
YUKI = (145, 180)                       # Where Yuki waits each Friday, between two lamps.
DOOR = (186, 174)                       # Kenji steps off the train here.
KSTOP = (160, 186)                      # He stops beside her.
OUT = [(145, 180), (122, 172)]          # She walks away to the left, and fades before the lamp.
# The office. The one lit desk is at the front right. Its chair is tucked under the front edge.
DESK = (208, 252)
# Yuki's room. She stands at the shelf with the pink phone.
PHONE = (108, 202)
# Grades, so the people sit in the light of each plate.
NIGHT = (0.92, 0.88, 0.86)
OFFICE = (0.86, 0.84, 0.86)
ROOM = (1.0, 0.92, 0.82)


class Lazy:
    """Loads a sprite on first use, so a render of one scene does not need the others baked."""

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

    # Scene edges on beats. Verse 1 on the platform, the office, the phone call, the office at the clock,
    # the chorus on the empty platform, the solo and bridge at the desk, the last train, the second call, dawn.
    E = [0.0] + [snap(t) for t in (15.9, 19.3, 28.8, 35.3, 48.6, 64.1, 84.2, 95.5)]
    SHOTS = list(zip(E, ["platform_1", "office_1", "room_1", "office_2", "platform_2", "office_3", "platform_3", "room_2", "dawn"]))

    names = ("hoomu", "hoomu_densha", "jimusho", "jimusho_asa", "heya")
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in names}
    paper = plates["hoomu"][2, 2].copy()
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {k: Occlusion(root, k) for k in names}
    S = lambda hero, name: Lazy(lambda: Sprite(root, name, hero))
    k = {n: S("kenji", n) for n in ("k_walk_l", "k_idle", "k_type", "k_rest")}
    y = {n: S("yuki", n) for n in ("y_idle", "y_wave", "y_walk_l", "y_sad", "y_phone", "y_kneel")}
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G, y=6)  # Higher than the default, so the place line clears the first lamp.

    def person(f, spr, i, x, yy, key, grade, shadow=(6, 2), reveal=1.0):
        if reveal >= 1:
            contact_shadow(f, int(x), int(yy), shadow[0], shadow[1], 0.6, bayer, ground[key], occ=occ[key])
        spr.draw(f, i, int(x), int(yy), occ=occ[key], grade=grade, reveal=reveal, bayer=bayer)

    def hold_end(spr, t, tail=14):
        """Plays a clip once, then rocks gently over its last frames, so a held pose never freezes."""
        n = spr.n
        i = spr.index(t, "once")
        if i < n - 1:
            return i
        kk = int((t - (n - 1) / spr.fps) * spr.fps) % (2 * tail)
        return n - 1 - (kk if kk < tail else 2 * tail - kk)

    def mix(a, b, u):
        """A Bayer dissolve from plate a to plate b."""
        if u <= 0:
            return a.copy()
        if u >= 1:
            return b.copy()
        out = a.copy()
        m = bayer < u
        out[m] = b[m]
        return out

    # The platform scenes ------------------------------------------------------------------
    def platform_1(f, T):
        f[:] = plates["hoomu_densha"]
        key = "hoomu_densha"
        people = []
        # Yuki waits, facing the train. When Kenji reaches her, she waves.
        if T < 12.8:
            people.append((YUKI[1], lambda: person(f, y["y_idle"], y["y_idle"].index(T, "pingpong"), *YUKI, key, NIGHT)))
        else:
            people.append((YUKI[1], lambda: person(f, y["y_wave"], y["y_wave"].index(T - 12.8, "pingpong"), *YUKI, key, NIGHT)))
        # Kenji steps off the train and walks to her. Nothing is drawn before he steps out.
        t0 = 8.2
        if T >= t0:
            path = [DOOR, KSTOP]
            t_in = t0 + path_length(path) / k["k_walk_l"].speed()
            if T < t_in:
                u = (T - t0) * k["k_walk_l"].speed() / path_length(path)
                x, yy = along(path, u)
                rev = ease((T - t0) / 0.4)
                people.append((yy, lambda x=x, yy=yy, rev=rev: person(f, k["k_walk_l"], k["k_walk_l"].index(T - t0), x, yy, key, NIGHT, reveal=rev)))
            else:
                people.append((KSTOP[1], lambda t_in=t_in: person(f, k["k_idle"], k["k_idle"].index(T - t_in, "pingpong"), *KSTOP, key, NIGHT)))
        for _, d in sorted(people, key=lambda q: q[0]):
            d()

    def platform_2(f, T):
        # The chorus. Yuki waits alone on the empty platform. Then her shoulders drop.
        f[:] = plates["hoomu"]
        s = 42.0
        if T < s:
            person(f, y["y_idle"], y["y_idle"].index(T - E[4], "pingpong"), *YUKI, "hoomu", NIGHT)
        else:
            person(f, y["y_sad"], y["y_sad"].index(T - s, "pingpong"), *YUKI, "hoomu", NIGHT)

    def platform_3(f, T):
        # The last train comes in. Its doors open and close. Nobody gets off. The train leaves, and Yuki walks away.
        arrive, leave = E[6], 73.4
        u = ease((T - arrive) / 1.0) * (1 - ease((T - leave) / 1.2))
        f[:] = mix(plates["hoomu"], plates["hoomu_densha"], u)
        key = "hoomu_densha" if u > 0.5 else "hoomu"
        walk = 79.5
        if T < 68.0:
            person(f, y["y_idle"], y["y_idle"].index(T - arrive, "pingpong"), *YUKI, key, NIGHT)
        elif T < walk:
            person(f, y["y_sad"], y["y_sad"].index(T - 68.0, "pingpong"), *YUKI, key, NIGHT)
        else:
            spr = y["y_walk_l"]
            L = path_length(OUT)
            u = (T - walk) * spr.speed() * 0.8 / L
            fade = 1.0 - ease((u - 0.55) / 0.45)
            if fade > 0:
                x, yy = along(OUT, min(u, 1.0))
                person(f, spr, spr.index((T - walk) * 0.8), x, yy, key, NIGHT, reveal=fade)

    # The office scenes ---------------------------------------------------------------------
    def office(f, T, rest_at=None):
        f[:] = plates["jimusho"]
        if rest_at is None or T < rest_at:
            person(f, k["k_type"], k["k_type"].index(T, "pingpong"), *DESK, "jimusho", OFFICE, shadow=(8, 3))
        else:
            person(f, k["k_rest"], hold_end(k["k_rest"], T - rest_at), *DESK, "jimusho", OFFICE, shadow=(8, 3))

    def office_1(f, T):
        office(f, T)

    def office_2(f, T):
        office(f, T)

    def office_3(f, T):
        # The solo, then the bridge. On "ペンを置いたら" he lays his head on his arms.
        office(f, T, rest_at=57.8)

    def dawn(f, T):
        # The empty office goes from night to dawn. The lamp goes off. White flowers and the unused ticket stay on the desk.
        f[:] = mix(plates["jimusho"], plates["jimusho_asa"], ease((T - E[8] - 1.0) / 6.0))

    # Yuki's room ------------------------------------------------------------------------
    def room(f, T, t0, kneel_at):
        f[:] = plates["heya"]
        if T < kneel_at:
            person(f, y["y_phone"], y["y_phone"].index(T - t0, "pingpong"), *PHONE, "heya", ROOM, shadow=(12, 4))
        else:
            person(f, y["y_kneel"], hold_end(y["y_kneel"], T - kneel_at), *PHONE, "heya", ROOM, shadow=(12, 4))

    def room_1(f, T):
        # "ごめん今週も". She listens. When the crosses on the calendar come, she sinks to her knees.
        room(f, T, E[2], 25.7)

    def room_2(f, T):
        # The second call, that night. She answers. Then she kneels by the phone.
        room(f, T, E[7], 90.0)

    scenes = {"platform_1": platform_1, "office_1": office_1, "room_1": room_1, "office_2": office_2,
              "platform_2": platform_2, "office_3": office_3, "platform_3": platform_3, "room_2": room_2, "dawn": dawn}

    def draw(i, t, T):
        f = np.empty((G, G, 3), np.uint8)
        key = SHOTS[0][1]
        for s, name in SHOTS:
            if T >= s:
                key = name
        scenes[key](f, T)
        # The title holds over the first bars, then dissolves.
        if T < 7.0:
            u = 1 - ease((T - 4.5) / 2.5)
            m = title & (bayer < u)
            f[m] = INK
        caps.draw(f, T)
        return f

    return draw
