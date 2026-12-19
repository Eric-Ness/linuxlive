#!/bin/bash
# Spike only: what Cinnamon is on this base (run by .github/workflows/cinnamon-probe.yml).
set -u
section() { printf '\n===== %s =====\n' "$*"; }

case $BASE in
ubuntu | debian)
	export DEBIAN_FRONTEND=noninteractive
	rm -f /etc/dpkg/dpkg.cfg.d/excludes
	apt-get update -qq
	apt-get install -y -qq cinnamon-core lightdm slick-greeter xserver-xorg gnome-software >/dev/null 2>&1 || echo "INSTALL FAILED"
	apt-get install -y -qq dconf-cli libglib2.0-bin >/dev/null 2>&1
	section versions
	dpkg-query -W -f '${Package} ${Version}\n' cinnamon cinnamon-core muffin cjs nemo libgtk-3-0t64 libgtk-3-0 libgtk-4-1 libadwaita-1-0 xapps-common libxapp1 xdg-desktop-portal-xapp cinnamon-settings-daemon slick-greeter lightdm xserver-xorg-core xwayland 2>/dev/null
	section "packages a look could use"
	for p in papirus-icon-theme fonts-inter fonts-inter-variable fonts-cantarell fonts-noto-core mint-y-icons mint-themes adwaita-icon-theme gnome-themes-extra yaru-theme-gtk yaru-theme-icon xdg-desktop-portal-xapp cinnamon-wayland; do
		printf '%s: %s\n' "$p" "$(apt-cache policy "$p" 2>/dev/null | awk '/Candidate/ {print $2}')"
	done
	section "installed recommends that matter"
	dpkg-query -W -f '${Package} ${Version}\n' 'adwaita-icon-theme' 'gnome-themes-extra*' 'mint-*' 'yaru*' 'papirus*' 'fonts-*' 2>/dev/null
	;;
fedora)
	dnf -y -q install cinnamon cinnamon-control-center lightdm slick-greeter xorg-x11-drv-libinput gnome-terminal >/dev/null 2>&1 || echo "INSTALL FAILED"
	section versions
	rpm -q cinnamon muffin cjs nemo gtk3 gtk4 libadwaita xapps xdg-desktop-portal-xapp cinnamon-settings-daemon slick-greeter lightdm xorg-x11-server-Xorg xorg-x11-server-Xwayland 2>&1
	section "packages a look could use"
	for p in papirus-icon-theme rsms-inter-fonts rsms-inter-vf-fonts abattis-cantarell-fonts google-noto-sans-fonts mint-y-icons mint-themes mint-y-theme adwaita-icon-theme gnome-themes-extra xdg-desktop-portal-xapp; do
		printf '%s: %s\n' "$p" "$(dnf -q repoquery --latest-limit 1 --qf '%{version}-%{release}' "$p" 2>/dev/null | head -n 1)"
	done
	section "installed themes and fonts"
	rpm -qa | grep -Ei 'theme|icon|font|mint' | sort
	;;
esac

export GSETTINGS_BACKEND=memory
section "GSettings defaults (as the image ships them)"
glib-compile-schemas /usr/share/glib-2.0/schemas 2>&1 | head -n 5
for key in "org.cinnamon.theme name" \
	"org.cinnamon.desktop.interface gtk-theme" "org.cinnamon.desktop.interface icon-theme" \
	"org.cinnamon.desktop.interface cursor-theme" "org.cinnamon.desktop.interface font-name" \
	"org.cinnamon.desktop.wm.preferences theme" "org.cinnamon.desktop.wm.preferences titlebar-font" \
	"org.cinnamon.desktop.wm.preferences button-layout" \
	"org.gnome.desktop.interface gtk-theme" "org.gnome.desktop.interface color-scheme" \
	"org.x.apps.portal color-scheme" "org.x.apps.portal accent-color" \
	"org.cinnamon panels-enabled" "org.cinnamon panels-height" "org.cinnamon enabled-applets" \
	"org.cinnamon hotcorner-layout" "org.cinnamon app-menu-icon-name" \
	"org.cinnamon.desktop.background picture-uri" "org.nemo.desktop font" \
	"org.cinnamon.desktop.interface toolkit-accessibility"; do
	# shellcheck disable=SC2086 # schema and key
	printf '%s = %s\n' "$key" "$(gsettings get $key 2>&1)"
done
section "GSettings overrides shipped by packages"
ls /usr/share/glib-2.0/schemas/*.override 2>/dev/null
grep -H -E 'theme|font|icon|panel|applet' /usr/share/glib-2.0/schemas/*.override 2>/dev/null | head -n 60

section "themes"
ls /usr/share/themes
for d in /usr/share/themes/*; do printf '%s: %s\n' "$(basename "$d")" "$(ls "$d" | tr '\n' ' ')"; done
section "icon themes"
ls /usr/share/icons
section "Cinnamon's own theme"
ls -la /usr/share/cinnamon/theme | head -n 40
wc -l /usr/share/cinnamon/theme/cinnamon.css
grep -n '@import' /usr/share/cinnamon/theme/cinnamon.css /usr/share/themes/*/cinnamon/*.css 2>/dev/null | head
head -n 60 /usr/share/cinnamon/theme/cinnamon.css
grep -n -E '^\.(panel|menu|popup-menu|calendar|window-list|grouped-window|sound-player|applet)[a-z-]* *\{' /usr/share/cinnamon/theme/cinnamon.css | head -n 80
section "St @import support (strings in the shell library)"
for lib in /usr/lib*/cinnamon/libst*.so* /usr/lib/*/cinnamon/libst*.so* /usr/lib64/cinnamon/libst*.so*; do
	[ -f "$lib" ] || continue
	printf '%s: ' "$lib"
	strings "$lib" 2>/dev/null | grep -c -i -E 'import' || python3 -c "import sys; d=open(sys.argv[1],'rb').read(); print(d.count(b'import'))" "$lib"
done

section "applets"
ls /usr/share/cinnamon/applets
section "menu applet settings"
python3 -c 'import json; d=json.load(open("/usr/share/cinnamon/applets/menu@cinnamon.org/settings-schema.json")); print({k: v.get("default") for k, v in d.items() if "default" in v})'
section "grouped window list settings"
python3 -c 'import json; d=json.load(open("/usr/share/cinnamon/applets/grouped-window-list@cinnamon.org/settings-schema.json")); print({k: v.get("default") for k, v in d.items() if "default" in v})'
section "calendar settings"
python3 -c 'import json; d=json.load(open("/usr/share/cinnamon/applets/calendar@cinnamon.org/settings-schema.json")); print({k: v.get("default") for k, v in d.items() if "default" in v})'

section "sessions"
ls -la /usr/share/xsessions /usr/share/wayland-sessions 2>&1
cat /usr/share/wayland-sessions/*cinnamon* 2>/dev/null
section "fonts"
fc-list : family 2>/dev/null | sort -u | head -n 60
section "cinnamon-settings modules"
ls /usr/share/cinnamon/cinnamon-settings/modules 2>/dev/null | tr '\n' ' '
echo
section "end"
