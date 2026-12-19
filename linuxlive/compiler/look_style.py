"""The linuxlive look's choices (branding.style), and everything worked out from them.

A style is a starting point (STARTS) with any of its choices changed: four
colours and a bar colour, how round things are, where the bar goes, which menu
opens, the fonts, and how icons and folders are drawn. Any choice goes with
any other. The shades in between (a hover, a hairline, quiet text) are mixed
from the paper and the ink, then pushed until they read, so a spec names five
colours at most and can't make a desktop nobody can use.

The result is a table of tokens: what the placeholders in the look's templates
(linuxlive/data/look/*.css.in and parts/) stand for.
"""

from __future__ import annotations

import colorsys
from dataclasses import dataclass, fields, replace

RGB = tuple[int, int, int]


def hex_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_hex(rgb: RGB) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def adjust_lightness(rgb: RGB, amount: float) -> RGB:
    """Sass's lighten (amount > 0) and darken (< 0): HSL lightness, in points."""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    l = max(0.0, min(1.0, l + amount / 100))
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, l, s))  # type: ignore[return-value]


def mix(a: RGB, b: RGB, percent: float) -> RGB:
    """Sass's mix: percent of a, the rest b."""
    return tuple(round(x * percent / 100 + y * (100 - percent) / 100) for x, y in zip(a, b))  # type: ignore[return-value]


def luminance(rgb: RGB) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: RGB, b: RGB) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


WHITE: RGB = (255, 255, 255)
BLACK: RGB = (0, 0, 0)

# The choices ------------------------------------------------------------

CORNERS = {"square": (0, 0), "soft": (4, 3), "round": (8, 6), "very-round": (16, 10)}  # large things, small things
LAYOUTS = ("bottom", "centred", "floating", "top", "side")
MENUS = ("tiles", "banner", "list", "rail")
TITLE_BARS = ("paper", "main")
MARKS = ("tab", "rule", "line", "none")
ICONS = ("line", "round", "tile")
FOLDERS = ("sheet", "chart", "solid", "numbered", "tint")


@dataclass(frozen=True)
class Font:
    family: str
    weight: str  # for titles, as Pango names it
    css_weight: int
    packages: dict[str, str]  # per base; a base left out doesn't have it


FONTS = {
    "inter": Font("Inter", "Semi-Bold", 600, {"ubuntu": "fonts-inter", "debian": "fonts-inter", "fedora": "rsms-inter-fonts"}),
    "lato": Font("Lato", "Bold", 700, {"ubuntu": "fonts-lato", "debian": "fonts-lato", "fedora": "lato-fonts"}),
    "comfortaa": Font("Comfortaa", "Bold", 700, {"ubuntu": "fonts-comfortaa", "debian": "fonts-comfortaa", "fedora": "aajohan-comfortaa-fonts"}),
    # Debian 13 has IBM Plex only in contrib, which linuxlive's images don't use.
    "plex-sans": Font("IBM Plex Sans", "Semi-Bold", 600, {"ubuntu": "fonts-ibm-plex", "fedora": "ibm-plex-sans-fonts"}),
    "plex-serif": Font("IBM Plex Serif", "Medium", 500, {"ubuntu": "fonts-ibm-plex", "fedora": "ibm-plex-serif-fonts"}),
    "plex-mono": Font("IBM Plex Mono", "Semi-Bold", 600, {"ubuntu": "fonts-ibm-plex", "fedora": "ibm-plex-mono-fonts"}),
    "jetbrains-mono": Font("JetBrains Mono", "Bold", 700,
                           {"ubuntu": "fonts-jetbrains-mono", "debian": "fonts-jetbrains-mono", "fedora": "jetbrains-mono-fonts"}),
}  # fmt: skip


@dataclass(frozen=True)
class Style:
    """Every choice, made. Colours are #rrggbb."""

    paper: str = "#fdfefe"  # windows and menus
    ink: str = "#1c2430"  # words and lines
    main: str = "#1c2430"  # filled things: coloured title bars, selections, folders
    accent: str = "#c4673f"  # marks: where you are, what is on
    bar: str | None = None  # the panel; the paper when None
    corners: str = "square"
    layout: str = "bottom"
    menu: str = "tiles"
    title_bar: str = "paper"
    mark: str = "tab"  # what marks the window in use
    font: str = "inter"
    title_font: str | None = None  # the font when None
    icons: str = "line"
    folders: str = "sheet"
    greeting: str = "Where to today?"  # under the name, in the banner menu

    @property
    def titles(self) -> str:
        return self.title_font or self.font


# Starting points: whole looks to change from, each with colours of its own.
STARTS = {
    # Square sheets of paper, one mark of colour. The look's first, and its default.
    "sheet": Style(),
    # An atlas: coloured title bars ruled in brass, medallions, a banner menu.
    "chart": Style(paper="#f7f1e3", ink="#12303d", main="#12485a", accent="#b9822f", bar="#0c2b3a", corners="soft", layout="centred",
                   menu="banner", title_bar="main", mark="rule", font="lato", title_font="plex-serif", icons="round", folders="chart"),
    # Round and bright, the bar in three floating pieces.
    "playful": Style(paper="#fffdf6", ink="#24331f", main="#2f7d32", accent="#d9452b", corners="very-round", layout="floating",
                     menu="tiles", title_bar="main", mark="none", font="lato", title_font="comfortaa", icons="tile", folders="solid"),
    # A typewritten log: one typeface, thin lines, numbered lists.
    "printout": Style(paper="#f8fbfd", ink="#1d3442", main="#3b7ea1", accent="#c0432c", corners="square", layout="top",
                      menu="list", title_bar="paper", mark="line", font="plex-mono", icons="line", folders="numbered"),
    # A workbench: a dark bar down the side and a menu as tall as the screen.
    "console": Style(paper="#fbfcfe", ink="#13263b", main="#2f6ea6", accent="#ff7043", bar="#0d2740", corners="round", layout="side",
                     menu="rail", title_bar="paper", mark="none", font="plex-sans", icons="line", folders="tint"),
}  # fmt: skip


def make_style(raw: dict | None, accent: str | None) -> Style:
    """The spec's branding.style (as the schema allows it) and accent_color."""
    raw = dict(raw or {})
    style = STARTS[raw.pop("start", "sheet")]
    changes = {k: v.lower() for k, v in (raw.pop("colors", None) or {}).items()}
    changes |= {k: v for k, v in raw.items() if k in {f.name for f in fields(Style)}}
    # A start's second typeface was chosen for its first.
    if "font" in raw and "title_font" not in raw:
        changes["title_font"] = None
    if accent:
        changes["accent"] = accent.lower()
    return replace(style, **changes)


def style_problems(style: Style, base: str) -> list[str]:
    """What a spec can get wrong that its schema can't see."""
    problems = []
    paper, ink = hex_rgb(style.paper), hex_rgb(style.ink)
    if luminance(paper) < 0.6:
        problems.append(f"branding/style/colors/paper: {style.paper} is too dark; windows are light in this look (the bar may be dark)")
    elif contrast(paper, ink) < 7:
        problems.append(f"branding/style/colors/ink: {style.ink} is hard to read on {style.paper}; use a darker ink")
    for key in dict.fromkeys((style.font, style.titles)):
        if base not in FONTS[key].packages:
            have = ", ".join(k for k, f in FONTS.items() if base in f.packages)
            problems.append(f"branding/style/font: {base.capitalize()} has no {FONTS[key].family} in its archive; it has {have}")
    return problems


# The tokens -------------------------------------------------------------


def until(colour: RGB, ground: RGB, least: float, towards: RGB) -> RGB:
    """The colour, moved towards another until it stands out from the ground."""
    for _ in range(50):
        if contrast(colour, ground) >= least:
            return colour
        colour = mix(towards, colour, 8)
    return towards


def on(fill: RGB, *wanted: RGB) -> RGB:
    """What to write on a fill: the first of these that reads, or black or white."""
    for colour in wanted:
        if contrast(colour, fill) >= 4.5:
            return colour
    return max((WHITE, BLACK), key=lambda c: contrast(c, fill))


def ramp(ground: RGB, words: RGB) -> dict[str, RGB]:
    """The shades between a ground and the words on it, each faint enough or plain enough."""
    return {
        "2": mix(words, ground, 4),  # a second sheet: sidebars, footers
        "wash": mix(words, ground, 9),  # hover
        "line": mix(words, ground, 12),
        "line_2": mix(words, ground, 22),  # round a control
        "ink_2": until(mix(words, ground, 75), ground, 5.0, words),
        "ink_3": until(mix(words, ground, 51), ground, 3.0, words),
    }


def palette(style: Style) -> dict[str, RGB]:
    paper, ink, main, accent = (hex_rgb(c) for c in (style.paper, style.ink, style.main, style.accent))
    bar = hex_rgb(style.bar or style.paper)
    page = ramp(paper, ink)
    bar_ink = on(bar, ink, paper)
    panel = ramp(bar, bar_ink)
    filled = style.title_bar == "main"
    title = main if filled else paper
    title_ink = on(main, paper, ink) if filled else ink
    titles = ramp(title, title_ink)
    deep = mix(BLACK, main, 35)
    return {
        "paper": paper, "paper_2": page["2"], "wash": page["wash"], "hairline": page["line"], "hairline_2": page["line_2"],
        "ink": ink, "ink_2": page["ink_2"], "ink_3": page["ink_3"],
        # The one main button in a dialog: ink, so the accent only marks; the main colour where windows wear it.
        "go": main if filled else ink, "on_go": on(main, paper, ink) if filled else on(ink, paper),
        "sel": main if filled else page["wash"], "sel_ink": on(main, paper, ink) if filled else ink,
        "panel": bar, "panel_ink": bar_ink, "panel_ink_2": panel["ink_2"], "panel_wash": panel["wash"], "panel_line": panel["line"],
        "panel_mark": until(accent, bar, 2.2, bar_ink),
        "title": title, "title_ink": title_ink, "title_ink_2": titles["ink_2"], "title_ink_3": titles["ink_3"],
        "title_wash": titles["wash"], "title_line": titles["line"],
        "main": main, "on_main": on(main, paper, ink), "main_mark": until(accent, main, 2.2, on(main, paper, ink)),
        "deep": deep, "on_deep": on(deep, paper, ink),  # over the wallpaper in the banner menu
        # The accent: as a fill, as words on the paper, and words on it.
        "accent_bg": accent, "accent": until(accent, paper, 4.5, ink), "on_accent": WHITE if contrast(WHITE, accent) >= 3.0 else on(accent, ink),
    }  # fmt: skip


def tokens(style: Style) -> dict[str, RGB | int | str]:
    """What every placeholder in the look's templates stands for."""
    large, small = CORNERS[style.corners]
    font, titles = FONTS[style.font], FONTS[style.titles]
    return {
        **palette(style),
        "r": large, "rs": small,
        "font": font.family, "title_font": titles.family, "title_weight": titles.css_weight,
    }  # fmt: skip


def dark_bar(style: Style) -> bool:
    colours = palette(style)
    return luminance(colours["panel_ink"]) > luminance(colours["panel"])
