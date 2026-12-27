"""The scripts that make the look's stylesheets, from Cinnamon's and GTK's Sass.

libsass isn't among the tests' requirements and the real Sass is downloaded, so
these use a few lines of Sass of their own and a compiler that knows just those:
variables and imports. What is tested is what the scripts do around it.
"""

from __future__ import annotations

import io
import re
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.make_cinnamon_theme as cinnamon
import scripts.make_gtk_square as square
import scripts.make_gtk_theme as gtk
from linuxlive.compiler.look import render_template
from linuxlive.compiler.look_style import Style, adjust_lightness, hex_rgb, mix, rgb_hex, tokens


def tiny_sass(filename: str, output_style: str) -> str:
    """Sass, if Sass were only $variables and @import."""
    variables, out = {}, []

    def fill(text):
        return re.sub(r"\$[\w-]+", lambda m: variables[m[0].replace("-", "_")], text)

    def load(path):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("@import"):
                for name in re.findall(r"""["']([\w-]+)["']""", line):
                    load(path.parent / f"_{name}.scss")
            elif m := re.match(r"(\$[\w-]+)\s*:\s*([^;]*);", line):
                variables[m[1].replace("-", "_")] = fill(m[2])
            elif line and not line.startswith(("//", "@mixin")):
                out.append(fill(line))

    load(Path(filename))
    return "\n".join(out) + "\n"


@pytest.fixture
def look(tmp_path, monkeypatch):
    """A look folder of the test's own, and the tiny Sass compiler."""
    monkeypatch.setitem(sys.modules, "sass", SimpleNamespace(compile=tiny_sass))
    folder = tmp_path / "look"
    (folder / "sass" / "gtk").mkdir(parents=True)
    for module in (cinnamon, gtk):
        monkeypatch.setattr(module, "LOOK", folder)
        monkeypatch.setattr(module, "ROOT", tmp_path)
    return folder


def write(folder: Path, **files: str) -> None:
    for name, text in files.items():
        (folder / f"{name}.scss").write_text(text, encoding="utf-8")


# ---- Cinnamon -------------------------------------------------------------------


UPSTREAM = {
    "cinnamon.scss": '@import "colors";\n@import "common";\n',
    "_colors.scss": "$bg: #ffffff;\n$upstream_only: #123456;\n",
    "_common.scss": "$base_border_radius: 6px;\n$modal_dialog_radius: 12px;\n"
                    "a { color: $bg; border: $upstream_only; border-radius: $base_border_radius; }\n"
                    "b { border-radius: $base_border_radius * 2; }\nc { border-radius: $modal_dialog_radius; }\n",
}  # fmt: skip


def tarball() -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name, text in {**{f"data/theme/cinnamon-sass/{n}": t for n, t in UPSTREAM.items()}, "README": "not Sass"}.items():
            info = tarfile.TarInfo(f"cinnamon-1.2.3/{name}")
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))
    return data.getvalue()


def test_cinnamons_stylesheet_becomes_a_template(look, tmp_path, monkeypatch, capsys):
    asked = []

    def urlopen(url, timeout):
        asked.append(url)
        return io.BytesIO(tarball())

    monkeypatch.setattr(cinnamon.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(cinnamon, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(cinnamon, "RELEASES", {"1.2": "1.2.3"})
    write(look / "sass", _colors="$bg: $ll_paper;\n", _linuxlive="d { color: $ll_accent; font-family: LLFont; font-weight: 7919; }\n")
    assert cinnamon.main() == 0
    assert asked == ["https://codeload.github.com/linuxmint/cinnamon/tar.gz/refs/tags/1.2.3"]
    assert sorted(p.name for p in (tmp_path / "cache" / "1.2.3").iterdir()) == sorted(UPSTREAM)
    header, _, css = (look / "cinnamon-1.2.css.in").read_text(encoding="utf-8").partition("*/\n")
    assert "Cinnamon 1.2.3" in header
    assert css.splitlines() == [
        "a { color: @paper@; border: #123456; border-radius: @rs@px; }",
        "b { border-radius: @rs@px; }",
        "c { border-radius: @r@px; }",
        "d { color: @accent@; font-family: @font@; font-weight: @title_weight@; }",
    ]
    assert "look/cinnamon-1.2.css.in" in capsys.readouterr().out.replace("\\", "/")
    # The compiler fills it from a spec's style.
    assert "a { color: #fdfefe;" in render_template(css, tokens(Style()))
    # Cinnamon's Sass is kept for the next time.
    assert cinnamon.main() == 0 and len(asked) == 1


def test_sass_without_radius_variables_is_refused(tmp_path):
    write(tmp_path, a="a { border-radius: 3px; }\n")
    with pytest.raises(SystemExit, match="no radius variables"):
        cinnamon.corners(tmp_path)


def compiles(make) -> list[str]:
    """One value per set of stand-ins, as the three compiles have it."""
    return [make({name: hex_rgb(value) for name, value in s.items()}) for s in cinnamon.SETS]


def rgba(rgb, alpha) -> str:
    return f"rgba({', '.join(map(str, rgb))}, {alpha})"


@pytest.mark.parametrize(
    ("make", "placeholder"),
    [
        (lambda s: rgb_hex(s["ink"]), "@ink@"),
        (lambda s: rgba(s["ink"], 0.2), "rgba(@ink|rgb@, 0.2)"),
        (lambda s: rgb_hex(adjust_lightness(s["main"], 10)), "@main|lighten:10@"),
        (lambda s: rgb_hex(adjust_lightness(s["accent_bg"], -7)), "@accent_bg|darken:7@"),
        (lambda s: rgb_hex(mix(s["paper"], s["ink"], 70)), "@paper|mix:ink:70@"),
        (lambda s: rgb_hex(mix(s["ink"], hex_rgb("#c01c28"), 50)), "@ink|mix:#c01c28:50@"),
    ],
)
def test_each_colour_is_traced_to_what_it_was_made_from(make, placeholder):
    assert cinnamon.explain(*compiles(make)) == placeholder


def test_a_colour_nobody_can_explain_stops_the_script():
    with pytest.raises(SystemExit, match="cannot explain"):
        cinnamon.explain("#000000", "#ffffff", "#00ff00")
    with pytest.raises(SystemExit, match="the alpha differs"):
        cinnamon.explain("rgba(1, 2, 3, 0.1)", "rgba(1, 2, 3, 0.2)", "rgba(1, 2, 3, 0.3)")
    # A black shadow of three strengths: the look has none.
    assert cinnamon.explain("rgba(0, 0, 0, 0.1)", "rgba(0, 0, 0, 0.2)", "rgba(0, 0, 0, 0.3)") == "transparent"


def test_templatize_leaves_no_stand_in_behind():
    a, b, c = (s["ink"] for s in cinnamon.SETS)
    assert cinnamon.templatize(f"x: {a} #abc", f"x: {b} #abc", f"x: {c} #abc") == "x: @ink@ #abc"
    with pytest.raises(SystemExit, match="more than colours"):
        cinnamon.templatize(f"x: {a}", f"y: {b}", f"x: {c}")
    with pytest.raises(SystemExit, match="more than colours"):
        cinnamon.templatize(f"x: {a}", f"x: {b}", "x: ")
    # The large corner twice, plus one and halved; the small one plus two; the weight plus one.
    for left in ("border-radius: 15434px", "border-radius: 7718px", "border-radius: 3858.5px", "border-radius: 8821px", "font-weight: 7920"):
        with pytest.raises(SystemExit, match="a stand-in is left, in a sum"):
            cinnamon.templatize(*[left] * 3)
    pill = "border-radius: 9999px; margin: 13.33333px; color: #123456"  # upstream's own
    assert cinnamon.templatize(*[pill] * 3) == pill
    with pytest.raises(SystemExit, match="a stand-in colour is left"):
        cinnamon.templatize(*[f"x: {a}"] * 3)


# ---- GTK ---------------------------------------------------------------------------


ADWAITA = {
    "_colors.scss": "$fg_color: #000000;\n$selected_fg_color: #ffffff;\n$selected_bg_color: #3584e4;\n",
    "_colors-public.scss": "// nothing\n",
    "_drawing.scss": "@mixin button($t) { }\n",
    "_common.scss": """$button_radius: 5px;
$menu_radius: 5px;
$window_radius: $button_radius + 3;
$popover_radius: $button_radius + 4;
%selected_items {
  background-color: $selected_bg_color;
  color: $selected_fg_color;
}
a { -gtk-outline-radius: $button-radius - 2; border-radius: $menu_radius; border-top-left-radius: 7px; }
b { border-radius: $window_radius; color: mix($selected_fg_color, $selected_bg_color, 50%); }
c { color: darken($selected_bg_color, 10%); background: url("assets/check.png"); }
d { color: desaturate($link_color, 100%); }
f { border-bottom-left-radius: $window_radius+1; }
f { border-bottom-right-radius: $window_radius+1; }
g { border-bottom-left-radius: $button_radius + 2; }
g { -gtk-outline-bottom-left-radius: $button_radius + 2; }
g { border-bottom-right-radius: $button_radius + 2; }
g { -gtk-outline-bottom-right-radius: $button_radius + 2; }
""",
}  # fmt: skip


@pytest.fixture
def adwaita(look, tmp_path, monkeypatch):
    """GTK's Sass to download; the list holds what was asked for."""
    asked = []

    def urlopen(url, timeout):
        asked.append(url)
        return io.BytesIO(ADWAITA[url.rsplit("/", 1)[1]].encode())

    monkeypatch.setattr(gtk.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(gtk, "CACHE", tmp_path / "gtk")
    write(look / "sass" / "gtk", _colors="$selected_bg_color: $ll_accent_bg;\n$ink_3: $ll_ink_3;\n", _drawing="// flat\n", _linuxlive="e { color: $ll_ink; }\n")
    return asked


def test_gtks_theme_becomes_a_template(adwaita, look, capsys):
    assert gtk.main() == 0
    assert len(adwaita) == len(gtk.FILES) and all(f"/{gtk.RELEASE}/" in url for url in adwaita)
    header, _, css = (look / "gtk-3.24.css.in").read_text(encoding="utf-8").partition("*/\n")
    assert gtk.RELEASE in header
    assert css.splitlines() == [
        # Selected items in the look's own way, not white on the accent.
        "%selected_items {",
        "  background-color: @sel@;",
        "  color: @sel_ink@;",
        "}",
        "a { -gtk-outline-radius: @rs@px; border-radius: @rs@px; border-top-left-radius: @r@px; }",
        "b { border-radius: @r@px; color: @sel_ink@; }",
        'c { color: @accent_bg@; background: url("resource:///org/gtk/libgtk/theme/Adwaita/assets/check.png"); }',
        "d { color: @ink_3@; }",
        # A message dialog's bottom corners, and the buttons that fill them, are the window's.
        "f { border-bottom-left-radius: @r@px; }",
        "f { border-bottom-right-radius: @r@px; }",
        "g { border-bottom-left-radius: @r@px; }",
        "g { -gtk-outline-bottom-left-radius: @r@px; }",
        "g { border-bottom-right-radius: @r@px; }",
        "g { -gtk-outline-bottom-right-radius: @r@px; }",
        "e { color: @ink@; }",
    ]
    assert "note:" not in capsys.readouterr().out
    assert gtk.main() == 0 and len(adwaita) == len(gtk.FILES)  # kept from the first time


def test_an_image_from_elsewhere_is_pointed_out(adwaita, look, capsys):
    write(look / "sass" / "gtk", _linuxlive='e { background: url("other.png"); }\n')
    assert gtk.main() == 0
    assert "some url() is not one of Adwaita's assets" in capsys.readouterr().out


def test_adwaita_that_changed_is_refused():
    assert gtk.once("a b", "a", "c") == "c b"
    for text in ("b", "a a"):
        with pytest.raises(SystemExit, match="has it changed"):
            gtk.once(text, "a", "c")
    assert gtk.once("a a", "a", "c", times=2) == "c c"
    with pytest.raises(SystemExit, match="2 times"):
        gtk.once("a", "a", "c", times=2)


def test_square_corners_for_everything_adwaita_rounds(tmp_path, monkeypatch, capsys):
    (tmp_path / "gtk.css").write_text("""
        /* button { border-radius: 9px; } */
        button, entry:focus
          > text { color: red; border-radius: 5px; }
        menu { border-top-left-radius: 7px; }
        headerbar { border-radius: 0 0px; }
        label { color: blue; }
        check radio, scale slider, button { border-radius: 100%; }
    """, encoding="utf-8")
    monkeypatch.setattr(square, "OUT", tmp_path / "square.css")
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "gtk.css")])
    assert square.main() == 0
    css = (tmp_path / "square.css").read_text(encoding="utf-8").partition("*/\n")[2]
    assert css == "button,\nentry:focus > text,\nmenu {\n  border-radius: 0;\n}\n"
    assert "3 selectors" in capsys.readouterr().out
