# Megatruh. Solo, 1988. Mbah Darmi sings to her husband Pak Karto in a night ward until the monitor stops,
# then on until daylight. The ward is one locked shot. The heart monitor beats on the song's beats.
# The film itself becomes the monitor three times: a full-frame green trace on the tube.
# Two memories cut in on tape: the pendhapa about 1960 with the whole village, then the two of them alone.
# The last shot is the empty pendhapa at dawn with the kendang.
import json
from pathlib import Path
import numpy as np
from PIL import Image
from pixkit import Sprite, Occlusion, Captions, contact_shadow, bayer_field, ease, title_mask, font_path, INK

G = 360
WARD_GRADE = np.array([0.80, 0.86, 0.96], np.float32)   # Night: cold, from the tube light.
DAWN_GRADE = np.array([1.00, 0.95, 0.88], np.float32)
MEM_GRADE = np.array([1.06, 0.96, 0.82], np.float32)    # Memory: warm lamp light, tired tape.
GREEN = np.array([120, 255, 150], np.float32)

# Shots: (start, kind). The trace shots put the heart on the whole tube.
SHOTS = [(0.0, "trace"), (4.5, "ward"), (38.6, "trace"), (41.0, "ward"), (49.5, "mem"), (56.5, "ward"),
         (80.0, "quiet"), (87.5, "ward"), (99.9, "flat"), (102.1, "ward"), (110.5, "esuk")]

# The ward, read from the plate grid.
SCREEN = (92, 188, 105, 200)           # The monitor screen, x0, y0, x1, y1.
CLOCK = (205, 138)
WINDOW = (240, 125, 284, 196)
LAMP = (105, 143)
MBAH = (172, 247)
KARTO_OLD = (164, 217)

# The pendhapa, read from the plate grid. Feet rows sit behind each instrument base.
KARTO = (150, 214)
DARMI = (190, 226)
PLAYERS = {"p1": (176, 215), "p2": (214, 228), "p3": (244, 231)}  # In front of the bonang, saron and gender, backs to the camera.
CROWD = {"v1": (150, 282), "v2": (98, 264), "v3": (200, 294), "v4": (244, 280), "v5": (288, 266)}
LAMPS = [(80, 172), (184, 168), (282, 182)]


def make(ctx):
    root = Path(ctx["root"])
    brief = ctx["brief"]
    beats = np.array(json.loads((root / "music" / "take_c.analysis.json").read_text())["beats"])
    bayer = bayer_field(G)
    plates = {k: np.asarray(Image.open(root / "plates" / f"{k}-360.png").convert("RGB")) for k in ("bangsal", "pendhapa", "pendhapa_esuk")}
    paper = plates["bangsal"][2, 2].astype(np.int32)
    ground = {k: np.abs(p.astype(np.int32) - p[2, 2].astype(np.int32)).sum(axis=2) > 6 for k, p in plates.items()}
    occ = {"bangsal": Occlusion(root, "bangsal"), "pendhapa": Occlusion(root, "pendhapa")}
    S = lambda hero, name: Sprite(root, name, hero)
    mb_kneel, mb_hold = S("mbah", "mb_kneel"), S("mbah", "mb_hold")
    ko_bed = S("karto_old", "ko_bed")
    ka_drum, ka_idle = S("karto", "ka_drum"), S("karto", "ka_idle")
    da_sinden = S("darmi", "da_sinden")
    play = {p: (S(p, f"{p}_play2"), S(p, f"{p}_play4")) for p in PLAYERS}
    crowd = {v: (S(v, f"{v}_jog"), S(v, f"{v}_cheer"), S(v, f"{v}_idle")) for v in CROWD}
    caps = Captions(brief["lines"], paper, mid_font=(font_path("msyh.ttc"), 13))
    title = title_mask(brief, G)

    # The window panes are the dark blue pixels inside the frame.
    # After the flat line Pak Karto does not move. He becomes part of the room, so he is drawn once into a still plate.
    still = plates["bangsal"].copy()
    S("karto_old", "ko_bed").draw(still, ko_bed.index(99.9, "pingpong"), *KARTO_OLD, occ=Occlusion(root, "bangsal"))
    wp = plates["bangsal"].astype(np.int32)
    pane = np.zeros((G, G), bool)
    x0, y0, x1, y1 = WINDOW
    sub = wp[y0:y1, x0:x1]
    pane[y0:y1, x0:x1] = (sub[..., 2] > sub[..., 0] + 8) & (sub.sum(axis=2) < 330)
    sky_rows = np.clip((np.arange(G) - WINDOW[1]) / (WINDOW[3] - WINDOW[1]), 0, 1)[:, None, None]
    yy, xx = np.mgrid[0:G, 0:G]
    glow_d = np.hypot(xx - 98, (yy - 200) * 1.3)
    lamp_d = np.hypot(xx - LAMP[0], (yy - LAMP[1]) * 1.6)
    window_d = np.hypot(xx - 262, (yy - 250) * 1.8)
    clock_face = plates["bangsal"][CLOCK[1] + 6, CLOCK[0] - 5].copy()

    def heart_beats(T):
        """The beats the heart plays at time T. All of them at first, then every second, then every fourth, then none."""
        out = []
        for n, b in enumerate(beats):
            if b > 99.9:
                break
            if b < 61.4 or (b < 71.4 and n % 2 == 0) or n % 4 == 0:
                out.append(b)
        thit = [38.8, 39.1, 39.38]
        out = [b for b in out if not 38.5 < b < 39.6] + thit
        return np.array(sorted(out))

    HB = heart_beats(0)

    def ecg(tau):
        """The trace value at times tau: a P bump, a sharp spike and a T bump after each heart beat."""
        v = np.zeros_like(tau)
        for b in HB:
            d = tau - b
            near = np.abs(d) < 0.6
            if not near.any():
                continue
            dd = d[near]
            v[near] += (0.12 * np.exp(-((dd + 0.14) / 0.035) ** 2) + 1.0 * np.exp(-(dd / 0.012) ** 2)
                        - 0.28 * np.exp(-((dd - 0.03) / 0.012) ** 2) + 0.22 * np.exp(-((dd - 0.24) / 0.06) ** 2))
        return v

    def pulse(T):
        """Glow strength from the last heart beat, from 1 down to 0."""
        past = HB[HB <= T]
        return float(np.exp(-(T - past[-1]) * 4)) if len(past) and T < 99.9 else 0.0

    def draw_trace(f, T, flat=False):
        """The whole tube as the monitor: a sweep that writes the trace from left to right."""
        f[:] = (6, 14, 9)
        speed = 120.0
        head = (T * speed) % G
        cols = np.arange(G)
        age = ((head - cols) % G) / speed
        tau = T - age
        v = np.zeros(G) if flat else ecg(tau)
        if flat:
            v[tau < 99.9] = ecg(tau[tau < 99.9])
        ys = (182 - v * 74).astype(int)
        bright = np.clip(1 - age / (G / speed), 0, 1) ** 1.5
        bright[(head - cols) % G < 1] = 0
        bright[(cols - head) % G < 10] = 0
        for x in range(G):
            if bright[x] <= 0:
                continue
            ya, yb = sorted((ys[x], ys[x - 1] if x else ys[x]))
            c = (GREEN * (0.25 + 0.75 * bright[x])).astype(np.uint8)
            f[ya - 1:yb + 2, x] = c
        # Faint grid of the monitor glass.
        f[::30, :] = np.maximum(f[::30, :], (14, 34, 20))
        f[:, ::30] = np.maximum(f[:, ::30], (14, 34, 20))

    def small_monitor(f, T):
        x0, y0, x1, y1 = SCREEN
        f[y0:y1, x0:x1] = (10, 30, 16)
        w = x1 - x0
        speed = 6.0
        head = (T * speed) % w
        cols = np.arange(w)
        age = ((head - cols) % w) / speed
        tau = T - age
        v = ecg(tau) if T < 99.9 else np.where(tau < 99.9, ecg(tau), 0)
        mid = (y0 + y1) // 2 + 2
        for c in range(w):
            if (cols[c] - head) % w < 2:
                continue
            y = int(np.clip(mid - v[c] * 6, y0, y1 - 1))
            f[y, x0 + c] = (110, 240, 140) if age[c] < 1.2 else (60, 150, 80)

    def clock(f, T):
        """The ward clock runs from ten past two to half past five across the film."""
        cx, cy = CLOCK
        f[(np.hypot(xx - cx, yy - cy) < 9.5)] = clock_face
        minutes = 2 * 60 + 10 + (T / 119.0) * (3 * 60 + 20)
        for ang, length in (((minutes / 720) * 2 * np.pi, 5.5), ((minutes % 60) / 60 * 2 * np.pi, 8.0)):
            for r in np.linspace(0, length, 16):
                f[int(round(cy - np.cos(ang) * r)), int(round(cx + np.sin(ang) * r))] = INK
        f[cy, cx] = INK

    def ward(f, T):
        p = (plates["bangsal"] if T < 99.9 else still).astype(np.float32)
        dawn = ease((T - 101.0) / 14.0)
        grade = WARD_GRADE * (1 - dawn) + DAWN_GRADE * dawn
        g = ground["bangsal"]
        # The tube light. It hums, and it goes off when the dawn comes.
        lamp_on = 1 - ease((T - 104.0) / 0.3)
        flicker = 0.9 if (int(T * 30) % 97) in (3, 4) else 1.0
        lit = np.clip(1 - lamp_d / 150, 0, 1) * 0.18 * lamp_on * flicker
        out = p * (grade * (1 - 0.18 * lamp_on + lit[..., None]))
        if T >= 99.9:
            out *= 0.92 + 0.08 * dawn
        # The monitor glow on the wall and floor, on each beat.
        k = pulse(T)
        gl = np.clip(1 - glow_d / 60, 0, 1) * k
        m = g & (bayer < gl * 0.9)
        out[m] = out[m] * 0.75 + GREEN * 0.25
        # The window: night blue, then the first light.
        sky = np.array([28, 36, 60], np.float32) * (1 - dawn) + (np.array([200, 196, 210], np.float32) * (1 - sky_rows) + np.array([244, 196, 150], np.float32) * sky_rows) * dawn
        out[pane] = np.broadcast_to(sky, (G, G, 3))[pane] if dawn > 0 else out[pane]
        sun = np.clip(1 - window_d / 70, 0, 1) * dawn
        m = g & (bayer < sun * 0.7)
        out[m] = out[m] * 0.8 + np.array([250, 214, 160]) * 0.2
        f[:] = np.clip(out, 0, 255).astype(np.uint8)
        f[~g] = paper
        clock(f, T)
        small_monitor(f, T)
        o = occ["bangsal"]
        # Pak Karto breathes in the bed. After the machine stops, his chest is still.
        if T < 99.9:
            ko_bed.draw(f, ko_bed.index(T, "pingpong"), *KARTO_OLD, occ=o, grade=grade)
        # Mbah Darmi kneels at the bed. From "tanganmu tak gegem iki" she holds his hand.
        x, y = MBAH
        contact_shadow(f, x, y, 9, 3, 0.7, bayer, g, occ=o)
        if T < 21.4:
            mb_kneel.draw(f, mb_kneel.index(T - 4.5, "pingpong"), x, y, occ=o, grade=grade)
        else:
            rate = 1.0 if T < 99.9 else 0.7
            mb_hold.draw(f, mb_hold.index((T - 21.4) * rate, "pingpong"), x, y, occ=o, grade=grade)
        # The title, on the paper above the room.
        if 5.0 <= T < 15.0:
            a = ease((T - 5.0) / 1.0) * (1 - ease((T - 13.5) / 1.5))
            m = title & (bayer < a)
            f[m] = INK

    def pendhapa(f, T, quiet):
        p = plates["pendhapa"].astype(np.float32)
        g = ground["pendhapa"]
        o = occ["pendhapa"]
        fl = 1 + 0.05 * np.sin(T * 13.0) * np.sin(T * 7.3)
        grade = MEM_GRADE * (0.72 if quiet else 1.0) * fl
        out = p * grade
        f[:] = np.clip(out, 0, 255).astype(np.uint8)
        f[~g] = paper
        t = T - (80.0 if quiet else 49.5)
        if not quiet:
            for n, (pname, (x, y)) in enumerate(PLAYERS.items()):
                a, b = play[pname]
                clip = a if (int(t / 3.5) + n) % 2 == 0 else b
                clip.draw(f, clip.index(t + n * 0.4, "loop"), x, y, occ=o, grade=grade)
        # Karto plays the kendang. In the quiet memory he plays slow, between rests.
        x, y = KARTO
        if quiet and int(t / 2.6) % 2 == 1:
            ka_idle.draw(f, ka_idle.index(t, "pingpong"), x, y, occ=o, grade=grade)
        else:
            ka_drum.draw(f, ka_drum.index(t * (0.7 if quiet else 1.0), "loop"), x, y, occ=o, grade=grade)
        x, y = DARMI
        contact_shadow(f, x, y, 8, 3, 0.6, bayer, g, occ=o)
        da_sinden.draw(f, da_sinden.index(t, "pingpong"), x, y, occ=o, grade=grade)
        if not quiet:
            # The village in the yard. On "wong sak ndeso podho rawuh" they dance and cheer.
            for n, (v, (x, y)) in enumerate(CROWD.items()):
                jog, cheer, idle = crowd[v]
                if T < 54.5:
                    clip = idle if n % 2 else jog
                else:
                    clip = cheer if (int((T - 54.5) / 1.1) + n) % 2 == 0 else jog
                contact_shadow(f, x, y, 7, 2, 0.6, bayer, g)
                clip.draw(f, clip.index(t + n * 0.3, "pingpong" if clip is idle else "loop"), x, y, occ=o, grade=grade)
        # The oil lamps breathe.
        for n, (lx, ly) in enumerate(LAMPS):
            r = 9 + 2 * np.sin(T * 5 + n)
            d = np.hypot(xx[ly - 14:ly + 14, lx - 14:lx + 14] - lx, yy[ly - 14:ly + 14, lx - 14:lx + 14] - ly)
            m = (bayer[ly - 14:ly + 14, lx - 14:lx + 14] < np.clip(1 - d / r, 0, 1) * 0.6) & g[ly - 14:ly + 14, lx - 14:lx + 14]
            blk = f[ly - 14:ly + 14, lx - 14:lx + 14]
            blk[m] = np.clip(blk[m] * 0.6 + np.array([255, 210, 120]) * 0.4, 0, 255).astype(np.uint8)

    def tape(f, T, start):
        """The memory plays from an older tape: a rolling tracking band, and a torn picture at the cut."""
        i = int(T * 30)
        band = int((T * 40) % (G + 40)) - 20
        for y in range(max(band, 0), min(band + 6, G)):
            f[y] = np.roll(f[y], 3 + (i + y) % 4, axis=0)
            f[y] = np.clip(f[y].astype(np.int32) + 26, 0, 255).astype(np.uint8)
        if T - start < 0.2:
            rng = np.random.default_rng(i)
            for y in range(0, G, 3):
                f[y:y + 3] = np.roll(f[y:y + 3], int(rng.integers(-24, 24)), axis=1)

    def esuk(f, T):
        p = plates["pendhapa_esuk"]
        f[:] = p
        g = ground["pendhapa_esuk"]
        f[~g] = paper
        # Leaves fall from the roof in the still air.
        for n in range(6):
            s = n * 1.7
            u = ((T - 110.5) * 0.12 + n * 0.19) % 1.0
            x = int(130 + n * 34 + 6 * np.sin(T * 1.3 + s))
            y = int(150 + u * 90)
            if 0 <= x < G and 0 <= y < G and g[y, x]:
                f[y, x] = (172, 96, 48)
                f[y, min(x + 1, G - 1)] = (140, 78, 40)

    def draw(i, t, T):
        f = np.zeros((G, G, 3), np.uint8)
        kind, start = "ward", 0.0
        for s, k in SHOTS:
            if T >= s:
                kind, start = k, s
        if kind == "trace":
            draw_trace(f, T)
        elif kind == "flat":
            draw_trace(f, T, flat=True)
        elif kind == "ward":
            ward(f, T)
        elif kind in ("mem", "quiet"):
            pendhapa(f, T, kind == "quiet")
            tape(f, T, start)
            f[~ground["pendhapa"]] = paper
        else:
            esuk(f, T)
        caps.draw(f, T)
        return f

    return draw
