#!/bin/bash
# Run by .github/workflows/look-preview.yml in a container of the base: look-preview.sh <base> <style>.
# Themes it as the image build would, starts Cinnamon on a virtual screen and
# photographs the desktop, menu, files and welcome window into /out.
set -eu
base=$1 style=$2
case $base in
fedora)
	dnf install -y -q --setopt=install_weak_deps=False cinnamon cinnamon-settings-daemon cinnamon-control-center cinnamon-session nemo gnome-terminal gnome-calculator file-roller gnome-disk-utility gnome-software \
		slick-greeter lightdm tigervnc-server-minimal xdotool ImageMagick xprop feh dbus-x11 dbus-daemon fontconfig mesa-dri-drivers python3-jsonschema python3-pyyaml adwaita-icon-theme \
		papirus-icon-theme rsms-inter-fonts lato-fonts aajohan-comfortaa-fonts ibm-plex-sans-fonts ibm-plex-serif-fonts ibm-plex-mono-fonts jetbrains-mono-fonts \
		glib2 sudo procps-ng findutils util-linux >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
	;;
*)
	export DEBIAN_FRONTEND=noninteractive
	fonts="fonts-inter fonts-lato fonts-comfortaa fonts-jetbrains-mono"
	[ "$base" = debian ] || fonts="$fonts fonts-ibm-plex gnome-icon-theme"
	apt-get update -qq
	# shellcheck disable=SC2086
	apt-get install -y -qq --no-install-recommends cinnamon nemo gnome-terminal gnome-calculator file-roller gnome-disk-utility gnome-software \
		slick-greeter lightdm tigervnc-standalone-server xdotool imagemagick x11-utils feh dbus-x11 fontconfig libgl1-mesa-dri python3-jsonschema python3-yaml adwaita-icon-theme \
		papirus-icon-theme $fonts libglib2.0-bin sudo >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
	;;
esac

cp -r /src /work && cd /work
case $style in
sheet) spec=look-ubuntu ;;
chart) spec=look-tikihead ;;
playful) spec=look-lawndarts ;;
printout) spec=look-numberstations ;;
console) spec=look-opensourceintel ;;
esac
# The same example on this base. Debian has no IBM Plex: the nearest it has.
python3 - "examples/$spec.yaml" "$base" <<'PY'
import sys, yaml
path, base = sys.argv[1:]
spec = yaml.safe_load(open(path, encoding="utf-8"))
spec["base"] = base
if base == "debian":
    from linuxlive.compiler.look_style import STARTS
    near = {"plex-sans": "inter", "plex-serif": "lato", "plex-mono": "jetbrains-mono"}
    style = spec["branding"].setdefault("style", {})
    start = STARTS[style.get("start", "sheet")]
    for key, was in (("font", start.font), ("title_font", start.titles)):
        if style.get(key, was) in near:
            style[key] = near[style.get(key, was)]
yaml.safe_dump(spec, open("examples/preview.yaml", "w", encoding="utf-8"))
PY
python3 -m linuxlive compile examples/preview.yaml -o /tmp/context
cp -r /tmp/context/rootfs/. /
# finalize's own functions, then only the ones for Cinnamon.
sed '/^rewrite_os_release$/,$d' /usr/libexec/linuxlive/finalize | sed '/^# In order/,$d' >/tmp/functions.sh
printf 'mkdir -p /etc/X11\nLL_DOCK="nemo.desktop org.gnome.Calculator.desktop org.gnome.Terminal.desktop"\nbrand_cinnamon\n' >>/tmp/functions.sh
chmod +x /usr/libexec/linuxlive/* || true
sh -eu /tmp/functions.sh

useradd -m live
mkdir -p /run/dbus && dbus-daemon --system --fork || true
cat >/tmp/session.sh <<'SESSION'
export XDG_CURRENT_DESKTOP=X-Cinnamon XDG_SESSION_DESKTOP=cinnamon DESKTOP_SESSION=cinnamon XDG_SESSION_TYPE=x11 LIBGL_ALWAYS_SOFTWARE=1 GDK_BACKEND=x11 LANG=C.UTF-8
export XDG_RUNTIME_DIR=/tmp/run-live; mkdir -p -m 700 $XDG_RUNTIME_DIR
cd ~
mkdir -p Desktop Documents Downloads Music Pictures Public Templates Videos
printf 'XDG_DESKTOP_DIR="$HOME/Desktop"\nXDG_DOWNLOAD_DIR="$HOME/Downloads"\nXDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_MUSIC_DIR="$HOME/Music"\nXDG_PICTURES_DIR="$HOME/Pictures"\nXDG_VIDEOS_DIR="$HOME/Videos"\nXDG_PUBLICSHARE_DIR="$HOME/Public"\nXDG_TEMPLATES_DIR="$HOME/Templates"\n' >~/.config/user-dirs.dirs
touch Documents/budget.ods Pictures/kitchen.png notes.txt
python3 - <<'PY' || true
import gi, os
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
for f in ("notes.txt", "Pictures/kitchen.png", "Documents/budget.ods"):
    Gtk.RecentManager.get_default().add_item("file://" + os.getcwd() + "/" + f)
GLib.timeout_add(900, Gtk.main_quit); Gtk.main()
PY
settings=$(find /usr/lib /usr/libexec -name csd-xsettings | head -1)
[ -z "$settings" ] || "$settings" >/out/xsettings.log 2>&1 &
cinnamon --replace >/out/cinnamon.log 2>&1 &
shot() { import -window root "/out/$1.png" || true; }
js() { gdbus call --session --dest org.Cinnamon --object-path /org/Cinnamon --method org.Cinnamon.Eval "$1" || true; }
sleep 14
feh --no-fehbg --bg-fill /usr/share/backgrounds/linuxlive/wallpaper.png
nemo-desktop >/dev/null 2>&1 &
sleep 3; shot 1-desktop
menu='const menu = imports.ui.appletManager.getRunningInstancesForUuid("menu@linuxlive")[0];'
js "$menu menu.menu.open(false);"
sleep 3; shot 2-menu
js "$menu let m = menu.menu.actor, c = menu.main_container, n = m.get_theme_node(), M = imports.ui.main.layoutManager.findMonitorForActor(menu.actor); 'sizes ' + JSON.stringify([M.height, c.natural_height, c.get_preferred_height(-1), c.height, m.get_preferred_height(-1), m.height, n.get_margin(0), n.get_margin(2), n.get_padding(2), menu.popup_height, menu._size_dirty, m.style])"
echo "menu:"; js "$menu let a = menu.menu.actor; JSON.stringify([a.x, a.y, a.width, a.height, a.opacity, a.visible, a.style_class, menu._applet_icon && menu._applet_icon.get_icon_size()])"
xdotool key Up; sleep 1; xdotool key Return; sleep 2; shot 3-menu-all
xdotool type themes; sleep 2; shot 3-menu-search
js "$menu menu.menu.close(false)"
nemo ~ >/dev/null 2>&1 & sleep 6; shot 4-files
js "$menu menu.menu.open(true);"; sleep 3; shot 5-menu-over-files
js "$menu menu.menu.close(false)"; js 'const c = imports.ui.appletManager.getRunningInstancesForUuid("calendar@cinnamon.org")[0]; c.menu.open(false);'; sleep 2; shot 6-calendar
js 'const c = imports.ui.appletManager.getRunningInstancesForUuid("calendar@cinnamon.org")[0]; c.menu.close(false);'
pkill -x nemo; sleep 1; gnome-calculator >/dev/null 2>&1 & gnome-terminal >/dev/null 2>&1; sleep 6; shot 7-apps
pkill -f gnome-calculator; pkill -f gnome-terminal-server; python3 /usr/libexec/linuxlive/welcome >/out/welcome.log 2>&1 & sleep 4; shot 8-welcome
# Still up at the end, with all of the look loaded.
js "$(cat /usr/share/linuxlive/look/check.js)" | tee /out/look.txt
grep -q '"whole"' /out/look.txt && touch /out/desktop-ok
cp ~/.cinnamon/glass.log ~/.local/state/cinnamon/glass.log /out/ 2>/dev/null || true
SESSION
chmod 777 /out
timeout 240 sudo -u live -H sh -c 'mkdir -p ~/.config; cp -r /etc/skel/. ~/; Xvnc :9 -geometry 1280x800 -depth 24 -SecurityTypes None >/out/screen.log 2>&1 & sleep 2; DISPLAY=:9 dbus-run-session bash /tmp/session.sh' || true
grep -iE "linuxlive|error|warning|critical" /out/cinnamon.log | sort | uniq -c | sort -rn | head -40
ls -la /out
[ -e /out/desktop-ok ] || { echo "Cinnamon is not running with the whole look: $(cat /out/look.txt)"; head -20 /out/cinnamon.log; exit 1; }
