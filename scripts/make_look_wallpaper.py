#!/usr/bin/env python3
"""Draw the linuxlive look's wallpaper (spike): three sheets of pale paper laid
over one another, the last with a thin edge of colour.

Worked out from the sheets' edges in floating point, with half a level of noise
before rounding: gradients this pale show bands otherwise.

    pip install numpy pillow   # only for this script, not for building distros
    python scripts/make_look_wallpaper.py examples/assets/look/wallpaper.png "#c4552b"
"""

import sys

import numpy as np
from PIL import Image

W, H = 2560, 1440
# Each sheet: its left edge as x at the top and at the bottom (of 1.0 wide),
# its colours at the top left and bottom right, and how strong its shadow is.
SHEETS = [
    (0.485, 0.262, (227, 233, 236), (203, 212, 219), 0.13),
    (0.660, 0.463, (245, 247, 249), (222, 229, 233), 0.15),
    (0.873, 0.712, (252, 253, 253), (231, 237, 240), 0.13),
]
DESK = ((239, 243, 245), (214, 222, 227))
SHADOW = np.array((46, 62, 76), float)


def main() -> None:
    out, accent = sys.argv[1], sys.argv[2].lstrip("#")
    colour = np.array([int(accent[i : i + 2], 16) for i in (0, 2, 4)], float)
    y, x = np.mgrid[0:H, 0:W].astype(float)
    u, v = x / W, y / H

    def blend(a, b, t):
        t = np.clip(t, 0, 1)[..., None]
        return np.array(a, float) * (1 - t) + np.array(b, float) * t

    img = blend(*DESK, 0.45 * u + 0.55 * v)
    for i, (top, bottom, light, dark, strength) in enumerate(SHEETS):
        # Distance to the right of the sheet's edge, in pixels.
        edge = (top + (bottom - top) * v) * W
        slope = (bottom - top) * W / H
        d = (x - edge) / np.hypot(1, slope)
        # Its shadow: close and crisp at the edge, long and faint beyond.
        away = np.clip(-d, 0, None)
        shade = strength * (0.45 * np.exp(-away / 14) + 0.55 * np.exp(-((away / 120) ** 1.3)))
        img = img * (1 - shade[..., None]) + SHADOW * shade[..., None]
        cover = np.clip(d + 0.5, 0, 1)[..., None]
        across = np.clip(d / (0.45 * W), 0, 1)
        img = img * (1 - cover) + blend(light, dark, 0.5 * across + 0.5 * v) * cover
        if i == len(SHEETS) - 1:
            line = (np.clip(d + 0.5, 0, 1) * np.clip(4.5 - d, 0, 1) * 0.92)[..., None]
            img = img * (1 - line) + colour * line
    noise = np.random.default_rng(7).uniform(-0.5, 0.5, (H, W, 1))
    Image.fromarray(np.clip(np.rint(img + noise), 0, 255).astype("uint8")).save(out, optimize=True)


if __name__ == "__main__":
    main()
