# The 48-colour snap drops the few green and red pixels of the chili plant on omah. The plant is the only living thing in the film.
# This puts the cell colours of the plant back from the raw painting. Run it after snap_plate.py.
import numpy as np
from PIL import Image
from pathlib import Path

HERE = Path(__file__).parent
BOX = (180, 185, 220, 222)  # the plant, in 360 grid pixels
for name in ("omah",):
    raw = np.asarray(Image.open(HERE / f"{name}-raw.png").convert("RGB")).astype(float)
    out = np.asarray(Image.open(HERE / f"{name}-360.png").convert("RGB")).copy()
    k = raw.shape[0] / out.shape[0]
    x0, y0, x1, y1 = BOX
    for y in range(y0, y1):
        for x in range(x0, x1):
            cell = raw[int(y * k):int((y + 1) * k), int(x * k):int((x + 1) * k)].reshape(-1, 3)
            r, g, b = cell[:, 0], cell[:, 1], cell[:, 2]
            green = (g > r + 8) & (g > b + 8)
            red = (r > g + 70) & (r > b + 60)
            pick = green | red
            if pick.sum() >= cell.shape[0] * 0.3:
                out[y, x] = cell[pick].mean(0).astype(np.uint8)
    Image.fromarray(out).save(HERE / f"{name}-360.png")
    Image.fromarray(out).resize((out.shape[1] * 3, out.shape[0] * 3), Image.NEAREST).save(HERE / f"{name}-360-x3.png")
    print(name, "done")
