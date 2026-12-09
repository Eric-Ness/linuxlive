"""The spec's Flathub browser is the system's default web browser."""

from __future__ import annotations

import pytest

from linuxlive.compiler import build_context
from linuxlive.spec import load_spec
from tests.conftest import spec_data, write_spec


@pytest.mark.parametrize("base", ["ubuntu", "debian", "fedora"])
def test_firefox_is_the_default_browser(workspace, base):
    ctx, _ = build_context(load_spec(write_spec(workspace, spec_data(base=base, apps=["firefox", "chromium"]))))
    text = ctx.files()["rootfs/etc/xdg/mimeapps.list"][0].decode()
    assert text.startswith("[Default Applications]\n")
    assert "x-scheme-handler/https=org.mozilla.firefox.desktop\n" in text
    assert "text/html=org.mozilla.firefox.desktop\n" in text


def test_chromium_when_there_is_no_firefox(workspace):
    ctx, _ = build_context(load_spec(write_spec(workspace, spec_data(apps=["chromium"]))))
    assert "x-scheme-handler/http=org.chromium.Chromium.desktop" in ctx.files()["rootfs/etc/xdg/mimeapps.list"][0].decode()


def test_no_browser_no_default(workspace):
    ctx, _ = build_context(load_spec(write_spec(workspace, spec_data(apps=["vlc"]))))
    assert "rootfs/etc/xdg/mimeapps.list" not in ctx.files()
