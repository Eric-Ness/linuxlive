#!/bin/bash
# Run by .github/workflows/look-preview.yml in a container of the base: look-preview.sh <base> <style>.
# Themes it as the image build would, starts Cinnamon on a virtual screen and
# photographs the desktop, menu, files and welcome window into /out.
set -eu
base=$1 style=$2 arm=$3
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
js() { timeout 10 gdbus call --session --dest org.Cinnamon --object-path /org/Cinnamon --method org.Cinnamon.Eval "$1" >/dev/null 2>&1 || true; }
menu='const menu = imports.ui.appletManager.getRunningInstancesForUuid("menu@linuxlive")[0];'
end=$(($(date +%s) + 660)) n=0 bad=0
while [ "$(date +%s)" -lt $end ]; do
	n=$((n + 1))
	cinnamon --replace >/tmp/cinnamon.log 2>&1 &
	pid=$!
	sleep 6
	python3 /usr/libexec/linuxlive/welcome >/dev/null 2>&1 & w=$!
	nemo-desktop >/dev/null 2>&1 & d=$!
	sleep 3; js "$menu menu.menu.open(true);"
	sleep 2; js "$menu menu._linuxliveHome.showList();"
	sleep 2; js "$menu menu.menu.close(true);"
	sleep 2
	if kill -0 $pid 2>/dev/null; then
		kill -9 $pid; wait $pid 2>/dev/null
	else
		wait $pid; rc=$?; bad=$((bad + 1)); echo "start $n: gone, exit $rc"; tail -3 /tmp/cinnamon.log
	fi
	kill -9 $w $d 2>/dev/null; pkill -9 -x nemo-desktop; sleep 1
done
echo "RESULT starts=$n gone=$bad COGL_DEBUG=${COGL_DEBUG:-unset}"
SESSION
[ "$arm" = control ] || printf '%s\n' "export COGL_DEBUG=$arm" | cat - /tmp/session.sh >/tmp/s2 && { [ "$arm" = control ] || mv /tmp/s2 /tmp/session.sh; }
sudo -u live -H sh -c 'mkdir -p ~/.config; cp -r /etc/skel/. ~/; Xvnc :9 -geometry 1280x800 -depth 24 -SecurityTypes None >/dev/null 2>&1 & sleep 2; DISPLAY=:9 dbus-run-session bash /tmp/session.sh' || true
