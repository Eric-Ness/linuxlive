"""The linuxlive look (branding.look: linuxlive): linuxlive's own desktop, as
an opinionated layer on Cinnamon. Spike: see docs/spikes/cinnamon-desktop.md.

Everything here is data the compiler writes into the image, like the rest of
the branding, so a spec with the look is still one "Build it for me" builds:

- a Cinnamon shell theme, compiled ahead of time from Cinnamon's own Sass
  (scripts/make_cinnamon_theme.py), one per Cinnamon version the bases ship;
  the compiler fills in the colours, corners and typefaces;
- a GTK 3 theme, compiled the same way from Adwaita's Sass
  (scripts/make_gtk_theme.py): flat controls;
- an icon theme over Papirus, with folders and app icons of our own
  (look_icons.py; finalize points Papirus's other folder names at them);
- GSettings defaults: those themes, the fonts, the panel's layout and hot corner;
- a small welcome app.

What differs from distro to distro is the spec's branding.style, which
look_style.py turns into the table the templates are filled from. Where the
panel goes, which menu opens and how windows are marked are short stylesheets
in linuxlive/data/look/parts, one of each kind added after the template.

Packages come from each base's own archive: Papirus and the fonts.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from linuxlive.catalog import DATA_DIR
from linuxlive.compiler import look_icons
from linuxlive.compiler.context import BuildContext
from linuxlive.compiler.look_style import FONTS, RGB, Style, adjust_lightness, dark_bar, hex_rgb, make_style, mix, palette, rgb_hex, tokens
from linuxlive.compiler.plan import Plan

LOOK_DIR = DATA_DIR / "look"
THEME = "linuxlive"
THEME_DIR = f"/usr/share/themes/{THEME}"
# The Cinnamon versions the bases ship (Ubuntu 26.04 and Debian 13: 6.4,
# Fedora 44: 6.6), each with a shell stylesheet compiled from its own Sass.
CINNAMON_VERSIONS = ("6.4", "6.6")
MENU_PARTS = re.compile(r"([.#])menu-((?:search|categories|category|applications?)-)")
LOGO = "/usr/share/pixmaps/linuxlive-logo.png"
PAPIRUS = "papirus-icon-theme"  # every base's name for it: what the look's icons build on

STATUS = ("systray", "xapp-status", "notifications", "printers", "removable-drives", "keyboard", "network", "sound", "power")


@dataclass(frozen=True)
class Layout:
    """Where the panel goes and what is on it. Only applets every base's
    Cinnamon has, and the look's two copies of them (menu@ and date@linuxlive)."""

    side: str  # of the screen
    size: int
    apps: int  # the size of the apps' icons
    menu_icon: str  # an icon's name, a file, or nothing
    menu_icon_size: int = 20
    centred: str = ""  # "": all on the left; "apps": the apps in the middle; "all": the menu too
    name: bool = True  # the distro's name on the menu button
    app_names: bool = True
    clock: str = "%a %e %b  %H:%M"
    date: bool = False  # the date, at the other end
    corner: int = 0  # the hot corner: top left, top right, bottom left or bottom right, clear of the menu

    def applets(self) -> list[str]:
        left, centre = [], []
        (centre if self.centred == "all" else left).append("menu@linuxlive")
        (centre if self.centred else left).append("grouped-window-list@cinnamon.org")
        if self.date:
            left.append("date@linuxlive")
        right = [*(f"{name}@cinnamon.org" for name in STATUS), "calendar@cinnamon.org"]
        zones = {"left": left, "center": centre, "right": right}
        return [f"panel1:{zone}:{i}:{name}" for zone, names in zones.items() for i, name in enumerate(names)]


LAYOUTS = {
    "bottom": Layout("bottom", 40, 20, "linuxlive-mark"),
    "centred": Layout("bottom", 58, 32, LOGO, 46, centred="all", name=False, app_names=False, clock="%H:%M", date=True),
    "floating": Layout("bottom", 70, 30, LOGO, 36, centred="apps", app_names=False, clock="%H:%M"),
    "top": Layout("top", 30, 16, "", clock="%Y-%m-%d %H:%M", corner=3),
    "side": Layout("left", 60, 28, LOGO, 38, name=False, app_names=False, clock="%H:%M%n%e %b", corner=3),
}
# The menu's width, and the height of its page (a rail's is the screen's).
MENU_SIZES = {"tiles": (440, 390), "banner": (644, 330), "list": (400, 440), "rail": (340, 600)}


# Templates -------------------------------------------------------------

PLACEHOLDER = re.compile(r"@([a-z_0-9]+)((?:\|[a-z]+(?::[a-z_0-9#]+)*)*)@")
Values = dict[str, RGB | int | str]


def render_template(template: str, values: Values) -> str:
    """Fill @name|lighten:N|mix:other:N|rgb@ placeholders (the theme scripts write them)."""

    def colour(name: str) -> RGB:
        value = hex_rgb(name) if name.startswith("#") else values[name]
        if not isinstance(value, tuple):
            raise ValueError(f"{name!r} is not a colour in the look's template")
        return value

    def fill(match: re.Match) -> str:
        name, ops = match.group(1), list(filter(None, match.group(2).split("|")))
        if not ops and not isinstance(values[name], tuple):
            return str(values[name])
        rgb = colour(name)
        as_rgb = False
        for op in ops:
            kind, *args = op.split(":")
            if kind == "lighten":
                rgb = adjust_lightness(rgb, int(args[0]))
            elif kind == "darken":
                rgb = adjust_lightness(rgb, -int(args[0]))
            elif kind == "mix":
                rgb = mix(rgb, colour(args[0]), int(args[1]))
            elif kind == "rgb":
                as_rgb = True
            else:
                raise ValueError(f"unknown colour operation {kind!r} in the look's template")
        return ", ".join(str(c) for c in rgb) if as_rgb else rgb_hex(rgb)

    return PLACEHOLDER.sub(fill, template)


def part(name: str, values: Values) -> str:
    """One of the short stylesheets a style picks from (linuxlive/data/look/parts)."""
    return render_template((LOOK_DIR / "parts" / f"{name}.css").read_text(encoding="utf-8"), values)


# The spec side ------------------------------------------------------------


def uses_look(plan: Plan) -> bool:
    return plan.spec.branding.look == "linuxlive"


FAVOURITES = (
    "org.gnome.Software.desktop", "org.gnome.Terminal.desktop", "cinnamon-settings.desktop",
    "cinnamon-settings-backgrounds.desktop", "org.gnome.DiskUtility.desktop", "org.gnome.FileRoller.desktop",
)  # fmt: skip


def style_of(plan: Plan) -> Style:
    return make_style(plan.spec.branding.style, plan.spec.branding.accent_color)


def branding_values(plan: Plan) -> dict[str, str]:
    """For finalize: which look, its accent and its fonts."""
    if not uses_look(plan):
        return {}
    style = style_of(plan)
    return {
        "LL_LOOK": "linuxlive",
        "LL_LOOK_ACCENT": style.accent,
        "LL_LOOK_ON_ACCENT": rgb_hex(palette(style)["on_accent"]),
        "LL_LOOK_FONT": FONTS[style.font].family,
        "LL_LOOK_TITLE_FONT": FONTS[style.titles].family,
    }


def packages(plan: Plan) -> tuple[str, ...]:
    if not uses_look(plan):
        return ()
    style = style_of(plan)
    return tuple(dict.fromkeys((PAPIRUS, *(FONTS[f].packages[plan.base.id] for f in (style.font, style.titles)))))


def style_json(plan: Plan) -> str:
    """The style, for what runs in the image: the menu (menu.js), the welcome
    window, and finalize, which makes "applets" their settings' defaults."""
    style = style_of(plan)
    layout = LAYOUTS[style.layout]
    width, height = MENU_SIZES[style.menu]
    drawn = style.icons != "line" or dark_bar(style)  # icons with a ground of their own are drawn larger
    if style.menu in ("tiles", "banner") and drawn:
        height += 30
    applets: dict[str, dict] = {
        "menu@linuxlive": {
            # 6.4: no favourites column or places, quieter categories.
            "favbox-show": False, "show-places": False, "show-category-icons": False, "application-icon-size": 20,
            "popup-width": width, "popup-height": height,
            # 6.6: no sidebar (its apps and buttons are on our page) or avatar; the search box on top.
            "show-sidebar": False, "system-position": "sidebar", "show-avatar": False, "show-description": False, "search-position": "top",
            "menu-custom": True, "menu-label": plan.spec.name if layout.name else "", "menu-icon": layout.menu_icon, "menu-icon-size": layout.menu_icon_size,
        },
        "calendar@cinnamon.org": {"use-custom-format": True, "custom-format": layout.clock},
        # The panel lists apps by name (2: the app's name), or as icons (1).
        "grouped-window-list@cinnamon.org": {"title-display": 2 if layout.app_names else 1},
    }  # fmt: skip
    if layout.date:
        applets["date@linuxlive"] = {"use-custom-format": True, "custom-format": "%A %-e %B"}
    return json.dumps({
        "menu": style.menu,
        "greeting": style.greeting,
        "tile_icon": 40 if style.icons != "line" else 32 if drawn else 24,
        "colours": {name: rgb_hex(rgb) for name, rgb in palette(style).items()},
        "applets": applets,
    }, indent=2) + "\n"  # fmt: skip


def packages_step(plan: Plan) -> str:
    names = packages(plan)
    if not names:
        return ""
    if plan.base.apt:
        run = ("RUN set -eux; \\\n    apt-get update; \\\n    apt-get install -y " + " ".join(names)
               + "; \\\n    apt-get clean; \\\n    rm -rf /var/lib/apt/lists/*")
    else:
        run = f"RUN set -eux; \\\n    dnf -y install {' '.join(names)}; \\\n    dnf clean all"
    return f"\n# The linuxlive look: its icon theme's base and its fonts.\n{run}\n"


def _gv(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _gv_list(values: tuple[str, ...] | list[str]) -> str:
    return "[" + ", ".join(_gv(v) for v in values) + "]"


def cinnamon_sections(plan: Plan) -> dict[str, dict[str, str]]:
    """GSettings defaults the look adds to Cinnamon's override."""
    if not uses_look(plan):
        return {}
    style = style_of(plan)
    layout = LAYOUTS[style.layout]
    family, titles = FONTS[style.font].family, FONTS[style.titles]
    corners = ["scale:false:0", "scale:false:0", "scale:false:0", "desktop:false:0"]
    corners[layout.corner] = "scale:true:0"
    # The menu's front page shows Cinnamon's favourites: the dock's, the rest
    # of the spec's apps, then the desktop's own (those it doesn't have are skipped).
    favourites = dict.fromkeys((*plan.dock, "nemo.desktop", *(f"{a.flatpak}.desktop" for a in plan.apps), *FAVOURITES))
    interface = {
        "gtk-theme": _gv(THEME),
        "icon-theme": _gv(THEME),
        "cursor-theme": _gv("Adwaita"),
        "font-name": _gv(f"{family} 10"),
    }
    return {
        "org.cinnamon.theme": {"name": _gv(THEME)},
        "org.cinnamon.desktop.interface": interface,
        "org.gnome.desktop.interface": {**interface, "color-scheme": _gv("prefer-light")},
        "org.x.apps.portal": {"color-scheme": _gv("prefer-light")},
        "org.cinnamon.desktop.wm.preferences": {
            "titlebar-font": _gv(f"{titles.family} {titles.weight} 10"),
            "button-layout": _gv(":minimize,maximize,close"),
        },
        # Grey, not coloured, edges on text: pale text on paper showed the fringes.
        "org.cinnamon.settings-daemon.plugins.xsettings": {"antialiasing": _gv("grayscale"), "hinting": _gv("slight")},
        # Files: one header, no menu bar until Alt is pressed, no bar at the bottom.
        "org.nemo.window-state": {"start-with-menu-bar": "false", "start-with-status-bar": "false", "sidebar-width": "190"},
        # Nemo's own defaults, said because Fedora puts all three on the desktop.
        "org.nemo.desktop": {"computer-icon-visible": "false", "home-icon-visible": "false", "trash-icon-visible": "false"},
        # The lock screen's clock: thin, and pale on the wallpaper it dims. Its own
        # markup is bold; markup in the format is the way round that.
        "org.cinnamon.desktop.screensaver": {
            "use-custom-format": "true",
            "time-format": _gv('<span foreground="#fdfefe" weight="300">%H:%M</span>'),
            "date-format": _gv('<span foreground="#c9d2d7" weight="400">%A %-e %B</span>'),
            "font-time": _gv(f"{titles.family} 80"),
            "font-date": _gv(f"{family} 18"),
            "font-message": _gv(f"{family} 13"),
            "floating-widgets": "false",
        },
        # Nemo's desktop font is a localized key, which GSettings won't take per desktop: left alone.
        # Panel layout, and a hot corner away from the menu (all windows side by side).
        "org.cinnamon": {
            "panels-enabled": _gv_list([f"1:0:{layout.side}"]),
            "panels-height": _gv_list([f"1:{layout.size}"]),
            "panel-zone-icon-sizes": _gv(f'[{{"panelId": 1, "left": {layout.apps}, "center": {layout.apps}, "right": 16}}]'),
            "panel-zone-symbolic-icon-sizes": _gv('[{"panelId": 1, "left": 16, "center": 16, "right": 16}]'),
            "enabled-applets": _gv_list(layout.applets()),
            "favorite-apps": _gv_list(plan.launchers(tuple(favourites))),
            "hotcorner-layout": _gv_list(corners),
        },
    }


def shell_css(style: Style, version: str) -> str:
    """Cinnamon's stylesheet for one of its versions, then the style's bar and menu."""
    values = tokens(style)
    template = (LOOK_DIR / f"cinnamon-{version}.css.in").read_text(encoding="utf-8")
    css = "\n".join((render_template(template, values), part(f"layout-{style.layout}", values), part(f"menu-{style.menu}", values)))
    # The look's rules name the menu's parts as 6.4 does; 6.6 put "app" in front.
    return css if version == "6.4" else MENU_PARTS.sub(r"\1appmenu-\2", css)


def gtk_css(style: Style) -> str:
    """GTK 3: Adwaita compiled with the look's flat drawing (scripts/
    make_gtk_theme.py), in this style, then how it marks windows."""
    values = tokens(style)
    css = [render_template((LOOK_DIR / "gtk-3.24.css.in").read_text(encoding="utf-8"), values)]
    if style.corners == "square":
        css.append((LOOK_DIR / "gtk-square.css").read_text(encoding="utf-8"))
    if style.mark != "none":
        css.append(part(f"mark-{style.mark}", values))
    return "\n".join(css)


def index_theme(plan: Plan) -> str:
    return f"""[Desktop Entry]
Type=X-GNOME-Metatheme
Name={THEME}
Comment=The linuxlive look for {plan.spec.name}, in its own colours
Encoding=UTF-8

[X-GNOME-Metatheme]
GtkTheme={THEME}
IconTheme={THEME}
CursorTheme=Adwaita
"""


def welcome_launcher(plan: Plan) -> str:
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name=Welcome to {plan.spec.name}",
        "Comment=First steps: apps, the look, settings",
        "Exec=/usr/libexec/linuxlive/welcome",
        "Icon=linuxlive-welcome",
        "Terminal=false",
        "Categories=System;",
        "Keywords=welcome;start;tour;",
    ]) + "\n"


def welcome_autostart(plan: Plan) -> str:
    """Opens it at every login; the app itself stays away once its box is unticked."""
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name=Welcome to {plan.spec.name}",
        "Exec=/usr/libexec/linuxlive/welcome --login",
        "Icon=linuxlive-welcome",
        "OnlyShowIn=X-Cinnamon;",
    ]) + "\n"


def add_look(ctx: BuildContext, plan: Plan) -> None:
    if not uses_look(plan):
        return
    if plan.desktop.id != "cinnamon":
        # The spec check refuses this; here for anyone building a Plan by hand.
        raise ValueError("the linuxlive look is for Cinnamon")
    from linuxlive.compiler.common import add_static_tree

    style = style_of(plan)
    ctx.add_text(f"rootfs{THEME_DIR}/index.theme", index_theme(plan))
    for version in CINNAMON_VERSIONS:
        # finalize keeps the one for the image's Cinnamon as cinnamon.css.
        ctx.add_text(f"rootfs{THEME_DIR}/cinnamon/cinnamon-{version}.css", shell_css(style, version))
    ctx.add_text(f"rootfs{THEME_DIR}/gtk-3.0/gtk.css", gtk_css(style))
    ctx.add_text(f"rootfs{look_icons.ICONS_DIR}/index.theme", look_icons.index_theme())
    for path, svg in look_icons.icons(style).items():
        ctx.add_text(f"rootfs{look_icons.ICONS_DIR}/{path}", svg)
    ctx.add_text("rootfs/usr/share/linuxlive/look/style.json", style_json(plan))
    ctx.add_text("rootfs/usr/share/linuxlive/look/welcome.css", part("welcome", tokens(style)))
    ctx.add_text("rootfs/etc/skel/.config/gtk-3.0/gtk.css", part("desktop-icons", tokens(style)))
    ctx.add_text("rootfs/usr/share/applications/linuxlive-welcome.desktop", welcome_launcher(plan))
    ctx.add_text("rootfs/etc/xdg/autostart/linuxlive-welcome.desktop", welcome_autostart(plan))
    add_static_tree(ctx, "look-linuxlive")
