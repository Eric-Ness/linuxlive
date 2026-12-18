"""The linuxlive look (branding.look: linuxlive): linuxlive's own desktop, as
an opinionated layer on Cinnamon. Spike: see docs/spikes/cinnamon-desktop.md.

Everything here is data the compiler writes into the image, like the rest of
the branding, so a spec with the look is still one "Build it for me" builds:

- a Cinnamon shell theme, compiled ahead of time from Cinnamon's own Sass with
  a light palette (scripts/make_cinnamon_theme.py), one per Cinnamon version
  the bases ship; the compiler fills in the spec's accent colour;
- a GTK 3 theme: Adwaita (built into GTK) with the accent in its selections,
  buttons, switches and focus rings, and flatter, lighter title bars;
- an icon theme over Papirus, its folders in the Papirus colour nearest the
  accent (made in finalize, which can see Papirus's files);
- GSettings defaults: those themes, Inter, the panel layout and hot corner;
- a small welcome app.

Packages come from each base's own archive: Papirus and Inter.
"""

from __future__ import annotations

import colorsys
import re

from linuxlive.catalog import DATA_DIR
from linuxlive.compiler.context import BuildContext
from linuxlive.compiler.plan import Plan

LOOK_DIR = DATA_DIR / "look"
THEME = "linuxlive"
THEME_DIR = f"/usr/share/themes/{THEME}"
# Without an accent in the spec, the look's own.
DEFAULT_ACCENT = "#c4673f"  # a warm terracotta on the cool neutrals
# The Cinnamon versions the bases ship (Ubuntu 26.04 and Debian 13: 6.4,
# Fedora 44: 6.6), each with a shell stylesheet compiled from its own Sass.
CINNAMON_VERSIONS = ("6.4", "6.6")
FONT = "Inter"

# Archive packages, per base: the icon theme the look's icons build on, and its font.
PACKAGES = {
    "ubuntu": ("papirus-icon-theme", "fonts-inter"),
    "debian": ("papirus-icon-theme", "fonts-inter"),
    "fedora": ("papirus-icon-theme", "rsms-inter-fonts"),
}

# Papirus's folder colours (papirus-folders' names) and roughly how each looks.
PAPIRUS_FOLDERS = {
    "blue": "#5294e2",
    "red": "#e25252",
    "green": "#87b158",
    "orange": "#ee923a",
    "yellow": "#f9bd30",
    "teal": "#16a085",
    "cyan": "#00bcd4",
    "violet": "#7e57c2",
    "magenta": "#ca71df",
    "pink": "#f06292",
    "brown": "#ae8e6c",
    "grey": "#8e8e8e",
    "indigo": "#5c6bc0",
    "deeporange": "#eb6637",
    "bluegrey": "#607d8b",
    "carmine": "#a30002",
    "darkcyan": "#45abb7",
}

# The panel: the menu, then running and pinned apps by name, on the left; the
# status applets and clock on the right. Only applets every base's Cinnamon has.
PANEL_APPLETS = (
    "panel1:left:0:menu@cinnamon.org",
    "panel1:left:1:grouped-window-list@cinnamon.org",
    "panel1:right:0:systray@cinnamon.org",
    "panel1:right:1:xapp-status@cinnamon.org",
    "panel1:right:2:notifications@cinnamon.org",
    "panel1:right:3:printers@cinnamon.org",
    "panel1:right:4:removable-drives@cinnamon.org",
    "panel1:right:5:keyboard@cinnamon.org",
    "panel1:right:6:network@cinnamon.org",
    "panel1:right:7:sound@cinnamon.org",
    "panel1:right:8:power@cinnamon.org",
    "panel1:right:9:calendar@cinnamon.org",
)


# Colours ---------------------------------------------------------------


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def adjust_lightness(rgb: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    """Sass's lighten (amount > 0) and darken (< 0): HSL lightness, in points."""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    l = max(0.0, min(1.0, l + amount / 100))
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, l, s))  # type: ignore[return-value]


def luminance(rgb: tuple[int, int, int]) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


WHITE = (255, 255, 255)
INK = (28, 36, 48)  # the look's text colour, #1c2430


def palette(accent: str) -> dict[str, tuple[int, int, int]]:
    """The accent's roles: as a fill, as text on the light background, and the
    text drawn on an accent fill (white where it reads, else the ink)."""
    fill = hex_rgb(accent)
    text = fill
    # Darken until it reads as text on white (WCAG AA for body text).
    for _ in range(60):
        if contrast(text, WHITE) >= 4.5:
            break
        text = adjust_lightness(text, -2)
    on_fill = WHITE if contrast(WHITE, fill) >= 3.0 else INK
    return {"accent_bg": fill, "accent": text, "on_accent": on_fill}


PLACEHOLDER = re.compile(r"@([a-z_]+)((?:\|[a-z]+(?::-?\d+)?)*)@")


def render_template(template: str, colours: dict[str, tuple[int, int, int]]) -> str:
    """Fill @name|lighten:N|rgb@ placeholders (scripts/make_cinnamon_theme.py writes them)."""

    def fill(match: re.Match) -> str:
        rgb = colours[match.group(1)]
        as_rgb = False
        for op in filter(None, match.group(2).split("|")):
            name, _, arg = op.partition(":")
            if name == "lighten":
                rgb = adjust_lightness(rgb, int(arg))
            elif name == "darken":
                rgb = adjust_lightness(rgb, -int(arg))
            elif name == "rgb":
                as_rgb = True
            else:
                raise ValueError(f"unknown colour operation {name!r} in the look's template")
        return ", ".join(str(c) for c in rgb) if as_rgb else rgb_hex(rgb)

    return PLACEHOLDER.sub(fill, template)


def nearest_folder_colour(accent: str) -> str:
    rgb = hex_rgb(accent)
    h, _l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))

    def distance(item: tuple[str, str]) -> float:
        other = hex_rgb(item[1])
        oh, _ol, os_ = colorsys.rgb_to_hls(*(c / 255 for c in other))
        hue = min(abs(h - oh), 1 - abs(h - oh))
        # Hue matters most; a grey accent should land on grey.
        return hue * 4 + abs(s - os_) + sum((a - b) ** 2 for a, b in zip(rgb, other)) ** 0.5 / 441

    return min(PAPIRUS_FOLDERS.items(), key=distance)[0]


# The spec side ------------------------------------------------------------


def uses_look(plan: Plan) -> bool:
    return plan.spec.branding.look == "linuxlive"


def accent(plan: Plan) -> str:
    return plan.spec.branding.accent_color or DEFAULT_ACCENT


def branding_values(plan: Plan) -> dict[str, str]:
    """For finalize: which look, and the folder colour it builds the icons from."""
    if not uses_look(plan):
        return {}
    return {
        "LL_LOOK": "linuxlive",
        "LL_LOOK_ACCENT": accent(plan),
        "LL_LOOK_FOLDERS": nearest_folder_colour(accent(plan)),
        "LL_LOOK_ON_ACCENT": rgb_hex(palette(accent(plan))["on_accent"]),
    }


def packages(plan: Plan) -> tuple[str, ...]:
    return PACKAGES[plan.base.id] if uses_look(plan) else ()


def packages_step(plan: Plan) -> str:
    names = packages(plan)
    if not names:
        return ""
    if plan.base.apt:
        run = ("RUN set -eux; \\\n    apt-get update; \\\n    apt-get install -y " + " ".join(names)
               + "; \\\n    apt-get clean; \\\n    rm -rf /var/lib/apt/lists/*")
    else:
        run = f"RUN set -eux; \\\n    dnf -y install {' '.join(names)}; \\\n    dnf clean all"
    return f"\n# The linuxlive look: its icon theme's base and its font.\n{run}\n"


def _gv(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _gv_list(values: tuple[str, ...] | list[str]) -> str:
    return "[" + ", ".join(_gv(v) for v in values) + "]"


def cinnamon_sections(plan: Plan) -> dict[str, dict[str, str]]:
    """GSettings defaults the look adds to Cinnamon's override."""
    if not uses_look(plan):
        return {}
    font = f"{FONT} 10"
    interface = {
        "gtk-theme": _gv(THEME),
        "icon-theme": _gv(THEME),
        "cursor-theme": _gv("Adwaita"),
        "font-name": _gv(font),
    }
    return {
        "org.cinnamon.theme": {"name": _gv(THEME)},
        "org.cinnamon.desktop.interface": interface,
        "org.gnome.desktop.interface": {**interface, "color-scheme": _gv("prefer-light")},
        "org.x.apps.portal": {"color-scheme": _gv("prefer-light")},
        "org.cinnamon.desktop.wm.preferences": {
            "titlebar-font": _gv(f"{FONT} Bold 10"),
            "button-layout": _gv(":minimize,maximize,close"),
        },
        # Nemo's desktop font is a localized key, which GSettings won't take per desktop: left alone.
        # Panel layout and the top-left hot corner (all windows side by side).
        "org.cinnamon": {
            "panels-enabled": _gv_list(["1:0:bottom"]),
            "panels-height": _gv_list(["1:30"]),
            "enabled-applets": _gv_list(PANEL_APPLETS),
            "hotcorner-layout": _gv_list(["scale:true:0", "scale:false:0", "scale:false:0", "desktop:false:0"]),
        },
    }


def gtk_css(colours: dict[str, tuple[int, int, int]]) -> str:
    """GTK 3: Adwaita, with the accent where Adwaita has its blue, and quieter title bars."""
    acc = rgb_hex(colours["accent_bg"])
    acc_text = rgb_hex(colours["accent"])
    on = rgb_hex(colours["on_accent"])
    hover = rgb_hex(adjust_lightness(colours["accent_bg"], 5))
    press = rgb_hex(adjust_lightness(colours["accent_bg"], -6))
    border = rgb_hex(adjust_lightness(colours["accent_bg"], -10))
    r, g, b = colours["accent_bg"]
    tint = f"rgba({r}, {g}, {b}, 0.16)"
    return f"""/* linuxlive look for GTK 3: Adwaita, in this distro's accent ({acc}).
 * Generated by linuxlive from the spec; do not edit by hand. */
@import url("resource:///org/gtk/libgtk/theme/Adwaita/gtk-contained.css");

@define-color accent_color {acc_text};
@define-color accent_bg_color {acc};
@define-color accent_fg_color {on};
@define-color theme_selected_bg_color {acc};
@define-color theme_selected_fg_color {on};
@define-color theme_unfocused_selected_bg_color {acc};
@define-color theme_unfocused_selected_fg_color {on};

/* Selections */
*:selected, selection, *:selected:focus,
treeview.view:selected, treeview.view:selected:focus,
iconview:selected, flowbox flowboxchild:selected,
calendar:selected, entry selection, textview text selection, label selection,
spinbutton:not(.vertical) selection {{
  background-color: {acc};
  color: {on};
}}
list row:selected, row:selected, placessidebar row:selected, stacksidebar row:selected,
.sidebar row:selected, .view:selected {{
  background-color: {acc};
  color: {on};
}}
row:selected label, row:selected image {{ color: {on}; }}

/* Buttons that do the main thing */
button.suggested-action, button.default.suggested-action,
.suggested-action button {{
  background-image: none;
  background-color: {acc};
  border-color: {border};
  color: {on};
  text-shadow: none;
  -gtk-icon-shadow: none;
  box-shadow: none;
}}
button.suggested-action:hover {{ background-image: none; background-color: {hover}; border-color: {border}; }}
button.suggested-action:active, button.suggested-action:checked {{ background-image: none; background-color: {press}; border-color: {border}; }}
button.suggested-action label {{ color: {on}; }}
button:checked:not(.suggested-action):not(.destructive-action) {{
  background-image: none;
  background-color: {tint};
  border-color: {border};
}}

/* Switches, checks, radios */
switch:checked {{ background-image: none; background-color: {acc}; border-color: {border}; }}
check:checked, check:indeterminate, radio:checked, radio:indeterminate,
treeview.view check:checked, treeview.view radio:checked {{
  background-image: none;
  background-color: {acc};
  border-color: {border};
  color: {on};
}}

/* Progress and levels */
progressbar progress, scale highlight, scale trough highlight,
levelbar block.filled:not(.low):not(.high):not(.full) {{
  background-image: none;
  background-color: {acc};
  border-color: {acc};
}}
scale slider:hover, scale slider:active {{ border-color: {border}; }}

/* Focus and links */
entry:focus, spinbutton:focus:not(.vertical), textview:focus {{
  border-color: {acc};
  box-shadow: inset 0 0 0 1px {acc};
}}
*:link, button:link, link, *:link label {{ color: {acc_text}; }}
notebook > header > tabs > tab:checked {{ box-shadow: inset 0 -3px {acc}; }}
notebook > header.bottom > tabs > tab:checked {{ box-shadow: inset 0 3px {acc}; }}
menuitem:hover, menu menuitem:hover, .menu menuitem:hover, modelbutton.flat:hover, .menuitem.button.flat:hover {{
  background-color: {tint};
  color: inherit;
}}

/* Title bars. The focused window is marked twice in the accent: a solid tab
 * at the left edge and a 2px rule across the top. Unfocused ones go plain.
 * Cinnamon's window manager draws its own frames from these rules too. */
headerbar, .titlebar:not(headerbar) {{
  background-image: none;
  background-color: #eef1f3;
  border-color: #d3dbdf;
  box-shadow: inset 6px 0 {acc}, inset 0 2px {acc};
}}
headerbar:backdrop, .titlebar:backdrop:not(headerbar) {{
  background-image: none;
  background-color: #f3f5f6;
  box-shadow: none;
}}
headerbar {{ min-height: 34px; padding: 0 8px 0 14px; }}

/* Window buttons: small square boxes; close is filled in the accent. Their
 * glyphs show on hover. */
headerbar button.titlebutton, .titlebar button.titlebutton {{
  min-height: 12px; min-width: 12px; padding: 0; margin: 0 3px;
  border: 1px solid #9aa9b3; border-radius: 0;
  background-image: none; background-color: transparent; box-shadow: none;
}}
headerbar button.titlebutton image, .titlebar button.titlebutton image {{ opacity: 0; }}
headerbar button.titlebutton:hover image, .titlebar button.titlebutton:hover image {{ opacity: 1; }}
headerbar button.titlebutton:hover, .titlebar button.titlebutton:hover {{
  border-color: #5a6570; background-color: {tint};
}}
headerbar button.titlebutton.close, .titlebar button.titlebutton.close {{
  background-color: {acc}; border-color: {acc}; color: {on};
}}
headerbar button.titlebutton.close:hover, .titlebar button.titlebutton.close:hover {{
  background-color: {press}; border-color: {press};
}}
headerbar:backdrop button.titlebutton.close, .titlebar:backdrop button.titlebutton.close {{
  background-color: transparent; border-color: #b8c3c9;
}}
headerbar:backdrop button.titlebutton, .titlebar:backdrop button.titlebutton {{ border-color: #b8c3c9; }}

/* Square corners throughout, as in the shell. Radios stay round, or they
 * would read as checkboxes. */
*, window, window.csd, decoration, .titlebar, headerbar, popover, popover.background,
menu, .menu, .context-menu, tooltip, tooltip.background {{ border-radius: 0; }}
radio, radio:checked, radio:indeterminate {{ border-radius: 100%; }}
"""


def index_theme(plan: Plan) -> str:
    return f"""[Desktop Entry]
Type=X-GNOME-Metatheme
Name={THEME}
Comment=The linuxlive look for {plan.spec.name}: light, in its accent colour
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
        "Icon=linuxlive-logo",
        "Terminal=false",
        "Categories=System;",
        "Keywords=welcome;start;tour;",
    ]) + "\n"


def add_look(ctx: BuildContext, plan: Plan) -> None:
    if not uses_look(plan):
        return
    if plan.desktop.id != "cinnamon":
        # The spec check refuses this; here for anyone building a Plan by hand.
        raise ValueError("the linuxlive look is for Cinnamon")
    from linuxlive.compiler.common import add_static_tree

    colours = palette(accent(plan))
    ctx.add_text(f"rootfs{THEME_DIR}/index.theme", index_theme(plan))
    for version in CINNAMON_VERSIONS:
        template = (LOOK_DIR / f"cinnamon-{version}.css.in").read_text(encoding="utf-8")
        # finalize keeps the one for the image's Cinnamon as cinnamon.css.
        ctx.add_text(f"rootfs{THEME_DIR}/cinnamon/cinnamon-{version}.css", render_template(template, colours))
    ctx.add_text(f"rootfs{THEME_DIR}/gtk-3.0/gtk.css", gtk_css(colours))
    ctx.add_text("rootfs/usr/share/applications/linuxlive-welcome.desktop", welcome_launcher(plan))
    add_static_tree(ctx, "look-linuxlive")
