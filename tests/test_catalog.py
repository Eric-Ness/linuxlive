"""A catalog that is wrong is refused, naming the place."""

from __future__ import annotations

import copy

import pytest

from linuxlive.catalog import CatalogError, parse_catalog

GOOD = {
    "bases": {"ubuntu": {"label": "Ubuntu", "release": "26.04", "family": "apt", "live_boot": "casper", "efi_packages": ["shim"],
                         "arm64": {"efi_packages": ["shim-arm64"]}}},
    "desktops": {"gnome": {"label": "GNOME", "shell_process": "gnome-shell", "ubuntu": {"packages": ["gnome"]}}},
    "apps": {"vlc": {"name": "VLC", "flatpak": "org.videolan.VLC"}},
}


def test_a_small_catalog_loads():
    catalog = parse_catalog(GOOD)
    base = catalog.bases["ubuntu"]
    assert catalog.variant("gnome", "ubuntu").packages == ("gnome",) and catalog.variant("gnome", "fedora") is None
    assert base.packages("efi_packages", "arm64") == ("shim-arm64",) and base.packages("efi_packages", "amd64") == ("shim",)
    assert catalog.apps["vlc"].arches == ("amd64", "arm64")


@pytest.mark.parametrize(
    ("place", "value", "message"),
    [
        (("bases", "ubuntu", "efi_packages"), "shim", "bases.ubuntu.efi_packages must be a list"),
        (("bases", "ubuntu", "efi_packages"), ["shim", ""], "bases.ubuntu.efi_packages must be a list of non-empty"),
        (("bases", "ubuntu", "arm64", "efi_packages"), [1], "bases.ubuntu.arm64.efi_packages must be a list"),
        (("bases", "ubuntu", "family"), "rpm", "bases.ubuntu.family must be one of apt, bootc"),
        (("bases", "ubuntu", "release"), 26.04, "bases.ubuntu.release must be a non-empty string"),
        (("desktops", "gnome", "shell_process"), "", "desktops.gnome.shell_process must be a non-empty string"),
        (("apps", "vlc", "flatpak"), None, "apps.vlc.flatpak must be a non-empty string"),
        (("keyboards",), ["us"], "keyboards must map"),
        (("keyboards",), {"us": ""}, "keyboards must map"),
        (("bases",), {}, "at least one base"),
        (("desktops",), None, "at least one base and one desktop"),
    ],
)
def test_mistakes_are_named(place, value, message):
    raw = copy.deepcopy(GOOD)
    *parents, last = place
    node = raw
    for key in parents:
        node = node[key]
    node[last] = value
    with pytest.raises(CatalogError, match=message):
        parse_catalog(raw)


def test_a_catalog_must_be_a_mapping():
    with pytest.raises(CatalogError, match="must be a mapping"):
        parse_catalog(["ubuntu"])
