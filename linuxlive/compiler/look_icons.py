"""The linuxlive look's icons: folders as square sheets of paper with the tab
of the look's windows, and line icons (look_glyphs.py) for the desktop's own
apps, settings and the small symbols in Files and the panel.

Each folder is drawn twice: on a 64-unit grid for 32px and up, and on a 16-unit grid
for the sizes below, where the large one's lines would blur. Papirus supplies
every other icon; finalize points the folders it has and these don't (and its
other names for these) at this set, by following Papirus's own links.
"""

from __future__ import annotations

from linuxlive.compiler.look_glyphs import APPS, SYMBOLIC, app_svg, symbolic_svg

INK = "#1c2430"
GLYPH = "#55616d"  # what is on the paper: quieter than the name below it
PAPER = "#fcfdfd"
EDGE = "#c3cdd3"
FOOT = "#e6ebee"  # the lower edge, so the sheet has a little weight

ICONS_DIR = "/usr/share/icons/linuxlive"

# What's on the paper: (the 64-unit glyph, the 16-unit one). Drawn in ink:
# "s" strokes a path, "f" fills one.
_SHARE = (
    [("f", "M28 26h8v8h-8zM22 46v-8h20v8z")],
    [("f", "M7 6h2v2H7zM5 12V9h6v3z")],
)
_NETWORK = (
    [("f", "M28 25h8v7h-8zM20 40h8v7h-8zM36 40h8v7h-8z"), ("s", "M32 32v4M24 40v-4h16v4")],
    [("f", "M7 6h2v2H7zM4 10h3v2H4zM9 10h3v2H9z"), ("s", "M8 8v1.5M5.5 10v-.5h5v.5")],
)
_VIDEO = (
    [("s", "M20 29h15v15H20z"), ("f", "M37 34l7-4v13l-7-4z")],
    [("f", "M4 7h5v5H4zM10 9l2-2v5l-2-2z")],
)
_PICTURES = (
    [("s", "M20 27h24v19H20z"), ("f", "M22 44l7-9 5 5 3-3 5 7zM35 30h4v4h-4z")],
    [("f", "M4 12l3-4 2 2 1-1 2 3zM10 6h2v2h-2z")],
)
GLYPHS: dict[str, tuple[list[tuple[str, str]], list[tuple[str, str]]]] = {
    "folder": ([], []),
    "folder-documents": (
        [("s", "M25 27h14v19H25zM28 32h8M28 36h8M28 40h5")],
        [("s", "M5 7.5h6M5 9.5h6M5 11.5h4")],
    ),
    "folder-download": (
        [("s", "M32 26v14M26 34l6 6 6-6M24 46h16")],
        [("f", "M7.5 6h1v3H11l-3 3-3-3h2.5z")],
    ),
    "folder-music": (
        [("s", "M28 43V28h11v13"), ("f", "M23 41h6v5h-6zM34 39h6v5h-6z")],
        [("f", "M6 6h5v5H9V7H7v5H5v-2h1z")],
    ),
    "folder-pictures": _PICTURES,
    "folder-videos": _VIDEO,
    "folder-video": _VIDEO,
    "folder-templates": (
        [("d", "M25 27h14v19H25z")],
        [("f", "M5 6h2v1H5zM9 6h2v1H9zM5 9h1v1H5zM10 9h1v1h-1zM5 12h2v1H5zM9 12h2v1H9z")],
    ),
    "folder-publicshare": _SHARE,
    "folder-public": _SHARE,
    "folder-image-people": _SHARE,
    "folder-recent": (
        [("s", "M32 27a9.5 9.5 0 1 0 .01 0zM32 31v6h5")],
        [("s", "M8 6a3 3 0 1 0 .01 0zM8 7.500v2h1.500")],
    ),
    "folder-remote": _NETWORK,
    "folder-network": _NETWORK,
    "network-workgroup": _NETWORK,
    "user-home": (
        [("s", "M22 37l10-9 10 9M25 35v11h14V35")],
        [("f", "M8 5.5l4 3.5h-1v3H9v-2H7v2H5V9H4z")],
    ),
    "user-desktop": (
        [("s", "M20 27h24v15H20zM26 46h12"), ("f", "M30 42h4v4h-4z")],
        [("f", "M4 6h8v5H4zM6 12h4v1H6z")],
    ),
    "user-bookmarks": (
        [("f", "M26 26h12v20l-6-5-6 5z")],
        [("f", "M6 6h4v6L8 10l-2 2z")],
    ),
}

# The bin: the same paper and accent, its lid the rule.
BINS = {
    "user-trash": (
        '<path d="M17 20h30v34H17z" fill="{paper}" stroke="{edge}" stroke-width="2"/>'
        '<path d="M26 10h12v5H26zM12 15h40v5H12z" fill="{accent}"/>'
        '<path d="M26 27v20M32 27v20M38 27v20" fill="none" stroke="{edge}" stroke-width="2"/>',
        '<path d="M4.500 5.500h7v8h-7z" fill="{paper}" stroke="{edge}"/>'
        '<path d="M6 1h4v2H6zM3 3h10v2H3z" fill="{accent}"/>'
        '<path d="M6.500 7v5M9.500 7v5" stroke="{edge}"/>',
    ),
    "user-trash-full": (
        '<path d="M20 9h13v14H20zM31 5h14v18H31z" fill="{paper}" stroke="{edge}" stroke-width="2"/>'
        '<path d="M17 20h30v34H17z" fill="{paper}" stroke="{edge}" stroke-width="2"/>'
        '<path d="M12 17h40v5H12z" fill="{accent}"/>'
        '<path d="M26 28v19M32 28v19M38 28v19" fill="none" stroke="{ink}" stroke-width="2"/>',
        '<path d="M5.500 2.500h3v3h-3zM8.500 1.500h3v4h-3z" fill="{paper}" stroke="{edge}"/>'
        '<path d="M4.500 5.500h7v8h-7z" fill="{paper}" stroke="{edge}"/>'
        '<path d="M3 4h10v2H3z" fill="{accent}"/>'
        '<path d="M6.500 7v5M9.500 7v5" stroke="{ink}"/>',
    ),
}

# The window buttons, for Cinnamon's frames and apps' own: hairline glyphs.
# GTK recolours symbolic icons by their fill, so each is an outline filled.
WINDOW_BUTTONS = {
    "window-minimize": "M4 8h8v1H4z",
    "window-maximize": "M4 4v8h8V4zM5 5h6v6H5z",
    "window-restore": "M6 3v2h1V4h5v5h-1v1h2V3zM3 6v7h7V6zM4 7h5v5H4z",
    "window-close": "M4.700 4L4 4.700 7.300 8 4 11.300l.7.7L8 8.700l3.300 3.300.7-.7L8.700 8 12 4.700 11.300 4 8 7.300z",
}


def _svg(grid: int, body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{grid}" height="{grid}" viewBox="0 0 {grid} {grid}">{body}</svg>\n'


def _folder(grid: int, glyph: list[tuple[str, str]], accent: str) -> str:
    if grid == 64:
        body = (
            f'<path d="M7 18h50v34H7z" fill="{PAPER}" stroke="{EDGE}" stroke-width="2"/>'
            f'<path d="M8 47h48v4H8z" fill="{FOOT}"/><path d="M6 11h20v6H6z" fill="{accent}"/>'
        )
        width = "2"
    else:
        body = f'<path d="M1.500 4.500h13v9h-13z" fill="{PAPER}" stroke="{EDGE}"/><path d="M1 2h6v2H1z" fill="{accent}"/>'
        width = "1"
    for kind, path in glyph:
        if kind == "f":
            body += f'<path d="{path}" fill="{GLYPH}"/>'
        else:
            dashes = ' stroke-dasharray="4 3"' if kind == "d" else ""
            body += f'<path d="{path}" fill="none" stroke="{GLYPH}" stroke-width="{width}"{dashes}/>'
    return _svg(grid, body)


def icons(accent: str) -> dict[str, str]:
    """Path under the icon theme -> SVG."""
    out: dict[str, str] = {}
    for which, (folder, grid) in enumerate((("scalable", 64), ("small", 16))):
        for name, glyphs in GLYPHS.items():
            out[f"{folder}/places/{name}.svg"] = _folder(grid, glyphs[which], accent)
        for name, bodies in BINS.items():
            body = bodies[which].format(paper=PAPER, edge=EDGE, ink=INK, accent=accent)
            out[f"{folder}/places/{name}.svg"] = _svg(grid, body)
    for name, path in WINDOW_BUTTONS.items():
        out[f"symbolic/actions/{name}-symbolic.svg"] = _svg(16, f'<path d="{path}" fill="#1c2430" fill-rule="evenodd"/>')
    # The mark (linuxlive-mark) is the menu button's, until the distro has a simple one of its own.
    for strokes, names in APPS.values():
        for name in names.split():
            out[f"line/apps/{name}.svg"] = app_svg(strokes, INK, accent)
    for strokes, names in SYMBOLIC:
        for name in names.split():
            out[f"symbolic/actions/{name}-symbolic.svg"] = symbolic_svg(strokes)
    return out


def index_theme() -> str:
    sections = [
        ("scalable/places", "Places", 64, 32, 512),
        ("small/places", "Places", 16, 8, 31),
        ("line/apps", "Applications", 24, 8, 512),
        ("symbolic/actions", "Actions", 16, 8, 512),
    ]
    text = (
        "[Icon Theme]\nName=linuxlive\n"
        "Comment=linuxlive's folders, in the distro's accent colour; the rest from Papirus\n"
        "Inherits=Papirus,Adwaita,hicolor\n"
        f"Directories={','.join(s[0] for s in sections)}\n"
    )
    for path, context, size, low, high in sections:
        text += f"\n[{path}]\nContext={context}\nSize={size}\nMinSize={low}\nMaxSize={high}\nType=Scalable\n"
    return text
