"""scripts/boottest.py without QEMU: a pretend virtual machine and a pretend clock.

The machine writes its serial log on a timeline and answers the monitor; the
clock moves only when boottest sleeps, so a ten-minute boot takes no time.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.boottest as boottest
from linuxlive.png import Image, read_png

W, H = 32, 24
BUSY = bytes(c for y in range(H) for x in range(W) for c in ((x * 8) % 256, (y * 10) % 256, ((x + y) * 5) % 256))
BLANK = bytes(W * H * 3)


class FakeVm:
    """QEMU as boottest sees it: a process, a serial log and a monitor.

    timeline: (seconds, serial output). exits_at: when it powers off, and
    last_words: what it writes in that very moment, after the last look at the log.
    """

    def __init__(self, timeline=(), *, exits_at=None, last_words=b"", screen=BUSY, monitor=True, hangs=False):
        self.now = 0.0
        self.timeline = sorted(timeline)
        self.exits_at, self.last_words = exits_at, last_words
        self.screen, self.monitor, self.hangs = screen, monitor, hangs
        self.broken: set[str] = set()  # monitor commands that fail
        self.commands: list[tuple[float, str, dict]] = []
        self.returncode = None
        self.killed = self.closed = False

    # the clock
    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.write_due()

    # the process
    def popen(self, cmd, stdout, stderr):
        self.cmd = cmd
        self.serial = Path(cmd[cmd.index("-serial") + 1].removeprefix("file:"))
        self.workdir = Path(cmd[cmd.index("-qmp") + 1].removeprefix("unix:").split(",")[0]).parent
        assert self.workdir.is_dir()
        self.write_due()
        return self

    def write_due(self) -> None:
        while self.timeline and self.timeline[0][0] <= self.now:
            self.write(self.timeline.pop(0)[1])

    def write(self, data: bytes) -> None:
        with open(self.serial, "ab") as fh:
            fh.write(data)

    def poll(self):
        if self.returncode is None and self.exits_at is not None and self.now >= self.exits_at:
            self.write(self.last_words)
            self.returncode = 0
        return self.returncode

    def wait(self, timeout=None):
        if self.hangs and not self.killed:
            raise subprocess.TimeoutExpired(self.cmd, timeout)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    # the monitor
    def qmp(self, path):
        if not self.monitor:
            raise ConnectionRefusedError("no monitor")
        return self

    def command(self, name, **arguments):
        self.commands.append((self.now, name, arguments))
        if name in self.broken:
            raise RuntimeError(f"QMP {name} failed")
        if name == "screendump":
            Path(arguments["filename"]).write_bytes(b"P6\n%d %d\n255\n" % (W, H) + self.screen)
        return {}

    def close(self) -> None:
        self.closed = True

    def times(self, name: str) -> list[float]:
        return [at for at, command, _ in self.commands if command == name]


@pytest.fixture
def boot(tmp_path, monkeypatch):
    """boot(vm, *arguments) -> exit code and result.json."""
    firmware = tmp_path / "firmware.fd"
    firmware.write_bytes(b"firmware")
    out = tmp_path / "out"

    def go(vm: FakeVm, *args: str, mode: str = "bios-cd", accel: str = "kvm"):
        monkeypatch.setattr(boottest, "time", SimpleNamespace(monotonic=vm.monotonic, sleep=vm.sleep))
        monkeypatch.setattr(boottest, "subprocess", SimpleNamespace(
            Popen=vm.popen, STDOUT=subprocess.STDOUT, TimeoutExpired=subprocess.TimeoutExpired))
        monkeypatch.setattr(boottest, "Qmp", vm.qmp)
        monkeypatch.setattr(boottest, "first_existing", lambda paths: str(firmware))
        monkeypatch.setattr("sys.argv", ["boottest.py", "--iso", str(tmp_path / "x.iso"), "--mode", mode, "--out", str(out), "--accel", accel, *args])
        code = boottest.main()
        return code, json.loads((out / "result.json").read_text(encoding="utf-8"))

    go.out = out
    return go


START, BOOTED, READY = b"LINUXLIVE_BOOTCHECK_START\r\n", b"LINUXLIVE_BOOTED\r\n", b"LINUXLIVE_SESSION_READY\r\n"


# ---- a boot, start to finish ----------------------------------------------------


def test_a_boot_that_works(boot, capsys):
    boot.out.mkdir()
    (boot.out / "serial.log").write_bytes(b"LINUXLIVE_BOOTED\n")  # left by an earlier run: must not count
    vm = FakeVm([(10, b"SeaBIOS\r\n" + START), (20, b"LINUXLIVE_FACT firmware=bios\r\nLINUXLIVE_FACT flatpak=a\r\nLINUXLIVE_FACT flatpak=b\r\n" + BOOTED)])
    code, result = boot(vm)
    assert code == 0
    assert (result["outcome"], result["mode"], result["firmware"], result["media"], result["accel"], result["iso"]) == (
        "booted", "bios-cd", "bios", "cd", "kvm", "x.iso")
    assert result["facts"] == {"firmware": ["bios"], "flatpak": ["a", "b"]}
    assert result["timings"] == {"LINUXLIVE_BOOTCHECK_START": 10, "LINUXLIVE_BOOTED": 20}
    assert result["markers"] == ["LINUXLIVE_BOOTCHECK_START", "LINUXLIVE_BOOTED"]
    # Pictures of the boot, until the boot check starts.
    assert result["boot_screenshots"] == ["boot-1.png", "boot-2.png"] and vm.times("screendump") == [4, 8]
    assert read_png(boot.out / "boot-1.png") == Image(W, H, BUSY)
    assert result["screenshots"] == [] and not (boot.out / "stuck.png").exists()
    # QEMU is told to quit, and its temporary folder goes.
    assert vm.commands[-1][1] == "quit" and vm.closed and not vm.workdir.exists()
    out = capsys.readouterr().out
    assert "outcome booted" in out and "flatpak = a, b" in out


def test_blank_screens_are_not_kept(boot):
    vm = FakeVm([(10, START), (20, BOOTED)], screen=BLANK)
    _code, result = boot(vm)
    assert vm.times("screendump") and result["boot_screenshots"] == []
    assert list(boot.out.glob("boot-*.png")) == []


def test_a_boot_that_never_reports_times_out(boot):
    vm = FakeVm()
    code, result = boot(vm, "--boot-timeout", "100")
    assert code == 1 and result["outcome"] == "timeout"
    assert 100 < result["elapsed"] <= 104
    assert len(result["boot_screenshots"]) == boottest.BOOT_SHOTS
    # What the boot got stuck on.
    assert result["screenshots"] == ["stuck.png"] and (boot.out / "stuck.png").is_file()


def test_the_boot_check_gets_its_own_time(boot):
    # Started just inside the boot timeout, done well after it.
    assert boot(FakeVm([(90, START), (380, BOOTED)]), "--boot-timeout", "100")[0] == 0
    code, result = boot(FakeVm([(90, START), (400, BOOTED)]), "--boot-timeout", "100")
    assert code == 1 and result["elapsed"] < 400


def test_without_kvm_everything_gets_longer_and_the_pointer_moves(boot):
    vm = FakeVm([(300, START), (340, BOOTED), (900, READY + b"LINUXLIVE_CHECKED\n")])
    code, result = boot(vm, "--session", "--boot-timeout", "100", "--session-timeout", "200", "--settle", "10", "--screenshots", "1", accel="tcg")
    assert code == 0 and result["accel"] == "tcg" and "tcg" in vm.cmd
    assert vm.times("screendump")[-1] == pytest.approx(950)  # 10 seconds to settle, times 5
    nudges = vm.times("input-send-event")
    assert nudges[0] == 340 and all(b - a >= 30 for a, b in zip(nudges, nudges[1:]))


def test_kvm_is_used_when_the_host_has_it(boot, monkeypatch):
    for usable, accel in ((True, "kvm"), (False, "tcg")):
        monkeypatch.setattr(boottest, "kvm_usable", lambda usable=usable: usable)
        assert boot(FakeVm([(2, START + BOOTED)]), accel="auto")[1]["accel"] == accel


def test_qemu_that_dies_is_reported(boot):
    vm = FakeVm(exits_at=6)
    code, result = boot(vm)
    assert code == 1 and result["outcome"] == "qemu-exited" and result["qemu_returncode"] == 0
    assert "stuck.png" not in result["screenshots"]


def test_no_monitor_is_an_error_with_a_result(boot):
    with pytest.raises(ConnectionRefusedError):
        boot(FakeVm(monitor=False))
    result = json.loads((boot.out / "result.json").read_text(encoding="utf-8"))
    assert result["outcome"] == "qemu-error" and "no monitor" in result["error"]


def test_qemu_that_will_not_quit_is_killed(boot):
    vm = FakeVm([(2, START + BOOTED)], hangs=True)
    vm.broken.add("quit")
    code, result = boot(vm)
    assert code == 0 and vm.killed and result["qemu_returncode"] == -9


# ---- the desktop session ----------------------------------------------------------


def test_a_session_is_photographed_once_it_has_settled(boot):
    vm = FakeVm([(10, START), (20, BOOTED), (30, READY), (150, b"LINUXLIVE_FACT late=yes\nLINUXLIVE_CHECKED\n")])
    code, result = boot(vm, "--session", "--settle", "45", "--screenshots", "2", "--screenshot-interval", "30")
    assert code == 0 and result["outcome"] == "session"
    assert result["screenshots"] == ["screenshot-1.png", "screenshot-2.png"]
    assert vm.times("screendump")[-2:] == [75, 105]
    # It waited for the boot check's last look before stopping the machine.
    assert result["facts"] == {"late": ["yes"]} and "tour" not in result


def test_a_boot_check_that_never_finishes_is_not_waited_for_forever(boot):
    code, result = boot(FakeVm([(10, START + BOOTED + READY)]), "--session", "--screenshots", "0", "--check-timeout", "60")
    assert code == 0 and result["elapsed"] <= 10 + 45 + 62


@pytest.mark.parametrize("ending", [b"LINUXLIVE_SESSION_TIMEOUT\n", b""], ids=["guest gave up", "nothing more"])
def test_a_boot_without_its_desktop_fails(boot, ending):
    code, result = boot(FakeVm([(10, START), (20, BOOTED), (90, ending)]), "--session", "--session-timeout", "200")
    assert code == 1 and result["outcome"] == "booted" and result["screenshots"] == ["stuck.png"]
    assert result["elapsed"] == 90 if ending else 210 < result["elapsed"] <= 214


def test_a_failed_screenshot_does_not_hide_the_result(boot, capsys):
    vm = FakeVm([(10, START + BOOTED + READY + b"LINUXLIVE_CHECKED\n")])
    vm.broken.add("screendump")
    code, result = boot(vm, "--session")
    assert code == 0 and result["screenshots"] == [] and result["boot_screenshots"] == []
    assert "screenshot failed" in capsys.readouterr().out


# ---- the installer ------------------------------------------------------------------


def test_an_install_ends_when_the_machine_powers_off(boot, tmp_path):
    # The last line comes with the power-off, after the log was last read.
    vm = FakeVm([(10, START + BOOTED), (20, b"LINUXLIVE_INSTALL_START\n")], exits_at=900, last_words=b"LINUXLIVE_INSTALLED\n")
    code, result = boot(vm, "--disk", str(tmp_path / "d.qcow2"), "--install-timeout", "1000", mode="install")
    assert code == 0 and result["outcome"] == "installed" and result["elapsed"] == 900


def test_an_install_that_fails(boot, tmp_path):
    vm = FakeVm([(10, START + BOOTED), (20, b"LINUXLIVE_INSTALL_START\nLINUXLIVE_FACT install_error=no GRUB\nLINUXLIVE_INSTALL_FAILED\n")])
    code, result = boot(vm, "--disk", str(tmp_path / "d.qcow2"), mode="install")
    assert code == 1 and result["outcome"] == "install-failed" and result["facts"]["install_error"] == ["no GRUB"]


def test_an_install_that_never_ends(boot, tmp_path):
    vm = FakeVm([(10, START + BOOTED), (20, b"LINUXLIVE_INSTALL_START\n")])
    code, result = boot(vm, "--disk", str(tmp_path / "d.qcow2"), "--install-timeout", "700", mode="install")
    # Booting is not enough here.
    assert code == 1 and result["outcome"] == "booted" and 720 < result["elapsed"] <= 724


# ---- the tour -------------------------------------------------------------------------

CHARACTERS = {code: ch for ch, code in boottest.QCODES.items()}
SHIFTS = {plain: ch for ch, plain in boottest.SHIFTED.items()}


def typed_text(vm: FakeVm) -> str:
    """What the machine's keyboard would have typed; other keys as <name>."""
    text = ""
    for _at, name, arguments in vm.commands:
        if name != "send-key":
            continue
        keys = [k["data"] for k in arguments["keys"]]
        ch = CHARACTERS.get(keys[-1], keys[-1])
        if len(ch) > 1 or len(keys) > 2 or keys[:-1] not in ([], ["shift"]):
            text += f"<{'+'.join(keys)}>"
        else:
            text += ch if len(keys) == 1 else SHIFTS.get(ch, ch.upper())
    return text


def test_the_tour_visits_every_stop(boot):
    vm = FakeVm([(10, START + BOOTED + READY + b"LINUXLIVE_CHECKED\n")])
    code, result = boot(vm, "--session", "--screenshots", "1", "--tour")
    assert code == 0
    assert result["tour"] == [f"tour-{i}-{name}.png" for i, (name, _s, _w) in enumerate(boottest.TOUR, 1)]
    assert all((boot.out / shot).is_file() for shot in result["tour"])
    text = typed_text(vm)
    for command in (boottest.RECENT_FILES, boottest.LOCK_LIVE, boottest.UNTICKED, boottest.LONG_NAME):
        assert command + "<ret>" in text  # every character has its key, quotes and all
    assert "<alt+f4>" in text and "<ctrl+alt+l>" in text


def test_a_tour_goes_on_when_the_keyboard_fails(boot, capsys):
    vm = FakeVm([(10, START + BOOTED + READY + b"LINUXLIVE_CHECKED\n")])
    vm.broken.add("send-key")
    code, result = boot(vm, "--session", "--tour")
    assert code == 0 and len(result["tour"]) == len(boottest.TOUR)
    assert "tour menu: QMP send-key failed" in capsys.readouterr().out


@pytest.mark.parametrize(("ch", "keys"), [
    ("a", ["a"]), ("7", ["7"]), ("A", ["shift", "a"]), (" ", ["spc"]), ("/", ["slash"]), ("&", ["shift", "7"]),
    ("|", ["shift", "backslash"]), ('"', ["shift", "apostrophe"]), ("~", ["shift", "grave_accent"]), ("?", ["shift", "slash"]),
])  # fmt: skip
def test_typed(ch, keys):
    assert boottest.typed(ch) == keys


# ---- the parts ----------------------------------------------------------------------------


def test_serial_log_reads_lines_as_they_come(tmp_path):
    log = boottest.SerialLog(tmp_path / "serial.log")
    log.poll()  # QEMU has not made the file yet
    assert log.markers == [] and log.facts == {}
    with open(tmp_path / "serial.log", "wb") as fh:
        for piece, markers in (
            (b"\x00[  1.2] kernel\r\nLINUXLIVE_BOO", []),
            (b"TED extra\r\n\xff\xfe noise LINUXLIVE_CHECKED\r\n", ["LINUXLIVE_BOOTED", "LINUXLIVE_CHECKED"]),
            (b"LINUXLIVE_FACT cmdline=root=UUID=0 ro\r\nLINUXLIVE_FACT empty=\n", ["LINUXLIVE_BOOTED", "LINUXLIVE_CHECKED"]),
        ):
            fh.write(piece)
            fh.flush()
            log.poll()
            assert log.markers == markers
    assert log.facts == {"cmdline": ["root=UUID=0 ro"], "empty": [""]}


class FakeSocket:
    """A monitor socket that refuses at first, then gives out its replies in small pieces."""

    refusals = 0
    replies = b""
    made: list["FakeSocket"] = []

    def __init__(self, family, kind):
        self.sent, self.closed = b"", False
        FakeSocket.made.append(self)

    def connect(self, path):
        if FakeSocket.refusals > 0:
            FakeSocket.refusals -= 1
            raise FileNotFoundError(path)

    def settimeout(self, timeout):
        pass

    def recv(self, size):
        piece, FakeSocket.replies = FakeSocket.replies[:7], FakeSocket.replies[7:]
        return piece

    def sendall(self, data):
        self.sent += data

    def close(self):
        self.closed = True


@pytest.fixture
def monitor(monkeypatch):
    """monitor(replies, refusals) sets up what the next Qmp finds."""
    clock = FakeVm()
    monkeypatch.setattr(boottest, "time", SimpleNamespace(monotonic=clock.monotonic, sleep=lambda s: setattr(clock, "now", clock.now + s)))
    monkeypatch.setattr(boottest, "socket", SimpleNamespace(socket=FakeSocket, AF_UNIX=1, SOCK_STREAM=1))

    def setup(*replies, refusals=0):
        FakeSocket.made = []
        FakeSocket.refusals = refusals
        FakeSocket.replies = b"".join(json.dumps(r).encode() + b"\r\n" for r in ({"QMP": {}}, {"return": {}}, *replies))
        return clock

    return setup


def test_qmp_talks_to_the_monitor(monitor):
    monitor({"event": "RESUME"}, {"return": {"status": "running"}}, {"error": {"desc": "no such file"}}, refusals=3)
    qmp = boottest.Qmp(Path("qmp.sock"))
    assert len(FakeSocket.made) == 4 and all(s.closed for s in FakeSocket.made[:3])  # tried until QEMU listened
    assert qmp.command("query-status") == {"status": "running"}  # the event before it is not the answer
    with pytest.raises(RuntimeError, match="screendump failed.*no such file"):
        qmp.command("screendump", filename="x.ppm")
    with pytest.raises(ConnectionError, match="closed"):
        qmp.command("quit")
    qmp.close()
    assert qmp.sock.closed
    sent = [json.loads(line) for line in qmp.sock.sent.splitlines()]
    assert sent[:3] == [{"execute": "qmp_capabilities"}, {"execute": "query-status"}, {"execute": "screendump", "arguments": {"filename": "x.ppm"}}]


def test_qmp_gives_up_when_qemu_never_listens(monitor):
    clock = monitor(refusals=10_000)
    with pytest.raises(FileNotFoundError):
        boottest.Qmp(Path("qmp.sock"), timeout=30)
    assert 30 < clock.now < 32


def test_a_missed_pointer_nudge_is_only_reported(capsys, monkeypatch):
    vm = FakeVm()
    vm.now = 100.0
    vm.broken.add("input-send-event")
    monkeypatch.setattr(boottest, "time", SimpleNamespace(monotonic=vm.monotonic, sleep=vm.sleep))
    boottest.Presence(vm, active=True).tick()
    assert "pointer nudge failed" in capsys.readouterr().out


def test_an_unreadable_boot_picture_is_dropped(tmp_path, monkeypatch, capsys):
    def unreadable(path):
        raise ValueError("broken")

    monkeypatch.setattr(boottest, "read_png", unreadable)
    result = {"boot_screenshots": []}
    boottest.boot_shot(FakeVm(), tmp_path, tmp_path, result)
    assert result["boot_screenshots"] == [] and not (tmp_path / "boot-1.png").exists()
    assert "unreadable" in capsys.readouterr().out


def test_firmware_is_the_first_file_there_is(tmp_path):
    (tmp_path / "b").touch()
    (tmp_path / "c").touch()
    assert boottest.first_existing([str(tmp_path / n) for n in "abc"]) == str(tmp_path / "b")
    with pytest.raises(SystemExit, match="none of these firmware files exist"):
        boottest.first_existing([str(tmp_path / "a")])


def test_kvm_needs_a_device_this_user_may_use(monkeypatch):
    for exists, allowed in ((True, True), (True, False), (False, True)):
        monkeypatch.setattr(boottest.os.path, "exists", lambda path, exists=exists: exists)
        monkeypatch.setattr(boottest.os, "access", lambda path, mode, allowed=allowed: allowed)
        usable = boottest.kvm_usable()
        monkeypatch.undo()
        assert usable is (exists and allowed)


# ---- the QEMU command -------------------------------------------------------------------------


@pytest.fixture
def command(tmp_path, monkeypatch):
    firmware = tmp_path / "firmware.fd"
    firmware.write_bytes(b"firmware")
    monkeypatch.setattr(boottest, "first_existing", lambda paths: str(firmware))
    return lambda mode, **more: boottest.qemu_command(Path("x.iso"), mode, tmp_path, tmp_path / "s", tmp_path / "q", 4096, 2, True, **more)


def test_each_mode_boots_what_it_says(command, tmp_path):
    bios = command("bios-cd")
    assert "ide-cd,drive=boot,bus=ide.0,bootindex=0" in bios and not [a for a in bios if "pflash" in a]
    usb = command("uefi-usb")
    assert "usb-storage,bus=xhci.0,drive=boot,bootindex=0" in usb and any("pflash" in a for a in usb)
    assert (tmp_path / "OVMF_VARS.fd").read_bytes() == b"firmware"  # its own copy of the variables, to write to
    secure = command("uefi-sb-cd")
    assert "q35,smm=on" in secure and "driver=cfi.pflash01,property=secure,value=on" in secure
    assert "q35" in usb and not [a for a in usb if "property=secure" in a]


@pytest.mark.parametrize("arch", ["amd64", "arm64"])
def test_disks_and_the_network(command, tmp_path, arch):
    disk = tmp_path / "d.qcow2"
    install = command("install", disk=disk, arch=arch, autoinstall_image="ghcr.io/x/y:1", autoinstall_autologin="spec")
    assert "virtio-blk-pci,drive=hd,bootindex=1" in install and any("file=x.iso" in a for a in install)  # the ISO first
    (settings,) = [a for a in install if a.startswith("name=opt/linuxlive/autoinstall")]
    assert settings.endswith(";image=ghcr.io/x/y:1;autologin=spec")
    installed = command("installed-uefi-sb", disk=disk, arch=arch)
    assert "virtio-blk-pci,drive=hd,bootindex=0" in installed and not [a for a in installed if "x.iso" in a or "autoinstall" in a]
    stick = command("persist-1", disk=disk, arch=arch)
    assert "usb-storage,bus=xhci.0,drive=stick,bootindex=0" in stick and not [a for a in stick if "x.iso" in a]
    usb = command("uefi-usb", arch=arch)
    assert "usb-storage,bus=xhci.0,drive=boot,bootindex=0" in usb
    assert not [a for a in usb if "restrict=on" in a]
    assert [a for a in command("uefi-usb", arch=arch, offline=True) if a.startswith("user") and a.endswith("restrict=on")]


@pytest.mark.parametrize("arch", ["amd64", "arm64"])
def test_commands_that_cannot_work_are_refused(command, tmp_path, arch):
    for mode in ("install", "installed-uefi-sb", "persist-1"):
        with pytest.raises(SystemExit, match="needs --disk"):
            command(mode, arch=arch)
    with pytest.raises(SystemExit, match="commas"):
        command("install", disk=tmp_path / "d", autoinstall_image="a,b", arch=arch)
