#!/usr/bin/env python3
"""Compile the linuxlive look's Cinnamon shell stylesheets (spike).

For each Cinnamon version the bases ship, this fetches Cinnamon's own Sass at
that release, swaps in the look's light palette (linuxlive/data/look/sass/
_colors.scss), adds the look's own rules (_linuxlive.scss) and compiles it.

The accent can't be known here, so the palette gives it stand-in colours. The
stylesheet is compiled twice, with two sets of stand-ins; every colour that
differs between the two is one drawn from the accent, and becomes a
placeholder (@accent_bg|lighten:10@, rgba(@accent_bg|rgb@, 0.2)) that the
compiler fills from the spec. A colour the script can't explain stops it.

    pip install libsass   # only for this script, not for building distros
    python scripts/make_cinnamon_theme.py

Writes linuxlive/data/look/cinnamon-<version>.css.in.
"""

from __future__ import annotations

import io
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from linuxlive.compiler.look import adjust_lightness, hex_rgb  # noqa: E402

LOOK = ROOT / "linuxlive" / "data" / "look"
CACHE = ROOT / "build" / "cinnamon-sass"
# Cinnamon version (as finalize matches it) -> the release whose Sass it is.
RELEASES = {"6.4": "6.4.13", "6.6": "6.6.9"}

STAND_INS = [
    {"accent_bg": "#102030", "accent": "#405060", "on_accent": "#708090"},
    {"accent_bg": "#2a1c4e", "accent": "#5a3c1e", "on_accent": "#1e5a3c"},
]
COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*(?:,\s*[\d.]+\s*)?\)")


def fetch(release: str) -> Path:
    dest = CACHE / release
    if (dest / "cinnamon.scss").is_file():
        return dest
    url = f"https://codeload.github.com/linuxmint/cinnamon/tar.gz/refs/tags/{release}"
    print(f"fetching {url}")
    data = urllib.request.urlopen(url, timeout=60).read()
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/", 1)
            if len(parts) < 2 or not parts[1].startswith("data/theme/cinnamon-sass/") or not member.isfile():
                continue
            rel = parts[1][len("data/theme/cinnamon-sass/"):]
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())  # type: ignore[union-attr]
    return dest


RADIUS_VARIABLE = re.compile(r"^(\$\w*radius)\s*:[^;]*;", re.MULTILINE)


def square(work: Path) -> None:
    """The look is square-cornered: every radius variable upstream defines
    ($base_border_radius and those built from it, $modal_dialog_radius)
    becomes 0 before compiling, so menus, popups and dialogs lose their corners."""
    found = 0
    for path in work.rglob("*.scss"):
        text = path.read_text(encoding="utf-8")
        new, count = RADIUS_VARIABLE.subn(r"\1: 0;", text)
        if count:
            found += count
            path.write_text(new, encoding="utf-8")
    if found == 0:
        raise SystemExit("no radius variables found upstream: has Cinnamon's Sass changed?")


def compile_with(upstream: Path, stand_in: dict[str, str]) -> str:
    import sass  # libsass, for this script only

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "sass"
        shutil.copytree(upstream, work)
        square(work)
        colours = (LOOK / "sass" / "_colors.scss").read_text(encoding="utf-8")
        for name, value in zip(("accent_bg", "accent", "on_accent"), STAND_INS[0].values()):
            colours = colours.replace(value, stand_in[name])
        # Variables a newer Cinnamon added keep upstream's values; ours replace the rest.
        upstream_colours = (upstream / "_colors.scss").read_text(encoding="utf-8")
        (work / "_colors.scss").write_text(upstream_colours + "\n// linuxlive look\n" + colours, encoding="utf-8")
        shutil.copy(LOOK / "sass" / "_linuxlive.scss", work / "_linuxlive.scss")
        main = (work / "cinnamon.scss").read_text(encoding="utf-8")
        (work / "cinnamon.scss").write_text(main + '\n@import "linuxlive";\n', encoding="utf-8")
        return sass.compile(filename=str(work / "cinnamon.scss"), output_style="expanded")


def parse(token: str) -> tuple[tuple[int, int, int], str | None]:
    if token.startswith("#"):
        return hex_rgb(token), None
    nums = [n.strip() for n in token[token.index("(") + 1 : -1].split(",")]
    return (int(nums[0]), int(nums[1]), int(nums[2])), (nums[3] if len(nums) > 3 else None)


def close(a: tuple[int, int, int], b: tuple[int, int, int]) -> bool:
    return all(abs(x - y) <= 1 for x, y in zip(a, b))


def explain(a: str, b: str) -> str:
    """The placeholder for a colour that differs between the two compiles."""
    (rgb_a, alpha_a), (rgb_b, alpha_b) = parse(a), parse(b)
    if alpha_a != alpha_b:
        raise SystemExit(f"cannot explain {a} / {b}: the alpha differs")
    for name in STAND_INS[0]:
        sa, sb = hex_rgb(STAND_INS[0][name]), hex_rgb(STAND_INS[1][name])
        for amount in range(-40, 41):
            if close(adjust_lightness(sa, amount), rgb_a) and close(adjust_lightness(sb, amount), rgb_b):
                op = "" if amount == 0 else (f"|lighten:{amount}" if amount > 0 else f"|darken:{-amount}")
                if alpha_a is None:
                    return f"@{name}{op}@"
                return f"rgba(@{name}{op}|rgb@, {alpha_a})"
    raise SystemExit(f"cannot explain {a} / {b}: not the accent, lightened or darkened")


def templatize(first: str, second: str) -> str:
    pieces_a, pieces_b = COLOUR.split(first), COLOUR.split(second)
    tokens_a, tokens_b = COLOUR.findall(first), COLOUR.findall(second)
    if pieces_a != pieces_b or len(tokens_a) != len(tokens_b):
        raise SystemExit("the two compiles differ in more than colours")
    out = [pieces_a[0]]
    for i, (a, b) in enumerate(zip(tokens_a, tokens_b)):
        out.append(a if a == b else explain(a, b))
        out.append(pieces_a[i + 1])
    return "".join(out)


def main() -> int:
    for version, release in RELEASES.items():
        upstream = fetch(release)
        css = templatize(*(compile_with(upstream, s) for s in STAND_INS))
        for stand_in in STAND_INS:
            for value in stand_in.values():
                if value.lower() in css.lower():
                    raise SystemExit(f"stand-in {value} survived in Cinnamon {version}'s stylesheet")
        header = (
            f"/* linuxlive look: Cinnamon {release}'s shell stylesheet with a light palette.\n"
            " * Compiled from Cinnamon's Sass (GPL-2.0-or-later) by scripts/make_cinnamon_theme.py;\n"
            " * The accent placeholders are filled in by linuxlive's compiler from the spec. */\n"
        )
        out = LOOK / f"cinnamon-{version}.css.in"
        out.write_text(header + css, encoding="utf-8", newline="\n")
        print(f"{out.relative_to(ROOT)}: {css.count(chr(10))} lines, {len(re.findall('@[a-z_]+', css))} accent colours")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
