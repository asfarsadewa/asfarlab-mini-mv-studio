# Cuts each prop concept in a folder from its flat background by colour distance, then crops it tight.
# Each <name>-concept.png becomes <name>.png with alpha. An existing cut is kept. Pass --force to cut again.
# The largest solid part is the prop. Holes inside it are filled, unless the name is listed in --keep-holes.
# Usage: python tools/cut_props.py mvs/<id>/props [--keep-holes ring,frame] [--force]
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage

ap = argparse.ArgumentParser()
ap.add_argument("folder")
ap.add_argument("--keep-holes", default="")
ap.add_argument("--force", action="store_true")
a_ = ap.parse_args()
holes = {s for s in a_.keep_holes.split(",") if s}
for src in sorted(Path(a_.folder).glob("*-concept.png")):
    name = src.name.replace("-concept.png", "")
    out = src.with_name(f"{name}.png")
    if out.exists() and not a_.force:
        print(f"Skip: {out.name} exists.")
        continue
    a = np.asarray(Image.open(src).convert("RGB")).astype(int)
    h, w = a.shape[:2]
    border = np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    near = np.abs(a - bg).sum(axis=2) < 40
    # The background is the near-background region that touches the border.
    lab, _ = ndimage.label(near)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    solid = ndimage.binary_opening(~np.isin(lab, list(edge)), iterations=2)
    lab, n = ndimage.label(solid)
    if n:
        sizes = ndimage.sum(solid, lab, range(1, n + 1))
        solid = lab == (int(np.argmax(sizes)) + 1)
        # A ring or a frame keeps its hole: a near-background pixel inside it is background.
        solid = solid & ~near if name in holes else ndimage.binary_fill_holes(solid)
    ys, xs = np.nonzero(solid)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = a
    rgba[..., 3] = solid * 255
    Image.fromarray(rgba[y0:y1, x0:x1]).save(out)
    print(out.name, x1 - x0, y1 - y0, "background", bg)
