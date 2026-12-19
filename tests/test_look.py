"""The linuxlive look (branding.look: linuxlive), the Cinnamon desktop spike."""

from __future__ import annotations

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
    LOOK_DIR,
    PLACEHOLDER,
    WHITE,
    cinnamon_sections,
    contrast,
    gtk_css,
    hex_rgb,
    palette,
    render_template,
)
from linuxlive.compiler.look_glyphs import APPS, SYMBOLIC
from linuxlive.compiler.look_icons import icons
from linuxlive.spec import SpecError, load_spec
from tests.conftest import spec_data, write_spec

OVERRIDE = "rootfs/usr/share/glib-2.0/schemas/zz_linuxlive.gschema.override"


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


def test_templates_only_hold_known_placeholders():
    for version in CINNAMON_VERSIONS:
        template = (LOOK_DIR / f"cinnamon-{version}.css.in").read_text(encoding="utf-8")
        names = {m.group(1) for m in PLACEHOLDER.finditer(template)}
        assert names <= {"accent_bg", "accent", "on_accent"}
        assert names, "no accent in the template"


@pytest.mark.parametrize("accent", ["#e0661f", "#f9e04b", "#0f766e", "#7f7f7f", "#ffffff", "#000000"])
def test_accent_text_reads_on_white_and_on_accent_reads_on_the_fill(accent):
    colours = palette(accent)
    assert contrast(colours["accent"], WHITE) >= 4.5
    assert contrast(colours["on_accent"], colours["accent_bg"]) >= 3.0 or accent in ("#7f7f7f",)


def test_gtk_theme_is_whole_and_in_the_accent():
    template = (LOOK_DIR / "gtk-3.24.css.in").read_text(encoding="utf-8")
    assert {m.group(1) for m in PLACEHOLDER.finditer(template)} <= {"accent_bg", "accent", "on_accent"}
    css = gtk_css(palette("#c2185b"))
    assert not PLACEHOLDER.search(css)
    assert css.count("{") == css.count("}")
    # Adwaita's own blue and beige are gone, and its images come from GTK.
    for colour in ("#3584e4", "#1b6acb", "#f6f5f4", "#cdc7c2"):
        assert colour not in css.lower()
    assert 'url("assets/' not in css and "url('assets/" not in css


def test_render_template_operations():
    colours = palette("#336699")
    out = render_template("a: @accent_bg@; b: rgba(@accent_bg|rgb@, 0.2); c: @accent_bg|lighten:10@", colours)
    assert out.startswith("a: #336699; b: rgba(51, 102, 153, 0.2); c: #")
    assert hex_rgb(out.rsplit("#", 1)[1][:6]) != (51, 102, 153)


def test_icons_are_well_formed_and_drawn_at_both_sizes():
    drawn = icons("#e0661f")
    for path, svg in drawn.items():
        ElementTree.fromstring(svg)
        assert "{" not in svg, path
    large = {p.split("/", 1)[1] for p in drawn if p.startswith("scalable/")}
    assert large == {p.split("/", 1)[1] for p in drawn if p.startswith("small/")}


def test_each_icon_name_has_one_drawing():
    for names in ([n for _, names in APPS.values() for n in names.split()], [n for _, names in SYMBOLIC for n in names.split()]):
        assert len(names) == len(set(names))
    drawn = icons("#c4552b")
    # The welcome window's and menu's icons are among them.
    for name in ("line/apps/linuxlive-mark.svg", "line/apps/linuxlive-install.svg", "line/apps/linuxlive-welcome.svg",
                 "symbolic/actions/linuxlive-arrow-symbolic.svg"):  # fmt: skip
        assert name in drawn


@pytest.mark.skipif(sys.platform == "win32", reason="needs real symlinks and sh")
def test_papirus_folder_names_lead_to_the_looks_icons(tmp_path):
    """finalize's link_folder_icons, over a small copy of Papirus's links."""
    papirus, theme = tmp_path / "places", tmp_path / "theme"
    papirus.mkdir()
    for path, svg in icons("#e0661f").items():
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
    sass = (LOOK_DIR / "sass" / "_linuxlive.scss").read_text(encoding="utf-8")
    assert not re.findall(r"border-(?:left|right|bottom):", sass)
