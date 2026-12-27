"""scripts/check_catalog.py against a pretend internet."""

from __future__ import annotations

import dataclasses
import io
import json
import urllib.error
from types import SimpleNamespace

import pytest

import scripts.check_catalog as check
from linuxlive.catalog import load_catalog, parse_catalog


class Reply(io.BytesIO):
    status = 200


@pytest.fixture
def web(monkeypatch):
    """The pages there are: URL -> body (text or JSON), or a status. Anything else is a 404."""
    pages: dict = {}

    def fetch(url, attempts=5):
        page = pages.get(url, 404)
        if isinstance(page, int):
            return page, b""
        return 200, page.encode() if isinstance(page, str) else json.dumps(page).encode()

    monkeypatch.setattr(check, "fetch", fetch)
    return pages


# ---- fetch --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answers", "expected", "asked"),
    [
        ([b"hello"], (200, b"hello"), 1),
        ([404], (404, b""), 1),  # an answer: not asked again
        ([503, TimeoutError(), urllib.error.URLError("no route"), b"up again"], (200, b"up again"), 4),
        ([503] * 9, (0, b""), 5),
    ],
)
def test_fetch_tries_again_only_when_it_may_help(monkeypatch, answers, expected, asked):
    seen, answers = [], iter(answers)

    def urlopen(request, timeout):
        seen.append(request.full_url)
        answer = next(answers)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(request.full_url, answer, "", {}, None)
        if isinstance(answer, Exception):
            raise answer
        return Reply(answer)

    monkeypatch.setattr(check.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(check, "time", SimpleNamespace(sleep=lambda seconds: None))
    assert check.fetch("https://example.org/x") == expected
    assert seen == ["https://example.org/x"] * asked


# ---- one item at a time ---------------------------------------------------------


APPSTREAM, SUMMARY = "https://flathub.org/api/v2/appstream/org.example.App", "https://flathub.org/api/v2/summary/org.example.App"


@pytest.mark.parametrize(
    ("appstream", "summary", "problem"),
    [
        ({"id": "org.example.App"}, {"arches": ["x86_64", "aarch64"]}, None),
        (500, {}, "Flathub returned HTTP 500"),
        ("null", {}, "no appstream entry"),
        ({"id": "org.example.Other"}, {}, "no appstream entry"),
        ({"id": "org.example.App"}, {"arches": ["x86_64", "aarch64"], "metadata": {"runtimeIsEol": True, "runtime": "old/22"}}, "old/22 is end-of-life"),
        ({"id": "org.example.App"}, {"arches": ["x86_64", "i386"]}, "builds it for amd64, the catalog says amd64, arm64"),
        ({"id": "org.example.App"}, 503, "builds it for nothing"),
    ],
)
def test_flathub(web, appstream, summary, problem):
    web.update({APPSTREAM: appstream, SUMMARY: summary})
    found = check.flathub("org.example.App", ("arm64", "amd64"))
    assert found is None if problem is None else problem in found


def test_ubuntu_package(web):
    web["https://packages.ubuntu.com/resolute/amd64/vim"] = "<h1>Package: vim (9.1)</h1>"
    web["https://packages.ubuntu.com/resolute/arm64/vim"] = "<p>No such package.</p>"
    assert check.ubuntu_package("resolute", "vim") is None
    assert check.ubuntu_package("resolute", "vim", "arm64") == "not in Ubuntu resolute for arm64"
    assert check.ubuntu_package("resolute", "nope") == "not in Ubuntu resolute for amd64"


def test_debian_package(web):
    def madison(name, *architectures):
        web[f"https://api.ftp-master.debian.org/madison?package={name}&s=trixie&f=json"] = [
            {name: {"trixie": {"1.0": {"architectures": list(architectures)}}}}]

    madison("vim", "amd64", "arm64")
    madison("fonts-lato", "all")
    madison("grub-pc", "amd64")
    web["https://api.ftp-master.debian.org/madison?package=nope&s=trixie&f=json"] = []
    assert check.debian_package("trixie", "vim", "arm64") is None
    assert check.debian_package("trixie", "fonts-lato", "arm64") is None
    assert check.debian_package("trixie", "grub-pc", "arm64") == "not in Debian trixie for arm64"
    assert check.debian_package("trixie", "nope") == "not in Debian trixie for amd64"
    assert check.debian_package("trixie", "unanswered") == "Debian's archive returned HTTP 404"


def test_fedora_package(web):
    web["https://mdapi.fedoraproject.org/f44/pkg/vim"] = {}
    assert check.fedora_package("44", "vim") is None
    assert check.fedora_package("44", "nope") == "not in Fedora 44 (mdapi HTTP 404)"


def test_image_tags_on_docker_hub_and_quay(web):
    web["https://hub.docker.com/v2/repositories/library/ubuntu/tags/26.04"] = {}
    quay = "https://quay.io/api/v1/repository/fedora/fedora-kinoite/tag/?specificTag={}&onlyActiveTags=true"
    web[quay.format(44)] = {"tags": [{"name": "44"}]}
    web[quay.format(12)] = {"tags": []}
    assert check.image_tag("docker.io/library/ubuntu:26.04") is None
    assert check.image_tag("docker.io/library/ubuntu:1.0") == "Docker Hub returned HTTP 404"
    assert check.image_tag("quay.io/fedora/fedora-kinoite:44") is None
    assert check.image_tag("quay.io/fedora/fedora-kinoite:12") == "quay.io has no active tag 12"
    assert check.image_tag("quay.io/fedora/none:1") == "quay.io has no active tag 1"
    assert check.image_tag("ghcr.io/x/y:1") == "no checker for registry ghcr.io"


def test_image_tags_on_amazons_registry(web, monkeypatch):
    asked = []

    def urlopen(request, timeout):
        asked.append((request.get_method(), request.full_url, request.get_header("Authorization")))
        if not request.full_url.endswith("/26.04"):
            raise urllib.error.HTTPError(request.full_url, 404, "", {}, None)
        return Reply(b"")

    monkeypatch.setattr(check.urllib.request, "urlopen", urlopen)
    assert check.image_tag("public.ecr.aws/ubuntu/ubuntu:26.04") == "public.ecr.aws gave no token (HTTP 404)"
    assert asked == []
    web["https://public.ecr.aws/token/"] = {"token": "anonymous"}
    assert check.image_tag("public.ecr.aws/ubuntu/ubuntu:26.04") is None
    assert asked == [("HEAD", "https://public.ecr.aws/v2/ubuntu/ubuntu/manifests/26.04", "Bearer anonymous")]
    assert check.image_tag("public.ecr.aws/ubuntu/ubuntu:1.0") == "public.ecr.aws has no tag 1.0 (HTTP 404)"


# ---- the whole catalog ------------------------------------------------------------


def small_catalog():
    def base(family, live_boot, release, **more):
        return {"label": "B", "release": release, "family": family, "live_boot": live_boot, "system_packages": ["common", "common"],
                "efi_packages": ["shim-amd64"], "installer_packages": ["gdisk"], "arm64": {"efi_packages": ["shim-arm64"]}, **more}

    return parse_catalog({
        "bases": {
            "ubuntu": base("apt", "casper", "26.04", image="docker.io/library/ubuntu:26.04", bootloader_packages=["grub-pc"],
                           arm64={"efi_packages": ["shim-arm64"], "bootloader_packages": ["grub-arm64"]}),
            "debian": base("apt", "live-boot", "13", kernel_packages=["linux-amd64"], bootloader_packages=["grub-pc"],
                           arm64={"kernel_packages": ["linux-arm64"], "bootloader_packages": ["grub-arm64"]}),
            "fedora": base("bootc", "dmsquash-live", "44", replaced_packages={"fedora-logos": "generic-logos"}),
        },
        "desktops": {"kde": {"label": "KDE", "shell_process": "plasmashell", "ubuntu": {"packages": ["plasma"]},
                             "fedora": {"image": "quay.io/fedora/kinoite:44"}}},
        "apps": {"firefox": {"name": "Firefox", "flatpak": "org.mozilla.firefox", "arches": ["amd64"]}},
        "languages": {"ja": {"label": "Japanese", "ubuntu": "ja", "fedora": "ja", "ubuntu_fonts": ["fonts-cjk"]}},
        "kiosk": {"debian": ["cage"]},
    })


@pytest.fixture
def upstream(monkeypatch):
    """Every checker says yes, except to what is in the returned dict; all questions are noted."""
    problems, asked = {}, []

    def checker(kind):
        def ask(*arguments):
            asked.append((kind, *arguments))
            return problems.get(arguments)
        return ask

    for kind in ("flathub", "ubuntu_package", "debian_package", "fedora_package", "image_tag"):
        monkeypatch.setattr(check, kind, checker(kind))
    return problems, asked


def test_everything_the_catalog_names_is_checked_once(upstream, monkeypatch, capsys):
    _problems, asked = upstream
    monkeypatch.setattr(check, "load_catalog", small_catalog)
    assert check.main() == 0
    assert len(asked) == len(set(asked))
    assert f"CATALOG UPSTREAM OK ({len(asked)} items)" in capsys.readouterr().out
    assert {a for a in asked if a[0] in ("flathub", "image_tag")} == {
        ("flathub", "org.mozilla.firefox", ("amd64",)), ("image_tag", "docker.io/library/ubuntu:26.04"), ("image_tag", "quay.io/fedora/kinoite:44")}
    ubuntu = {a[2:] for a in asked if a[0] == "ubuntu_package"}
    assert {("common",), ("plasma",), ("shim-amd64",), ("language-pack-ja",), ("fonts-cjk",), ("shim-arm64", "arm64"), ("common", "arm64")} <= ubuntu
    # Each CPU's boot packages are looked for only in its own archive.
    assert not {("shim-arm64",), ("shim-amd64", "arm64"), ("grub-arm64",), ("grub-pc", "arm64")} & ubuntu
    # What installing to disk needs, on every base and CPU.
    assert {("gdisk",), ("gdisk", "arm64"), ("grub-pc",), ("grub-arm64", "arm64")} <= ubuntu
    debian = {a[2:] for a in asked if a[0] == "debian_package"}
    assert {("linux-amd64",), ("grub-pc",), ("cage",), ("linux-arm64", "arm64"), ("grub-arm64", "arm64"), ("cage", "arm64")} <= debian
    assert not {("linux-amd64", "arm64"), ("grub-pc", "arm64"), ("linux-arm64",)} & debian
    assert {("gdisk",), ("gdisk", "arm64")} <= debian
    assert {("generic-logos",), ("langpacks-ja",), ("gdisk",)} <= {a[2:] for a in asked if a[0] == "fedora_package"}


def test_one_missing_package_fails_the_check(upstream, monkeypatch, capsys):
    problems, _asked = upstream
    problems[("44", "common")] = "not in Fedora 44"
    monkeypatch.setattr(check, "load_catalog", small_catalog)
    assert check.main() == 1
    out = capsys.readouterr().out
    assert "FAIL fedora common: not in Fedora 44\n" in out and "ok   flatpak org.mozilla.firefox\n" in out
    assert "CATALOG UPSTREAM FAILED: 1 of" in out and "CATALOG UPSTREAM OK" not in out


def test_the_real_catalog_can_be_checked(upstream):
    # Every base has a checker, and a code name for its release.
    assert check.main() == 0
    catalog, asked = load_catalog(), upstream[1]
    assert {a[1] for a in asked if a[0] == "flathub"} == {app.flatpak for app in catalog.apps.values()}
    # Every package list a base has, whatever lists it gets later, is asked for on each CPU it is built for.
    names = {(a[0].removesuffix("_package"), a[2], a[3] if len(a) > 3 else "amd64") for a in asked if a[0].endswith("_package")}
    for base in catalog.bases.values():
        for arch in ("amd64",) if base.id == "fedora" else ("amd64", "arm64"):
            for field in dataclasses.fields(base):
                # (blocked ones are never installed, and the replacements are pairs)
                if field.name.endswith("_packages") and field.name not in ("blocked_packages", "replaced_packages", "arch_packages"):
                    assert {(base.id, name, arch) for name in base.packages(field.name, arch)} <= names, (base.id, field.name, arch)
