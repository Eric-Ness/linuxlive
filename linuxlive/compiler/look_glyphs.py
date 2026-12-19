"""The linuxlive look's line glyphs: what each icon is a drawing of.

A glyph is a list of strokes. Each is a path of straight lines (M H V L Z,
absolute), `o cx cy r` for a circle or `a cx cy r from to` for an arc (degrees,
clockwise from the right). A leading `*` draws it in the accent, `=` fills it
instead, `#` fills it in the accent.

APPS are on a 24-unit grid, SYMBOLIC on a 16-unit one; lines sit on half units
so they land on whole pixels at 24 and 16 px.
"""

from __future__ import annotations

import math
import re

_FRAME = "M3.5 4.5H20.5V19.5H3.5Z"
_SCREEN = "M3.5 4.5H20.5V15.5H3.5Z"
_DISC = "o 12 12 8.5"
_LIST = ["M11.5 6.5H20.5M11.5 12.5H20.5M11.5 18.5H20.5", "*M3.5 6.5L5.5 8.5L8.5 4.5", "M4 12.5H8M4 18.5H8"]

# glyph -> (strokes, the icon names it answers to)
APPS: dict[str, tuple[list[str], str]] = {
    "mark": (["#M7 7H17V17H7Z"], "linuxlive-mark"),
    "files": (["M3.5 7.5H20.5V19.5H3.5Z", "*M3.5 4.5H9.5"], "system-file-manager nemo org.gnome.Nautilus"),
    "terminal": ([_FRAME, "*M7 9L10 12L7 15", "M12.5 15.5H16.5"], "utilities-terminal org.gnome.Terminal gnome-terminal terminal"),
    "software": (["M3.5 3.5H10.5V10.5H3.5Z", "M3.5 13.5H10.5V20.5H3.5Z", "M13.5 13.5H20.5V20.5H13.5Z", "*M17 3.5V10.5M13.5 7H20.5"],
                 "org.gnome.Software gnome-software system-software-install software-store"),
    "settings": (["M3.5 7.5H12.5M18.5 7.5H20.5M3.5 16.5H5.5M11.5 16.5H20.5", "*M12.5 4.5H18.5V10.5H12.5Z", "M5.5 13.5H11.5V19.5H5.5Z"],
                 "preferences-system preferences-desktop cinnamon-settings org.gnome.Settings cs-general"),
    "text": (["M5.5 3.5H18.5V20.5H5.5Z", "*M8.5 8.5H12.5", "M8.5 12.5H15.5M8.5 16.5H15.5"],
             "accessories-text-editor text-editor org.gnome.TextEditor xed org.x.editor"),
    "calculator": (["M5.5 3.5H18.5V20.5H5.5Z", "*M8.5 7.5H15.5", "M8.5 12.5H9.5M14.5 12.5H15.5M8.5 16.5H9.5M14.5 16.5H15.5"],
                   "accessories-calculator org.gnome.Calculator gnome-calculator"),
    "picture": ([_FRAME, "M4.5 16.5L9 12L13 16L15.500 13.500L19.5 17.5", "#M14.5 7.5H17.5V10.5H14.5Z"],
                "cs-backgrounds preferences-desktop-wallpaper org.gnome.Loupe eog org.gnome.eog xviewer pix"),
    "mail": (["M3.5 5.5H20.5V18.5H3.5Z", "*M4.5 7L12 13.5L19.5 7"], "internet-mail mail-client evolution org.gnome.Evolution"),
    "calendar": (["M3.5 5.5H20.5V20.5H3.5Z", "M8 3V7M16 3V7", "*M4.5 10.5H19.5"], "org.gnome.Calendar gnome-calendar office-calendar"),
    "web": ([_DISC, "M3.5 12H20.5", "a 4.97 12 11.03 -50 50", "a 19.03 12 11.03 130 230", "#M10.5 10.500H13.5V13.5H10.5Z"],
            "web-browser internet-web-browser org.gnome.Epiphany"),
    "screenshot": (["M3.5 8.5V3.5H8.5M15.5 3.5H20.5V8.5M20.5 15.5V20.5H15.5M8.5 20.5H3.5V15.5", "#M10 10H14V14H10Z"],
                   "applets-screenshooter org.gnome.Screenshot gnome-screenshot"),
    "disks": (["M3.5 5.5H20.5V18.5H3.5Z", "M4.5 13.5H19.5", "#M15.5 15H18V17H15.5Z"], "gnome-disks org.gnome.DiskUtility disk-utility"),
    "archive": (["M4.5 3.5H19.5V20.5H4.5Z", "*M12 4.5V7.5M12 9.5V11.5", "M10.5 13.5H13.5V17.5H10.5Z"], "file-roller org.gnome.FileRoller archive-manager"),
    "help": ([_DISC, "M9.5 10V7.5H14.5V11.5H12V13.5", "#M11 15.5H13V17.5H11Z"], "help-browser yelp org.gnome.Yelp system-help"),
    "bluetooth": (["M7 7.5L17 16.5L12 20.5V3.5L17 7.5L7 16.5"], "bluetooth blueman cs-bluetooth preferences-system-bluetooth preferences-bluetooth"),
    "printer": (["M6.5 8.5V3.5H17.5V8.5", "M6.5 16.5H3.5V8.5H20.5V16.5H17.5", "*M6.5 13.5H17.5V20.5H6.5Z"],
                "printer system-config-printer cs-printer cups"),
    "network": (["M9.5 3.5H14.5V8.5H9.5Z", "M3.5 15.5H8.5V20.5H3.5Z", "*M15.5 15.5H20.5V20.5H15.5Z", "M12 8.5V12.5M6 15.5V12.5H18V15.5"],
                "cs-network nm-connection-editor preferences-system-network network-workgroup-app nm-device-wired"),
    "applets": ([_FRAME, "M4.5 15.5H19.5", "#M13 11H18V13.5H13Z"], "cs-applets"),
    "clock": ([_DISC, "*M12 7V12.5H15.5"], "cs-date-time preferences-system-time org.gnome.clocks"),
    "defaults": (["M3.5 3.5H10.5V10.5H3.5Z", "M13.5 3.5H20.5V10.5H13.5Z", "M3.5 13.5H10.5V20.5H3.5Z", "*M13.5 13.5H20.5V20.5H13.5Z"],
                 "cs-default-applications preferences-desktop-default-applications"),
    "desklets": ([_FRAME, "*M12.5 7.5H17.5V12.5H12.5Z"], "cs-desklets"),
    "desktop": ([_SCREEN, "M12 15.5V19.5", "*M8.5 19.5H15.5"], "cs-desktop"),
    "display": (["M3.5 5.5H20.5V16.5H3.5Z", "M8.5 19.5H15.5", "*M7.5 12.5V9.5H10.5M16.5 9.5V12.5H13.5"],
                "cs-display preferences-desktop-display video-display cs-screen"),
    "effects": (["M3.5 3.5H14.5V14.5H3.5Z", "*M9.5 9.5H20.5V20.5H9.5Z"], "cs-desktop-effects"),
    "info": ([_DISC, "M12 11V16.5", "#M11 7H13V9H11Z"], "cs-details hwinfo system-info"),
    "extensions": (["M3.5 3.5H20.5V20.5H3.5Z", "*M12 8V16M8 12H16"], "cs-extensions"),
    "fonts": (["M5 19.5L12 4.500L19 19.5", "*M8 14.5H16"], "cs-fonts preferences-desktop-font"),
    "gestures": (["M7.5 8.5L4 12L7.5 15.5M16.5 8.5L20 12L16.5 15.5", "*M8 12H16"], "cs-gestures"),
    "keyboard": (["M2.5 6.5H21.5V17.5H2.5Z", "M6 10.5H7M9.5 10.5H10.5M13.500 10.5H14.5M17 10.5H18", "*M8 14.5H16"],
                 "cs-keyboard preferences-desktop-keyboard input-keyboard cinnamon-virtual-keyboard onboard cs-input-method"),
    "mouse": (["M7.5 3.5H16.5V20.5H7.5Z", "*M12 7V10.5"], "cs-mouse preferences-desktop-mouse input-mouse"),
    "nightlight": ([_DISC, "#M12 4V20L16 18.5L19 15.5L20 12L19 8.5L16 5.5Z"], "cs-nightlight"),
    "notifications": (["M3.5 4.5H20.5V16.5H11.5L7.5 20.5V16.5H3.5Z", "*M8 10.5H16"], "cs-notifications"),
    "corners": (["M9.5 3.5H20.5V20.5H3.5V9.5", "#M3 3H7V7H3Z"], "cs-overview"),
    "panel": ([_FRAME, "#M5 15.5H19V18H5Z"], "cs-panel"),
    "power": (["a 12 13 7.5 -50 230", "*M12 4V11.5"], "cs-power system-shutdown preferences-system-power"),
    "lock": (["M5.5 10.5H18.5V20.5H5.5Z", "M8.5 10.5V4.5H15.5V10.5", "#M11 14H13V17H11Z"], "cs-privacy system-lock-screen cs-firewall preferences-system-privacy"),
    "screensaver": ([_SCREEN, "M8.5 19.5H15.5", "*o 12 10 2.5"], "cs-screensaver preferences-desktop-screensaver"),
    "sound": (["M3.5 9.5H7L12.5 5V19L7 14.5H3.5Z", "*a 12 12 4.5 -45 45", "*a 12 12 8.5 -45 45"], "cs-sound multimedia-volume-control preferences-sound"),
    "startup": (["M8.5 4.5L19.5 12L8.5 19.5Z", "*M4.5 4.5V19.5"], "cs-startup-programs"),
    "themes": (["M3.5 3.5H20.5V20.5H3.5Z", "M4.5 14.5H19.5M12 4.5V14.5", "#M13.5 5H19V13H13.5Z"], "cs-themes preferences-desktop-theme cs-cat-appearance"),
    "tiling": ([_FRAME, "M12 5.5V18.5", "*M13 12H19.5"], "cs-tiling"),
    "access": (["o 12 5 2", "*M4.5 9.5H19.5", "M12 9.5V14.5L8.5 20.5M12 14.5L15.5 20.5"], "cs-universal-access preferences-desktop-accessibility"),
    "user": (["o 12 8 4.5", "*a 12 21 7.5 185 355"], "cs-user system-users cs-user-accounts cs-login user-info"),
    "accounts": (["o 12 12 3.5", "*a 12 12 8.5 30 330", "M15.5 9V13.500L17.500 15.5L20 14"], "cs-online-accounts goa-panel gnome-online-accounts-gtk org.gnome.OnlineAccounts"),
    "windows": ([_FRAME, "*M4.5 8.5H19.5"], "cs-windows preferences-system-windows"),
    "workspaces": (["M3.5 6.5H10.5V17.5H3.5Z", "*M13.5 6.5H20.5V17.5H13.5Z"], "cs-workspaces"),
    "list": (_LIST, "cs-actions alacarte"),
    "colour": (["o 8.5 9 5", "o 15.5 9 5", "*o 12 15 5"], "cs-color preferences-color gnome-color-manager"),
    "language": (["M3.5 4.5H14.5V14.5H7.5L3.5 18.5Z", "*M17.500 9.5H20.5V20.5L17 17.5H10.5"], "cs-language cs-region preferences-desktop-locale"),
    "install": (["M3.5 13.5V20.5H20.5V13.5", "*M12 3.5V14.5M8 11L12 15L16 11"], "linuxlive-install"),
    "welcome": (["M3 11.5L12 3.500L21 11.5", "M5.5 10.500V20.5H18.5V10.5", "*M12 20.5V14.5"], "linuxlive-welcome"),
}

_HOME = ["M1.5 8L8 2.500L14.5 8", "M3.5 8V13.5H12.5V8"]
_FOLDER = ["M1.5 5.5H14.5V13.5H1.5Z", "M1.5 2.5H6.5"]
_NODES = ["M5.5 2.5H10.5V6.5H5.5Z", "M1.5 10.5H5.5V13.5H1.5Z", "M10.5 10.5H14.5V13.5H10.5Z", "M8 7V8.5M3.5 10V8.5H12.5V10"]
_SPEAKER = "M1.5 6.5H4L7.5 3.5V12.5L4 9.5H1.5Z"
_FIND = ["o 6.5 6.5 4.5", "M10 10L14 14"]
_DOT = "=M7 12H9V14H7Z"
_WIFI = ["a 8 13 4 225 315", "a 8 13 7.5 225 315", "a 8 13 11 225 315"]
_BREAK = ["M1.5 8.5H5M11 8.5H14.5", "M6 6.5L10 10.5M10 6.5L6 10.5"]
_WAIT = ["=M2 7H4V9H2Z", "=M7 7H9V9H7Z", "=M12 7H14V9H12Z"]

# glyph strokes, the names it answers to (each gets -symbolic).
SYMBOLIC: list[tuple[list[str], str]] = [
    (_HOME, "user-home go-home folder-home"),
    (["M1.5 3.5H14.5V12.5H1.5Z", "M2.5 10.5H13.5"], "user-desktop"),
    (["M1.5 2.5H14.5V10.5H1.5Z", "M5 13.5H11"], "computer video-display"),
    (["M1.5 4.5H14.5V11.5H1.5Z", "=M11 7H13V9H11Z"], "drive-harddisk drive-harddisk-system drive-removable-media"),
    (_FOLDER, "folder folder-open"),
    (_NODES, "network-workgroup network-server folder-remote network-wired network-transmit-receive network-cellular-connected"),
    (["M2 4.5H14", "M5.5 4V1.5H10.5V4", "M3.5 5V14.5H12.5V5"], "user-trash edit-delete"),
    (["M2 4.5H14", "M5.5 4V1.5H10.5V4", "M3.5 5V14.5H12.5V5", "M6.5 7V12M9.5 7V12"], "user-trash-full"),
    (["o 8 8 6", "M8 4.5V8.5H11"], "document-open-recent"),
    (["M3.5 1.5H12.5V14.5H3.5Z", "M6 5.5H10M6 8.5H10"], "folder-documents"),
    (["M8 2V10M4.5 7L8 10.5L11.5 7M3 13.5H13"], "folder-download folder-downloads"),
    (["M5.5 12V2.5H12.5V10", "=M3 11H6V14H3Z", "=M10 9H13V12H10Z"], "folder-music"),
    (["M1.5 2.5H14.5V13.5H1.5Z", "M2.5 11.5L6 8L9 11L11 9L13.5 11.5"], "folder-pictures"),
    (["M1.5 4.5H10.5V11.5H1.5Z", "M11.500 8L14.5 5.5V10.5Z"], "folder-videos"),
    (["o 8 5 2.5", "a 8 14.5 5 185 355"], "folder-publicshare avatar-default"),
    (["M3.5 3V1.5H5M7 1.5H9M11 1.5H12.5V3M12.5 5V7M12.5 9V11M12.5 13V14.5H11M9 14.5H7M5 14.5H3.5V13M3.5 11V9M3.5 7V5"], "folder-templates"),
    (["M8 1.5L10 6H14.5L11 9L12.300 13.800L8 11L3.700 13.800L5 9L1.5 6H6Z"], "xapp-user-favorites starred"),
    (_FIND, "edit-find system-search folder-saved-search"),
    (["M10 3L5 8L10 13"], "go-previous"),
    (["M6 3L11 8L6 13"], "go-next"),
    (["M3 10L8 5L13 10"], "go-up"),
    (["M3 6L8 11L13 6"], "go-down"),
    (["M1.5 4.5H14.5V11.5H1.5Z", "M4.5 6.5V9.5"], "location find-location"),
    (["M2.5 2.5H6.5V6.5H2.5Z", "M9.5 2.5H13.5V6.5H9.5Z", "M2.5 9.5H6.5V13.5H2.5Z", "M9.5 9.5H13.5V13.5H9.5Z"], "view-grid"),
    (["M2 3.5H14M2 8.5H14M2 13.5H14"], "view-list"),
    (["=M2 3H4V5H2Z", "=M2 7H4V9H2Z", "=M2 11H4V13H2Z", "M6 4.5H8M6 8.5H8M6 12.5H8", "=M10 3H12V5H10Z", "=M10 7H12V9H10Z", "=M10 11H12V13H10Z", "M13.5 4.5H14.5M13.5 8.5H14.5M13.5 12.5H14.5"], "view-compact"),
    ([_SPEAKER, "a 7.5 8 3 -45 45", "a 7.5 8 6 -45 45"], "audio-volume-high"),
    ([_SPEAKER, "a 7.5 8 3 -45 45"], "audio-volume-medium audio-volume-low"),
    ([_SPEAKER, "M10.5 6L14.5 10M14.5 6L10.5 10"], "audio-volume-muted"),
    ([_DOT, *_WIFI], "network-wireless network-wireless-connected network-wireless-signal-excellent"),
    ([_DOT, *_WIFI[:2]], "network-wireless-signal-good network-wireless-signal-ok"),
    ([_DOT, _WIFI[0]], "network-wireless-signal-weak"),
    ([_DOT], "network-wireless-signal-none"),
    (_BREAK, "network-offline network-lost network-error network-wired-no-route network-wireless-no-route network-wired-disconnected"),
    (_WAIT, "network-wired-acquiring network-wireless-acquiring network-vpn-acquiring network-cellular-acquiring"),
    (["M3.5 7.5H12.5V14.5H3.5Z", "M5.5 7V2.5H10.5V7"], "network-vpn system-lock-screen changes-prevent"),
    (["M9.5 2.5H2.5V13.5H9.5M6 8H14M11 5L14 8L11 11"], "system-log-out"),
    (["a 8 8.5 5.5 -50 230", "M8 1.5V7.5"], "system-shutdown"),
    (["M1.5 8H14M10 4L14 8L10 12"], "linuxlive-arrow screensaver-unlock"),
    (["M4 4L12 12M12 4L4 12"], "edit-clear"),
    (["o 6 5 2.5", "a 6 14.5 5 185 355", "M10.5 2.5L13 5L10.5 7.5"], "screensaver-switch-users"),
]


def _split(stroke: str) -> tuple[str, str]:
    return (stroke[0], stroke[1:]) if stroke[0] in "*=#" else ("", stroke)


def _points(shape: str) -> list[tuple[list[tuple[float, float]], bool]]:
    """A stroke as polylines: (points, closed)."""
    words = shape.split()
    if words[0] in ("o", "a"):
        cx, cy, r = (float(w) for w in words[1:4])
        start, end = (0.0, 360.0) if words[0] == "o" else (float(words[4]), float(words[5]))
        steps = max(8, round((end - start) / 7.5))
        angles = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
        points = [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in angles]
        return [(points[:-1], True) if words[0] == "o" else (points, False)]
    out: list[tuple[list[tuple[float, float]], bool]] = []
    x = y = 0.0
    for op, args in re.findall(r"([MLHVZ])([^MLHVZ]*)", shape):
        nums = [float(n) for n in args.split()]
        if op == "Z":
            out[-1] = (out[-1][0], True)
            continue
        if op == "H":
            x = nums[0]
        elif op == "V":
            y = nums[0]
        else:
            x, y = nums
        if op == "M":
            out.append(([], False))
        out[-1][0].append((x, y))
    return out


def _n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _d(points: list[tuple[float, float]], closed: bool = True) -> str:
    return "M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in points) + ("Z" if closed else "")


def _outline(points: list[tuple[float, float]], closed: bool, width: float) -> str:
    """The stroke as a filled shape: mitred joins, square ends."""
    half = width / 2
    count = len(points)

    def direction(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        return dx / length, dy / length

    if not closed:
        points = list(points)
        (dx, dy), (ex, ey) = direction(points[0], points[1]), direction(points[-2], points[-1])
        points[0] = (points[0][0] - dx * half, points[0][1] - dy * half)
        points[-1] = (points[-1][0] + ex * half, points[-1][1] + ey * half)
    left, right = [], []
    for i, (x, y) in enumerate(points):
        before = direction(points[i - 1], points[i]) if closed or i else None
        after = direction(points[i], points[(i + 1) % count]) if closed or i < count - 1 else None
        a, b = before or after, after or before
        nx, ny = -(a[1] + b[1]), a[0] + b[0]  # type: ignore[index]
        length = math.hypot(nx, ny) or 1.0
        nx, ny = nx / length, ny / length
        reach = half / max(0.35, nx * -a[1] + ny * a[0])  # type: ignore[index]
        left.append((x + nx * reach, y + ny * reach))
        right.append((x - nx * reach, y - ny * reach))
    return _d(left) + _d(right) if closed else _d(left + right[::-1])


def app_svg(strokes: list[str], ink: str, accent: str, ground: str = "", scale: float = 1.0) -> str:
    """An app's icon on the 24-unit grid: strokes 1.5 wide, or a little over
    half the size and bolder on a ground (an SVG shape) drawn first."""
    body = ""
    width = _n(1.5 if scale == 1 else 1.4 / scale)
    for stroke in strokes:
        kind, shape = _split(stroke)
        colour = accent if kind in ("*", "#") else ink
        path = "".join(_d(points, closed) for points, closed in _points(shape))
        if kind in ("=", "#"):
            body += f'<path d="{path}" fill="{colour}"/>'
        else:
            body += f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="square"/>'
    if scale != 1:
        body = f'<g transform="translate({_n(12 - 12 * scale)} {_n(12 - 12 * scale)}) scale({_n(scale)})">{body}</g>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">{ground}{body}</svg>\n'


def symbolic_svg(strokes: list[str]) -> str:
    """A symbolic icon. GTK recolours these by their fill, so strokes are drawn
    as filled outlines, 1.2 wide on the 16-unit grid."""
    body = ""
    for stroke in strokes:
        kind, shape = _split(stroke)
        for points, closed in _points(shape):
            path = _d(points) if kind in ("=", "#") else _outline(points, closed, 1.2)
            body += f'<path d="{path}" fill="#1c2430" fill-rule="evenodd"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">{body}</svg>\n'
