"""Check CI build and boot results against the spec they came from.

CI writes a results directory:

  meta.json                   commit, base and spec path of the run
  iso.json                    `linuxlive inspect-iso` output
  modes/<mode>/result.json    one QEMU boot (scripts/boottest.py)
  modes/<mode>/*.png          screenshots from that boot

This module turns those into pass/fail outcomes. Each expectation is derived
from the spec and catalog, never copied from the results, so a run that boots
the wrong thing fails.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from linuxlive.catalog import Catalog, load_catalog
from linuxlive.compiler.extras import file_sha256, script_names
from linuxlive.compiler.options import KIOSK_USER, firefox_policies_text
from linuxlive.compiler.plan import LOGO_NAME, Plan, plan_build
from linuxlive.png import ImageError, colour_palette, dominant_hue, hue_fraction, image_info, outside_middle, palette_fraction, read_png, screen_variety
from linuxlive.spec import Spec

CHECKS = ("iso", "boot", "session", "install", "persistence")
BOOT_MODES = ("bios-cd", "uefi-cd", "uefi-sb-cd", "bios-usb", "uefi-usb")
SECURE_BOOT_MODE = "uefi-sb-cd"
SESSION_MODE = "uefi-usb"
HUE_THRESHOLD = 0.25
# A pale or grey wallpaper has too little colour for the hue check: when its own
# dominant hue covers less than PALE_SELF of itself, the screenshot is matched
# against its main colours instead, which must cover PALETTE_THRESHOLD of it.
PALE_SELF = 0.4
PALETTE_THRESHOLD = 0.5
# The look's welcome window (780 x 524) opens in the middle of the desktop at login,
# over 40% of the 1280 x 800 test screen. With the look, the wallpaper is measured
# around this box: the window, with room for where the panel moves it.
WELCOME_BOX = (860, 610)
# Names Ubuntu and Fedora may report for the same zone as the spec's.
ZONE_ALIASES = {"UTC": "Etc/UTC", "Universal": "Etc/UTC", "Zulu": "Etc/UTC", "UCT": "Etc/UTC",
                "Etc/Universal": "Etc/UTC", "Etc/Zulu": "Etc/UTC", "Etc/UCT": "Etc/UTC"}
# Kiosk mode shows an app, not the wallpaper: its screenshots must not be blank
# (one colour over nearly all of the screen, or hardly any colours at all).
BLANK_SHARE = 0.97
MIN_COLOURS = 24
MB = 1 << 20

COMMON_FILES = {
    ".disk/info": 1,
    "boot/grub/grub.cfg": 1,
}
# The UEFI boot chain on each CPU, and BIOS GRUB on PCs.
ARCH_FILES = {
    "amd64": {"boot/grub/i386-pc/eltorito.img": 1, "EFI/BOOT/BOOTX64.EFI": 100 * 1024, "EFI/BOOT/grubx64.efi": 100 * 1024, "EFI/BOOT/mmx64.efi": 1},
    "arm64": {"EFI/BOOT/BOOTAA64.EFI": 100 * 1024, "EFI/BOOT/grubaa64.efi": 100 * 1024, "EFI/BOOT/mmaa64.efi": 1},
}
# ARM computers have no BIOS: their ISOs boot from CD and USB through UEFI only.
ARCH_BOOT_MODES = {"amd64": ("bios-cd", "uefi-cd", "uefi-sb-cd", "bios-usb", "uefi-usb"), "arm64": ("uefi-cd", "uefi-sb-cd", "uefi-usb")}
LAYOUT_FILES = {
    "casper": {"casper/filesystem.squashfs": 500 * MB, "casper/vmlinuz": 5 * MB, "casper/initrd": 10 * MB},
    "liveos": {"LiveOS/squashfs.img": 500 * MB, "live/vmlinuz": 5 * MB, "live/initrd.img": 10 * MB},
    "live": {"live/filesystem.squashfs": 500 * MB, "live/vmlinuz": 5 * MB, "live/initrd.img": 10 * MB},
}
# xorriso writes the boot catalog, and patches a boot info table into the El
# Torito image, as it writes the ISO, so md5sum.txt cannot cover those two.
MD5_UNLISTED = {"boot.catalog", "boot/grub/i386-pc/eltorito.img"}


@dataclass(frozen=True)
class Outcome:
    check: str
    ok: bool
    detail: str


class _Collector:
    def __init__(self, check: str) -> None:
        self.check = check
        self.outcomes: list[Outcome] = []

    def expect(self, ok: bool, detail: str) -> bool:
        self.outcomes.append(Outcome(self.check, bool(ok), detail))
        return bool(ok)


def _load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _facts(result: dict, key: str) -> list[str]:
    return list((result.get("facts") or {}).get(key) or [])


def _fact(result: dict, key: str) -> str | None:
    values = _facts(result, key)
    return values[0] if values else None


def check_meta(spec: Spec, results: Path, expect_commit: str | None) -> list[Outcome]:
    c = _Collector("meta")
    meta = _load(results / "meta.json")
    if meta is None:
        c.expect(False, "meta.json is missing or not valid JSON")
        return c.outcomes
    c.expect(meta.get("base") == spec.base, f"results are for base {meta.get('base')!r}, spec says {spec.base!r}")
    if expect_commit:
        c.expect(
            meta.get("commit") == expect_commit,
            f"results come from commit {meta.get('commit')!r}, expected {expect_commit!r}",
        )
    return c.outcomes


def check_iso(plan: Plan, results: Path) -> list[Outcome]:
    c = _Collector("iso")
    iso = _load(results / "iso.json")
    if iso is None:
        c.expect(False, "iso.json is missing or not valid JSON")
        return c.outcomes
    c.expect(iso.get("volume_id") == plan.volid, f"volume ID is {iso.get('volume_id')!r}, expected {plan.volid!r}")
    torito = iso.get("el_torito") or {}
    if plan.arch.bios:
        c.expect(torito.get("bios") is True, "El Torito catalog has a bootable BIOS entry")
        c.expect((iso.get("mbr") or {}).get("signature") is True, "MBR boot signature is present (USB BIOS boot)")
    else:
        c.expect(torito.get("bios") is not True, f"no BIOS entry in El Torito on {plan.arch.name} (it has no BIOS)")
    c.expect(torito.get("efi") is True, "El Torito catalog has a bootable EFI entry")
    gpt = iso.get("gpt") or {}
    c.expect(gpt.get("present") is True and gpt.get("esp") is not None, "GPT with an EFI system partition (USB UEFI boot)")
    files = iso.get("files") or {}
    for name, minimum in {**COMMON_FILES, **ARCH_FILES[plan.arch.name], **LAYOUT_FILES[plan.live_layout]}.items():
        size = files.get(name)
        c.expect(size is not None and size >= minimum, f"{name} is {size} bytes, needs at least {minimum}")
    if plan.live_layout == "casper":
        # casper-md5check checks the medium against md5sum.txt in every live session.
        md5 = iso.get("md5sum")
        c.expect(isinstance(md5, dict), "md5sum.txt is on the ISO for casper's medium check")
        if isinstance(md5, dict):
            c.expect(
                md5.get("entries", 0) > 0 and not md5.get("mismatched") and not md5.get("missing"),
                f"md5sum.txt lists {md5.get('entries')} files and matches them "
                f"(mismatched: {md5.get('mismatched')}, missing: {md5.get('missing')})",
            )
            extra = sorted(set(md5.get("unlisted") or []) - MD5_UNLISTED)
            c.expect(not extra, f"md5sum.txt covers every file but the boot catalog and El Torito image (also unlisted: {extra})")
    return c.outcomes


def check_boot(spec: Spec, results: Path, arch: str = "amd64") -> list[Outcome]:
    c = _Collector("boot")
    for mode in ARCH_BOOT_MODES[arch]:
        result = _load(results / "modes" / mode / "result.json")
        if result is None:
            c.expect(False, f"{mode}: result.json is missing or not valid JSON")
            continue
        outcome = result.get("outcome")
        if not c.expect(outcome in ("booted", "session"), f"{mode}: reached userspace (outcome {outcome!r})"):
            continue
        firmware = "bios" if mode.startswith("bios") else "uefi"
        c.expect(_fact(result, "firmware") == firmware, f"{mode}: guest reports {_fact(result, 'firmware')!r} firmware, expected {firmware!r}")
        secure = "1" if mode == SECURE_BOOT_MODE else "0"
        c.expect(
            _fact(result, "secureboot") == secure,
            f"{mode}: guest reports Secure Boot {_fact(result, 'secureboot')!r}, expected {secure!r}",
        )
        c.expect(_fact(result, "os_name") == spec.name, f"{mode}: os-release NAME is {_fact(result, 'os_name')!r}")
    return c.outcomes


def wallpaper_hue(spec: Spec) -> float:
    fmt, _w, _h = image_info(spec.branding.wallpaper)
    if fmt != "png":
        raise ImageError("the screenshot check needs a PNG wallpaper to measure its colour")
    hue = dominant_hue(read_png(spec.branding.wallpaper))
    if hue is None:
        raise ImageError("the wallpaper has no dominant colour to look for")
    return hue


def wallpaper_reference(spec: Spec, screen: tuple[int, int] | None = None) -> tuple[str, float | list[tuple[float, float, float]]]:
    """What to look for in the screenshots: ("hue", degrees) for a colourful
    wallpaper, or ("palette", its main colours) for a pale or grey one. With a
    screen size, only of what shows around the welcome window on it."""
    fmt, _w, _h = image_info(spec.branding.wallpaper)
    if fmt != "png":
        raise ImageError("the screenshot check needs a PNG wallpaper to measure its colour")
    image = read_png(spec.branding.wallpaper)
    step = 4
    if screen:
        image, step = outside_middle(image, screen, WELCOME_BOX), 1
    hue = dominant_hue(image, step=step)
    if hue is not None and hue_fraction(image, hue, step=step) >= PALE_SELF:
        return "hue", hue
    return "palette", colour_palette(image, step=step)


def _same_zone(a: str | None, b: str) -> bool:
    return bool(a) and ZONE_ALIASES.get(a, a) == ZONE_ALIASES.get(b, b)


def _check_upstream_branding(c: _Collector, plan: Plan, result: dict) -> None:
    """Ubuntu's, Debian's and Fedora's names and logos are theirs; the distro shows its own."""
    spec = plan.spec
    if plan.base.id == "fedora":
        logos = _fact(result, "fedora_logo_packages")
        c.expect(logos == "none", f"Fedora logo packages installed: {logos!r}, expected 'none'")
    if plan.base.apt:
        issue = _fact(result, "issue") or ""
        c.expect(
            issue.startswith(f"{spec.name} {spec.version} "),
            f"/etc/issue begins {issue!r}, expected {spec.name + ' ' + spec.version!r}",
        )
        if plan.base.id == "ubuntu" and plan.desktop.id == "gnome":
            icon = _fact(result, "dock_show_apps_icon")
            c.expect(icon == "generic", f"dock's Show Apps icon is {icon!r}, expected GNOME's grid ('generic'), not the Ubuntu logo")
    if plan.desktop.id == "kde" and plan.kiosk_app is None:
        icons = _fact(result, "kde_launcher_icon")
        c.expect(icons == LOGO_NAME, f"KDE launcher icon is {icons!r}, expected the distro logo {LOGO_NAME!r}")


def _check_live_session(c: _Collector, plan: Plan, result: dict) -> None:
    """Nothing failed, nothing nags about updates, nothing offers a missing installer."""
    for key in ("failed_units", "failed_units_after_settle"):
        units = _fact(result, key)
        units = units.strip() if units is not None else None
        logs = _facts(result, "failed_unit_log")
        c.expect(units in ("none", ""), f"no failed systemd units ({key}: {units!r})" + (f"; logs: {' | '.join(logs)}" if logs and units not in ("none", "") else ""))
    notifiers = _fact(result, "update_notifiers")
    c.expect(notifiers == "none", f"update notifiers in the live session: {notifiers!r}, expected 'none'")
    software = _fact(result, "gnome_software_updates")
    c.expect(
        software in ("false", "absent"),
        f"GNOME Software checks for updates: {software!r}, expected 'false' (or 'absent' without GNOME Software)",
    )
    if plan.desktop.id == "kde" and plan.kiosk_app is None:
        installer = _fact(result, "plasma_welcome_installer")
        c.expect(
            installer is not None and not installer.startswith("missing:"),
            f"Plasma Welcome offers installer {installer!r}, which must exist or be 'none'",
        )
    if plan.desktop.id == "cinnamon":
        # The panel's printers applet runs them; without lpstat its helper dies at every login.
        missing = _fact(result, "printer_commands_missing")
        c.expect(missing == "none", f"programs Cinnamon's printers applet runs, missing: {missing!r}, expected 'none'")
    if plan.base.id == "ubuntu":
        # The last report wins; "running" means it had not finished when the VM stopped.
        verdicts = _facts(result, "casper_md5check")
        verdict = verdicts[-1] if verdicts else None
        c.expect(verdict in ("pass", "running"), f"casper's medium check: {verdict!r}, expected 'pass' (or still 'running')")


def _check_extras(c: _Collector, plan: Plan, result: dict, where: str, *, installed: bool) -> None:
    """The spec's own packages, files and scripts (bootcheck's extra_* and *_script facts)."""
    spec = plan.spec
    packages = sorted(_facts(result, "extra_package"))
    for name in spec.packages:
        c.expect(f"{name}=yes" in packages, f"{where}package {name} is installed (found {packages})")
    files = set(_facts(result, "extra_file"))
    for f in spec.files:
        c.expect(f"{f.dest}={file_sha256(f.src)}" in files, f"{where}{f.dest} holds the spec's {f.src.name}")
    built = set(_facts(result, "user_build"))
    for repo in spec.repos:
        c.expect(f"repo {repo.url} {repo.commit} ok" in built, f"{where}repo {repo.slug} was built in at {repo.commit[:12]}")
    for name in script_names(spec.scripts.build):
        c.expect(f"build {name} ok" in built, f"{where}build script {name} ran")
    logins = sorted(_facts(result, "first_login_script"))
    for name in script_names(spec.scripts.first_login):
        c.expect(f"{name}=0" in logins, f"{where}first-login script {name} ran and succeeded (found {logins})")
    if installed:
        boots = sorted(_facts(result, "first_boot_script"))
        for name in script_names(spec.scripts.first_boot):
            c.expect(f"{name}=0" in boots, f"{where}first-boot script {name} ran and succeeded (found {boots})")


def _same_url(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


def _check_settings(c: _Collector, plan: Plan, result: dict, where: str, *, live: bool) -> None:
    """The spec's settings, firefox and kiosk, as the running system has them."""
    spec = plan.spec
    s = spec.settings
    kiosk = plan.kiosk_app is not None
    if live:
        # An installed system has the name its installer was given.
        c.expect(_fact(result, "hostname") == plan.hostname, f"{where}computer name is {_fact(result, 'hostname')!r}, expected {plan.hostname!r}")
    if s.language:
        want = f"{s.language}.UTF-8"
        c.expect(_fact(result, "system_locale") == want, f"{where}system locale is {_fact(result, 'system_locale')!r}, expected {want!r}")
        lang = _fact(result, "session_lang") or ""
        c.expect(lang.lower().replace("utf8", "utf-8") == want.lower(), f"{where}the session runs in {lang!r}, expected {want!r}")
        if not kiosk:
            translation = _fact(result, "shell_translation") or ""
            c.expect(translation.startswith("/"), f"{where}the desktop shell has its words in {s.language} (catalog: {translation!r})")
    if s.timezone:
        c.expect(_same_zone(_fact(result, "timezone"), s.timezone), f"{where}time zone is {_fact(result, 'timezone')!r}, expected {s.timezone!r}")
    if s.keyboard:
        c.expect(_fact(result, "keyboard_system") == s.keyboard, f"{where}system keyboard layout is {_fact(result, 'keyboard_system')!r}, expected {s.keyboard!r}")
        c.expect(_fact(result, "keyboard_session") == s.keyboard, f"{where}the session types with layout {_fact(result, 'keyboard_session')!r}, expected {s.keyboard!r}")
    states = dict(f.split("=", 1) for f in _facts(result, "hidden_app") if "=" in f)
    for name in s.hidden_apps:
        c.expect(states.get(name) in ("hidden", "absent"), f"{where}menu entry {name} is not shown ({states.get(name)!r})")
    if plan.dock and not kiosk:
        want = " ".join(plan.panel_pins)
        c.expect(_fact(result, "dock_apps") == want, f"{where}the dock pins {want!r} (found {_fact(result, 'dock_apps')!r})")
    policies = firefox_policies_text(plan)
    if policies is not None:
        digest = hashlib.sha256(policies.encode("utf-8")).hexdigest()
        c.expect(_fact(result, "firefox_policies") == digest, f"{where}Firefox's system policies are the spec's (found {_fact(result, 'firefox_policies')!r})")
    if kiosk:
        c.expect(_fact(result, "desktop_shells") == "none", f"{where}kiosk mode runs no desktop shell (running: {_fact(result, 'desktop_shells')!r})")
        apps = (_fact(result, "kiosk_apps") or "").split()
        c.expect(plan.kiosk_app.flatpak in apps, f"{where}kiosk mode shows {plan.kiosk_app.flatpak} (running apps: {apps})")
        if plan.kiosk_app.id == "firefox" and spec.firefox is not None:
            opened = _facts(result, "firefox_open")
            if spec.firefox.homepage:
                c.expect(any(_same_url(u, spec.firefox.homepage) for u in opened),
                         f"{where}Firefox opened the home page {spec.firefox.homepage} (open: {opened})")
            marks = _facts(result, "firefox_bookmark")
            for b in spec.firefox.bookmarks:
                c.expect(any(_same_url(u, b.url) for u in marks), f"{where}Firefox has the bookmark {b.name} ({b.url}; found {marks})")


def _check_flatpak_runs(c: _Collector, plan: Plan, result: dict, where: str) -> None:
    """Every Flatpak app starts as the session's user (its sandbox works).
    Kiosk mode checks its own app instead."""
    if not plan.apps or plan.kiosk_app is not None:
        return
    runs = dict(r.split("=", 1) for r in _facts(result, "flatpak_runs") if "=" in r)
    for app in plan.apps:
        got = runs.get(app.flatpak)
        c.expect(got == "ok", f"{where}Flatpak {app.flatpak} ({app.name}) starts in the session ({got!r})")


def _check_not_blank(c: _Collector, mode_dir: Path, result: dict, what: str = "the kiosk's screen") -> None:
    best = None
    measured = []
    for name in result.get("screenshots") or []:
        try:
            share, colours = screen_variety(read_png(mode_dir / name))
        except (ImageError, OSError) as exc:
            c.expect(False, f"screenshot {name} is unreadable: {exc}")
            continue
        measured.append(f"{name}: {share:.0%} one colour, {colours} colours")
        if share < BLANK_SHARE and colours >= MIN_COLOURS:
            best = name
    c.expect(best is not None, f"{what} shows something (needs under {BLANK_SHARE:.0%} one colour and {MIN_COLOURS}+ colours; "
             f"measured {', '.join(measured) or 'no screenshots'})")


def _session_shell(plan: Plan) -> str:
    # Kiosk mode: Cage, not a desktop.
    return "cage" if plan.kiosk_app is not None else plan.desktop.shell_process


def _check_shell_ran(c: _Collector, plan: Plan, result: dict, where: str, place: str) -> None:
    """The desktop shell stayed up from login until the test ended, and nothing
    crashed meanwhile (bootcheck's shell_after_settle, shell_watch,
    shell_crashed, shell_restarted and crash_report facts)."""
    shell = _session_shell(plan)
    after = _fact(result, "shell_after_settle")
    errors = _facts(result, "session_error")
    c.expect(
        after == shell,
        f"{where}desktop shell still running 30 s after login: {after!r}, expected {shell!r}"
        + (f"; session errors: {' | '.join(errors)}" if errors else ""),
    )
    # bootcheck goes on watching the shell until the VM is stopped after the
    # last screenshot, and says so if it dies (or Cinnamon falls back) later.
    crashed = _fact(result, "shell_crashed")
    c.expect(
        _fact(result, "shell_watch") == shell and crashed is None,
        f"{where}desktop shell kept running until the test ended (watched: {_fact(result, 'shell_watch')!r}"
        + (f", crashed {crashed} s after login" if crashed is not None else "")
        + ")"
        + (f"; session errors: {' | '.join(errors)}" if errors and crashed is not None else ""),
    )
    # One that crashed and came back (the user logged in again) is running too, as another process.
    restarted = _fact(result, "shell_restarted")
    c.expect(
        restarted is None,
        f"{where}desktop shell is still the one that started at login"
        + (f" (restarted: {restarted})" if restarted else "")
        + (f"; session errors: {' | '.join(errors)}" if errors and restarted else ""),
    )
    # Ubuntu tells the user about each one ("... has experienced an internal error").
    crashes = _facts(result, "crash_report")
    c.expect(not crashes, f"{where}nothing crashed {place}" + (f" (crash reports: {' | '.join(crashes)})" if crashes else ""))


def check_session(plan: Plan, results: Path) -> list[Outcome]:
    spec = plan.spec
    c = _Collector("session")
    mode_dir = results / "modes" / SESSION_MODE
    result = _load(mode_dir / "result.json")
    if result is None:
        c.expect(False, f"{SESSION_MODE}: result.json is missing or not valid JSON")
        return c.outcomes
    c.expect(result.get("outcome") == "session", f"{SESSION_MODE}: desktop session came up (outcome {result.get('outcome')!r})")
    pretty = _fact(result, "os_pretty_name") or ""
    prefix = f"{spec.name} {spec.version} (based on "
    c.expect(pretty.startswith(prefix), f"PRETTY_NAME is {pretty!r}, expected it to start with {prefix!r}")
    c.expect(_fact(result, "image_id") == spec.id, f"IMAGE_ID is {_fact(result, 'image_id')!r}, expected {spec.id!r}")
    c.expect(
        _fact(result, "image_version") == spec.version,
        f"IMAGE_VERSION is {_fact(result, 'image_version')!r}, expected {spec.version!r}",
    )
    # CI names each build (build.yml's build_id); a build without one has none to check.
    build_id = (_load(results / "meta.json") or {}).get("build_id")
    if build_id:
        c.expect(_fact(result, "build_id") == build_id, f"BUILD_ID is {_fact(result, 'build_id')!r}, expected this build's {build_id!r}")
    kiosk = plan.kiosk_app is not None
    # Kiosk mode: Cage, not a desktop; the installer is in the boot menu only.
    shell = _session_shell(plan)
    c.expect(_fact(result, "shell") == shell, f"desktop shell is {_fact(result, 'shell')!r}, expected {shell!r}")
    if kiosk:
        c.expect(_fact(result, "session_user") == KIOSK_USER, f"kiosk mode runs as {KIOSK_USER} (session user {_fact(result, 'session_user')!r})")
    else:
        c.expect(_fact(result, "installer_icon") == "desktop", f"the live desktop shows the installer (installer_icon {_fact(result, 'installer_icon')!r})")
        if plan.base.id == "ubuntu" and plan.desktop.id == "gnome":
            # Ubuntu's desktop icons (DING) start a launcher only when it is
            # trusted and executable; otherwise a double-click says "untrusted".
            launcher = _fact(result, "installer_launcher") or ""
            c.expect(launcher.startswith("trusted=true mode=7"), f"a double-click on the installer's desktop launcher starts it (installer_launcher {launcher!r})")
            # The icons themselves, the launcher's among them, are drawn by DING.
            icons = _fact(result, "desktop_icons")
            logs = _facts(result, "desktop_icons_log")
            c.expect(
                icons == "running",
                f"the desktop's icons are drawn (DING running; desktop_icons {icons!r})" + (f"; log: {' | '.join(logs)}" if logs else ""),
            )
        # The installer's window lists disks as the live user, through sudo -n; the
        # boot medium itself is always among them.
        listed = _fact(result, "installer_disks") or ""
        c.expect(listed.isdigit() and int(listed) >= 1, f"the installer's window can list the disks as the live user (installer_disks {listed!r})")
    c.expect(_fact(result, "first_login_wizard") == "none", f"no upstream welcome wizard opens in the live session (running: {_fact(result, 'first_login_wizard')!r})")
    # Kiosk mode shows one app full screen: no desktop, so no look to load.
    if plan.spec.branding.look == "linuxlive" and not kiosk:
        c.expect(_fact(result, "look") == "whole", f"the look's theme, applets and menu are loaded (look {_fact(result, 'look')!r})")
        c.expect(_fact(result, "welcome_window") == "open", f"the look's welcome window opens at login (welcome_window {_fact(result, 'welcome_window')!r})")
    _check_shell_ran(c, plan, result, "", "in the live session")
    c.expect(
        _fact(result, "plymouth_theme") == "linuxlive",
        f"Plymouth theme is {_fact(result, 'plymouth_theme')!r}, expected 'linuxlive'",
    )
    packed = (_fact(result, "initrd_plymouth_themes") or "").split()
    c.expect("linuxlive" in packed, f"initramfs carries the linuxlive boot splash (themes packed: {packed})")
    # By content, not name: Debian's plymouth hook packs its own logo as watermark.png.
    watermark = _fact(result, "initrd_watermark")
    c.expect(watermark == "logo", f"the boot splash in the initramfs draws the distro's logo (initrd_watermark {watermark!r})")
    splash = plan.spec.branding.splash
    if splash:
        # The spec's own splash: the script module, and everything it draws, where the first boot stage can load it.
        module = _fact(result, "plymouth_module")
        c.expect(module == "script", f"boot splash theme uses the script module (plymouth_module {module!r})")
        files = set((_fact(result, "initrd_splash_files") or "").split())
        plugins = set((_fact(result, "initrd_plymouth_plugins") or "").split())
        wanted = {"linuxlive.plymouth", "linuxlive.script", "watermark.png", *(p.name for p in splash.images)}
        missing = sorted(wanted - files) + ([] if "script" in plugins else ["the script plugin"])
        c.expect(
            not missing,
            "initramfs carries the boot splash script, its images and the script plugin"
            + (f" (missing: {', '.join(missing)}; plugins: {sorted(plugins)})" if missing else f" ({len(wanted)} files, plugins: {sorted(plugins)})"),
        )
    if plan.base.id == "ubuntu":
        # Ubuntu shows a separate text-mode splash when early graphics are missing.
        c.expect(
            _fact(result, "plymouth_text_theme") == "linuxlive-text",
            f"text-mode splash is {_fact(result, 'plymouth_text_theme')!r}, expected 'linuxlive-text'",
        )
        c.expect(
            "linuxlive-text" in packed and "ubuntu-text" not in packed,
            f"initramfs carries the linuxlive text splash and not Ubuntu's (themes packed: {packed})",
        )
    installed = set(_facts(result, "flatpak"))
    for app in plan.apps:
        c.expect(app.flatpak in installed, f"Flatpak {app.flatpak} ({app.name}) is installed")
    _check_extras(c, plan, result, "", installed=False)
    _check_settings(c, plan, result, "", live=True)
    _check_flatpak_runs(c, plan, result, "")
    if plan.base.id == "fedora":
        c.expect(_fact(result, "selinux") == "Enforcing", f"SELinux is {_fact(result, 'selinux')!r}, expected 'Enforcing'")
    _check_upstream_branding(c, plan, result)
    _check_live_session(c, plan, result)
    if kiosk:
        _check_not_blank(c, mode_dir, result)
        return c.outcomes

    try:
        around = None  # the screen's size, when only the part around the welcome window counts
        if spec.branding.look == "linuxlive" and result.get("screenshots"):
            _fmt, *size = image_info(mode_dir / result["screenshots"][0])
            around = (size[0], size[1]) if size[0] > WELCOME_BOX[0] and size[1] > WELCOME_BOX[1] else None
        kind, ref = wallpaper_reference(spec, around)
    except (ImageError, OSError) as exc:
        c.expect(False, f"could not measure the wallpaper: {exc}")
        return c.outcomes
    if kind == "palette":
        # A flat pale screen would match a pale palette too; the desktop must show more.
        _check_not_blank(c, mode_dir, result, "the desktop")
    best = 0.0
    measured = []
    for name in result.get("screenshots") or []:
        try:
            shot, step = read_png(mode_dir / name), 4
            if around:
                shot, step = outside_middle(shot, around, WELCOME_BOX), 1
            fraction = hue_fraction(shot, ref, step=step) if kind == "hue" else palette_fraction(shot, ref, step=step)  # type: ignore[arg-type]
        except (ImageError, OSError) as exc:
            c.expect(False, f"screenshot {name} is unreadable: {exc}")
            continue
        measured.append(f"{name}={fraction:.2f}")
        best = max(best, fraction)
    seen = (', '.join(measured) or 'no screenshots') + (' around the welcome window' if around else '')
    if kind == "hue":
        c.expect(best >= HUE_THRESHOLD, f"wallpaper hue {ref:.0f} deg covers {best:.0%} of the best screenshot (needs {HUE_THRESHOLD:.0%}; measured {seen})")
    else:
        c.expect(best >= PALETTE_THRESHOLD, f"the pale wallpaper's {len(ref)} main colours cover {best:.0%} of the best screenshot "  # type: ignore[arg-type]
                 f"(needs {PALETTE_THRESHOLD:.0%}; measured {seen})")
    return c.outcomes


INSTALL_MODES = ("install", "installed-uefi-sb", "installed-bios")
TEST_USER = "tester"  # what scripts/boottest.py's unattended install creates


def check_install(plan: Plan, results: Path) -> list[Outcome]:
    """The installer: the unattended install onto a blank disk, then that disk
    booted alone under UEFI with Secure Boot and under BIOS. Fedora installs
    from the image the build published (meta.json's image); a build that
    published none installs from the stick, from a BIOS start too."""
    c = _Collector("install")
    fedora = plan.base.id == "fedora"
    image = (_load(results / "meta.json") or {}).get("image")
    stick = fedora and not image
    if stick:
        image = f"localhost/linuxlive/{plan.spec.id}:installed"
    modes = results / "modes"
    install = _load(modes / "install" / "result.json")
    if install is None:
        c.expect(False, "install: result.json is missing or not valid JSON")
        return c.outcomes
    error = _fact(install, "install_error")
    if not c.expect(install.get("outcome") == "installed",
                    f"install: the unattended install finished (outcome {install.get('outcome')!r})" + (f"; installer: {error}" if error else "")):
        return c.outcomes
    live = _load(modes / SESSION_MODE / "result.json") or {}
    uefi = _load(modes / "installed-uefi-sb" / "result.json")
    if uefi is None:
        c.expect(False, "installed-uefi-sb: result.json is missing or not valid JSON")
    else:
        c.expect(uefi.get("outcome") == "session", f"installed-uefi-sb: the installed disk boots to the desktop (outcome {uefi.get('outcome')!r})")
        c.expect(_fact(uefi, "boot_medium") == "disk", f"installed-uefi-sb: started from the disk, not the ISO (boot_medium {_fact(uefi, 'boot_medium')!r})")
        c.expect(_fact(uefi, "secureboot") == "1", f"installed-uefi-sb: Secure Boot on (guest reports {_fact(uefi, 'secureboot')!r})")
        if fedora:
            # composefs: an overlay at /, on the xfs bootc made at /sysroot.
            c.expect(_fact(uefi, "root_fstype") == "overlay" and _fact(uefi, "sysroot_fstype") == "xfs",
                     f"installed-uefi-sb: composefs root on xfs (/ is {_fact(uefi, 'root_fstype')!r}, /sysroot is {_fact(uefi, 'sysroot_fstype')!r})")
        else:
            c.expect(_fact(uefi, "root_fstype") == "ext4", f"installed-uefi-sb: root file system is {_fact(uefi, 'root_fstype')!r}, expected 'ext4'")
        if fedora:
            c.expect(_fact(uefi, "bootc_image") == image, f"installed-uefi-sb: a bootc system updating from {image!r} (bootc status: {_fact(uefi, 'bootc_image')!r})")
            # From the stick: a local image name, which Discover does not try to reach.
            transport = "containers-storage" if stick else "registry"
            c.expect(_fact(uefi, "bootc_transport") == transport,
                     f"installed-uefi-sb: the image's transport is {transport!r} (bootc status: {_fact(uefi, 'bootc_transport')!r})")
            # Plymouth draws the splash only for a kernel started with rhgb (the image's kargs.d).
            cmdline = (_fact(uefi, "cmdline") or "").split()
            c.expect("rhgb" in cmdline, f"installed-uefi-sb: the installed system starts with the boot splash (rhgb in cmdline {' '.join(cmdline)!r})")
        else:
            c.expect(_fact(uefi, "casper_installed") == "no", f"installed-uefi-sb: casper removed (casper_installed {_fact(uefi, 'casper_installed')!r})")
            if plan.base.live_boot == "live-boot":
                left = _fact(uefi, "live_boot_packages")
                c.expect(left == "none", f"installed-uefi-sb: live-boot and live-config removed (still installed: {left!r})")
            # Debian's GRUB passes only "quiet"; the installer adds splash.
            cmdline = (_fact(uefi, "cmdline") or "").split()
            c.expect("splash" in cmdline, f"installed-uefi-sb: the installed system starts with the boot splash (splash in cmdline {' '.join(cmdline)!r})")
            watermark = _fact(uefi, "initrd_watermark")
            c.expect(watermark == "logo", f"installed-uefi-sb: the installed system's boot splash draws the distro's logo (initrd_watermark {watermark!r})")
        c.expect("loglevel=3" in cmdline, f"installed-uefi-sb: the kernel's errors stay off the boot screen (loglevel=3 in cmdline {' '.join(cmdline)!r})")
        c.expect(_fact(uefi, "login_users") == TEST_USER, f"installed-uefi-sb: the only login user is {TEST_USER!r} (found {_fact(uefi, 'login_users')!r})")
        session_user = KIOSK_USER if plan.kiosk_app else TEST_USER
        c.expect(_fact(uefi, "session_user") == session_user, f"installed-uefi-sb: logged in as {session_user!r} (session user {_fact(uefi, 'session_user')!r})")
        if plan.spec.settings.autologin:
            # The install left automatic login to the spec (boottest.py --autoinstall-autologin spec).
            c.expect(_fact(uefi, "autologin_users") == TEST_USER,
                     f"installed-uefi-sb: the spec's automatic login is on for {TEST_USER!r} (login screen logs in: {_fact(uefi, 'autologin_users')!r})")
        c.expect(_fact(uefi, "os_name") == plan.spec.name, f"installed-uefi-sb: os-release NAME is {_fact(uefi, 'os_name')!r}")
        # The installed desktop is the one people keep: its shell must stay up too
        # (Cinnamon's fallback-mode dialog is all that is left when it does not).
        _check_shell_ran(c, plan, uefi, "installed-uefi-sb: ", "on the installed desktop")
        c.expect(_fact(uefi, "first_login_wizard") == "none", f"installed-uefi-sb: no first-login welcome wizard opens (running: {_fact(uefi, 'first_login_wizard')!r})")
        if plan.spec.branding.look == "linuxlive" and plan.kiosk_app is None:
            c.expect(_fact(uefi, "look") == "whole", f"installed-uefi-sb: the look's theme, applets and menu are loaded (look {_fact(uefi, 'look')!r})")
            c.expect(_fact(uefi, "welcome_window") == "open", f"installed-uefi-sb: the look's welcome window opens at login (welcome_window {_fact(uefi, 'welcome_window')!r})")
        c.expect(_fact(uefi, "installer_icon") != "desktop", f"installed-uefi-sb: no installer on the installed desktop (installer_icon {_fact(uefi, 'installer_icon')!r})")
        apps = sorted(_facts(live, "flatpak"))
        c.expect(sorted(_facts(uefi, "flatpak")) == apps, f"installed-uefi-sb: the live session's apps are installed ({sorted(_facts(uefi, 'flatpak'))} vs {apps})")
        for key in ("failed_units", "failed_units_after_settle"):
            c.expect((_fact(uefi, key) or "").strip() == "none",
                     f"installed-uefi-sb: no failed systemd units ({key}: {_fact(uefi, key)!r}); logs: {' | '.join(_facts(uefi, 'failed_unit_log'))}")
        _check_extras(c, plan, uefi, "installed-uefi-sb: ", installed=True)
        _check_settings(c, plan, uefi, "installed-uefi-sb: ", live=False)
        _check_flatpak_runs(c, plan, uefi, "installed-uefi-sb: ")
    if not plan.arch.bios:
        return c.outcomes
    bios = _load(modes / "installed-bios" / "result.json")
    if bios is None:
        c.expect(False, "installed-bios: result.json is missing or not valid JSON")
    else:
        c.expect(bios.get("outcome") in ("booted", "session"), f"installed-bios: the installed disk boots under BIOS (outcome {bios.get('outcome')!r})")
        c.expect(_fact(bios, "firmware") == "bios" and _fact(bios, "boot_medium") == "disk",
                 f"installed-bios: BIOS firmware, started from the disk (firmware {_fact(bios, 'firmware')!r}, boot_medium {_fact(bios, 'boot_medium')!r})")
    if stick:
        made = _load(modes / "install-bios" / "result.json") or {}
        c.expect(made.get("outcome") == "installed", f"install-bios: the install from a BIOS start finished (outcome {made.get('outcome')!r}; installer: {_fact(made, 'install_error')})")
        again = _load(modes / "installed-from-bios" / "result.json") or {}
        c.expect(again.get("outcome") in ("booted", "session") and _fact(again, "firmware") == "bios" and _fact(again, "boot_medium") == "disk",
                 f"installed-from-bios: the disk it made boots under BIOS (outcome {again.get('outcome')!r}, boot_medium {_fact(again, 'boot_medium')!r})")
    return c.outcomes


PERSIST_MODES = ("persist-1", "persist-2")


def check_persistence(plan: Plan, results: Path) -> list[Outcome]:
    """Persistence: one stick booted twice. The first boot saves to the
    partition casper made; the second finds the system's and the user's
    markers from the first. A spec without persistence has nothing to check."""
    c = _Collector("persistence")
    if not plan.spec.persistence:
        return c.outcomes
    first = _load(results / "modes" / "persist-1" / "result.json")
    second = _load(results / "modes" / "persist-2" / "result.json")
    for mode, result in zip(PERSIST_MODES, (first, second)):
        if not c.expect(result is not None, f"{mode}: result.json is present"):
            return c.outcomes
        c.expect(result.get("outcome") == "session", f"{mode}: the live desktop came up from the stick (outcome {result.get('outcome')!r})")
        cmdline = (_fact(result, "cmdline") or "").split()
        c.expect("persistent" in cmdline or "persistence" in cmdline,
                 f"{mode}: the default boot entry saves changes (cmdline {' '.join(cmdline)!r})")
        partition = _fact(result, "persistence_partition") or "none"
        log = _fact(result, "persistence_log")
        c.expect(partition != "none", f"{mode}: the partition changes are saved to is on the stick ({partition!r})"
                 + (f"; linuxlive-persistence: {log}" if log else ""))
    c.expect(_fact(first, "persistence_seen") == "none", f"persist-1: a new stick has nothing saved yet ({_fact(first, 'persistence_seen')!r})")
    boot_one = _fact(first, "boot_id")
    c.expect(bool(boot_one) and _fact(second, "persistence_seen") == boot_one,
             f"persist-2: the system kept what the first boot wrote (saw {_fact(second, 'persistence_seen')!r}, first boot {boot_one!r})")
    c.expect(bool(boot_one) and _fact(second, "persistence_home_seen") == boot_one,
             f"persist-2: the user's files were kept (saw {_fact(second, 'persistence_home_seen')!r}, first boot {boot_one!r})")
    c.expect(_fact(second, "boot_id") != boot_one, "persist-2 is a second boot, not the first one again")
    return c.outcomes


def verify_results(
    spec: Spec,
    results: Path,
    checks=CHECKS,
    *,
    expect_commit: str | None = None,
    catalog: Catalog | None = None,
) -> list[Outcome]:
    unknown = set(checks) - set(CHECKS)
    if unknown:
        raise ValueError(f"unknown checks: {', '.join(sorted(unknown))}")
    results = Path(results)
    # Which of the spec's ISOs these results are for (meta.json; older runs built amd64 only).
    arch = (_load(results / "meta.json") or {}).get("arch") or "amd64"
    plan = plan_build(spec, catalog or load_catalog(), arch)
    outcomes = check_meta(spec, results, expect_commit)
    if "iso" in checks:
        outcomes += check_iso(plan, results)
    if "boot" in checks:
        outcomes += check_boot(spec, results, plan.arch.name)
    if "session" in checks:
        outcomes += check_session(plan, results)
    if "install" in checks:
        outcomes += check_install(plan, results)
    if "persistence" in checks:
        outcomes += check_persistence(plan, results)
    return outcomes
