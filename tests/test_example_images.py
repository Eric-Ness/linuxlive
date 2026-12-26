"""The scripts that draw the example art: what they draw, and that the files in examples/ are what they draw."""

from __future__ import annotations

import struct
import zlib

import pytest

import scripts.make_splash_example as splash
import scripts.make_test_assets as testos
from linuxlive.png import _unfilter, dominant_hue, hue_distance, image_info, read_png
from tests.conftest import EXAMPLES, ROOT

LOOK_THEME = ROOT / "linuxlive/data/rootfs/look-linuxlive/usr/share/themes/linuxlive"


def pixel(image, x, y):
    i = (y * image.width + x) * 3
    return tuple(image.pixels[i : i + 3])


def rgba(path):
    """Size and RGBA bytes of an 8-bit RGBA PNG (read_png drops the alpha)."""
    data, pos, idat = path.read_bytes(), 8, b""
    width, height, depth, colour = struct.unpack(">IIBB", data[16:26])
    assert (depth, colour) == (8, 6)
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        assert struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])[0] == zlib.crc32(kind + body)
        idat += body if kind == b"IDAT" else b""
        pos += 12 + length
    return width, height, _unfilter(zlib.decompress(idat), width, height, 4)


def test_splash_images_are_the_ones_in_the_example(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "new" / "splash")])
    splash.main()
    drawn = sorted(p.name for p in (tmp_path / "new" / "splash").iterdir())
    assert drawn == ["bar-bg.png", "bar.png", "dart.png"] and "dart.png" in capsys.readouterr().out
    for name in drawn:
        assert read_png(tmp_path / "new" / "splash" / name) == read_png(EXAMPLES / "assets/lawndarts/splash" / name), name


def test_the_splash_dart_points_right():
    dart = splash.dart()
    colours = {pixel(dart, x, y) for x in range(dart.width) for y in range(dart.height)}
    assert colours == {splash.GRASS, splash.ORANGE, splash.STEEL}
    # How tall it is in each column: fins at the back, then the shaft, then a tip that narrows to a point.
    tall = [sum(pixel(dart, x, y) != splash.GRASS for y in range(dart.height)) for x in range(dart.width)]
    assert tall[0] == tall[-1] == 0 and max(tall) == max(tall[4:18]) and tall[109] == 1
    assert tall[92:110] == sorted(tall[92:110], reverse=True)
    # Drawn on the splash's own background: no edge shows.
    assert all(pixel(dart, x, y) == splash.GRASS for x in (0, dart.width - 1) for y in range(dart.height))


def test_testos_wallpaper_is_pink_and_darkens_downwards():
    wall = testos.wallpaper(480, 270)
    assert (wall.width, wall.height) == (480, 270)
    assert hue_distance(dominant_hue(wall), 335) < 3
    assert sum(pixel(wall, 0, 0)) > sum(pixel(wall, 0, 269))
    # A diagonal band is a shade darker, not another hue.
    light, band = pixel(wall, 159, 0), pixel(wall, 160, 0)
    assert sum(band) < sum(light)


def test_testos_assets_are_written(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(testos.wallpaper, "__defaults__", (192, 108))  # full size takes seconds
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "new")])
    assert testos.main() == 0
    assert "logo.png" in capsys.readouterr().out
    assert read_png(tmp_path / "new" / "wallpaper.png") == testos.wallpaper(192, 108)
    width, height, pixels = rgba(tmp_path / "new" / "logo.png")
    assert (width, height, pixels) == rgba(EXAMPLES / "assets" / "logo.png")

    def at(x, y):
        return tuple(pixels[(y * width + x) * 4 : (y * width + x) * 4 + 4])

    assert at(0, 0)[3] == at(255, 255)[3] == 0  # nothing round the ring
    assert at(128, 15) == (255, 255, 255, 255)  # the ring
    assert at(105, 100)[3] == 255 and at(105, 100) != (255, 255, 255, 255)  # the L
    assert 0 < at(200, 100)[3] < 255  # inside the ring, beside the L


# ---- the look's pictures, drawn with Pillow (and NumPy) ---------------------------
#
# Neither is among the tests' requirements, so without them these are skipped.


def test_look_images_are_the_ones_in_the_repository(tmp_path, monkeypatch):
    pytest.importorskip("PIL")
    import scripts.make_look_images as look

    monkeypatch.setattr(look, "ROOT", tmp_path)
    monkeypatch.setattr(look, "THEME", tmp_path / "theme")
    look.mark()
    look.previews()
    for drawn, kept, size in (
        (tmp_path / "examples/assets/look/logo.png", EXAMPLES / "assets/look/logo.png", (256, 256)),
        (tmp_path / "theme/cinnamon/thumbnail.png", LOOK_THEME / "cinnamon/thumbnail.png", (126, 36)),
        (tmp_path / "theme/gtk-3.0/thumbnail.png", LOOK_THEME / "gtk-3.0/thumbnail.png", (126, 36)),
    ):
        assert image_info(drawn) == ("png", *size)
        a, b = read_png(drawn).pixels, read_png(kept).pixels
        # Pillow's versions smooth edges a little differently.
        assert sum(abs(x - y) for x, y in zip(a, b)) / len(a) < 1, drawn


def test_look_wallpaper_is_pale_with_one_line_of_colour(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    import scripts.make_look_wallpaper as look

    monkeypatch.setattr(look, "W", 640)
    monkeypatch.setattr(look, "H", 360)
    for name in ("a.png", "b.png"):
        monkeypatch.setattr("sys.argv", ["x", str(tmp_path / name), "#c4552b"])
        look.main()
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()  # its noise is always the same
    wall = read_png(tmp_path / "a.png")
    assert (wall.width, wall.height) == (640, 360)
    for y in (0, 180, 359):
        row = [pixel(wall, x, y) for x in range(wall.width)]
        coloured = [x for x, (r, g, b) in enumerate(row) if r - b > 60]
        assert 3 <= len(coloured) <= 7 and coloured[-1] - coloured[0] == len(coloured) - 1, (y, coloured)
        assert all(min(p) > 150 for x, p in enumerate(row) if x < coloured[0] - 1 or x > coloured[-1] + 1)
