"""verify_results against synthetic CI results: one good run, then one break each."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import random
from pathlib import Path

import pytest

from linuxlive.spec import load_spec
from linuxlive.png import Image, write_png
from linuxlive.verify import BOOT_MODES, SECURE_BOOT_MODE, SESSION_MODE, _same_zone, verify_results
from tests.conftest import EXAMPLES, PINK, solid_png, tiny_jpeg

COMMIT = "0123456789abcdef0123456789abcdef01234567"
GB = 1 << 30
REPO_COMMIT = "7de84ed49850a29bc2fce32d66d0d83509b99daf"
MOTD_SHA = hashlib.sha256((EXAMPLES / "assets/extras/motd").read_bytes()).hexdigest()


def iso_report(layout: str) -> dict:
    payload = {
        "casper": {"casper/filesystem.squashfs": 3 * GB, "casper/vmlinuz": 15 << 20, "casper/initrd": 80 << 20},
        "liveos": {"LiveOS/squashfs.img": 3 * GB, "live/vmlinuz": 15 << 20, "live/initrd.img": 80 << 20},
        "live": {"live/filesystem.squashfs": 3 * GB, "live/vmlinuz": 15 << 20, "live/initrd.img": 80 << 20},
    }[layout]
    return {
        "volume_id": "TESTOS_0_1",
        "el_torito": {"present": True, "bios": True, "efi": True, "entries": []},
        "mbr": {"signature": True, "partitions": []},
        "gpt": {"present": True, "esp": {"index": 2, "first_lba": 100, "last_lba": 200}, "partitions": 2},
        "files": {
            ".disk/info": 50,
            "boot/grub/grub.cfg": 900,
            "boot/grub/i386-pc/eltorito.img": 30000,
            "EFI/BOOT/BOOTX64.EFI": 950_000,
            "EFI/BOOT/grubx64.efi": 2_500_000,
            "EFI/BOOT/mmx64.efi": 850_000,
            **payload,
        },
        "md5sum": (
            {"entries": 312, "mismatched": [], "missing": [], "unlisted": ["boot.catalog", "boot/grub/i386-pc/eltorito.img"]}
            if layout == "casper"
            else None
        ),
    }


PRETTY_NAMES = {
    "ubuntu": "TestOS 0.1 (based on Ubuntu 26.04 LTS)",
    "debian": "TestOS 0.1 (based on Debian GNU/Linux 13 (trixie))",
    "fedora": "TestOS 0.1 (based on Fedora Linux 44 (Kinoite))",
}
LAYOUTS = {"ubuntu": "casper", "debian": "live", "fedora": "liveos"}


def boot_result(mode: str, base: str, *, session: bool) -> dict:
    facts = {
        "os_name": ["TestOS"],
        "os_pretty_name": [PRETTY_NAMES[base]],
        "image_id": ["testos"],
        "image_version": ["0.1"],
        "build_id": ["2026.10.15.7"],
        "firmware": ["bios" if mode.startswith("bios") else "uefi"],
        "secureboot": ["1" if mode == SECURE_BOOT_MODE else "0"],
        "plymouth_theme": ["linuxlive"],
        "plymouth_text_theme": ["linuxlive-text" if base == "ubuntu" else "text"],
        "initrd_plymouth_themes": ["linuxlive linuxlive-text spinner" if base == "ubuntu" else "details linuxlive text"],
        "initrd_watermark": ["logo"],
        "selinux": ["Enforcing" if base == "fedora" else "absent"],
        "flatpak": ["org.mozilla.firefox", "org.videolan.VLC"],
        "hostname": ["testos"],
        "issue": ["\\S" if base == "fedora" else "TestOS 0.1 \\n \\l"],
    }
    if base == "ubuntu":
        facts["dock_show_apps_icon"] = ["generic"]
    if base == "fedora":
        facts["fedora_logo_packages"] = ["none"]
    markers = ["LINUXLIVE_BOOTCHECK_START", "LINUXLIVE_BOOTED"]
    if session:
        facts["shell"] = ["gnome-shell" if base == "ubuntu" else "plasmashell"]
        facts["shell_after_settle"] = facts["shell"]
        facts["shell_watch"] = facts["shell"]
        facts["failed_units"] = ["none"]
        facts["failed_units_after_settle"] = ["none"]
        facts["update_notifiers"] = ["none"]
        facts["gnome_software_updates"] = ["false" if base == "ubuntu" else "absent"]
        facts["installer_icon"] = ["desktop"]
        facts["installer_disks"] = ["1"]
        facts["first_login_wizard"] = ["none"]
        facts["flatpak_runs"] = ["org.mozilla.firefox=ok", "org.videolan.VLC=ok"]
        if base == "ubuntu":
            facts["casper_md5check"] = ["pass"]
            facts["installer_launcher"] = ["trusted=true mode=755"]
            facts["desktop_icons"] = ["running"]
        if base != "ubuntu":  # TestOS on Debian and Fedora is KDE
            facts["kde_launcher_icon"] = ["linuxlive-logo"]
            facts["plasma_welcome_installer"] = ["none"]
        # The TestOS examples' own packages, file, build steps and first-login script.
        facts["extra_package"] = ["htop=yes"] + (["dnsutils=yes"] if base == "debian" else [])
        facts["extra_file"] = [f"/etc/motd={MOTD_SHA}"]
        facts["user_build"] = [f"repo https://github.com/Eric-Ness/linuxlive {REPO_COMMIT} ok", "build 10-build.sh ok"]
        facts["first_login_script"] = ["10-first-login.sh=0"]
        markers.append("LINUXLIVE_SESSION_READY")
    return {
        "mode": mode,
        "outcome": "session" if session else "booted",
        "markers": markers,
        "facts": facts,
        "screenshots": ["screenshot-1.png"] if session else [],
    }


FEDORA_IMAGE = "ghcr.io/eric-ness/linuxlive/testos-fedora:latest"


def make_results(root: Path, base: str = "ubuntu") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    meta = {"commit": COMMIT, "base": base, "spec": f"examples/testos-{base}.yaml", "build_id": "2026.10.15.7"}
    if base == "fedora":
        meta["image"] = FEDORA_IMAGE
    (root / "meta.json").write_text(json.dumps(meta))
    (root / "iso.json").write_text(json.dumps(iso_report(LAYOUTS[base])))
    for mode in BOOT_MODES:
        mode_dir = root / "modes" / mode
        mode_dir.mkdir(parents=True)
        session = mode == SESSION_MODE
        (mode_dir / "result.json").write_text(json.dumps(boot_result(mode, base, session=session)))
        if session:
            # A screenshot filled with the wallpaper colour.
            solid_png(mode_dir / "screenshot-1.png", 160, 100, PINK)
    # The installer: an unattended install, then the installed disk alone.
    live = boot_result(SESSION_MODE, base, session=True)
    installed = boot_result("uefi-sb-cd", base, session=True)
    installed["mode"] = "installed-uefi-sb"
    installed["facts"].update(boot_medium=["disk"], login_users=["tester"], session_user=["tester"],
                              flatpak=live["facts"]["flatpak"], first_login_wizard=["none"], installer_icon=["menu-only"],
                              first_boot_script=["10-first-boot.sh=0"])
    installed["facts"].pop("installer_launcher", None)  # no launcher on the installed desktop
    if base == "ubuntu":
        installed["facts"].update(root_fstype=["ext4"], casper_installed=["no"], cmdline=["BOOT_IMAGE=/boot/vmlinuz root=UUID=0 ro quiet splash loglevel=3"])
    elif base == "debian":
        installed["facts"].update(root_fstype=["ext4"], casper_installed=["no"], live_boot_packages=["none"], cmdline=["BOOT_IMAGE=/boot/vmlinuz root=UUID=0 ro quiet splash loglevel=3"])
    else:
        installed["facts"].update(root_fstype=["overlay"], sysroot_fstype=["xfs"], bootc_image=[FEDORA_IMAGE], bootc_transport=["registry"],
                                  cmdline=["BOOT_IMAGE=(hd0,gpt2)/boot/ostree/default/vmlinuz root=UUID=0 rw rhgb quiet loglevel=3"])
    bios = boot_result("bios-usb", base, session=False)
    bios["mode"] = "installed-bios"
    bios["facts"].update(boot_medium=["disk"])
    for name, data in [("install", {"mode": "install", "outcome": "installed", "facts": {}, "markers": ["LINUXLIVE_INSTALLED"]}),
                       ("installed-uefi-sb", installed), ("installed-bios", bios)]:
        (root / "modes" / name).mkdir(parents=True)
        (root / "modes" / name / "result.json").write_text(json.dumps(data))
    return root


def load(base: str = "ubuntu"):
    return load_spec(EXAMPLES / f"testos-{base}.yaml")


def failures(outcomes):
    return [o.detail for o in outcomes if not o.ok]


def edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


@pytest.mark.parametrize("base", ["ubuntu", "debian", "fedora"])
def test_good_results_pass_every_check(tmp_path, base):
    results = make_results(tmp_path / "r", base)
    outcomes = verify_results(load(base), results, expect_commit=COMMIT)
    assert failures(outcomes) == []
    # Every boot mode, every app and the screenshot were actually looked at.
    details = " ".join(o.detail for o in outcomes)
    for mode in BOOT_MODES:
        assert f"{mode}:" in details
    assert "org.videolan.VLC" in details and "covers 100%" in details


def _set_fact(mode, key, value):
    def change(data):
        data["facts"][key] = value

    return f"modes/{mode}/result.json", change


BREAKS = {
    "the unattended install failed": (
        "modes/install/result.json",
        lambda d: d.update(outcome="install-failed", facts={"install_error": ["installing GRUB for BIOS failed"]}),
        "the unattended install finished (outcome 'install-failed'); installer: installing GRUB for BIOS failed",
    ),
    "installed system kept casper": (*_set_fact("installed-uefi-sb", "casper_installed", ["yes"]), "casper removed (casper_installed 'yes')"),
    "installed system boots without the splash": (
        *_set_fact("installed-uefi-sb", "cmdline", ["BOOT_IMAGE=/boot/vmlinuz root=UUID=0 ro quiet"]),
        "installed-uefi-sb: the installed system starts with the boot splash (splash in cmdline",
    ),
    "installed system packs another logo": (
        *_set_fact("installed-uefi-sb", "initrd_watermark", ["other"]),
        "installed-uefi-sb: the installed system's boot splash draws the distro's logo (initrd_watermark 'other')",
    ),
    "installed disk started the ISO instead": (*_set_fact("installed-uefi-sb", "boot_medium", ["live"]), "started from the disk, not the ISO (boot_medium 'live')"),
    "installed disk without Secure Boot": (*_set_fact("installed-uefi-sb", "secureboot", ["0"]), "installed-uefi-sb: Secure Boot on (guest reports '0')"),
    "installed apps missing": (*_set_fact("installed-uefi-sb", "flatpak", []), "the live session's apps are installed"),
    "spec's package missing": (*_set_fact(SESSION_MODE, "extra_package", ["htop=no"]), "package htop is installed"),
    "spec's file changed": (*_set_fact(SESSION_MODE, "extra_file", ["/etc/motd=" + "0" * 64]), "/etc/motd holds the spec's motd"),
    "build script did not run": (
        *_set_fact(SESSION_MODE, "user_build", [f"repo https://github.com/Eric-Ness/linuxlive {REPO_COMMIT} ok"]),
        "build script 10-build.sh ran",
    ),
    "repo built at another commit": (
        *_set_fact(SESSION_MODE, "user_build", ["repo https://github.com/Eric-Ness/linuxlive " + "a" * 40 + " ok", "build 10-build.sh ok"]),
        "repo Eric-Ness/linuxlive was built in at 7de84ed49850",
    ),
    "first-login script failed": (*_set_fact(SESSION_MODE, "first_login_script", ["10-first-login.sh=1"]), "first-login script 10-first-login.sh ran and succeeded"),
    "first-boot script failed": (
        *_set_fact("installed-uefi-sb", "first_boot_script", ["10-first-boot.sh=2"]),
        "installed-uefi-sb: first-boot script 10-first-boot.sh ran and succeeded",
    ),
    "installed system lost the spec's file": (*_set_fact("installed-uefi-sb", "extra_file", []), "installed-uefi-sb: /etc/motd holds"),
    "Ubuntu's welcome wizard opens on the installed desktop": (
        *_set_fact("installed-uefi-sb", "first_login_wizard", ["gnome-initial-setup"]),
        "no first-login welcome wizard opens (running: 'gnome-initial-setup')",
    ),
    "installed disk fails under BIOS": ("modes/installed-bios/result.json", lambda d: d.update(outcome="timeout"), "the installed disk boots under BIOS (outcome 'timeout')"),
    "no installer on the live desktop": (*_set_fact(SESSION_MODE, "installer_icon", ["menu-only"]), "the live desktop shows the installer (installer_icon 'menu-only')"),
    "the installer's window may not list disks": (
        *_set_fact(SESSION_MODE, "installer_disks", ["refused: sudo: a password is required"]),
        "the installer's window can list the disks as the live user (installer_disks 'refused: sudo: a password is required')",
    ),
    "results from another commit": ("meta.json", lambda d: d.update(commit="f" * 40), "results come from commit"),
    "results for another base": ("meta.json", lambda d: d.update(base="fedora"), "results are for base"),
    "the build is not the one named": (*_set_fact(SESSION_MODE, "build_id", ["2026.09.03.1"]), "BUILD_ID is '2026.09.03.1', expected this build's '2026.10.15.7'"),
    "wrong volume id": ("iso.json", lambda d: d.update(volume_id="OTHER"), "volume ID is 'OTHER'"),
    "no EFI boot entry": ("iso.json", lambda d: d["el_torito"].update(efi=False), "bootable EFI entry"),
    "no BIOS boot entry": ("iso.json", lambda d: d["el_torito"].update(bios=False), "bootable BIOS entry"),
    "no MBR signature": ("iso.json", lambda d: d["mbr"].update(signature=False), "MBR boot signature"),
    "no EFI partition": ("iso.json", lambda d: d["gpt"].update(esp=None), "GPT with an EFI system partition"),
    "squashfs missing": ("iso.json", lambda d: d["files"].pop("casper/filesystem.squashfs"), "casper/filesystem.squashfs is None"),
    "squashfs too small": ("iso.json", lambda d: d["files"].update({"casper/filesystem.squashfs": 1000}), "casper/filesystem.squashfs is 1000 bytes"),
    "no md5sum.txt": ("iso.json", lambda d: d.update(md5sum=None), "md5sum.txt is on the ISO"),
    "md5sum.txt not reported": ("iso.json", lambda d: d.pop("md5sum"), "md5sum.txt is on the ISO"),
    "a checksum does not match": (
        "iso.json",
        lambda d: d["md5sum"].update(mismatched=["casper/filesystem.squashfs"]),
        "mismatched: ['casper/filesystem.squashfs']",
    ),
    "a listed file is missing": ("iso.json", lambda d: d["md5sum"].update(missing=["casper/initrd"]), "missing: ['casper/initrd']"),
    "an empty md5sum.txt": ("iso.json", lambda d: d["md5sum"].update(entries=0), "md5sum.txt lists 0 files"),
    "a file md5sum.txt leaves out": (
        "iso.json",
        lambda d: d["md5sum"]["unlisted"].append("casper/vmlinuz"),
        "also unlisted: ['casper/vmlinuz']",
    ),
    "a mode timed out": ("modes/bios-usb/result.json", lambda d: d.update(outcome="timeout"), "bios-usb: reached userspace"),
    "Secure Boot off in the SB mode": (*_set_fact(SECURE_BOOT_MODE, "secureboot", ["0"]), "uefi-sb-cd: guest reports Secure Boot '0'"),
    "Secure Boot claimed without SB firmware": (*_set_fact("uefi-cd", "secureboot", ["1"]), "uefi-cd: guest reports Secure Boot '1'"),
    "BIOS mode booted via UEFI": (*_set_fact("bios-cd", "firmware", ["uefi"]), "bios-cd: guest reports 'uefi' firmware"),
    "wrong OS name": (*_set_fact("uefi-cd", "os_name", ["Ubuntu"]), "uefi-cd: os-release NAME is 'Ubuntu'"),
    "no desktop session": (f"modes/{SESSION_MODE}/result.json", lambda d: d.update(outcome="booted"), "desktop session came up"),
    "wrong PRETTY_NAME": (*_set_fact(SESSION_MODE, "os_pretty_name", ["Ubuntu 26.04 LTS"]), "PRETTY_NAME is 'Ubuntu 26.04 LTS'"),
    "wrong IMAGE_ID": (*_set_fact(SESSION_MODE, "image_id", ["ubuntu"]), "IMAGE_ID is 'ubuntu'"),
    "wrong desktop shell": (*_set_fact(SESSION_MODE, "shell", ["plasmashell"]), "desktop shell is 'plasmashell'"),
    "upstream boot splash": (*_set_fact(SESSION_MODE, "plymouth_theme", ["bgrt"]), "Plymouth theme is 'bgrt'"),
    "splash configured but not in the initramfs": (
        *_set_fact(SESSION_MODE, "initrd_plymouth_themes", ["bgrt spinner ubuntu-text"]),
        "initramfs carries the linuxlive boot splash",
    ),
    "upstream logo packed as the splash's watermark": (
        *_set_fact(SESSION_MODE, "initrd_watermark", ["other"]),
        "the boot splash in the initramfs draws the distro's logo (initrd_watermark 'other')",
    ),
    "Ubuntu's text splash still selected": (
        *_set_fact(SESSION_MODE, "plymouth_text_theme", ["ubuntu-text"]),
        "text-mode splash is 'ubuntu-text'",
    ),
    "Ubuntu's text splash still packed": (
        *_set_fact(SESSION_MODE, "initrd_plymouth_themes", ["linuxlive spinner ubuntu-text"]),
        "initramfs carries the linuxlive text splash and not Ubuntu's",
    ),
    "app missing": (*_set_fact(SESSION_MODE, "flatpak", ["org.mozilla.firefox"]), "Flatpak org.videolan.VLC (VLC) is installed"),
    "apps cannot start in the live session": (
        *_set_fact(SESSION_MODE, "flatpak_runs", [
            "org.mozilla.firefox=failed: bwrap: Creating new namespace failed: Permission denied error: ldconfig failed, exit status 256",
            "org.videolan.VLC=ok",
        ]),
        "Flatpak org.mozilla.firefox (Firefox) starts in the session ('failed: bwrap",
    ),
    "the second app cannot start": (
        *_set_fact(SESSION_MODE, "flatpak_runs", ["org.mozilla.firefox=ok"]),
        "Flatpak org.videolan.VLC (VLC) starts in the session (None)",
    ),
    "apps cannot start on the installed disk": (
        *_set_fact("installed-uefi-sb", "flatpak_runs", []),
        "installed-uefi-sb: Flatpak org.mozilla.firefox (Firefox) starts in the session (None)",
    ),
    "the installer's desktop launcher is untrusted": (
        *_set_fact(SESSION_MODE, "installer_launcher", ["trusted=unset mode=755"]),
        "a double-click on the installer's desktop launcher starts it (installer_launcher 'trusted=unset mode=755')",
    ),
    "the desktop's icons are not drawn": (
        f"modes/{SESSION_MODE}/result.json",
        lambda d: d["facts"].update(desktop_icons=["never up for 20 s (extension ACTIVE)"], desktop_icons_log=["ding: Gdk-CRITICAL: no display"]),
        "the desktop's icons are drawn (DING running; desktop_icons 'never up for 20 s (extension ACTIVE)'); log: ding: Gdk-CRITICAL: no display",
    ),
    "the installer's desktop launcher is not executable": (
        *_set_fact(SESSION_MODE, "installer_launcher", ["trusted=true mode=644"]),
        "a double-click on the installer's desktop launcher starts it (installer_launcher 'trusted=true mode=644')",
    ),
    "shell crashed after starting": (
        f"modes/{SESSION_MODE}/result.json",
        lambda d: d["facts"].update(shell_after_settle=["none"], session_error=["cinnamon[812]: segfault at 0 ip 00007f"]),
        "desktop shell still running 30 s after login: 'none', expected 'gnome-shell'; session errors: cinnamon[812]: segfault",
    ),
    "shell crashed after the settle check": (
        f"modes/{SESSION_MODE}/result.json",
        lambda d: d["facts"].update(shell_crashed=["64"], session_error=["systemd-coredump[990]: Process 812 (cinnamon) of user 999 dumped core."]),
        "desktop shell kept running until the test ended (watched: 'gnome-shell', crashed 64 s after login); session errors: systemd-coredump",
    ),
    "shell crashed and came back": (
        f"modes/{SESSION_MODE}/result.json",
        lambda d: d["facts"].update(shell_restarted=["pid 1830 at login, 2711 30 s later"], session_error=["gnome-shell[1830]: segfault at 0"]),
        "desktop shell is still the one that started at login (restarted: pid 1830 at login, 2711 30 s later); session errors: gnome-shell[1830]",
    ),
    "the shell left a crash report": (
        *_set_fact(SESSION_MODE, "crash_report", [
            "_usr_bin_gnome-shell.999.crash: ExecutablePath: /usr/bin/gnome-shell",
            "_usr_bin_gnome-shell.999.crash: Signal: 11",
        ]),
        "nothing crashed in the live session (crash reports: _usr_bin_gnome-shell.999.crash: ExecutablePath: /usr/bin/gnome-shell"
        " | _usr_bin_gnome-shell.999.crash: Signal: 11)",
    ),
    # Any program's crash fails the session, not just the shell's: Ubuntu shows each one to the user.
    "another program's script crashed": (
        *_set_fact(SESSION_MODE, "crash_report", [
            "_usr_share_cinnamon_applets_printers@cinnamon.org_lpstat-a.py.999.crash: ExecutablePath: /usr/share/cinnamon/applets/printers@cinnamon.org/lpstat-a.py",
            "_usr_share_cinnamon_applets_printers@cinnamon.org_lpstat-a.py.999.crash: Exception: FileNotFoundError: [Errno 2] No such file or directory: '/usr/bin/lpstat'",
        ]),
        "nothing crashed in the live session (crash reports: _usr_share_cinnamon_applets_printers@cinnamon.org_lpstat-a.py.999.crash:"
        " ExecutablePath: /usr/share/cinnamon/applets/printers@cinnamon.org/lpstat-a.py"
        " | _usr_share_cinnamon_applets_printers@cinnamon.org_lpstat-a.py.999.crash: Exception: FileNotFoundError",
    ),
    "another program dumped core": (
        *_set_fact(SESSION_MODE, "crash_report", ["systemd-coredump: Process 2051 (tracker-miner-f) of user 999 dumped core."]),
        "nothing crashed in the live session (crash reports: systemd-coredump: Process 2051 (tracker-miner-f) of user 999 dumped core.)",
    ),
    "shell not watched": (
        *_set_fact(SESSION_MODE, "shell_watch", []),
        "desktop shell kept running until the test ended (watched: None)",
    ),
    # The installed desktop's shell and crashes, as the live session's (spike 39473084794: Cinnamon's fallback mode).
    "installed desktop's shell crashed after starting": (
        "modes/installed-uefi-sb/result.json",
        lambda d: d["facts"].update(shell_after_settle=["none"], session_error=["llvmpipe-0[1410]: segfault at 708b69a3966c ip 0000708c1403e4ca"]),
        "installed-uefi-sb: desktop shell still running 30 s after login: 'none', expected 'gnome-shell'; session errors: llvmpipe-0[1410]: segfault",
    ),
    "installed desktop's shell crashed after the settle check": (
        "modes/installed-uefi-sb/result.json",
        lambda d: d["facts"].update(shell_crashed=["31"], session_error=["llvmpipe-1[1405]: segfault at 79098fe623bc ip 0000790af40db3b9"]),
        "installed-uefi-sb: desktop shell kept running until the test ended (watched: 'gnome-shell', crashed 31 s after login); session errors: llvmpipe-1[1405]",
    ),
    "installed desktop's shell crashed and came back": (
        *_set_fact("installed-uefi-sb", "shell_restarted", ["pid 1402 at login, 2311 30 s later"]),
        "installed-uefi-sb: desktop shell is still the one that started at login (restarted: pid 1402 at login, 2311 30 s later)",
    ),
    "installed desktop's shell not watched": (
        *_set_fact("installed-uefi-sb", "shell_watch", []),
        "installed-uefi-sb: desktop shell kept running until the test ended (watched: None)",
    ),
    "the installed desktop's shell left a crash report": (
        *_set_fact("installed-uefi-sb", "crash_report", [
            "_usr_bin_cinnamon.1000.crash: ExecutablePath: /usr/bin/cinnamon",
            "_usr_bin_cinnamon.1000.crash: Signal: 11",
        ]),
        "installed-uefi-sb: nothing crashed on the installed desktop (crash reports: _usr_bin_cinnamon.1000.crash: ExecutablePath: /usr/bin/cinnamon"
        " | _usr_bin_cinnamon.1000.crash: Signal: 11)",
    ),
    "another program dumped core on the installed desktop": (
        *_set_fact("installed-uefi-sb", "crash_report", ["systemd-coredump: Process 2051 (tracker-miner-f) of user 1000 dumped core."]),
        "installed-uefi-sb: nothing crashed on the installed desktop (crash reports: systemd-coredump: Process 2051 (tracker-miner-f) of user 1000 dumped core.)",
    ),
    "Ubuntu logo on the dock": (*_set_fact(SESSION_MODE, "dock_show_apps_icon", ["ubuntu"]), "dock's Show Apps icon is 'ubuntu'"),
    "dock icon not reported": (*_set_fact(SESSION_MODE, "dock_show_apps_icon", []), "dock's Show Apps icon is None"),
    "/etc/issue names Ubuntu": (*_set_fact(SESSION_MODE, "issue", ["Ubuntu 26.04 LTS \\n \\l"]), "/etc/issue begins 'Ubuntu 26.04 LTS"),
    "no screenshots": (f"modes/{SESSION_MODE}/result.json", lambda d: d.update(screenshots=[]), "measured no screenshots"),
    "a unit failed": (
        *_set_fact(SESSION_MODE, "failed_units", ["casper-md5check.service "]),
        "no failed systemd units (failed_units: 'casper-md5check.service')",
    ),
    "a unit failed after login": (
        *_set_fact(SESSION_MODE, "failed_units_after_settle", ["plymouth-start.service"]),
        "no failed systemd units (failed_units_after_settle: 'plymouth-start.service')",
    ),
    "failed units not reported": (*_set_fact(SESSION_MODE, "failed_units", []), "no failed systemd units (failed_units: None)"),
    "an update notifier starts": (
        *_set_fact(SESSION_MODE, "update_notifiers", ["update-notifier"]),
        "update notifiers in the live session: 'update-notifier'",
    ),
    "update notifiers not reported": (*_set_fact(SESSION_MODE, "update_notifiers", []), "update notifiers in the live session: None"),
    "GNOME Software checks for updates": (
        *_set_fact(SESSION_MODE, "gnome_software_updates", ["true"]),
        "GNOME Software checks for updates: 'true'",
    ),
    "GNOME Software's setting unreadable": (
        *_set_fact(SESSION_MODE, "gnome_software_updates", ["error"]),
        "GNOME Software checks for updates: 'error'",
    ),
    "casper's medium check failed": (
        *_set_fact(SESSION_MODE, "casper_md5check", ["running", "fail"]),
        "casper's medium check: 'fail'",
    ),
    "casper's medium check service failed": (
        *_set_fact(SESSION_MODE, "casper_md5check", ["failed"]),
        "casper's medium check: 'failed'",
    ),
    "casper's medium check not reported": (*_set_fact(SESSION_MODE, "casper_md5check", []), "casper's medium check: None"),
}


@pytest.mark.parametrize("case", sorted(BREAKS))
def test_each_break_is_caught(tmp_path, case):
    rel, change, expected = BREAKS[case]
    results = make_results(tmp_path / "r")
    edit_json(results / rel, change)
    found = failures(verify_results(load(), results, expect_commit=COMMIT))
    assert any(expected in f for f in found), found


@pytest.mark.parametrize(("colour", "label"), [((40, 90, 210), "blue"), ((128, 128, 128), "grey"), ((5, 5, 5), "black")])
def test_screenshot_without_the_wallpaper_fails(tmp_path, colour, label):
    results = make_results(tmp_path / "r")
    solid_png(results / "modes" / SESSION_MODE / "screenshot-1.png", 160, 100, colour)
    found = failures(verify_results(load(), results, expect_commit=COMMIT))
    assert any("covers 0% of the best screenshot" in f for f in found), (label, found)


def test_selinux_must_be_enforcing_on_fedora(tmp_path):
    results = make_results(tmp_path / "r", "fedora")
    rel, change = _set_fact(SESSION_MODE, "selinux", ["Permissive"])
    edit_json(results / rel, change)
    found = failures(verify_results(load("fedora"), results, expect_commit=COMMIT))
    assert any("SELinux is 'Permissive'" in f for f in found), found


def test_installed_fedora_must_start_with_the_splash(tmp_path):
    results = make_results(tmp_path / "r", "fedora")
    assert not failures(verify_results(load("fedora"), results, expect_commit=COMMIT))
    rel, change = _set_fact("installed-uefi-sb", "cmdline", ["BOOT_IMAGE=(hd0,gpt2)/boot/ostree/default/vmlinuz root=UUID=0 rw"])
    edit_json(results / rel, change)
    found = failures(verify_results(load("fedora"), results, expect_commit=COMMIT))
    assert any("installed system starts with the boot splash" in f for f in found), found


@pytest.mark.parametrize("base", ["ubuntu", "debian", "fedora"])
def test_installed_system_must_keep_kernel_errors_off_the_screen(tmp_path, base):
    results = make_results(tmp_path / "r", base)
    rel, change = _set_fact("installed-uefi-sb", "cmdline", ["root=UUID=0 ro quiet splash rhgb"])
    edit_json(results / rel, change)
    found = failures(verify_results(load(base), results, expect_commit=COMMIT))
    assert any("kernel's errors stay off the boot screen" in f for f in found), found


def test_fedora_image_sets_the_splash_kernel_arguments():
    # bootc install to-disk reads /usr/lib/bootc/kargs.d/*.toml from the image.
    import tomllib
    from linuxlive.compiler.common import ROOTFS_DATA
    kargs = tomllib.loads((ROOTFS_DATA / "fedora/usr/lib/bootc/kargs.d/10-linuxlive.toml").read_text())["kargs"]
    assert {"rhgb", "quiet", "loglevel=3"} <= set(kargs)


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("fedora_logo_packages", ["fedora-logos"], "Fedora logo packages installed: 'fedora-logos'"),
        ("fedora_logo_packages", [], "Fedora logo packages installed: None"),
        ("kde_launcher_icon", ["start-here"], "KDE launcher icon is 'start-here'"),
        ("kde_launcher_icon", ["none"], "KDE launcher icon is 'none'"),
        ("plasma_welcome_installer", ["missing:liveinst"], "Plasma Welcome offers installer 'missing:liveinst'"),
        ("plasma_welcome_installer", [], "Plasma Welcome offers installer None"),
        ("failed_units", ["mcelog.service "], "no failed systemd units (failed_units: 'mcelog.service')"),
    ],
)
def test_fedora_and_kde_branding_must_be_the_distros(tmp_path, key, value, expected):
    results = make_results(tmp_path / "r", "fedora")
    rel, change = _set_fact(SESSION_MODE, key, value)
    edit_json(results / rel, change)
    found = failures(verify_results(load("fedora"), results, expect_commit=COMMIT))
    assert any(expected in f for f in found), found


def test_checks_can_be_run_separately(tmp_path):
    results = make_results(tmp_path / "r")
    edit_json(results / f"modes/{SESSION_MODE}/result.json", lambda d: d.update(outcome="booted"))
    assert failures(verify_results(load(), results, ["iso", "boot"], expect_commit=COMMIT)) == []
    assert failures(verify_results(load(), results, ["session"], expect_commit=COMMIT))


def test_missing_results_fail_rather_than_pass(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    found = failures(verify_results(load(), empty, expect_commit=COMMIT))
    assert any("meta.json is missing" in f for f in found)
    assert any("iso.json is missing" in f for f in found)
    # Every boot mode, the session, and the install.
    assert sum("result.json is missing" in f for f in found) == len(BOOT_MODES) + 2


def test_unknown_check_names_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown checks: bogus"):
        verify_results(load(), make_results(tmp_path / "r"), ["iso", "bogus"])


def test_fedora_install_is_checked_against_the_published_image(tmp_path):
    results = make_results(tmp_path / "r", "fedora")
    assert failures(verify_results(load("fedora"), results, ["install"], expect_commit=COMMIT)) == []
    edit_json(results / "modes/installed-uefi-sb/result.json", lambda d: d["facts"].update(bootc_image=["ghcr.io/someone/else:latest"]))
    found = failures(verify_results(load("fedora"), results, ["install"], expect_commit=COMMIT))
    assert any("a bootc system updating from 'ghcr.io/eric-ness/linuxlive/testos-fedora:latest'" in f for f in found)


def test_fedora_install_that_kept_kde_setup_user_fails(tmp_path):
    # Round 7: KDE's own first-boot setup logged in as plasma-setup instead of the user.
    results = make_results(tmp_path / "r", "fedora")
    edit_json(results / "modes/installed-uefi-sb/result.json", lambda d: d["facts"].update(session_user=["plasma-setup"]))
    assert any("logged in as 'tester' (session user 'plasma-setup')" in f for f in failures(verify_results(load("fedora"), results, ["install"], expect_commit=COMMIT)))


def test_kde_welcome_and_a_left_over_installer_icon_fail(tmp_path):
    # Round 9: KDE's Welcome Center (Fedora's logo) opened, and Install TestOS stayed on the installed desktop.
    results = make_results(tmp_path / "r", "fedora")
    edit_json(results / f"modes/{SESSION_MODE}/result.json", lambda d: d["facts"].update(first_login_wizard=["plasma-welcome"]))
    edit_json(results / "modes/installed-uefi-sb/result.json", lambda d: d["facts"].update(installer_icon=["desktop"]))
    found = failures(verify_results(load("fedora"), results, ["session", "install"], expect_commit=COMMIT))
    assert any("no upstream welcome wizard opens in the live session (running: 'plasma-welcome')" in f for f in found)
    assert any("no installer on the installed desktop (installer_icon 'desktop')" in f for f in found)


def test_fedora_build_without_a_published_image_must_install_from_the_stick(tmp_path):
    results = make_results(tmp_path / "r", "fedora")
    edit_json(results / "meta.json", lambda d: d.pop("image"))
    edit_json(results / "modes/installed-uefi-sb/result.json",
              lambda d: d["facts"].update(bootc_image=["localhost/linuxlive/testos:installed"], bootc_transport=["containers-storage"]))

    def found():
        return failures(verify_results(load("fedora"), results, ["install"], expect_commit=COMMIT))

    assert any("install-bios: the install from a BIOS start finished" in f for f in found())
    bios = json.loads((results / "modes/installed-bios/result.json").read_text(encoding="utf-8"))
    for mode, data in (("install-bios", {"outcome": "installed", "facts": {}}), ("installed-from-bios", bios)):
        (results / "modes" / mode).mkdir()
        (results / "modes" / mode / "result.json").write_text(json.dumps(data), encoding="utf-8")
    assert found() == []
    edit_json(results / "modes/installed-from-bios/result.json", lambda d: d.update(outcome="timeout"))
    assert any("installed-from-bios: the disk it made boots under BIOS" in f for f in found())


def test_a_system_installed_from_the_stick_names_a_local_image(tmp_path):
    # v0.9.6 named it as a registry image (docker://localhost/...): Discover
    # then tried https://localhost and showed "Update Issue" every time it opened.
    results = make_results(tmp_path / "r", "fedora")
    edit_json(results / "meta.json", lambda d: d.pop("image"))
    edit_json(results / "modes/installed-uefi-sb/result.json",
              lambda d: d["facts"].update(bootc_image=["localhost/linuxlive/testos:installed"], bootc_transport=["registry"]))
    found = failures(verify_results(load("fedora"), results, ["install"], expect_commit=COMMIT))
    assert any("the image's transport is 'containers-storage' (bootc status: 'registry')" in f for f in found)


def test_failed_unit_on_the_installed_disk_fails(tmp_path):
    # Spike 47173688368: bootupd could not read bootc's record, and nothing noticed.
    results = make_results(tmp_path / "r", "fedora")
    edit_json(results / "modes/installed-uefi-sb/result.json", lambda d: d["facts"].update(failed_units=["bootloader-update.service"]))
    assert any("installed-uefi-sb: no failed systemd units" in f for f in failures(verify_results(load("fedora"), results, ["install"], expect_commit=COMMIT)))


def test_fedora_live_desktop_needs_the_installer(tmp_path):
    results = make_results(tmp_path / "r", "fedora")
    edit_json(results / f"modes/{SESSION_MODE}/result.json", lambda d: d["facts"].update(installer_icon=["menu-only"]))
    assert any("the live desktop shows the installer" in f for f in failures(verify_results(load("fedora"), results, ["session"], expect_commit=COMMIT)))


def pale_desktop(path: Path, seed: int, *, icons: bool = True) -> Path:
    """A pale, grainy wallpaper; with icons, as a desktop shows it (a dark top
    bar and a row of coloured icons)."""
    rng = random.Random(seed)
    w, h = 160, 100
    px = bytearray()
    for y in range(h):
        for x in range(w):
            v = rng.randint(-6, 6)
            rgb = (236 + v, 242 + v, 247 + v)
            if icons and y < 6:
                rgb = (30, 30, 30)
            elif icons and 10 <= y < 18 and x < 120 and (x // 8) % 2 == 0:
                rgb = ((x * 37) % 256, (x * 91) % 256, (y * 53) % 256)
            px += bytes(rgb)
    write_png(path, Image(w, h, bytes(px)))
    return path


def pale_spec(tmp_path):
    spec = load()
    wall = pale_desktop(tmp_path / "pale.png", seed=1, icons=False)
    return dataclasses.replace(spec, branding=dataclasses.replace(spec.branding, wallpaper=wall))


def test_a_pale_wallpaper_is_matched_by_its_colours(tmp_path):
    results = make_results(tmp_path / "r")
    pale_desktop(results / "modes" / SESSION_MODE / "screenshot-1.png", seed=2)
    outcomes = verify_results(pale_spec(tmp_path), results, expect_commit=COMMIT)
    assert not failures(outcomes), failures(outcomes)
    assert any("pale wallpaper" in o.detail and o.ok for o in outcomes)


@pytest.mark.parametrize(("make", "expected"), [
    (lambda p: solid_png(p, 160, 100, (233, 84, 32)), "main colours cover 0%"),     # Ubuntu's own wallpaper
    (lambda p: solid_png(p, 160, 100, (240, 244, 248)), "the desktop shows something"),  # a flat pale screen
])
def test_a_pale_wallpaper_still_catches_a_wrong_screen(tmp_path, make, expected):
    results = make_results(tmp_path / "r")
    make(results / "modes" / SESSION_MODE / "screenshot-1.png")
    found = failures(verify_results(pale_spec(tmp_path), results, expect_commit=COMMIT))
    assert any(expected in f for f in found), found


def look_desktop(path: Path, wall, window=(246, 240, 226), bar=(12, 43, 58)) -> Path:
    """A 1280 x 800 desktop of the linuxlive look at login: wallpaper wall(x, y),
    a panel along the bottom and the welcome window in the middle."""
    px = bytearray()
    for y in range(800):
        for x in range(1280):
            px += bytes(bar if y >= 742 else window if 250 <= x < 1030 and 97 <= y < 621 else wall(x, y))
    write_png(path, Image(1280, 800, bytes(px)))
    return path


def look_spec(tmp_path, wall, look="linuxlive"):
    spec = load()
    path = tmp_path / "wall.png"
    write_png(path, Image(1280, 800, b"".join(bytes(wall(x, y)) for y in range(800) for x in range(1280))))
    return dataclasses.replace(spec, branding=dataclasses.replace(spec.branding, wallpaper=path, look=look))


# Pale stripes, a tenth of them too dark to be among the main colours.
def stripes(x, y):
    return (90 + x % 160, 20, 20) if x % 40 < 4 else (236, 242, 247)


# Pale at the edges, its colour nearly all behind the welcome window.
def hidden_colour(x, y):
    return PINK if 236 <= x < 1044 and 96 <= y < 640 else (236, 242, 247)


@pytest.mark.parametrize("wall", [stripes, hidden_colour])
def test_the_welcome_window_does_not_hide_the_wallpaper_from_the_check(tmp_path, wall):
    results = make_results(tmp_path / "r")
    shot = results / "modes" / SESSION_MODE / "screenshot-1.png"
    look_desktop(shot, wall)
    found = [o for o in verify_results(look_spec(tmp_path, wall), results, ["session"], expect_commit=COMMIT) if "around the welcome window" in o.detail]
    assert [o.ok for o in found] == [True], found
    # Without the look nothing is left out, and this much covered is a failure.
    plain = verify_results(look_spec(tmp_path, wall, None), results, ["session"], expect_commit=COMMIT)
    assert any("best screenshot" in o.detail and not o.ok for o in plain)
    # Another wallpaper behind the window is still caught.
    look_desktop(shot, lambda x, y: (44, 0, 30))
    found = failures(verify_results(look_spec(tmp_path, wall), results, ["session"], expect_commit=COMMIT))
    assert any("around the welcome window" in f for f in found), found


def test_kiosk_mode_has_no_look_to_check(tmp_path):
    """Kiosk mode shows one app full screen, with no desktop: the look's theme
    and welcome window can't be there, live or installed (linuxlive-library#52)."""
    kiosk = load_spec(EXAMPLES / "kiosk-ubuntu.yaml")
    kiosk = dataclasses.replace(kiosk, desktop="cinnamon", branding=dataclasses.replace(kiosk.branding, look="linuxlive"))
    results = make_results(tmp_path / "r")
    looked = [o.detail for o in verify_results(kiosk, results, expect_commit=COMMIT) if "the look's" in o.detail]
    assert looked == []
    # Without kiosk mode, both are checked, live and installed.
    desktop = dataclasses.replace(kiosk, kiosk=None)
    looked = [o.detail for o in verify_results(desktop, results, expect_commit=COMMIT) if "the look's" in o.detail]
    assert len(looked) == 4, looked


def test_utc_has_more_than_one_name():
    assert _same_zone("Etc/UTC", "UTC") and _same_zone("UTC", "Etc/UTC") and _same_zone("Europe/Madrid", "Europe/Madrid")
    assert not _same_zone("Europe/London", "UTC") and not _same_zone(None, "UTC")


# ---- A spec's own boot splash ----

def splash_spec():
    """TestOS with the lawn darts example's splash."""
    spec = load()
    darts = load_spec(EXAMPLES / "lawndarts-ubuntu.yaml").branding.splash
    return dataclasses.replace(spec, branding=dataclasses.replace(spec.branding, splash=darts))


GOOD_SPLASH = {
    "plymouth_module": ["script"],
    "initrd_splash_files": ["bar-bg.png bar.png dart.png linuxlive.plymouth linuxlive.script watermark.png"],
    "initrd_plymouth_plugins": ["details script text"],
}


def splash_results(tmp_path, **changes):
    results = make_results(tmp_path / "r")
    edit_json(results / "modes" / SESSION_MODE / "result.json", lambda d: d["facts"].update({**GOOD_SPLASH, **changes}))
    return results


def test_a_packed_splash_passes(tmp_path):
    outcomes = verify_results(splash_spec(), splash_results(tmp_path), expect_commit=COMMIT)
    assert not failures(outcomes), failures(outcomes)
    passed = [o.detail for o in outcomes if o.ok]
    assert any(d.startswith("boot splash theme uses the script module") for d in passed)
    assert any(d.startswith("initramfs carries the boot splash script, its images and the script plugin (6 files") for d in passed)


@pytest.mark.parametrize(("change", "expected"), [
    ({"plymouth_module": ["two-step"]}, "boot splash theme uses the script module (plymouth_module 'two-step')"),
    ({"plymouth_module": []}, "boot splash theme uses the script module (plymouth_module None)"),
    ({"initrd_splash_files": ["bar.png linuxlive.plymouth linuxlive.script watermark.png"]}, "missing: bar-bg.png, dart.png"),
    ({"initrd_splash_files": ["bar-bg.png bar.png dart.png linuxlive.plymouth watermark.png"]}, "missing: linuxlive.script"),
    ({"initrd_plymouth_plugins": ["details text two-step"]}, "missing: the script plugin"),
    ({"initrd_splash_files": ["none"], "initrd_plymouth_plugins": ["none"]}, "missing: bar-bg.png, bar.png, dart.png, linuxlive.plymouth, linuxlive.script, watermark.png, the script plugin"),
])
def test_a_splash_missing_from_the_boot_is_caught(tmp_path, change, expected):
    found = failures(verify_results(splash_spec(), splash_results(tmp_path, **change), expect_commit=COMMIT))
    assert any(expected in f for f in found), found


def test_without_a_splash_the_script_checks_do_not_apply(tmp_path):
    outcomes = verify_results(load(), make_results(tmp_path / "r"), expect_commit=COMMIT)
    assert not failures(outcomes)
    assert not any("boot splash" in o.detail and "script" in o.detail for o in outcomes)


def test_a_look_that_did_not_load_is_caught(tmp_path):
    """The look's theme, applets and menu, live and installed (bootcheck's "look")."""
    spec = load_spec(EXAMPLES / "look-ubuntu.yaml")
    results = make_results(tmp_path)
    said = lambda: [f for f in failures(verify_results(spec, results, expect_commit=COMMIT)) if "theme, applets and menu" in f]  # noqa: E731
    assert len(said()) == 2  # no answer at all
    for mode in (SESSION_MODE, "installed-uefi-sb"):
        edit_json(results / f"modes/{mode}/result.json", lambda d: d["facts"].update(look=["whole"]))
    assert not said()
    edit_json(results / f"modes/{SESSION_MODE}/result.json", lambda d: d["facts"].update(look=["missing: applet menu@linuxlive"]))
    assert "menu@linuxlive" in " ".join(said())


def drop(name):
    return lambda r: (r / "modes" / name / "result.json").unlink()


@pytest.mark.parametrize(("break_it", "expected"), [
    (drop("installed-uefi-sb"), "installed-uefi-sb: result.json is missing or not valid JSON"),
    (drop("installed-bios"), "installed-bios: result.json is missing or not valid JSON"),
    (lambda r: (r / "modes" / "install" / "result.json").write_text("{"), "install: result.json is missing or not valid JSON"),
    (lambda r: (r / "modes" / SESSION_MODE / "screenshot-1.png").write_bytes(b"not a png"), "screenshot screenshot-1.png is unreadable"),
    (lambda r: (r / "modes" / SESSION_MODE / "screenshot-1.png").unlink(), "screenshot screenshot-1.png is unreadable"),
])  # fmt: skip
def test_results_with_a_file_missing_or_broken_fail(tmp_path, break_it, expected):
    results = make_results(tmp_path / "r")
    break_it(results)
    found = failures(verify_results(load(), results, expect_commit=COMMIT))
    assert any(expected in f for f in found), found


def test_an_unreadable_picture_of_a_pale_desktop_fails(tmp_path):
    results = make_results(tmp_path / "r")
    (results / "modes" / SESSION_MODE / "screenshot-1.png").write_bytes(b"not a png")
    found = failures(verify_results(pale_spec(tmp_path), results, ["session"], expect_commit=COMMIT))
    assert any("unreadable" in f for f in found) and any("the desktop shows something" in f for f in found), found


def test_a_jpeg_wallpaper_cannot_be_measured(tmp_path):
    spec = load()
    wall = tiny_jpeg(tmp_path / "wall.jpg", 1920, 1080)
    spec = dataclasses.replace(spec, branding=dataclasses.replace(spec.branding, wallpaper=wall))
    found = failures(verify_results(spec, make_results(tmp_path / "r"), ["session"], expect_commit=COMMIT))
    assert any("could not measure the wallpaper" in f and "needs a PNG" in f for f in found), found
