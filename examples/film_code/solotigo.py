# Solotigo, 1987 - 1999. Five boys grow up in Salatiga, from primary school to the end of high school.
# Lapangan Pancasila opens and closes the film. It holds the three choruses: five kids, then four teens with a gap,
# then five men at dusk. Between them: SD 02, the kampung, Senjoyo, the road to Merbabu, SMP 1, Madya Theatre and SMA 1.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import (INK, Captions, Occlusion, Sprite, along, bayer_field, contact_shadow, ease, path_length, title_mask)
from studio_paths import font_path

KIDS = ["k1", "k2", "k3", "k4", "k5"]
TEENS = ["t1", "t2", "t3", "t4", "t5"]
MEN = ["a1", "a2", "a3", "a4", "a5"]

# Scene cuts in song seconds. The analog eras in the brief change at 56.0 and 74.6, on two of these cuts.
SCENES = [(0.0, "intro"), (10.6, "sd02"), (16.4, "kampung"), (23.3, "senjoyo"), (25.5, "surup"), (28.9, "dalan"),
          (40.3, "chorus1"), (56.0, "smp1"), (63.7, "bioskop"), (74.6, "sekolah"), (83.8, "chorus2"),
          (102.6, "lulus"), (120.3, "senja")]
PLATE = {"intro": "lapangan", "sd02": "sd02", "kampung": "kampung", "senjoyo": "senjoyo", "surup": "kampung", "dalan": "dalan",
         "chorus1": "lapangan", "smp1": "smp1", "bioskop": "bioskop", "sekolah": "sekolah", "chorus2": "lapangan_sore",
         "lulus": "sekolah", "senja": "lapangan_senja"}
# Plate grades. The people get a lighter grade than the plate, so that they read at dusk.
PLATE_GRADE = {"surup": (0.80, 0.68, 0.78)}
PEOPLE_GRADE = {"surup": (0.90, 0.80, 0.88), "senja": (0.86, 0.82, 0.92), "chorus2": (1.0, 0.94, 0.84)}
DISSOLVE = 0.3


class At:
    """An occlusion test at a fixed ground row, for a person raised on a seat or a saddle."""

    def __init__(self, occ, y):
        self.occ, self.y = occ, y

    def blocks(self, feet_y, lift=0):
        return self.occ.blocks(self.y)


class Prop:
    """A baked prop clip: f_0000.png ... and meta.json with an anchor and frame groups."""

    def __init__(self, folder, solid=False, fps=12):
        folder = Path(folder)
        self.meta = json.loads((folder / "meta.json").read_text())
        self.anchor = self.meta["anchor"]
        self.fps = fps
        frames = []
        for p in sorted(folder.glob("f_*.png")):
            fr = np.asarray(Image.open(p).convert("RGBA")).copy()
            if solid:
                # The thin tubes of a bicycle bake as faint alpha. Make each pixel above a quarter solid dark iron.
                on = fr[..., 3] > 64
                fr[..., :3] = (fr[..., :3].astype(np.float32) * 0.55).astype(np.uint8)
                fr[..., 3] = np.where(on, 255, 0)
            frames.append(fr)
        self.frames = frames

    def frame(self, group, t):
        a, b = self.meta["groups"][group]
        return a + int(max(t, 0) * self.fps) % (b - a)

    def draw(self, f, k, x, y, occ=None, ground_y=None, grade=None, reveal=1.0, bayer=None):
        fr = self.frames[k]
        G = f.shape[0]
        x0, y0 = int(round(x - self.anchor[0])), int(round(y - self.anchor[1]))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + fr.shape[1], G), min(y0 + fr.shape[0], G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = fr[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        mask = part[..., 3] > 127
        if occ is not None:
            mask &= ~occ.blocks(y if ground_y is None else ground_y)[ay0:ay1, ax0:ax1]
        if reveal < 1 and bayer is not None:
            mask &= bayer[ay0:ay1, ax0:ax1] < reveal
        rgb = part[..., :3].astype(np.float32)
        if grade is not None:
            rgb *= np.array(grade, np.float32)
        f[ay0:ay1, ax0:ax1][mask] = np.clip(rgb[mask], 0, 255).astype(np.uint8)


def make(ctx):
    root, brief, a, G = ctx["root"], ctx["brief"], ctx["a"], ctx["grid"]
    beats = np.array(a["beats"])
    paper = np.array(brief["paper"], np.uint8)
    bayer = bayer_field(G)

    plates = {}

    def plate(name):
        if name not in plates:
            img = np.asarray(Image.open(root / "plates" / f"{name}-360.png").convert("RGB")).copy()
            # Read the paper from the plate corner. The snapped paper differs from the brief paper.
            ground = np.any(img != img[0, 0], axis=2)
            img[~ground] = paper
            occ = Occlusion(root, name) if (root / "occlusion" / f"{name}.png").exists() else None
            plates[name] = {"img": img, "ground": ground, "occ": occ}
        return plates[name]

    sprites = {}

    def sp(cast, job):
        key = f"{cast}_{job}"
        if key not in sprites:
            spr = Sprite(root, key, hero=cast)
            # A clip that drifts out of its canvas leaves empty or cut frames. Keep the frames before the first one.
            for k in range(spr.n):
                a_ = spr.frames[k][..., 3]
                if not a_.any() or a_[:, 0].any() or a_[:, -1].any():
                    spr.n, spr.frames = max(k, 1), spr.frames[:max(k, 1)]
                    break
            sprites[key] = spr
        return sprites[key]

    props = {"onthel": Prop(root / "props" / "onthel_9_135", solid=True), "motor": Prop(root / "props" / "motor_11_135"),
             "asu": Prop(root / "props" / "asu_16_30", fps=10)}

    def cutout(name, height):
        im = Image.open(root / "props" / f"{name}.png").convert("RGBA")
        im = im.crop(im.getbbox())
        w = max(1, round(im.width * height / im.height))
        arr = np.asarray(im.resize((w, height), Image.NEAREST)).copy()
        arr[..., 3] = np.where(arr[..., 3] > 127, 255, 0)
        return arr

    kite = cutout("layangan", 13)
    guitar = cutout("gitar", 12)

    def blit(f, arr, cx, cy, grade=None):
        h, w = arr.shape[:2]
        x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + w, G), min(y0 + h, G)
        if ax0 >= ax1 or ay0 >= ay1:
            return
        part = arr[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
        m = part[..., 3] > 0
        rgb = part[..., :3].astype(np.float32) * (np.array(grade, np.float32) if grade else 1)
        f[ay0:ay1, ax0:ax1][m] = np.clip(rgb[m], 0, 255).astype(np.uint8)

    def line(f, p0, p1, colour, every=1):
        n = int(max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))) + 1
        for k in range(0, n, every):
            u = k / max(n - 1, 1)
            x, y = int(round(p0[0] + (p1[0] - p0[0]) * u)), int(round(p0[1] + (p1[1] - p0[1]) * u))
            if 0 <= x < G and 0 <= y < G:
                f[y, x] = colour

    def beat(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    # ---- people ----

    queue = []

    def later(y, fn):
        """Queue a draw. Each scene draws its queue from the back row to the front row."""
        queue.append((y, len(queue), fn))

    def person(f, P, s, i, x, y, grade=None, lift=0, shadow=True, reveal=1.0, water=None, light=None, after=None):
        if reveal <= 0:
            return
        later(y, lambda: _person(f, P, s, i, x, y, grade, lift, shadow, reveal, water, light, after))

    def _person(f, P, s, i, x, y, grade, lift, shadow, reveal, water, light, after):
        """Draw frame i with the feet at x, y. lift raises the body onto a seat. water cuts the body below that row."""
        if shadow and lift == 0 and water is None:
            contact_shadow(f, x, y, max(3, s.size // 9), 1.5, 0.55 * reveal, bayer, P["ground"], occ=P["occ"])
        occ = P["occ"]
        if occ is not None and lift:
            occ = At(occ, y)
        if water is None:
            s.draw(f, i, x, y - lift, occ=occ, grade=grade, reveal=reveal, bayer=bayer, light=light)
        else:
            tmp = f.copy()
            s.draw(tmp, i, x, y - lift, occ=occ, grade=grade, reveal=reveal, bayer=bayer, light=light)
            f[:water] = tmp[:water]
        if after:
            after()

    def walk(s, path, t, rate=1.0):
        """Walk a path from time 0 at the pace of the clip. The frame comes from the distance walked, so feet do not slide.
        rate plays the clip faster. Keep it between 1 and 2."""
        L = path_length(path)
        v = s.speed() * rate
        d = min(max(t, 0) * v, L)
        x, y = along(path, d / L if L else 1)
        i = int(d * s.fps / (v / rate)) % s.n if v else 0
        return x, y, i, d >= L

    def walk_time(s, path, rate=1.0):
        return path_length(path) / (s.speed() * rate)

    def loop(s, t, offset=0.0):
        # Wrap the time into one cycle, so that a clip synced to a later beat never clamps to its first frame.
        if "look" in s.name:
            return s.index(t + offset, "pingpong")
        return s.index((t + offset) % (s.n / s.fps))

    # ---- the title and the captions ----

    tmask = title_mask(brief, G)
    halo = tmask.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            halo |= np.roll(np.roll(tmask, dy, 0), dx, 1)
    captions = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 12))

    def title(f, T):
        k = ease((T - 0.4) / 0.8) * (1 - ease((T - 8.2) / 1.0))
        if k <= 0:
            return
        f[halo & (bayer < k)] = paper
        f[tmask & (bayer < k)] = INK

    # ---- scenes ----

    def kite_on(f, P, s, i, x, y, k, T, lift=0):
        hx, hy = s.point(i, "right", x, y - lift)
        kx = x + 26 + 6 * np.sin(T * 1.3 + k * 1.7)
        ky = 34 + 9 * (k % 3) + 3 * np.sin(T * 2.1 + k)
        line(f, (hx, hy), (kx, ky + 4), (236, 232, 222), every=2)
        blit(f, kite, kx, ky)

    def intro(f, P, T, g):
        # Five kids run onto the square from behind the big tree. Then they fly their kites.
        for k, c in enumerate(KIDS):
            y = 186 + 6 * k + (3 if k % 2 else 0)
            path = [(62, y), (150 + 26 * k, y)]
            run = sp(c, "run_r")
            t = T - 0.3 - 0.45 * k
            if t <= 0:
                continue
            x, yy, i, done = walk(run, path, t)
            if not done:
                person(f, P, run, i, x, yy, g)
                if t > 0:
                    later(yy + 0.2, lambda run=run, i=i, x=x, yy=yy, k=k: kite_on(f, P, run, i, x - 40, yy, k, T))
            else:
                pull = sp(c, "pull_ur")
                i = loop(pull, T, 0.37 * k)
                person(f, P, pull, i, x, yy, g)
                later(yy + 0.2, lambda pull=pull, i=i, x=x, yy=yy, k=k: kite_on(f, P, pull, i, x, yy, k, T))

    def sd02(f, P, T, g):
        # The bell has rung. Five kids walk out of the school gate and turn down the street.
        t = T - 10.6
        for k, c in enumerate(KIDS):
            x = 227 + (8 if k % 2 else 0)
            y0 = 212 - 9 * k
            down = sp(c, "walk_d")
            p1 = [(x, y0), (x, 246)]
            t1 = walk_time(down, p1)
            if t < t1:
                xx, yy, i, _ = walk(down, p1, t)
                person(f, P, down, i, xx, yy, g)
            else:
                dl = sp(c, "walk_dl")
                xx, yy, i, _ = walk(dl, [(x, 246), (x - 120, 246 + 33)], t - t1)
                person(f, P, dl, i, xx, yy, g, reveal=1 - ease((t - t1 - 4.0) / 0.6))

    LANE_FRONT = (100, 240)

    def lane(u, side):
        # The kampung lane from the front edge to the back, from the measured centre line. side moves across the lane.
        return (LANE_FRONT[0] + 85 * u + side, LANE_FRONT[1] - 74 * u + side * 0.3)

    def kampung(f, P, T, g):
        t = T - 16.4
        sides = [-10, 4, -3, 11, -16]
        stops = [0.86, 0.9, 0.78, 0.74, 0.7]
        # The cut kite drifts back over the roofs into the mango tree.
        u = ease(t / 3.4)
        kx, ky = 70 + 190 * u, 150 - 40 * u + 4 * np.sin(T * 3)
        if t < 3.6:
            line(f, (kx, ky + 4), (kx - 6 + 3 * np.sin(T * 4), ky + 30), (236, 232, 222), every=2)
        blit(f, kite, kx, ky)
        chase = t >= 5.4
        for k, c in enumerate(KIDS):
            run = sp(c, "run_ur14")
            start, stop = lane(0.05 - 0.07 * k, sides[k]), lane(stops[k], sides[k])
            tk = t
            if not chase:
                x, y, i, done = walk(run, [start, stop], tk)
                if not done:
                    person(f, P, run, i, x, y, g)
                elif k < 2:
                    pick = sp(c, "pick14")
                    person(f, P, pick, loop(pick, T, 0.4 * k), x, y, g)
                else:
                    ch = sp(c, "cheer14")
                    person(f, P, ch, loop(ch, T, 0.3 * k), x, y, g)
            else:
                # The dog comes down the lane. Everyone runs back to the front.
                back = sp(c, "run_dl14")
                x, y, i, done = walk(back, [stop, lane(-0.25, sides[k])], t - 5.4)
                person(f, P, back, i, x, y, g, reveal=1 - ease((y - 236) / 6))
        if t > 4.6:
            dog = props["asu"]
            d = (t - 4.6) * 44
            x, y = along([lane(1.08, 2), lane(-0.3, 2)], d / path_length([lane(1.08, 2), lane(-0.3, 2)]))
            later(y, lambda k=dog.frame("walk", t), x=x, y=y: dog.draw(f, k, x, y, occ=P["occ"], grade=g))

    def senjoyo(f, P, T, g):
        # A swim at the Senjoyo spring. The water cuts each body at the waist. Rings spread from each swimmer.
        spots = [(150, 196), (172, 186), (196, 200), (218, 190), (238, 206)]
        for k, (c, (x, y)) in enumerate(zip(KIDS, spots)):
            ch = sp(c, "cheer")
            bob = 1.5 * np.sin(T * 5 + k)
            yy = y + 9 + bob
            person(f, P, ch, loop(ch, T, 0.25 * k), x, yy, g, water=int(y))
            for r in (4, 7):
                ph = (T * 3 + k * 0.7 + r) % 3
                rr = r + ph * 2
                for ang in np.linspace(0, 2 * np.pi, 18, endpoint=False):
                    px, py = int(x + rr * np.cos(ang)), int(y + 0.45 * rr * np.sin(ang))
                    if 0 <= px < G and 0 <= py < G and (ang * 3 + T * 6) % 2 < 1.2:
                        f[py, px] = np.clip(f[py, px].astype(int) + 40, 0, 255)

    def surup(f, P, T, g):
        # Dusk. The kids walk home up the lane. A mother waits on her step and scolds them.
        t = T - 25.5
        ibu = sp("ibu", "accuse")
        person(f, P, ibu, loop(ibu, t), 270, 205, g)
        sides = [-8, 5, -2, 10, -14]
        for k, c in enumerate(KIDS):
            w = sp(c, "walk_ur14")
            x, y, i, _ = walk(w, [lane(0.0 - 0.09 * k, sides[k]), lane(0.9, sides[k])], t + 1.2)
            person(f, P, w, i, x, y, g)

    ROAD = [(36, 232), (130, 197), (206, 181), (255, 152), (302, 128)]

    def dalan(f, P, T, g):
        # Five bicycles ride the road to Merbabu. The last one lags, and the others wait for it on the far side.
        t = T - 28.9
        bike = props["onthel"]
        L = path_length(ROAD)
        for k, c in enumerate(KIDS):
            tk = t - 1.15 * k - (0.6 if k == 4 else 0)
            if tk < 0:
                continue
            v = 40 if k < 4 else 36 + 10 * ease((tk - 3) / 2)
            d = min(tk * v, L)
            x, y = along(ROAD, d / L)
            reveal = ease(tk / 0.4) * (1 - ease((d - L + 18) / 16))
            if reveal <= 0:
                continue
            later(y - 0.1, lambda k=bike.frame("drive", tk), x=x, y=y, r=reveal: bike.draw(f, k, x, y, occ=P["occ"], grade=g, reveal=r, bayer=bayer))
            rider = sp(c, "pedal9")
            person(f, P, rider, loop(rider, tk), x - 1, y, g, lift=7, reveal=reveal)

    DANCE_SPOTS = [(232, 186), (206, 195), (258, 195), (182, 206), (284, 205)]

    def chorus1(f, P, T, g):
        # The first chorus. The kids run in to their places and dance. On the last line they jump together.
        t = T - 40.3
        for k, (c, (fx, fy)) in enumerate(zip(KIDS, DANCE_SPOTS)):
            run = sp(c, "run_r")
            path = [(fx - 44 - 6 * k, fy), (fx, fy)]
            x, y, i, done = walk(run, path, t + 0.3 * k)
            if not done:
                person(f, P, run, i, x, y, g)
                continue
            if T < 49.46:
                s = sp(c, "dance_a")
                i = loop(s, T - beat(42.9), 0.0)
            elif T < 53.3:
                s = sp(c, "dance_b")
                i = loop(s, T - beat(49.46))
            elif T < 53.3 + sp(c, "jump").n / 24:
                s = sp(c, "jump")
                i = s.index(T - 53.3, "hold")
            else:
                s = sp(c, "cheer")
                i = loop(s, T - 55.5)
            person(f, P, s, i, fx, fy, g)
        if T < 47:
            # One kite still flies over the square.
            kx, ky = 120 + 80 * ease((T - 40.3) / 6), 70 + 4 * np.sin(T * 1.7)
            blit(f, kite, kx, ky)

    def smp1(f, P, T, g):
        # Junior high. They stand under the banyan. Then they skip school through the gate and run off down the street.
        t = T - 56.0
        spots = [(160, 200), (172, 195), (181, 206), (165, 212), (177, 218)]
        RUN = 60.9
        for k, (c, (x, y)) in enumerate(zip(TEENS, spots)):
            if T < RUN + 0.2 * k:
                s = sp(c, "laugh11" if (k % 2 or T > 59.32) else "idle11")
                person(f, P, s, loop(s, T, 0.4 * k), x, y, g)
                continue
            down = sp(c, "run_d11")
            p1 = [(x, y), (x, 258)]
            tt = T - RUN - 0.2 * k
            t1 = walk_time(down, p1, 1.8)
            if tt < t1:
                xx, yy, i, _ = walk(down, p1, tt, 1.8)
                person(f, P, down, i, xx, yy, g)
            else:
                dr = sp(c, "run_dr11")
                xx, yy, i, _ = walk(dr, [(x, 258), (x + 100, 258 + 28)], tt - t1)
                person(f, P, dr, i, xx, yy, g, reveal=1 - ease((xx - x - 60) / 30))

    def road_b(x):
        # The street in front of Madya Theatre, from the measured kerb.
        return 248 + 0.17 * (x - 60)

    def bioskop(f, P, T, g):
        # Madya Theatre. A guitar on the bench. One boy comes on his father's motorbike and falls into the drain.
        sit = {"t1": (86, 199), "t3": (104, 200), "t2": (190, 201), "t5": (212, 201)}
        for k, (c, (x, y)) in enumerate(sit.items()):
            if c == "t3":
                s = sp(c, "play11")
                i = loop(s, T)
                lx, ly = s.point(i, "left", x, y)
                rx, ry = s.point(i, "right", x, y)
                person(f, P, s, i, x, y, g, after=lambda gx=(lx + rx) / 2, gy=(ly + ry) / 2 + 2: blit(f, guitar, gx, gy))
            elif c == "t1" and T >= 70.9:
                s = sp(c, "look11")
                person(f, P, s, loop(s, T - 70.9), x, y, g)
            elif 68.8 <= T < 70.9 and c != "t1":
                s = sp(c, "laugh11")
                person(f, P, s, loop(s, T, 0.3 * k), x, y, g)
            else:
                s = sp(c, "sit11")
                person(f, P, s, loop(s, T, 0.5 * k), x, y, g)
        if T >= 66.3:
            bike = props["motor"]
            t = T - 66.3
            x = min(14 + 86 * t, 214) if t < 2.3 else 214
            y = road_b(x)
            if t < 2.3:
                k = bike.frame("drive", t)
            elif t < 2.8:
                k = bike.frame("brake", t - 2.3)
            else:
                k = bike.frame("idle", t)
            later(y - 0.1, lambda k=k, x=x, y=y, r=ease(t / 0.3): bike.draw(f, k, x, y, occ=P["occ"], grade=g, reveal=r, bayer=bayer))
            if t < 2.5:
                person(f, P, sp("t4", "sit11"), loop(sp("t4", "sit11"), t), x - 2, y, g, lift=7, reveal=ease(t / 0.3))
            else:
                # He tips over into the drain and crouches there in the water.
                c = sp("t4", "crouch11")
                person(f, P, c, loop(c, t - 2.5), 236, 252, g, water=247, shadow=False)

    def sekolah(f, P, T, g):
        # High school, 1998. Prices rise and a father loses his job. One boy walks out of the gate for Jakarta.
        spots = {"t1": (150, 188), "t2": (172, 194), "t3": (192, 186), "t5": (164, 204), "t4": (205, 198)}
        for k, (c, (x, y)) in enumerate(spots.items()):
            if c == "t4" and T >= 80.0:
                w = sp(c, "walk_dr12")
                path = [(x, y), (x + 56, y + 41.5), (x + 56, y + 62)]
                xx, yy, i, _ = walk(w, path, T - 80.0)
                person(f, P, w, i, xx, yy, g, reveal=1 - ease((yy - 252) / 8))
            elif T >= 80.8 and c != "t4":
                s = sp(c, "wave12")
                person(f, P, s, loop(s, T - 80.8, 0.2 * k), x, y, g)
            else:
                s = sp(c, "idle12")
                person(f, P, s, loop(s, T, 0.6 * k), x, y, g)

    SORE_SPOTS = {"t1": (196, 196), "t2": (224, 188), "t3": (252, 196), "t5": (308, 194)}

    def chorus2(f, P, T, g):
        # The second chorus. Four teens dance. The place of the boy in Jakarta stays empty.
        t = T - 83.8
        for k, (c, (fx, fy)) in enumerate(SORE_SPOTS.items()):
            w = sp(c, "walk_dr12")
            path = [(fx - 27, fy - 20), (fx, fy)]
            x, y, i, done = walk(w, path, t + 0.4 * k)
            if not done:
                person(f, P, w, i, x, y, g)
                continue
            if T < 95.18:
                s = sp(c, "dance_a12")
                i = loop(s, T - beat(86.0))
            elif T < 99.2:
                s = sp(c, "dance_b12")
                i = loop(s, T - beat(95.18))
            else:
                s = sp(c, "laugh12")
                i = loop(s, T, 0.3 * k)
            person(f, P, s, i, fx, fy, g)

    def lulus(f, P, T, g):
        # Graduation, 1999. Pairs scrawl on each other's shirts, then hug. Then they go their own ways. Boy 2 stays.
        pairs = {"t1": (165, 192), "t2": (176, 192), "t3": (205, 186), "t5": (216, 186)}
        hug = {"t1": (168, 192), "t2": (175, 192), "t3": (208, 186), "t5": (215, 186)}
        leave = {"t1": (111.2, "walk_ul12", (-60, -30)), "t3": (112.4, "walk_dl12", (-60, 30)), "t5": (114.1, "walk_dl12", (-50, 25))}
        for k, c in enumerate(pairs):
            x, y = pairs[c]
            if T < 104.86:
                s = sp(c, "idle12")
                person(f, P, s, loop(s, T, 0.5 * k), x, y, g)
            elif T < 107.94:
                s = sp(c, "scrawl12")
                person(f, P, s, loop(s, T - 104.86, 0.3 * k), x, y, g)
            elif T < 111.2 or c == "t2" or T < leave[c][0]:
                hx, hy = hug[c]
                if T < 111.2:
                    s = sp(c, "hug12")
                    person(f, P, s, loop(s, T - 107.94), hx, hy, g)
                elif c == "t2":
                    s = sp(c, "look12") if T >= 114.12 else sp(c, "idle12")
                    person(f, P, s, loop(s, T - 114.12), hx, hy, g)
                else:
                    s = sp(c, "idle12")
                    person(f, P, s, loop(s, T, 0.5 * k), hx, hy, g)
            else:
                t0, job, (dx, dy) = leave[c]
                hx, hy = hug[c]
                w = sp(c, job)
                xx, yy, i, _ = walk(w, [(hx, hy), (hx + dx, hy + dy)], T - t0)
                person(f, P, w, i, xx, yy, g, reveal=1 - ease((T - t0 - 3.0) / 0.8))

    LAMP = (139, 200)
    REUNION = {"a2": (232, 196), "a1": (196, 204), "a3": (268, 202), "a4": (214, 214), "a5": (226, 196)}
    ARRIVE = {"a1": 126.0, "a3": 130.0, "a4": 133.0, "a5": 134.4}

    def senja(f, P, T, g):
        # Dusk on the square. The one who stayed waits. The others come home one by one. The last one hugs him.
        light = (LAMP[0], LAMP[1], 46, (1.08, 0.98, 0.84))
        for k, c in enumerate(["a2", "a1", "a3", "a4", "a5"]):
            fx, fy = REUNION[c]
            if c == "a2" and T < 135.76:
                s = sp(c, "hug") if T >= 134.4 else sp(c, "idle")
                person(f, P, s, loop(s, T - 134.4), fx + 2, fy, g, light=light)
                continue
            if c != "a2":
                w = sp(c, "walk_r")
                path = [(56, fy), (fx, fy)]
                t0 = ARRIVE[c] - walk_time(w, path)
                x, y, i, done = walk(w, path, T - t0)
                if T < t0:
                    continue
                if not done:
                    person(f, P, w, i, x, y, g, light=light)
                    continue
            if T < 135.76:
                if c == "a5":
                    s = sp(c, "hug")
                    person(f, P, s, loop(s, T - 134.4), fx - 2, fy, g, light=light)
                else:
                    s = sp(c, "wave")
                    person(f, P, s, loop(s, T - ARRIVE[c]), fx, fy, g, light=light)
            elif T < 147.24:
                s = sp(c, "dance_a")
                person(f, P, s, loop(s, T - beat(135.76), 0.0), fx, fy, g, light=light)
            elif T < 149.9:
                s = sp(c, "idle")
                person(f, P, s, loop(s, T, 0.5 * k), fx, fy, g, light=light)
            else:
                s = sp(c, "wave")
                person(f, P, s, loop(s, T - 149.9, 0.25 * k), fx, fy, g, light=light)

    DRAW = {"intro": intro, "sd02": sd02, "kampung": kampung, "senjoyo": senjoyo, "surup": surup, "dalan": dalan,
            "chorus1": chorus1, "smp1": smp1, "bioskop": bioskop, "sekolah": sekolah, "chorus2": chorus2, "lulus": lulus,
            "senja": senja}

    def scene_at(T):
        k = 0
        for j, (t0, _) in enumerate(SCENES):
            if T >= t0:
                k = j
        return k

    def render_scene(j, T):
        name = SCENES[j][1]
        P = plate(PLATE[name])
        f = P["img"].copy()
        if name in PLATE_GRADE:
            f[P["ground"]] = np.clip(f[P["ground"]] * np.array(PLATE_GRADE[name]), 0, 255).astype(np.uint8)
        queue.clear()
        DRAW[name](f, P, T, PEOPLE_GRADE.get(name))
        for _, _, fn in sorted(queue, key=lambda q: (q[0], q[1])):
            fn()
        queue.clear()
        if name == "intro":
            title(f, T)
        return f

    def draw(i, t, T):
        j = scene_at(T)
        f = render_scene(j, T)
        since = T - SCENES[j][0]
        if j > 0 and since < DISSOLVE:
            # A Bayer dissolve from the last scene.
            old = render_scene(j - 1, T)
            f = np.where((bayer < ease(since / DISSOLVE))[..., None], f, old).astype(np.uint8)
        captions.draw(f, T)
        return f

    return draw
