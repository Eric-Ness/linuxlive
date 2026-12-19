#!/usr/bin/env python3
"""Draw the linuxlive look's small pictures (spike): the example's mark, and
the previews Cinnamon's Themes settings show for the look.

    pip install pillow   # only for this script, not for building distros
    python scripts/make_look_images.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
INK, PAPER, WASH, LINE, QUIET, ACCENT = "#1c2430", "#fdfefe", "#e8edf0", "#c9d2d7", "#8a959f", "#c4552b"
THEME = ROOT / "linuxlive/data/rootfs/look-linuxlive/usr/share/themes/linuxlive"


def canvas(w: int, h: int, scale: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (w * scale, h * scale), PAPER)
    return image, ImageDraw.Draw(image)


def save(image: Image.Image, path: Path, size: tuple[int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.resize(size, Image.LANCZOS).save(path, optimize=True)


def mark() -> None:
    """A lawn dart in its ring, on a square sheet: it reads on a light desktop
    and on the dark boot splash alike."""
    s = 8
    image, d = canvas(256, 256, s)
    d.ellipse([44 * s, 64 * s, 192 * s, 212 * s], outline=INK, width=18 * s)
    # The dart falls from the top right into the middle of the ring.
    d.polygon([(x * s, y * s) for x, y in ((118, 138), (138, 98), (158, 118))], fill=ACCENT)
    d.line([(140 * s, 116 * s), (190 * s, 66 * s)], fill=PAPER, width=34 * s)
    d.line([(144 * s, 112 * s), (196 * s, 60 * s)], fill=ACCENT, width=14 * s)
    d.polygon([(x * s, y * s) for x, y in ((170, 86), (170, 54), (200, 24), (200, 56), (232, 56), (202, 86))], fill=ACCENT)
    save(image, ROOT / "examples/assets/look/logo.png", (256, 256))


def previews() -> None:
    s = 4
    image, d = canvas(126, 36, s)
    d.rectangle([0, 0, 126 * s, s], fill=LINE)
    d.rectangle([10 * s, 14 * s, 18 * s, 22 * s], fill=ACCENT)
    d.rectangle([24 * s, 16 * s, 52 * s, 20 * s], fill=INK)
    d.rectangle([64 * s, 16 * s, 88 * s, 20 * s], fill=QUIET)
    d.rectangle([60 * s, 33 * s, 92 * s, 36 * s], fill=ACCENT)
    save(image, THEME / "cinnamon/thumbnail.png", (126, 36))

    image, d = canvas(126, 36, s)
    d.rectangle([0, 0, 126 * s - 1, 36 * s - 1], outline=LINE, width=s)
    d.rectangle([0, 0, 18 * s, 2 * s], fill=ACCENT)
    d.rectangle([50 * s, 8 * s, 76 * s, 11 * s], fill=INK)
    d.rectangle([s, 18 * s, 34 * s, 35 * s - 1], fill=WASH)
    d.rectangle([88 * s, 22 * s, 116 * s, 30 * s], fill=INK)
    save(image, THEME / "gtk-3.0/thumbnail.png", (126, 36))


if __name__ == "__main__":
    mark()
    previews()
