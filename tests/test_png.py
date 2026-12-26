from __future__ import annotations

import random
import struct
import zlib

import pytest

from linuxlive.png import (
    Image,
    ImageError,
    colour_palette,
    dominant_hue,
    hue_distance,
    hue_fraction,
    image_info,
    outside_middle,
    palette_fraction,
    read_png,
    read_ppm,
    screen_variety,
    write_png,
)
from tests.conftest import EXAMPLES, PINK, solid_png, tiny_jpeg


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def _filtered_png(width, height, pixels, channels, colour_type, filters, palette=b""):
    """Encode rows with the given PNG filter types, independently of read_png."""
    stride = width * channels
    prev = bytes(stride)
    raw = bytearray()
    for y in range(height):
        line = pixels[y * stride : (y + 1) * stride]
        kind = filters[y % len(filters)]
        out = bytearray()
        for i, value in enumerate(line):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            predictor = {0: 0, 1: a, 2: b, 3: (a + b) // 2, 4: _paeth(a, b, c)}[kind]
            out.append((value - predictor) & 0xFF)
        raw += bytes([kind]) + out
        prev = line
    chunks = [(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0))]
    if palette:
        chunks.append((b"PLTE", palette))
    chunks += [(b"IDAT", zlib.compress(bytes(raw))), (b"IEND", b"")]
    body = b"\x89PNG\r\n\x1a\n"
    for kind, data in chunks:
        body += struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return body


def test_write_then_read_round_trips(tmp_path):
    rng = random.Random(1)
    image = Image(7, 5, bytes(rng.randrange(256) for _ in range(7 * 5 * 3)))
    write_png(tmp_path / "x.png", image)
    assert read_png(tmp_path / "x.png") == image


@pytest.mark.parametrize("filters", [[1], [2], [3], [4], [0, 1, 2, 3, 4]])
def test_all_png_filter_types_decode(tmp_path, filters):
    rng = random.Random(2)
    width, height = 9, 6
    pixels = bytes(rng.randrange(256) for _ in range(width * height * 3))
    (tmp_path / "f.png").write_bytes(_filtered_png(width, height, pixels, 3, 2, filters))
    assert read_png(tmp_path / "f.png").pixels == pixels


def test_rgba_grey_and_palette_images_decode_to_rgb(tmp_path):
    rgba = bytes([10, 20, 30, 255, 40, 50, 60, 0])
    (tmp_path / "a.png").write_bytes(_filtered_png(2, 1, rgba, 4, 6, [0]))
    assert read_png(tmp_path / "a.png").pixels == bytes([10, 20, 30, 40, 50, 60])
    (tmp_path / "g.png").write_bytes(_filtered_png(2, 1, bytes([7, 200]), 1, 0, [1]))
    assert read_png(tmp_path / "g.png").pixels == bytes([7, 7, 7, 200, 200, 200])
    palette = bytes([255, 0, 0, 0, 0, 255])
    (tmp_path / "p.png").write_bytes(_filtered_png(2, 1, bytes([1, 0]), 1, 3, [0], palette))
    assert read_png(tmp_path / "p.png").pixels == bytes([0, 0, 255, 255, 0, 0])


def test_image_info_reads_png_and_jpeg_headers(tmp_path):
    assert image_info(solid_png(tmp_path / "a.png", 33, 21)) == ("png", 33, 21)
    assert image_info(tiny_jpeg(tmp_path / "b.jpg", 1920, 1080)) == ("jpeg", 1920, 1080)
    (tmp_path / "c.png").write_text("hello")
    with pytest.raises(ImageError):
        image_info(tmp_path / "c.png")


def test_unsupported_png_is_rejected(tmp_path):
    data = bytearray(_filtered_png(1, 1, bytes(3), 3, 2, [0]))
    data[24] = 16  # bit depth 16
    (tmp_path / "deep.png").write_bytes(bytes(data))
    with pytest.raises(ImageError, match="bit depth 16"):
        read_png(tmp_path / "deep.png")


def test_read_ppm(tmp_path):
    (tmp_path / "s.ppm").write_bytes(b"P6\n# QEMU\n2 1\n255\n" + bytes([1, 2, 3, 4, 5, 6]))
    image = read_ppm(tmp_path / "s.ppm")
    assert (image.width, image.height, image.pixels) == (2, 1, bytes([1, 2, 3, 4, 5, 6]))
    (tmp_path / "bad.ppm").write_bytes(b"P3\n1 1\n255\n0 0 0\n")
    with pytest.raises(ImageError):
        read_ppm(tmp_path / "bad.ppm")


def solid(rgb, width=40, height=30):
    return Image(width, height, bytes(rgb) * (width * height))


def test_dominant_hue_of_a_solid_colour():
    assert hue_distance(dominant_hue(solid(PINK)), 336) < 3
    assert hue_distance(dominant_hue(solid((30, 90, 220))), 221) < 3


def test_dominant_hue_ignores_greys():
    assert dominant_hue(solid((128, 128, 128))) is None


def test_example_wallpaper_is_deep_pink():
    hue = dominant_hue(read_png(EXAMPLES / "assets" / "wallpaper.png"))
    assert hue_distance(hue, 335) < 6


def test_hue_fraction_positive_and_negative_controls():
    assert hue_fraction(solid(PINK), 336) == 1.0
    assert hue_fraction(solid((30, 90, 220)), 336) == 0.0  # another hue
    assert hue_fraction(solid((128, 128, 128)), 336) == 0.0  # grey has no hue
    assert hue_fraction(solid((48, 6, 23)), 336) == 1.0  # same hue, dimmed


def test_hue_fraction_measures_partial_coverage():
    top = bytes(PINK) * (40 * 15)
    bottom = bytes((20, 20, 20)) * (40 * 15)
    assert hue_fraction(Image(40, 30, top + bottom), 336, step=1) == pytest.approx(0.5)


def test_hue_distance_wraps_around():
    assert hue_distance(350, 10) == 20
    assert hue_distance(10, 350) == 20
    assert hue_distance(180, 0) == 180


def pale_noise(seed=7, width=160, height=100):
    """A pale blue-white wallpaper with a little grain, like a quiet waterfall."""
    rng = random.Random(seed)
    px = bytearray()
    for _ in range(width * height):
        v = rng.randint(-6, 6)
        px += bytes((236 + v, 242 + v, 247 + v))
    return Image(width, height, bytes(px))


def test_colour_palette_of_a_solid_colour():
    palette = colour_palette(solid(PINK))
    assert len(palette) == 1 and all(abs(a - b) < 0.5 for a, b in zip(palette[0], PINK))


def test_palette_matches_a_pale_wallpaper_and_nothing_else():
    wall = pale_noise()
    assert dominant_hue(wall) is None  # too pale for the hue check
    palette = colour_palette(wall)
    assert palette_fraction(pale_noise(seed=8), palette) > 0.9
    for other in [(233, 84, 32), (44, 0, 30), (30, 30, 30), (40, 90, 210)]:
        assert palette_fraction(solid(other), palette) == 0, other


def test_palette_ignores_white_windows_unless_the_wallpaper_is_white():
    white = solid((255, 255, 255))
    assert palette_fraction(white, colour_palette(pale_noise())) == 0
    assert palette_fraction(white, colour_palette(white)) == 1.0


def png(path, *, depth=8, colour=2, interlace=0, width=1, height=1, raw=b"\x00\x01\x02\x03", palette=b"", header=True):
    """A PNG with any one thing wrong with it."""
    chunks = [(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, colour, 0, 0, interlace))] if header else []
    chunks += [(b"PLTE", palette)] if palette else []
    chunks += [(b"IDAT", raw if raw == b"junk" else zlib.compress(raw)), (b"IEND", b"")]
    body = b"".join(struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d)) for k, d in chunks)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + body)
    return path


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        (dict(interlace=1), "interlaced"),
        (dict(colour=5), "colour type 5"),
        (dict(colour=3, raw=b"\x00\x00"), "no PLTE"),
        (dict(colour=3, raw=b"\x00\x02", palette=bytes(6)), "index out of range"),
        (dict(raw=b"junk"), "corrupt"),
        (dict(raw=b"\x00\x01"), "wrong length"),
        (dict(raw=b"\x09\x01\x02\x03"), "filter type 9"),
        (dict(header=False), "missing its IHDR"),
    ],
)
def test_broken_pngs_are_refused_with_the_reason(tmp_path, wrong, message):
    with pytest.raises(ImageError, match=message):
        read_png(png(tmp_path / "x.png", **wrong))


def test_a_cut_off_png_is_refused(tmp_path):
    whole = png(tmp_path / "x.png").read_bytes()
    (tmp_path / "cut.png").write_bytes(whole[:45])  # in the middle of the pixels
    with pytest.raises(ImageError, match="truncated"):
        read_png(tmp_path / "cut.png")
    (tmp_path / "x.gif").write_bytes(b"GIF89a")
    with pytest.raises(ImageError, match="not a PNG"):
        read_png(tmp_path / "x.gif")


def test_grey_with_alpha_decodes_to_rgb(tmp_path):
    path = png(tmp_path / "x.png", colour=4, width=2, raw=b"\x00" + bytes([9, 255, 200, 0]))
    assert read_png(path).pixels == bytes([9, 9, 9, 200, 200, 200])


def test_image_info_refuses_png_headers_without_a_size(tmp_path):
    with pytest.raises(ImageError, match="zero dimension"):
        image_info(png(tmp_path / "x.png", width=0))
    with pytest.raises(ImageError, match="missing its IHDR"):
        image_info(png(tmp_path / "x.png", header=False))


def sof(marker=0xC0, width=30, height=20):
    return bytes([0xFF, marker]) + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"


@pytest.mark.parametrize(
    "before",
    [
        b"\xff\xe0\x00\x10" + bytes(14),  # an APP0 segment
        b"\xff\xff\xff\xfe\x00\x04hi",  # fill bytes, then a comment
        b"\xff\x01\xff\xd0",  # markers without a length
        b"\xff\xc4\x00\x03\x00",  # Huffman tables: close to a frame header's marker, but not one
    ],
)
def test_jpeg_sizes_are_found_behind_other_segments(tmp_path, before):
    for marker in (0xC0, 0xC2):  # baseline and progressive
        (tmp_path / "x.jpg").write_bytes(b"\xff\xd8" + before + sof(marker) + b"\xff\xd9")
        assert image_info(tmp_path / "x.jpg") == ("jpeg", 30, 20)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"\xff\xd9\x00\x00", "no frame header"),
        (sof()[:7], "no frame header"),
        (b"\xff\xe0\x00\x10", "no frame header"),
        (b"junk", "corrupt JPEG"),
        (sof(width=0), "zero dimension"),
    ],
)
def test_broken_jpegs_are_refused(tmp_path, data, message):
    (tmp_path / "x.jpg").write_bytes(b"\xff\xd8" + data)
    with pytest.raises(ImageError, match=message):
        image_info(tmp_path / "x.jpg")


@pytest.mark.parametrize(
    ("data", "message"),
    [(b"P6\n2 1\n", "truncated PPM header"), (b"P6\n1 1\n65535\n" + bytes(6), "8-bit"), (b"P6\n2 1\n255\n" + bytes(5), "truncated PPM pixel")],
)
def test_broken_screendumps_are_refused(tmp_path, data, message):
    (tmp_path / "x.ppm").write_bytes(data)
    with pytest.raises(ImageError, match=message):
        read_ppm(tmp_path / "x.ppm")


def test_an_image_must_have_the_pixels_it_says():
    with pytest.raises(ImageError, match="positive"):
        Image(0, 5, b"")
    with pytest.raises(ImageError, match="does not match"):
        Image(2, 2, bytes(11))


def test_outside_middle_needs_something_outside():
    with pytest.raises(ImageError, match="outside the box"):
        outside_middle(solid(PINK), (400, 300), (900, 900))


def test_screen_variety_tells_a_blank_screen_from_a_busy_one():
    assert screen_variety(solid((0, 0, 0))) == (1.0, 1)
    half = Image(40, 30, bytes(PINK) * 600 + bytes((20, 20, 20)) * 600)
    assert screen_variety(half, step=1) == (0.5, 2)
