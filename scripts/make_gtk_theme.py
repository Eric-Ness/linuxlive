#!/usr/bin/env python3
"""Compile the linuxlive look's GTK 3 theme (spike).

Fetches Adwaita's Sass at a GTK 3.24 release, sets its colours to the look's
(linuxlive/data/look/sass/gtk/_colors.scss), replaces its drawing mixins with
flat ones (_drawing.scss), adds the look's own rules (_linuxlive.scss) and
compiles it. Like make_cinnamon_theme.py, it compiles with sets of stand-ins
and leaves a placeholder for everything drawn from them.

    pip install libsass   # only for this script, not for building distros
    python scripts/make_gtk_theme.py

Writes linuxlive/data/look/gtk-3.24.css.in. For a style with square corners,
gtk-square.css (scripts/make_gtk_square.py) comes after it.
"""

from __future__ import annotations

import re
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from make_cinnamon_theme import LOOK, SETS, templatize, variables  # noqa: E402

RELEASE = "3.24.52"
CACHE = ROOT / "build" / "gtk-sass" / RELEASE
FILES = ("_colors.scss", "_colors-public.scss", "_common.scss", "_drawing.scss")
ASSETS = "resource:///org/gtk/libgtk/theme/Adwaita/assets/"


def fetch() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if not (CACHE / name).is_file():
            url = f"https://raw.githubusercontent.com/GNOME/gtk/{RELEASE}/gtk/theme/Adwaita/{name}"
            print(f"fetching {url}")
            (CACHE / name).write_bytes(urllib.request.urlopen(url, timeout=60).read())
    return CACHE


def once(text: str, old: str, new: str, times: int = 1) -> str:
    if text.count(old) != times:
        raise SystemExit(f"expected {old!r} {'once' if times == 1 else f'{times} times'} in Adwaita's Sass, found {text.count(old)}: has it changed?")
    return text.replace(old, new)


def compile_with(upstream: Path, stand_in: dict[str, str]) -> str:
    import sass  # libsass, for this script only

    def read(path: Path) -> str:
        return path.read_text(encoding="utf-8")

    ours = LOOK / "sass" / "gtk"
    colours = variables(stand_in) + read(ours / "_colors.scss")
    drawing = once(read(upstream / "_drawing.scss"), "@mixin button(", "@mixin adwaita_button(")
    # Selected items in the style's own way, not white on the accent.
    common = read(upstream / "_common.scss")
    common = once(common, "%selected_items {\n  background-color: $selected_bg_color;", "%selected_items {\n  background-color: $ll_sel;")
    common = re.sub(r"mix\(\$(?:backdrop_)?selected_fg_color, [^()]*\)", "$ll_sel_ink", common)
    common = re.sub(r"mix\(\$fg_color, \$selected_bg_color, 10%\)", "$hairline_2", common)
    common = re.sub(r"\$(?:backdrop_)?selected_fg_color", "$ll_sel_ink", common)
    # The style's corners. Radii worked out from others would come out wrong for square ones.
    for old, new in (("$button_radius: 5px;", "$button_radius: $rs;"), ("$menu_radius: 5px;", "$menu_radius: $rs;"),
                     ("$window_radius: $button_radius + 3;", "$window_radius: $r;"), ("$popover_radius: $button_radius + 4;", "$popover_radius: $r;"),
                     ("-gtk-outline-radius: $button-radius - 2;", "-gtk-outline-radius: $rs;")):  # fmt: skip
        common = once(common, old, new)
    # A message dialog's bottom corners, and those of the buttons that fill them.
    common = once(common, "-radius: $window_radius+1;", "-radius: $r;", times=2)
    common = once(common, "-radius: $button_radius + 2;", "-radius: $r;", times=4)
    common = common.replace("border-top-left-radius: 7px", "border-top-left-radius: $r").replace("border-top-right-radius: 7px", "border-top-right-radius: $r")
    # Tints Adwaita works out from its blue, which mean nothing for another accent.
    common = re.sub(r"desaturate\(\$(?:link|checkradio_bg)_color, 100%\)", "$ink_3", common)
    common = re.sub(r"darken\(\$(?:selected_bg|selected_borders|accent|progress_bg)_color, *\d+%\)", "$selected_bg_color", common)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name, text in {
            "_colors.scss": read(upstream / "_colors.scss") + "\n" + colours,
            "_drawing.scss": drawing,
            "_flat.scss": read(ours / "_drawing.scss"),
            "_common.scss": common,
            "_colors-public.scss": read(upstream / "_colors-public.scss"),
            "_linuxlive.scss": read(ours / "_linuxlive.scss"),
            "gtk.scss": "$variant: 'light';\n@import 'colors', 'drawing', 'flat', 'common', 'colors-public', 'linuxlive';\n",
        }.items():
            (work / name).write_text(text, encoding="utf-8")
        css = sass.compile(filename=str(work / "gtk.scss"), output_style="expanded")
    return css.replace('url("assets/', f'url("{ASSETS}').replace("url('assets/", f"url('{ASSETS}")


def main() -> int:
    upstream = fetch()
    css = templatize(*(compile_with(upstream, s) for s in SETS))
    if "url(" in css.replace(f'url("{ASSETS}', "").replace(f"url('{ASSETS}", ""):
        print("note: some url() is not one of Adwaita's assets")
    out = LOOK / "gtk-3.24.css.in"
    header = (f"/* linuxlive look, GTK 3. Generated by scripts/make_gtk_theme.py from Adwaita's Sass\n"
              f" * (GTK {RELEASE}, LGPL-2.1-or-later) with the look's colours and rules; do not edit by hand. */\n")
    out.write_bytes((header + css).encode())
    print(f"{out.relative_to(ROOT)}: {css.count(chr(10))} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
