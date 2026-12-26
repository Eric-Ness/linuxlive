"""The linuxlive look (branding.look: linuxlive), the Cinnamon desktop spike."""

from __future__ import annotations

import itertools
import json
import os
import re
import subprocess
import sys
from xml.etree import ElementTree

import pytest

from linuxlive.catalog import DATA_DIR
from linuxlive.compiler import build_context
from linuxlive.compiler.look import (
    CINNAMON_VERSIONS,
    LAYOUTS,
    LOOK_DIR,
    MENU_SIZES,
    PLACEHOLDER,
    cinnamon_sections,
    gtk_css,
    part,
    render_template,
    shell_css,
)
from linuxlive.compiler.look_glyphs import APPS, SYMBOLIC
from linuxlive.compiler.look_icons import icons
from linuxlive.compiler.look_style import (
    CORNERS,
    FOLDERS,
    FONTS,
    ICONS,
    LAYOUTS as LAYOUT_NAMES,
    MARKS,
    MENUS,
    STARTS,
    TITLE_BARS,
    Style,
    contrast,
    hex_rgb,
    make_style,
    palette,
    tokens,
)
from linuxlive.spec import SpecError, load_spec
from tests.conftest import spec_data, write_spec

OVERRIDE = "rootfs/usr/share/glib-2.0/schemas/zz_linuxlive.gschema.override"


LINE = Style(accent="#e0661f")


def files(ctx) -> dict[str, str]:
    return {p: d.decode("utf-8", "replace") for p, (d, _m) in ctx.files().items() if not p.endswith(".png")}


def look_spec(workspace, base="ubuntu", **branding):
    return load_spec(write_spec(workspace, spec_data(base=base, desktop="cinnamon", branding={"look": "linuxlive", **branding})))


def test_the_look_is_for_cinnamon_only(workspace):
    with pytest.raises(SpecError) as err:
        load_spec(write_spec(workspace, spec_data(desktop="gnome", branding={"look": "linuxlive"})))
    assert "branding/look" in " ".join(err.value.problems)


def test_without_the_look_nothing_of_it_is_written(workspace):
    ctx, _ = build_context(load_spec(write_spec(workspace, spec_data(base="ubuntu", desktop="cinnamon"))))
    out = files(ctx)
    assert not any("share/themes/linuxlive" in p or "welcome" in p for p in out)
    assert "LL_LOOK" not in out["rootfs/usr/lib/linuxlive/branding.env"]
    assert "papirus" not in out["Containerfile"]


@pytest.mark.parametrize("base,font", [("ubuntu", "fonts-inter"), ("debian", "fonts-inter"), ("fedora", "rsms-inter-fonts")])
def test_the_look_on_each_base(workspace, base, font):
    ctx, _ = build_context(look_spec(workspace, base=base, accent_color="#c2185b"))
    out = files(ctx)
    assert f"papirus-icon-theme {font}" in out["Containerfile"]
    for version in CINNAMON_VERSIONS:
        css = out[f"rootfs/usr/share/themes/linuxlive/cinnamon/cinnamon-{version}.css"]
        assert "@" not in re.sub(r"@import|@media|@keyframes", "", css), "an accent placeholder was left unfilled"
        assert "#c2185b" in css
    assert "#c2185b" in out["rootfs/usr/share/themes/linuxlive/gtk-3.0/gtk.css"]
    override = out[OVERRIDE]
    assert "[org.cinnamon.theme:X-Cinnamon]\nname='linuxlive'" in override
    assert "'panel1:left:1:grouped-window-list@cinnamon.org'" in override
    # The panel's menu is the look's copy of Cinnamon's, with a front page.
    assert "'panel1:left:0:menu@linuxlive'" in override
    assert "menu@cinnamon.org" not in override
    menu = out["rootfs/usr/share/linuxlive/look/menu.js"]
    assert "function main(" in menu and "_upstreamMain(" in menu
    # Its front page starts with the favourites: the file manager, then the desktop's own.
    assert "favorite-apps=['nemo.desktop', " in override
    assert "font-name='Inter 10'" in override
    theme = "rootfs/usr/share/icons/linuxlive"
    assert "Inherits=Papirus," in out[f"{theme}/index.theme"]
    for size in ("scalable", "small"):
        assert "#c2185b" in out[f"{theme}/{size}/places/folder-documents.svg"]
    assert "Name=Welcome to TestOS" in out["rootfs/usr/share/applications/linuxlive-welcome.desktop"]


def test_welcome_opens_at_login_until_unticked(workspace):
    ctx, _ = build_context(look_spec(workspace))
    out = files(ctx)
    entry = out["rootfs/etc/xdg/autostart/linuxlive-welcome.desktop"]
    assert "Exec=/usr/libexec/linuxlive/welcome --login\n" in entry
    assert "--login" not in out["rootfs/usr/share/applications/linuxlive-welcome.desktop"]
    # The app's own answer, without GTK: just the two functions.
    source = out["rootfs/usr/libexec/linuxlive/welcome"]
    body = source[source.index("def wanted_at_login"):source.index("def live_session")]
    done = workspace / "welcome-done"
    for unticked, words, opens in ((False, ["quiet"], True), (True, ["quiet"], False), (False, ["linuxlive.install"], False)):
        if unticked:
            done.write_text("")
        else:
            done.unlink(missing_ok=True)
        scope = {"os": os, "DONE": str(done), "boot_words": lambda words=words: words}
        exec(body, scope)
        assert scope["wanted_at_login"]() is opens


def test_cinnamon_finds_flatpaks_by_its_own_name_for_them(workspace):
    """Cinnamon's menu library adds :flatpak to a Flatpak's desktop file name;
    pinned without it, the app is missing from the panel and the menu."""
    data = spec_data(desktop="cinnamon", apps=["firefox", "vlc"], settings={"dock": ["vlc"]}, branding={"look": "linuxlive"})
    ctx, plan = build_context(load_spec(write_spec(workspace, data)))
    assert plan.panel_pins == ("nemo.desktop", "org.videolan.VLC.desktop:flatpak")
    # finalize pins LL_DOCK as it stands.
    assert "LL_DOCK='nemo.desktop org.videolan.VLC.desktop:flatpak'" in files(ctx)["rootfs/usr/lib/linuxlive/branding.env"]
    favourites = cinnamon_sections(plan)["org.cinnamon"]["favorite-apps"]
    assert favourites.startswith("['nemo.desktop', 'org.videolan.VLC.desktop:flatpak', 'org.mozilla.firefox.desktop:flatpak', ")


def test_templates_and_parts_only_hold_known_placeholders():
    known = tokens(Style())
    for path in (*LOOK_DIR.glob("*.css.in"), *(LOOK_DIR / "parts").glob("*.css")):
        text = path.read_text(encoding="utf-8")
        names = {m.group(1) for m in PLACEHOLDER.finditer(text)}
        assert names <= set(known), path.name
        css = render_template(text, known)
        assert "@" not in re.sub(r"@import|@media|@keyframes|@define-color|@[a-z_]+;|@2\.png", "", re.sub(r"/\*.*?\*/", "", css, flags=re.S)), path.name
        assert css.count("{") == css.count("}"), path.name
    for version in CINNAMON_VERSIONS:
        names = {m.group(1) for m in PLACEHOLDER.finditer((LOOK_DIR / f"cinnamon-{version}.css.in").read_text(encoding="utf-8"))}
        assert {"paper", "ink", "panel", "accent_bg", "r", "rs", "font", "title_font"} <= names


def test_every_choice_is_in_the_schema_and_has_what_it_needs():
    schema = json.loads((DATA_DIR / "spec.schema.json").read_text(encoding="utf-8"))["properties"]["branding"]["properties"]["style"]["properties"]
    for key, choices in {"start": STARTS, "corners": CORNERS, "layout": LAYOUT_NAMES, "menu": MENUS, "title_bar": TITLE_BARS, "mark": MARKS,
                         "font": FONTS, "title_font": FONTS, "icons": ICONS, "folders": FOLDERS}.items():  # fmt: skip
        assert schema[key]["enum"] == list(choices), key
    assert set(LAYOUTS) == set(LAYOUT_NAMES) and set(MENU_SIZES) == set(MENUS)
    values = tokens(Style())
    for name in (*(f"layout-{x}" for x in LAYOUT_NAMES), *(f"menu-{x}" for x in MENUS), *(f"mark-{x}" for x in MARKS if x != "none")):
        assert part(name, values)


# Colours people might pick: pale and bright accents, main colours from near white to near black, bars of every lightness.
PAPERS = [("#ffffff", "#000000"), ("#fdfefe", "#1c2430"), ("#f7f1e3", "#12303d"), ("#e4dcc8", "#2a1a10"), ("#e9e2ff", "#2b1152")]
HUES = ["#ffffff", "#f9e04b", "#e0661f", "#7f7f7f", "#2f7d32", "#12485a", "#000000"]


def test_any_colours_stay_readable():
    for (paper, ink), main, accent, bar, title_bar in itertools.product(PAPERS, HUES, HUES, (None, *HUES), TITLE_BARS):
        c = palette(Style(paper=paper, ink=ink, main=main, accent=accent, bar=bar, title_bar=title_bar))
        told = (paper, main, accent, bar, title_bar)
        for words, ground, least in (
            ("ink", "paper", 7), ("ink", "wash", 4.5), ("ink_2", "paper", 4.5), ("ink_3", "paper", 3), ("accent", "paper", 4.5),
            ("sel_ink", "sel", 4.5), ("on_go", "go", 4.5), ("on_main", "main", 4.5), ("on_deep", "deep", 4.5), ("on_accent", "accent_bg", 3),
            ("panel_ink", "panel", 4.5), ("panel_ink_2", "panel", 4.5), ("panel_mark", "panel", 2.2), ("panel_ink", "panel_line", 3),
            ("title_ink", "title", 4.5), ("title_ink_2", "title", 4.4), ("title_ink_3", "title", 3), ("title_ink", "title_wash", 3.4),
        ):  # fmt: skip
            assert contrast(c[words], c[ground]) >= least, (words, ground, told)


@pytest.mark.parametrize("start", STARTS)
def test_each_start_makes_a_whole_look(workspace, start):
    ctx, plan = build_context(look_spec(workspace, style={"start": start}))
    out = files(ctx)
    style = STARTS[start]
    css = out["rootfs/usr/share/themes/linuxlive/cinnamon/cinnamon-6.4.css"]
    assert FONTS[style.font].family in css and style.paper in css
    for family in (style.font, style.titles):
        assert FONTS[family].packages["ubuntu"] in out["Containerfile"]
    told = json.loads(out["rootfs/usr/share/linuxlive/look/style.json"])
    assert told["menu"] == style.menu
    menu = told["applets"]["menu@linuxlive"]
    assert menu["menu-label"] or menu["menu-icon"], "a menu button with nothing on it"
    sections = cinnamon_sections(plan)["org.cinnamon"]
    assert f"'1:0:{LAYOUTS[style.layout].side}'" in sections["panels-enabled"]
    # Both of the look's own applets are only named where finalize makes them.
    assert ("date@linuxlive" in sections["enabled-applets"]) == ("date@linuxlive" in told["applets"])


def test_a_style_changes_only_what_it_names(workspace):
    style = make_style({"start": "chart", "colors": {"main": "#5A1030"}, "layout": "side"}, "#00AA88")
    chart = STARTS["chart"]
    assert (style.main, style.accent, style.layout) == ("#5a1030", "#00aa88", "side")
    assert (style.paper, style.menu, style.titles, style.folders) == (chart.paper, chart.menu, chart.titles, chart.folders)
    # A start's second typeface goes with its first.
    assert make_style({"start": "chart", "font": "inter"}, None).titles == "inter"
    assert make_style({"start": "chart", "font": "inter", "title_font": "lato"}, None).titles == "lato"
    assert make_style(None, None) == Style()


def test_styles_that_cannot_work_are_refused(workspace):
    for style, base, says in (
        ({"colors": {"paper": "#101010"}}, "ubuntu", "too dark"),
        ({"colors": {"ink": "#a0a0a0"}}, "ubuntu", "hard to read"),
        ({"start": "printout"}, "debian", "Debian has no IBM Plex Mono"),
    ):
        with pytest.raises(SpecError) as err:
            look_spec(workspace, base=base, style=style)
        assert says in " ".join(err.value.problems)
    with pytest.raises(SpecError) as err:
        load_spec(write_spec(workspace, spec_data(desktop="cinnamon", branding={"style": {"start": "chart"}})))
    assert "branding/style" in " ".join(err.value.problems)


def test_gtk_theme_is_whole_in_every_start():
    for style in STARTS.values():
        css = gtk_css(style)
        assert not PLACEHOLDER.search(css)
        assert css.count("{") == css.count("}")
        assert "calc(" not in css, "GTK 3 has no calc()"
        # Adwaita's own blue and beige are gone, and its images come from GTK.
        for colour in ("#3584e4", "#1b6acb", "#f6f5f4", "#cdc7c2"):
            assert colour not in css.lower()
        assert 'url("assets/' not in css and "url('assets/" not in css
    assert "square corners for GTK 3" in gtk_css(Style()) and "square corners for GTK 3" not in gtk_css(STARTS["playful"])
    assert "border-radius: 16px" in shell_css(STARTS["playful"], "6.4")


def test_render_template_operations():
    colours = tokens(Style(accent="#336699"))
    out = render_template("a: @accent_bg@; b: rgba(@accent_bg|rgb@, 0.2); c: @accent_bg|lighten:10@", colours)
    assert out.startswith("a: #336699; b: rgba(51, 102, 153, 0.2); c: #")
    assert hex_rgb(out.rsplit("#", 1)[1][:6]) != (51, 102, 153)
    assert render_template("@ink|mix:#ffffff:0@ @r@px '@font@'", colours) == "#ffffff 0px 'Inter'"
    assert render_template("@accent_bg|darken:100@", colours) == "#000000"
    with pytest.raises(ValueError, match="unknown colour operation 'blur'"):
        render_template("@ink|blur:2@", colours)
    with pytest.raises(ValueError, match="'r' is not a colour"):
        render_template("@r|lighten:2@", colours)


@pytest.mark.parametrize("style", [*STARTS.values(), Style(bar="#101820"), Style(folders="solid", main="#f0e040")])
def test_icons_are_well_formed_and_drawn_at_both_sizes(style):
    drawn = icons(style)
    for path, svg in drawn.items():
        ElementTree.fromstring(svg)
        assert "{" not in svg, path
    large = {p.split("/", 1)[1] for p in drawn if p.startswith("scalable/")}
    assert large == {p.split("/", 1)[1] for p in drawn if p.startswith("small/")}


def test_each_icon_name_has_one_drawing():
    for names in ([n for _, names in APPS.values() for n in names.split()], [n for _, names in SYMBOLIC for n in names.split()]):
        assert len(names) == len(set(names))
    drawn = icons(LINE)
    # The welcome window's and menu's icons are among them.
    for name in ("line/apps/linuxlive-mark.svg", "line/apps/linuxlive-install.svg", "line/apps/linuxlive-welcome.svg",
                 "symbolic/actions/linuxlive-arrow-symbolic.svg"):  # fmt: skip
        assert name in drawn


@pytest.mark.skipif(sys.platform == "win32", reason="needs real symlinks and sh")
def test_papirus_folder_names_lead_to_the_looks_icons(tmp_path):
    """finalize's link_folder_icons, over a small copy of Papirus's links."""
    papirus, theme = tmp_path / "places", tmp_path / "theme"
    papirus.mkdir()
    for path, svg in icons(LINE).items():
        (theme / path).parent.mkdir(parents=True, exist_ok=True)
        (theme / path).write_text(svg)
    for name in ("folder-blue", "folder-blue-documents", "folder-blue-code", "folder-blue-music-open", "folder-red", "user-blue-home",
                 "user-red-home", "folder-cloudy", "certificate-server", "user-trash"):  # fmt: skip
        (papirus / f"{name}.svg").write_text("papirus")
    for name, target in {
        "folder": "folder-blue", "folder-documents": "folder-blue-documents", "folder-downloads": "folder-download",
        "folder-code": "folder-blue-code", "folder-script": "folder-code", "folder-music-open": "folder-blue-music-open",
        "inode-directory": "folder", "folder_home": "user-home", "user-home": "user-blue-home",
        "trashcan_empty": "user-trash", "folder-loop": "folder-loop2", "folder-loop2": "folder-loop",
    }.items():  # fmt: skip
        (papirus / f"{name}.svg").symlink_to(f"{target}.svg")
    finalize = (DATA_DIR / "rootfs/common/usr/libexec/linuxlive/finalize").read_text(encoding="utf-8")
    function = re.search(r"^link_folder_icons\(\) \{.*?^\}$", finalize, re.M | re.S).group(0)
    subprocess.run(["sh", "-euc", f'{function}\nlink_folder_icons "$1" "$2"', "sh", str(papirus), str(theme)], check=True, timeout=60)
    for size in ("scalable", "small"):
        links = {p.stem: p.readlink().stem for p in (theme / size / "places").iterdir() if p.is_symlink()}
        assert links == {
            "folder-downloads": "folder-download", "folder-code": "folder", "folder-script": "folder",
            "folder-music-open": "folder-music", "folder-cloudy": "folder", "inode-directory": "folder",
            "folder_home": "user-home", "trashcan_empty": "user-trash", "folder-loop": "folder", "folder-loop2": "folder",
        }  # fmt: skip


def test_dividers_have_a_colour_cinnamon_will_paint():
    """Cinnamon paints every side of a border in the top side's colour, so a
    border-left, -right or -bottom shorthand alone is invisible."""
    for path in (LOOK_DIR / "sass" / "_linuxlive.scss", *(LOOK_DIR / "parts").glob("layout-*.css"), *(LOOK_DIR / "parts").glob("menu-*.css")):
        assert not re.findall(r"border-(?:left|right|bottom):", path.read_text(encoding="utf-8")), path.name


def test_shell_css_has_no_negative_margins():
    # Cinnamon keeps margins as unsigned numbers: -8px made a popup 2^32 high.
    for path in sorted((LOOK_DIR / "parts").glob("*.css")) + sorted(LOOK_DIR.glob("cinnamon*.css.in")):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert not re.search(r"margin[a-z-]*:[^;]*-\d", line), f"{path.name}: {line}"


def test_the_menus_rules_reach_both_cinnamons():
    """6.6 renamed the parts of Cinnamon's menu; the look's rules follow."""
    for style in STARTS.values():
        old, new = shell_css(style, "6.4"), shell_css(style, "6.6")
        assert "#menu-search-entry" in old and "\n.menu-search-box" in old
        assert not re.search(r"[.#]menu-(search|categor|application)", new)
        assert new.count(".appmenu-search-box {") >= 2  # Cinnamon's own, then the look's after it
        assert ".menu-ll-home" in new


def test_short_colours_are_read_in_full():
    assert hex_rgb("#fa0") == hex_rgb("#ffaa00") == (255, 170, 0)
