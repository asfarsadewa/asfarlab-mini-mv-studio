# 起立 (Qili). Huining, Gansu, 1986 to 2006. A substitute teacher on a loess ridge.
# Scenes: the ridge in 1986, the classroom, the ridge in 2006, the last lesson, the work places of the grown pupils, the ridge at dusk.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import (INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, ease, path_length, title_mask)
from studio_paths import font_path

# Scene edges sit on beats of take E.
SCENES = [
    ("ridge86", 0.0, 31.133, "liang_1986"),
    ("room86", 31.133, 54.567, "jiaoshi"),
    ("ridge06", 54.567, 68.767, "liang_2006"),
    ("room06", 68.767, 78.033, "jiaoshi"),
    ("work", 78.033, 94.4, "chejian"),
    ("dusk", 94.4, 999.0, "liang_2006"),
]
DUSK = (1.0, 0.80, 0.66)
DUSK_SPRITE = (0.92, 0.76, 0.64)

# The ridge path from the spring pool up to the yard, in grid pixels.
POOL, P1, P2, P3, P4, TOP = (214, 276), (224, 263), (231, 250), (252, 236), (224, 215), (248, 184)
YARD = (240, 177)
DOOR = (163, 161)


class Route:
    """One person on one plate: walk legs and hold legs in order from a start time.
    A walk leg is ("walk", job, points, seconds). Its clip plays at the pace that the distance needs.
    A hold leg is ("hold", job, seconds, mode, point). seconds None holds until the scene ends."""

    def __init__(self, film, cast, start, legs, grade=None, reveal_at=None):
        self.cast, self.grade, self.reveal_at = cast, grade, reveal_at
        self.legs, t = [], start
        for leg in legs:
            spr = film.sprite(cast, leg[1])
            if leg[0] == "walk":
                pts, secs = leg[2], leg[3]
                natural = path_length(pts) / spr.speed()
                pace = natural / secs
                if not 0.7 <= pace <= 2.05:
                    raise SystemExit(f"{cast} {leg[1]}: the clip plays at {pace:.2f} times its speed. Change the time of this leg.")
                self.legs.append(("walk", spr, t, t + secs, pts, pace))
                t += secs
            else:
                secs, mode, pt = leg[2], leg[3], leg[4]
                end = t + secs if secs is not None else 1e9
                self.legs.append(("hold", spr, t, end, pt, mode))
                t = end
        self.end = t

    def at(self, T):
        for kind, spr, t0, t1, a, b in self.legs:
            if t0 <= T < t1:
                if kind == "walk":
                    x, y = along(a, (T - t0) / (t1 - t0))
                    return spr, spr.index((T - t0) * b), x, y
                return spr, spr.index(T - t0, b), a[0], a[1]
        return None

    def points(self):
        for leg in self.legs:
            if leg[0] == "walk":
                pts = leg[4]
                for a, b in zip(pts, pts[1:]):
                    for u in np.linspace(0, 1, 12):
                        yield (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            else:
                yield leg[4]


class Film:
    def __init__(self, ctx):
        self.root = Path(ctx["root"])
        self.brief = ctx["brief"]
        self.G = ctx["grid"]
        self.bayer = bayer_field(self.G)
        self.cache = {}
        self.plates, self.ground, self.occ, self.foot = {}, {}, {}, {}
        shapes = json.loads((self.root / "occluders.json").read_text())
        for _, _, _, name in SCENES:
            if name in self.plates:
                continue
            p = np.asarray(Image.open(self.root / "plates" / f"{name}-360.png").convert("RGB"))
            self.plates[name] = p
            # The ground is every pixel that differs from the paper of this plate.
            self.ground[name] = (p != p[0, 0]).any(-1)
            self.occ[name] = Occlusion(self.root, name)
            self.foot[name] = [s["footprint"] for s in shapes.get(name, []) if "footprint" in s]
        # The dusk plate tints the island only. The paper keeps its colour.
        d = self.plates["liang_2006"].astype(np.float32)
        g = self.ground["liang_2006"]
        d[g] = d[g] * np.array(DUSK, np.float32)
        self.dusk = d.astype(np.uint8)
        self.title = title_mask(self.brief, self.G)
        self.caps = Captions(self.brief["lines"], self.brief["paper"], top_font=(font_path("msyh.ttc"), 15))
        self.board = self.chalk_names()
        self.routes = self.stage()
        self.clearance()

    def sprite(self, cast, job):
        key = (cast, job)
        if key not in self.cache:
            self.cache[key] = Sprite(self.root, job, hero=cast)
        return self.cache[key]

    # Staging. Each scene returns its routes, keyed by scene name.
    def stage(self):
        R = {}
        # The ridge in 1986. Ma climbs up from the spring at dawn. In the pre-chorus the pupils leave one by one.
        ma = Route(self, "ma", 0.4, [
            ("walk", "ma_carry_ur", [POOL, P1, P2, P3], 6.0),
            ("walk", "ma_carry_ul", [P3, P4], 3.6),
            ("walk", "ma_carry_ur", [P4, TOP], 4.0),
            ("walk", "ma_walk_ul", [TOP, YARD, (184, 166)], 5.0),
            ("hold", "ma_idle", 3.9, "loop", (184, 166)),
            ("hold", "ma_wave", None, "loop", (184, 166)),
        ])
        kids = []
        for n, k in enumerate(("k1", "k2", "k3", "k4")):
            t0 = 22.9 + n * 1.6
            kids.append(Route(self, k, t0, [
                ("walk", f"{k}_walk_dr", [DOOR, (200, 170), YARD, TOP], 7.3),
                ("walk", f"{k}_walk_dl", [TOP, P4], 3.2),
                ("walk", f"{k}_walk_dr", [P4, P3], 2.9),
                ("walk", f"{k}_walk_dl", [P3, P2, P1, POOL], 4.5),
            ], reveal_at=t0))
        R["ridge86"] = [ma] + kids
        # The classroom in 1986. The pupils sit, stand on 起立 and sway through the chorus.
        seats = {"k1": (100, 279), "k2": (128, 279), "k3": (200, 285), "k4": (228, 285)}
        room = []
        for n, (k, pt) in enumerate(seats.items()):
            rise = 30.1 + 0.08 * n
            room.append(Route(self, k, rise, [
                ("hold", f"{k}_stand", 5.0, "clamp", pt),
                ("hold", f"{k}_sway", None, "loop", pt),
            ]))
        room.append(Route(self, "ma", 31.0, [
            ("hold", "ma_idle16", 3.9, "loop", (258, 203)),
            ("hold", "ma_nod16", 2.4, "loop", (258, 203)),
            ("hold", "ma_idle16", 13.0, "loop", (258, 203)),
            ("hold", "ma_nod16", 2.4, "loop", (258, 203)),
            ("hold", "ma_idle16", None, "loop", (258, 203)),
        ]))
        R["room86"] = room
        # The ridge in 2006. The official pastes the notice on the school door. Ma stands in the yard.
        R["ridge06"] = [
            Route(self, "guan", 54.567, [
                ("walk", "gu_walk_ul", [(246, 186), YARD, (168, 163)], 5.0),
                ("hold", "gu_paste", 4.4, "pingpong", (168, 163)),
                ("walk", "gu_walk_dr", [(168, 163), YARD, TOP], 4.8),
            ]),
            Route(self, "ma_old", 54.567, [
                ("hold", "mo_idle", 6.3, "loop", (118, 171)),
                ("hold", "mo_sad", None, "loop", (118, 171)),
            ]),
        ]
        # The last lesson. Ma fills the rest of the blackboard with names.
        R["room06"] = [Route(self, "ma_old", 68.767, [
            ("hold", "mo_write", 7.3, "loop", (248, 198)),
            ("hold", "mo_back16", None, "loop", (272, 198)),
        ])]
        # The grown pupils stand up at their work places, then dance the final chorus.
        spots = {"w4": (86, 257), "w5": (118, 263), "w1": (212, 250), "w2": (246, 263), "w3": (280, 252)}
        work = []
        for n, (w, pt) in enumerate(spots.items()):
            first, second = ("groove", "hook") if n % 2 == 0 else ("hook", "groove")
            work.append(Route(self, w, 76.8 + 0.12 * n, [
                ("hold", f"{w}_stand", 4.7, "clamp", pt),
                ("hold", f"{w}_{first}", 6.9, "loop", pt),
                ("hold", f"{w}_{second}", None, "loop", pt),
            ]))
        R["work"] = work
        # Dusk. Ma leaves the school and walks down the ridge. Halfway down he turns back once.
        R["dusk"] = [Route(self, "ma_old", 94.4, [
            ("hold", "mo_idle", 1.6, "loop", (184, 166)),
            ("walk", "mo_walk_dr", [(184, 166), YARD, TOP], 5.0),
            ("walk", "mo_walk_dl", [TOP, P4], 3.2),
            ("hold", "mo_back", 4.6, "loop", P4),
            ("walk", "mo_walk_dr", [P4, P3], 3.0),
            ("walk", "mo_walk_dl", [P3, P2, P1, POOL], 4.6),
            ("hold", "mo_sad", None, "loop", POOL),
        ], grade=DUSK_SPRITE)]
        return R

    def clearance(self):
        """Stop the render if a person stands or walks inside a solid footprint."""
        for scene, _, _, plate in SCENES:
            for route in self.routes[scene]:
                for x, y in route.points():
                    for cx, cy, rx, ry in self.foot[plate]:
                        if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1:
                            raise SystemExit(f"{scene}: {route.cast} enters a footprint at {x:.0f}, {y:.0f}.")

    def chalk_names(self):
        """Rows of small chalk strokes on the blackboard. They read as names at this size. No glyph is readable."""
        rng = np.random.default_rng(7)
        marks = np.zeros((self.G, self.G), bool)
        for row in range(7):
            y = 142 + row * 5
            x = 171
            while x < 274:
                w = int(rng.integers(4, 9))
                for dx in range(w):
                    if rng.random() < 0.72:
                        marks[y + int(rng.integers(0, 2)), min(x + dx, 274)] = True
                x += w + int(rng.integers(2, 4))
        return marks

    def scene_at(self, T):
        for name, t0, t1, plate in SCENES:
            if t0 <= T < t1:
                return name, t0, plate
        return SCENES[-1][0], SCENES[-1][1], SCENES[-1][3]

    def frame(self, T):
        scene, t0, plate = self.scene_at(T)
        f = (self.dusk if scene == "dusk" else self.plates[plate]).copy()
        occ, ground = self.occ[plate], self.ground[plate]
        if scene in ("ridge06", "dusk") and (scene == "dusk" or T >= 61.0):
            self.notice(f, 1.0 if scene == "dusk" else ease((T - 61.0) / 0.5))
        if scene == "room06":
            self.write_board(f, T)
        people = []
        for route in self.routes[scene]:
            got = route.at(T)
            if got:
                people.append((got[3], route, got))
        for _, route, (spr, i, x, y) in sorted(people, key=lambda p: p[0]):
            reveal = 1.0
            if route.reveal_at is not None:
                reveal = ease((T - route.reveal_at) / 0.35)
            contact_shadow(f, x, y, 4 if plate != "jiaoshi" else 6, 1.6, 0.55 * reveal, self.bayer, ground, occ=occ)
            spr.draw(f, i, x, y, occ=occ, grade=route.grade, reveal=reveal, bayer=self.bayer)
        if scene == "dusk":
            self.dust(f, T)
        if T < 5.6:
            on = self.title & (self.bayer < 1 - ease((T - 4.6) / 1.0))
            f[on] = INK
        self.caps.draw(f, T)
        return f

    def notice(self, f, u):
        """The county notice on the school door: white paper with a red stamp."""
        m = np.zeros(f.shape[:2], bool)
        m[140:148, 157:163] = True
        m &= self.bayer < u
        f[m] = (236, 232, 222)
        if u >= 1:
            f[145:147, 160:162] = (190, 40, 36)

    def write_board(self, f, T):
        """Most of the board is full when the bridge starts. Ma adds the last names on the right."""
        u = ease((T - 69.0) / 6.8)
        edge = 236 + (274 - 236) * u
        xs = np.arange(self.G)[None, :]
        m = self.board & (xs < edge)
        f[m] = (214, 214, 206)

    def dust(self, f, T):
        """Chalk dust drifts out of the school door at dusk."""
        if T < 103.5:
            return
        rng = np.random.default_rng(3)
        for _ in range(14):
            born = 103.5 + rng.random() * 9.0
            age = T - born
            if 0 <= age < 5.0:
                x = int(DOOR[0] + rng.integers(-4, 5) + age * (5 + rng.random() * 6))
                y = int(DOOR[1] - 10 - age * (3 + rng.random() * 4) + np.sin(age * 2 + born) * 2)
                if 0 <= x < self.G and 0 <= y < self.G and self.bayer[y, x] < 1 - age / 5.0:
                    f[y, x] = (236, 232, 222)


def make(ctx):
    film = Film(ctx)
    return lambda i, t, T: film.frame(T)
