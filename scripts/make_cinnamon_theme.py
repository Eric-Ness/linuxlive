#!/usr/bin/env python3
"""Compile the linuxlive look's Cinnamon shell stylesheets (spike).

For each Cinnamon version the bases ship, this fetches Cinnamon's own Sass at
that release, swaps in the look's palette (linuxlive/data/look/sass/
_colors.scss), adds the look's own rules (_linuxlive.scss) and compiles it.

Nobody has chosen the colours yet, so every token of linuxlive/compiler/
look_style.py gets a stand-in: an unlikely colour, length, typeface or weight.
The stylesheet is compiled three times, with three sets of colours; each one
that differs between them was drawn from a token, and becomes a placeholder
(@accent_bg|lighten:10@, rgba(@ink|rgb@, 0.2), @ink|mix:paper:30@) that the
compiler fills from the spec. A colour the script can't explain stops it.

    pip install libsass   # only for this script, not for building distros
    python scripts/make_cinnamon_theme.py

Writes linuxlive/data/look/cinnamon-<version>.css.in.
"""

from __future__ import annotations

import io
import itertools
import random
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from linuxlive.compiler.look_style import STARTS, adjust_lightness, hex_rgb, mix, palette, rgb_hex  # noqa: E402

LOOK = ROOT / "linuxlive" / "data" / "look"
CACHE = ROOT / "build" / "cinnamon-sass"
# Cinnamon version (as finalize matches it) -> the release whose Sass it is.
RELEASES = {"6.4": "6.4.13", "6.6": "6.6.9"}

# Sass asks how light some colours are, so a token's stand-ins are light where
# its colour is in the look's own style, and dark where that is dark: not so far
# that lightening or darkening one ends in plain white or black.
LIGHT = {"paper", "paper_2", "wash", "hairline", "hairline_2", "sel", "panel", "panel_wash", "panel_line",
         "title", "title_wash", "title_line", "on_go", "on_accent"}  # fmt: skip
TOKENS = tuple(palette(STARTS["sheet"]))


def stand_ins(seed: int) -> dict[str, str]:
    pick = random.Random(seed)
    return {t: rgb_hex(tuple(pick.randint(*((168, 206) if t in LIGHT else (60, 116))) for _ in range(3))) for t in TOKENS}  # type: ignore[arg-type]


FIXED = ("#b3261e", "#c01c28")  # reds every style has, mixed with ones it chooses
SETS = [stand_ins(seed) for seed in (11, 23, 47)]
RADIUS, RADIUS_SMALL, WEIGHT = 7717, 8819, 7919  # no stylesheet has these of its own
COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*(?:,\s*[\d.]+\s*)?\)")


def variables(stand_in: dict[str, str]) -> str:
    """The stand-ins, as Sass."""
    lines = [f"$ll_{name}: {value};" for name, value in stand_in.items()]
    return "\n".join([*lines, f"$r: {RADIUS}px;", f"$rs: {RADIUS_SMALL}px;"]) + "\n"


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
RADIUS_SUM = re.compile(r"(\$base_border_radius) *[*+] *[\d.]+")


def corners(work: Path) -> None:
    """The style says how round things are: every radius variable upstream
    defines becomes the small stand-in ($modal_dialog_radius the large one),
    and sums made with them, which a square corner would get wrong, go."""
    found = 0
    for path in work.rglob("*.scss"):
        text = path.read_text(encoding="utf-8")
        new = RADIUS_SUM.sub(r"\1", text)
        new, count = RADIUS_VARIABLE.subn(lambda m: f"{m[1]}: {RADIUS if 'modal' in m[1] else RADIUS_SMALL}px;", new)
        found += count
        if new != text:
            path.write_text(new, encoding="utf-8")
    if found == 0:
        raise SystemExit("no radius variables found upstream: has Cinnamon's Sass changed?")


def compile_with(upstream: Path, stand_in: dict[str, str]) -> str:
    import sass  # libsass, for this script only

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "sass"
        shutil.copytree(upstream, work)
        corners(work)
        colours = variables(stand_in) + (LOOK / "sass" / "_colors.scss").read_text(encoding="utf-8")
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


@cache
def explain(*colours: str) -> str:
    """The placeholder for a colour that differs between the compiles: a token,
    one lightened or darkened, or two mixed."""
    parsed = [parse(c) for c in colours]
    seen, alphas = [rgb for rgb, _ in parsed], {alpha for _, alpha in parsed}
    if len(alphas) != 1 and set(seen) == {(0, 0, 0)}:
        return "transparent"  # a text shadow Adwaita fits to the lightness under it: the look has none
    if len(alphas) != 1:
        raise SystemExit(f"cannot explain {colours}: the alpha differs")
    alpha = alphas.pop()

    def filled(op: str) -> str:
        return f"@{op}@" if alpha is None else f"rgba(@{op}|rgb@, {alpha})"

    sets = [{name: hex_rgb(value) for name, value in s.items()} for s in SETS]
    for amount in sorted(range(-40, 41), key=abs):
        for name in TOKENS:
            if all(close(adjust_lightness(s[name], amount), rgb) for s, rgb in zip(sets, seen)):
                return filled(name + ("" if amount == 0 else f"|lighten:{amount}" if amount > 0 else f"|darken:{-amount}"))
    for s in sets:
        s |= {value: hex_rgb(value) for value in FIXED}
    for a, b in itertools.chain(itertools.permutations(TOKENS, 2), itertools.product(TOKENS, FIXED)):
        for percent in range(5, 100, 5):
            if all(close(mix(s[a], s[b], percent), rgb) for s, rgb in zip(sets, seen)):
                return filled(f"{a}|mix:{b}:{percent}")
    raise SystemExit(f"cannot explain {colours}: not a token, one lightened or darkened, or two mixed")


def templatize(*compiled: str) -> str:
    pieces, found = [COLOUR.split(css) for css in compiled], [COLOUR.findall(css) for css in compiled]
    if any(p != pieces[0] for p in pieces) or len({len(f) for f in found}) != 1:
        raise SystemExit("the compiles differ in more than colours")
    out = [pieces[0][0]]
    for i, colours in enumerate(zip(*found)):
        out.append(colours[0] if len(set(colours)) == 1 else explain(*colours))
        out.append(pieces[0][i + 1])
    css = "".join(out)
    css = css.replace(f"{RADIUS}px", "@r@px").replace(f"{RADIUS_SMALL}px", "@rs@px")
    css = css.replace("LLFont", "@font@").replace("LLTitle", "@title_font@").replace(f"font-weight: {WEIGHT}", "font-weight: @title_weight@")
    # Upstream's only number this long is a pill's 9999px: any other was worked out from a stand-in.
    if left := re.search(r"LLF|LLT|(?<![\w.#])(?!9999px)\d{4,}", css):
        raise SystemExit(f"a stand-in is left, in a sum: {css[max(0, left.start() - 60) : left.end() + 20]!r}")
    for value in (v for s in SETS for v in s.values()):
        if value in css.lower():
            raise SystemExit(f"a stand-in colour is left: {value}")
    return css


def main() -> int:
    for version, release in RELEASES.items():
        upstream = fetch(release)
        css = templatize(*(compile_with(upstream, s) for s in SETS))
        header = (
            f"/* linuxlive look: Cinnamon {release}'s shell stylesheet, with the look's palette and rules.\n"
            " * Compiled from Cinnamon's Sass (GPL-2.0-or-later) by scripts/make_cinnamon_theme.py;\n"
            " * the placeholders are filled in by linuxlive's compiler from the spec. */\n"
        )
        out = LOOK / f"cinnamon-{version}.css.in"
        out.write_text(header + css, encoding="utf-8", newline="\n")
        print(f"{out.relative_to(ROOT)}: {css.count(chr(10))} lines, {len(re.findall('@[a-z_0-9]+[|@]', css))} placeholders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
