"""The command line: what each command prints, writes and returns."""

from __future__ import annotations

import json
import runpy

import pytest

from linuxlive import __version__, cli
from tests.conftest import EXAMPLES, spec_data, write_spec
from tests.test_isoinspect import FILES, build_iso
from tests.test_verify import COMMIT, make_results


def test_compile_writes_the_context(workspace, tmp_path, capsys):
    spec = write_spec(workspace, spec_data())
    out = tmp_path / "ctx"
    assert cli.main(["compile", str(spec), "-o", str(out)]) == 0
    assert (out / "Containerfile").is_file()
    iso = json.loads((out / "linuxlive.json").read_text(encoding="utf-8"))["iso"]
    said = capsys.readouterr().out
    assert "TestOS 0.1" in said and iso["file_name"] in said and iso["volume_id"] in said


def test_compile_refuses_a_folder_that_is_not_its_own(workspace, tmp_path, capsys):
    (tmp_path / "mine").mkdir()
    (tmp_path / "mine" / "notes.txt").write_text("keep")
    assert cli.main(["compile", str(write_spec(workspace, spec_data())), "-o", str(tmp_path / "mine")]) == 2
    assert "refusing to overwrite" in capsys.readouterr().err
    assert (tmp_path / "mine" / "notes.txt").read_text() == "keep"


def test_every_problem_of_a_bad_spec_is_listed(workspace, capsys):
    spec = write_spec(workspace, spec_data(apps=["notepad"], branding={"wallpaper": "none.png"}))
    assert cli.main(["validate", str(spec)]) == 2
    err = capsys.readouterr().err
    assert "invalid spec" in err and "  - apps: unknown app 'notepad'" in err and "  - branding/wallpaper: file 'none.png' not found" in err


def test_inspect_iso_prints_and_writes_the_report(tmp_path, capsys):
    iso = build_iso(tmp_path / "x.iso", files=FILES)
    assert cli.main(["inspect-iso", str(iso), "--json", str(tmp_path / "new" / "iso.json")]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed == json.loads((tmp_path / "new" / "iso.json").read_text(encoding="utf-8"))
    assert printed["volume_id"] == "TESTOS_0_1" and len(printed["sha256"]) == 64
    assert cli.main(["inspect-iso", str(iso), "--no-checksum"]) == 0
    assert "sha256" not in json.loads(capsys.readouterr().out)


def test_inspecting_something_else_is_an_error(tmp_path, capsys):
    (tmp_path / "x.iso").write_bytes(b"\0" * 100_000)
    assert cli.main(["inspect-iso", str(tmp_path / "x.iso")]) == 2
    assert "error: no ISO 9660" in capsys.readouterr().err


def test_verify_results_says_what_passed(tmp_path, capsys):
    results = make_results(tmp_path / "r")
    command = ["verify-results", "--spec", str(EXAMPLES / "testos-ubuntu.yaml"), "--results", str(results), "--check", "iso, boot"]
    assert cli.main([*command, "--expect-commit", COMMIT]) == 0
    out = capsys.readouterr().out
    assert "VERIFY OK iso,boot (" in out and "FAIL" not in out
    assert cli.main([*command, "--expect-commit", "f" * 40]) == 1
    out = capsys.readouterr().out
    assert "VERIFY FAILED: " in out and "FAIL " in out and "VERIFY OK" not in out


def test_python_dash_m_runs_the_command_line(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["linuxlive", "--version"])
    with pytest.raises(SystemExit) as done:
        runpy.run_module("linuxlive", run_name="__main__")
    assert done.value.code == 0 and capsys.readouterr().out.strip() == f"linuxlive {__version__}"
