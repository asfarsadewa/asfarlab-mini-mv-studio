# Gogaeknim. Seoul, 2012 to 2019. Ji-eun answers calls on the 12th floor. Every call opens with "I love you, customer".
# The supervisor counts her breaks. At three in the morning the team dances in the stairwell.
# A notice comes: a machine will take the line, and it learned from her voice. She takes the last call alone.
# The machine answers in her voice. The team dances once more in the dark stairwell. She walks out. The machine stays on.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import Sprite, Occlusion, Captions, contact_shadow, bayer_field, ease, title_mask, font_path, along, path_length, INK

G = 360

# The call centre floor, read from the plate grid. The team faces the monitors.
SEAT_J = (72, 254)      # Ji-eun, front row, first desk. The same desk stays on the empty floor.
SEAT_W2 = (116, 264)    # Front row, second desk.
SEAT_M1 = (145, 238)    # Middle row. The front row hides the legs.
SEAT_W3 = (185, 245)
SEAT_M2 = (225, 253)
BOSS_IN = (258, 268)    # The supervisor waits at the front right of the floor.
BOSS_AT = (132, 277)    # He stops behind Ji-eun and points at her.
BOSS_RAP = (212, 282)   # In the rap he stands at the front and points at the room.
# Ji-eun leaves the empty floor along the front, then up the right aisle to the door.
EXIT_A = [(78, 262), (190, 284)]
EXIT_B = [(190, 284), (270, 262), (302, 224), (300, 197)]
# The stairwell landing. Ji-eun leads at the front.
DANCE = {"jieun": (205, 290), "w2": (110, 262), "w3": (160, 280), "m1": (252, 276), "m2": (292, 258)}
OFFSET = {"jieun": 0.0, "w2": 0.53, "w3": 1.07, "m1": 0.53, "m2": 1.6}
DARK = (0.42, 0.48, 0.66)              # The dark stairwell grade.
EXIT_GLOW = (284, 168, 80, (0.42, 0.62, 0.5))  # The green exit lamp lights the near dancers.
# The wall screen and the smart speakers.
SCREEN = (185, 105, 270, 160)
RING = (254, 156, 14, 5.5, 10, 3)      # The close-up speaker: centre, outer and inner radii.
GREEN = np.array([110, 235, 140], np.float32)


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
    beats = np.array(json.loads((root / "music" / "take_a.analysis.json").read_text())["beats"])
    words = json.loads((root / "music" / "take_a.words.json").read_text(encoding="utf-8"))
    words = [w for w in words.get("words", words) if w.get("type", "word") == "word"]
    bayer = bayer_field(G)

    def snap(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    # Scene edges sit on beats.
    E1, E2, E3, E4, E5, E6 = snap(26.6), snap(49.4), snap(62.0), snap(70.3), snap(79.0), snap(97.0)
    SHOTS = [(0.0, "samu"), (E1, "gyedan"), (E2, "samu"), (E3, "samu_bin"), (E4, "mesin"), (E5, "gyedan_kkeojin"), (E6, "samu_bin")]

    names = ("samu", "samu_bin", "gyedan", "gyedan_kkeojin", "mesin")
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in names}
    paper = plates["samu"][2, 2].copy()
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {k: Occlusion(root, k) for k in ("samu", "samu_bin", "gyedan", "gyedan_kkeojin")}
    S = lambda hero, name: Lazy(lambda: Sprite(root, name, hero))
    team = ("jieun", "w2", "w3", "m1", "m2")
    call = {c: S(c, f"{'j' if c == 'jieun' else c}_call") for c in team}
    dance = {c: S(c, f"{'j' if c == 'jieun' else c}_dance") for c in team}
    j_sad, j_dr, j_ur = S("jieun", "j_sad"), S("jieun", "j_walk_dr"), S("jieun", "j_walk_ur")
    t_l, t_point, t_idle = S("timjang", "t_walk_l"), S("timjang", "t_point"), S("timjang", "t_idle")
    caps = Captions(brief["lines"], paper, top_font=(font_path("malgun.ttf"), 15), mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)

    # The red bars of the wall screen. They flare on each beat.
    x0, y0, x1, y1 = SCREEN
    p_ = plates["samu"].astype(np.int32)
    bars = np.zeros((G, G), bool)
    bars[y0:y1, x0:x1] = (p_[y0:y1, x0:x1, 0] > p_[y0:y1, x0:x1, 1] + 30)
    # The ring of the close-up speaker.
    yy, xx = np.mgrid[0:G, 0:G]
    cx, cy, ro, rq, ri, rj = RING
    ring = (((xx - cx) / ro) ** 2 + ((yy - cy) / rq) ** 2 <= 1) & (((xx - cx) / ri) ** 2 + ((yy - cy) / rj) ** 2 > 1) & (yy <= cy + 1)

    def beat_at(t):
        """The last beat at or before t, so that a move keeps the beat and never waits on frame 0."""
        earlier = beats[beats <= t]
        return float(earlier[-1]) if len(earlier) else t

    def pulse(T, rate=6.0):
        past = beats[beats <= T]
        return float(np.exp(-(T - past[-1]) * rate)) if len(past) else 0.0

    def voice(T, start, end):
        """1 while a sung word in the window sounds, with a short tail."""
        v = 0.0
        for w in words:
            if start <= w["start"] <= end:
                if w["start"] <= T <= w["end"]:
                    return 1.0
                if T > w["end"]:
                    v = max(v, float(np.exp(-(T - w["end"]) * 5)))
        return v

    def glow(f, mask, k, base=0.25):
        a = base + (1 - base) * k
        m = mask & (bayer < max(a, 0.15) + 0.35)
        f[m] = np.clip(f[m] * (1 - a) + GREEN * a, 0, 255).astype(np.uint8)

    def walk_path(sprite, path, t0, T):
        u = (T - t0) * sprite.speed() / path_length(path)
        return along(path, u), sprite.index(T - t0), u >= 1

    def person(f, sprite, i, x, y, o_, g, shadow=(6, 2), grade=None, light=None, reveal=1.0):
        if reveal >= 1:
            contact_shadow(f, x, y, shadow[0], shadow[1], 0.6, bayer, g, occ=o_)
        sprite.draw(f, i, x, y, occ=o_, grade=grade, light=light, reveal=reveal, bayer=bayer)

    def seated(f, T, o_, g, who):
        # Each agent sits at a desk on a call. The phases differ, so the room never moves as one.
        for n, c in enumerate(who):
            seat = {"jieun": SEAT_J, "w2": SEAT_W2, "m1": SEAT_M1, "w3": SEAT_W3, "m2": SEAT_M2}[c]
            person(f, call[c], call[c].index(T + 1.7 * n, "pingpong"), *seat, o_, g, (5, 2))

    def floor(f, T, rap):
        f[:] = plates["samu"]
        g, o_ = ground["samu"], occ["samu"]
        # The wall screen counts the waiting calls. In the rap the red bars flare on the beat.
        k = pulse(T) * (1.0 if rap else 0.4)
        if k > 0.05:
            m = bars & (bayer < k)
            f[m] = np.clip(f[m].astype(np.int32) + 60, 0, 255).astype(np.uint8)
        # Draw from the back row to the front row.
        seated(f, T, o_, g, ("m2", "w3", "m1", "w2", "jieun"))
        if not rap:
            # The supervisor waits, walks to Ji-eun and points at her on the toilet line.
            if T < 13.0:
                person(f, t_idle, t_idle.index(T, "pingpong"), *BOSS_IN, o_, g)
            else:
                (x, y), i, done = walk_path(t_l, [BOSS_IN, BOSS_AT], 13.0, T)
                if not done:
                    person(f, t_l, i, x, y, o_, g)
                elif T < 22.0 or T > 25.8:
                    person(f, t_idle, t_idle.index(T - 13.0, "pingpong"), *BOSS_AT, o_, g)
                else:
                    person(f, t_point, t_point.index(T - 22.0, "pingpong"), *BOSS_AT, o_, g)
        else:
            # The notice. He points at the room while the rap names the machine.
            if 57.0 <= T < 60.8:
                person(f, t_point, t_point.index(T - 57.0, "pingpong"), *BOSS_RAP, o_, g)
            else:
                person(f, t_idle, t_idle.index(T - E2, "pingpong"), *BOSS_RAP, o_, g)

    def stairs(f, T, key, start):
        f[:] = plates[key]
        g, o_ = ground[key], occ[key]
        dark = key == "gyedan_kkeojin"
        # Back dancers first. Each dancer keeps the beat from the same downbeat, a step apart.
        for c in sorted(team, key=lambda c: DANCE[c][1]):
            x, y = DANCE[c]
            i = dance[c].index(T - beat_at(start) + OFFSET[c], "loop")
            person(f, dance[c], i, x, y, o_, g, (9, 3), grade=DARK if dark else None, light=EXIT_GLOW if dark else None)

    def empty_floor(f, T):
        f[:] = plates["samu_bin"]
        g, o_ = ground["samu_bin"], occ["samu_bin"]
        if T < E4:
            # The last call. She sits alone.
            person(f, call["jieun"], call["jieun"].index(T - E3, "pingpong"), *SEAT_J, o_, g, (5, 2))
        else:
            # The outro. She stands by the desk, then walks to the door and out.
            if T < 100.5:
                person(f, j_sad, j_sad.index(T - E6, "pingpong"), *EXIT_A[0], o_, g)
                return
            (x, y), i, done = walk_path(j_dr, EXIT_A, 100.5, T)
            if not done:
                person(f, j_dr, i, x, y, o_, g)
                return
            t1 = 100.5 + path_length(EXIT_A) / j_dr.speed()
            (x, y), i, done = walk_path(j_ur, EXIT_B, t1, T)
            t2 = t1 + path_length(EXIT_B) / j_ur.speed()
            # She fades through the door over one second.
            fade = 1.0 - ease((T - t2) / 1.0) if done else 1.0
            if fade > 0:
                person(f, j_ur, j_ur.index(T - t1), x, y, o_, g, reveal=fade)

    def close_up(f, T):
        f[:] = plates["mesin"]
        # The machine answers in her voice. The ring lights with each word.
        glow(f, ring, voice(T, 70.0, 78.5), base=0.2)

    def draw(i, t_, T):
        f = np.zeros((G, G, 3), np.uint8)
        plate = "samu"
        for s, key in SHOTS:
            if T >= s:
                plate = key
        if plate == "samu":
            floor(f, T, rap=T >= E2)
        elif plate in ("gyedan", "gyedan_kkeojin"):
            stairs(f, T, plate, E1 if plate == "gyedan" else E5)
        elif plate == "samu_bin":
            empty_floor(f, T)
        else:
            close_up(f, T)
        f[~ground[plate]] = paper
        if T < 8.0:
            al = ease((T - 0.6) / 1.0) * (1 - ease((T - 6.8) / 1.0))
            f[title & (bayer < al)] = INK
        caps.draw(f, T)
        return f

    return draw
