"""scripts/ci_unit_summary.py: the unit job's summary, from pytest's JUnit report."""

from __future__ import annotations

import json

import pytest

import scripts.ci_unit_summary as summary

SUITE = '<testsuite tests="10" failures="1" errors="2" skipped="3"/>'


@pytest.mark.parametrize(
    ("xml", "counts"),
    [
        (SUITE, (10, 4, 3, 3)),
        (f"<testsuites>{SUITE}<testsuite tests='5'/></testsuites>", (15, 9, 3, 3)),
        ("<testsuites/>", (0, 0, 0, 0)),
    ],
)
def test_counts_come_from_every_suite(tmp_path, monkeypatch, capsys, xml, counts):
    (tmp_path / "junit.xml").write_text(xml, encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["x", "--junit", str(tmp_path / "junit.xml"), "--commit", "abc", "--shellcheck", "ok",
                                     "--compiled", "a", "b", "--out", str(tmp_path / "out.json")])
    assert summary.main() == 0
    written = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert (written["tests"], written["passed"], written["failed"], written["skipped"]) == counts
    assert (written["commit"], written["shellcheck"], written["compiled"]) == ("abc", "ok", ["a", "b"])
    assert json.loads(capsys.readouterr().out) == written
