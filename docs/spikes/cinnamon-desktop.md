# Spike: a linuxlive desktop of our own, on Cinnamon

December 2026, branch `spike/cinnamon-desktop`. The question: could linuxlive
ship "its own desktop" as an opinionated, branded layer on Cinnamon (level 1:
theme, layout, defaults, welcome app; no fork, no packages of our own)?

**Recommendation: go**, as an opt-in look on Cinnamon for Ubuntu and Debian
first, with Fedora in the same release only if we accept a second stylesheet
to maintain. The layer works on all three bases with no new packages of our
own, it boots and passes every existing test, and it costs about six to eight
weeks to finish. The lasting cost is following Cinnamon's stylesheet from one
release to the next; the reasons and the conditions are under
[Recommendation](#recommendation).

## What was built

One new spec option, off unless a spec asks for it:

```yaml
desktop: cinnamon
branding:
  accent_color: "#c4552b"
  look: linuxlive        # upstream (the default) or linuxlive
```

With `look: linuxlive` the compiler adds, as data like the rest of the
branding (so "Build it for me" still builds it):

| Piece | How |
| --- | --- |
| Shell theme (panel, menus, calendar, dialogs, notifications) | Cinnamon's own Sass at the release each base ships, compiled with a light palette and our rules ([`_colors.scss`](../../linuxlive/data/look/sass/_colors.scss), [`_linuxlive.scss`](../../linuxlive/data/look/sass/_linuxlive.scss)) by [`scripts/make_cinnamon_theme.py`](../../scripts/make_cinnamon_theme.py). The script compiles twice with stand-in accents, turns every colour drawn from the accent into a placeholder, and the compiler fills them from `branding.accent_color`. One template per Cinnamon version (`cinnamon-6.4.css.in`, `cinnamon-6.6.css.in`); finalize keeps the one matching the image's Cinnamon and stops the build if there is none. |
| GTK 3 apps | Adwaita's own Sass (3.24), compiled the same way with our colours and flat drawing ([`make_gtk_theme.py`](../../scripts/make_gtk_theme.py)), then every corner squared. |
| Icons | Folders and the bin are our own ([`look_icons.py`](../../linuxlive/compiler/look_icons.py)): a square sheet of paper with the windows' tab in the exact accent, drawn once for 32 px and up and once for smaller sizes. Line icons for the desktop's apps, settings and symbols come from [`look_glyphs.py`](../../linuxlive/compiler/look_glyphs.py). Papirus has the rest. Finalize follows Papirus's links between folder names and points each (about 105) at ours, so none of its own folders shows; a kind we have no drawing for, such as `folder-git`, gets the plain folder. |
| Font | Inter, for the shell, apps and title bars. |
| Layout and defaults | One thin bottom panel: the menu, pinned and running apps on the left; status and clock on the right. The menu has a front page of favourites and recent files. The top-left hot corner shows all windows. Calendar format, button layout, prefer-light colour scheme, the lock screen's clock, the login screen's theme and font. |
| Welcome app | [`/usr/libexec/linuxlive/welcome`](../../linuxlive/data/rootfs/look-linuxlive/usr/libexec/linuxlive/welcome): Python and GTK 3, which every Cinnamon already has. The distro's logo and name, Install (live session only), Get apps, Make it yours, Settings. In the menu as "Welcome to <name>"; opens at every login until its box is unticked (`/etc/xdg/autostart`, and a marker in the user's own config), except when the boot menu's Install entry opens the installer. |
| Packages | From each base's archive only: `papirus-icon-theme` and `fonts-inter` (`rsms-inter-fonts` on Fedora). |

Specs without the option compile exactly as before, apart from the shared
finalize script, whose new function only runs with `LL_LOOK=linuxlive`.
Examples: [`examples/look-ubuntu.yaml`](../../examples/look-ubuntu.yaml),
`look-debian.yaml` and `look-fedora.yaml` (Lawn Darts Linux in the look, with
its own id so nothing collides with the published Lawn Darts).

The spike also adds `scripts/boottest.py --tour`, which types keys into the
live session over QMP (Super for the menu, a search, Enter, Super+C for the
calendar) and takes a screenshot at each step. `build.yml` and `spike.yml`
take a `tour` input that runs it once after the checks. It is not a check.

### The look

The first pass was light with a roomy 44 px panel, a centred icon task list
and round popups. Eric then shared the aesthetic he is after: Anthropic's
film of a prototype operating system, with cool pale neutrals, a single warm
accent, a thin quiet bar of app names and restrained windows. The second pass
follows that: a 30 px panel of app names, cooler neutrals and a navy ink,
smaller radii, flat title bars, and terracotta as the default accent when a
spec gives none. It deliberately avoids Mint-Y's signatures: no dark panel,
no favourites column in the menu, no Mint-Y green, different icons and font.

Eric's verdict on the second pass was that it still read as standard
Cinnamon, and that he wanted to keep the bottom bar but change the pieces.
The third pass does that, and was built on Ubuntu only, the quickest base to
turn round in CI:

- **Square corners everywhere.** `scripts/make_cinnamon_theme.py` sets every
  radius variable in Cinnamon's Sass to 0 before compiling (menus, popups,
  dialogs, OSDs), and our own rules square the rest; only dots (event dots,
  badges, the pointer ripple) stay round. GTK apps lose theirs too:
  [`scripts/make_gtk_square.py`](../../scripts/make_gtk_square.py) takes every
  selector Adwaita (GTK 3.24) gives a radius and writes it again at 0, after
  the import, because a blanket `*` rule loses to Adwaita's own. Radios and
  scale knobs stay round.
- **A title bar of our own**, on the focused window: a solid accent tab at the
  left edge, a 2px accent rule across the top, and window buttons as small
  square boxes with close filled in the accent. Unfocused windows drop both
  marks and the fill. Cinnamon's window manager draws its frames (Files,
  Settings) from the same GTK rules, because its theme is "Default", which
  doesn't exist and falls back to GTK; there the buttons are a little larger
  and always show their glyphs, while in GTK's own title bars (the welcome
  app) the glyphs appear on hover.
- **A pale wallpaper** for the look examples, soft blue-grey with a faint warm
  patch ([`examples/assets/look/wallpaper.png`](../../examples/assets/look/wallpaper.png), 78 KB).

Layouts with a top bar and a dock, or a left rail, were sketched and set
aside: the bottom bar stays.

The fourth pass restyled the panel and the menu, carrying the title bar's
accent tab through both:

- **The menu button** is the distro's name on an accent block, the full height
  of the panel (the applet's own label setting, its icon left empty).
- **Running apps** are plain names; the focused one is white with the accent
  tab on its left edge, like its title bar. No underline.
- **The menu** is square, its categories an index with the tab on the
  selected one (and on the selected app), and it has **a footer**: the distro
  and its version, then Lock, Log out and Power off.

The footer needs code, not just a theme. Rather than fork Cinnamon's menu,
`finalize` copies the image's own `menu@cinnamon.org` to `menu@linuxlive`,
renames its `main()` and appends
[`menu.js`](../../linuxlive/data/rootfs/look-linuxlive/usr/share/linuxlive/look/menu.js),
whose `main()` calls upstream's and then adds the footer and the button's
style class. The menu stays whatever Cinnamon the base ships; the build stops
if upstream ever has more or fewer than one `main()`, or still names itself
anywhere in the copy. That last check exists because the first build of this
pass had no menu at all: the applet asks for its settings as
`menu@cinnamon.org` in its code, the copy asked for the stock applet's, and it
never started. CI passed that build anyway (see the follow-ups).

The clock has a slot of its own, with a divider before it, and the menu a
divider between categories and apps. Two limits of Cinnamon's CSS got in the
way. An inset shadow is only painted on an element with a background or a
border, and every side of a border is painted in the top side's colour, so
`border-left: 1px solid` alone is invisible. The colour has to be set on all
sides and the width on one; a test keeps the shorthand out.

Eric then asked for a smaller menu. It is 440 by 400 plus the footer, where
Cinnamon's is 590 by 515, with 20 px icons, tighter rows and gutters, and
without the strip Cinnamon keeps for the selected app's description.

The fifth pass is a redesign from scratch, after Eric asked for something far
more polished, worked out as mockups first and built on Ubuntu. Sheets of
paper on a desk, with one mark of colour: the accent only shows where you are
(the tab on the window in use, the rule under its name in the panel, today in
the calendar), and the main button is ink. It replaces the accent blocks and
side tabs of the passes above.

- **App windows** are Adwaita 3.24 compiled from its Sass with our colours and
  flat drawing ([`scripts/make_gtk_theme.py`](../../scripts/make_gtk_theme.py)),
  not rules patched on top. Cinnamon always centres window titles, so the
  mockups' mark beside the title became a short tab at the window's top left,
  the same as on the folders.
- **Window shadows** are drawn by Muffin from fixed numbers no theme can reach.
  Our menu applet runs inside Cinnamon and sets softer ones.
- **Line icons** for the desktop's apps, every Cinnamon settings page and the
  small symbols in Files and the panel, each a line of strokes in
  [`look_glyphs.py`](../../linuxlive/compiler/look_glyphs.py). Apps we haven't
  drawn (Firefox, VLC) keep their own.
- **The menu** opens on a page of its own: eight favourites, the last three
  files, and an icon footer. All apps and typing lead to Cinnamon's own list
  and search, which stay upstream's code. If our page fails to start, the stock menu is
  what's left.
- **The welcome window** has the distro's name on a sheet at the left and four
  steps at the right. **The lock screen** is the paper, dimmed, with a thin
  pale clock and a white password box. The mockup's was light, but
  cinnamon-screensaver paints 70% black over the wallpaper and places the
  password box itself. Changing that means patching its code, which an update
  would undo.
- **Files** hides its menu bar until Alt and its status bar altogether, which also
  hides the free space and the zoom slider.
- **The wallpaper** (`scripts/make_look_wallpaper.py`) and the examples' mark
  (`scripts/make_look_images.py`) are drawn by scripts. The spec still owns both.

Screenshots from CI's live session (QEMU, 1280×800, Ubuntu 26.04, accent
`#c4552b`).

| | |
| --- | --- |
| Stock Cinnamon on Ubuntu (Lawn Darts, main) ![before](cinnamon-desktop/before-stock-cinnamon.jpg) | The look: default state ![desktop](cinnamon-desktop/ubuntu-desktop.jpg) |
| The menu: favourites and recent files ![menu](cinnamon-desktop/ubuntu-menu.jpg) | All apps, Cinnamon's own list ![all apps](cinnamon-desktop/ubuntu-menu-all.jpg) |
| Files ![files](cinnamon-desktop/ubuntu-files.jpg) | The welcome window ![welcome](cinnamon-desktop/ubuntu-welcome.jpg) |
| A settings window ![settings](cinnamon-desktop/ubuntu-settings-themes.jpg) | The terminal ![terminal](cinnamon-desktop/ubuntu-terminal.jpg) |
| The longest name a spec allows, 40 characters: the menu button stops at 200 px ![long name](cinnamon-desktop/ubuntu-long-name.jpg) | |
| The calendar ![calendar](cinnamon-desktop/ubuntu-calendar.jpg) | The lock screen ![lock](cinnamon-desktop/ubuntu-lock.jpg) |

The fourth pass: [menu](cinnamon-desktop/v4-ubuntu-menu.jpg),
[files](cinnamon-desktop/v4-ubuntu-files.jpg),
[welcome](cinnamon-desktop/v4-ubuntu-welcome.jpg).
The third pass: [files](cinnamon-desktop/v3-ubuntu-files.jpg),
[welcome](cinnamon-desktop/v3-ubuntu-welcome.jpg). The second pass, before the
square pieces: [welcome](cinnamon-desktop/v2-ubuntu-welcome.jpg), [desktop](cinnamon-desktop/v2-ubuntu-desktop.jpg),
[menu](cinnamon-desktop/v2-ubuntu-menu.jpg),
[files](cinnamon-desktop/v2-ubuntu-files.jpg),
[calendar](cinnamon-desktop/v2-ubuntu-calendar.jpg). The first pass (44 px
panel, centred icons): [welcome](cinnamon-desktop/v1-ubuntu-welcome.jpg), [menu](cinnamon-desktop/v1-ubuntu-menu.jpg),
[settings](cinnamon-desktop/v1-ubuntu-settings-themes.jpg),
[calendar](cinnamon-desktop/v1-ubuntu-calendar.jpg), and the same on
[Debian 13](cinnamon-desktop/v1-debian-calendar.jpg).

### One look, many distros: styles

Eric's next review: the look was too tied to one distro and wouldn't travel to
Tiki Head, Lawn Darts, Number Stations or OpenSourceIntel Linux. So the sixth
pass takes everything that gave it a character out of the theme and puts it in
the spec:

```yaml
branding:
  look: linuxlive
  accent_color: "#b9822f"
  style:
    start: chart        # sheet (the default, the fifth pass), chart, playful, printout, console
    colors: {paper: "#f7f1e3", ink: "#12303d", main: "#12485a", bar: "#0c2b3a"}
    corners: soft       # square, soft, round, very-round
    layout: centred     # bottom, centred, floating, top, side
    menu: banner        # tiles, banner, list, rail
```

`start` gives every choice a value; any of them can then be changed, so the
starts are examples and not the limit. The rest are `title_bar`, `mark`,
`font`, `title_font`, `icons`, `folders` and `greeting`.

| | |
| --- | --- |
| Tiki Head, `chart` ![Tiki Head](cinnamon-desktop/v6-tikihead.jpg) | Lawn Darts, `playful` ![Lawn Darts](cinnamon-desktop/v6-lawndarts.jpg) |
| Number Stations, `printout` ![Number Stations](cinnamon-desktop/v6-numberstations.jpg) | OpenSourceIntel, `console` ![OpenSourceIntel](cinnamon-desktop/v6-opensourceintel.jpg) |

Pictures from the preview below; the discs look the same. These are example specs in this repository (`examples/look-*.yaml`). The
released distros are unchanged, and three of them use GNOME: taking a style
means moving to Cinnamon.

- **Colours.** The themes are compiled from upstream's Sass with stand-in
  colours, corners and fonts, three sets of them; the generator compares the
  results and writes down what each value is ("ink, 30% towards paper"). The
  compiler fills in the spec's. A test tries close to 4,000 combinations,
  yellow on white included, and holds text to a readable contrast in all of
  them.
- **Layouts and menus** are short stylesheets over the shell theme
  (`linuxlive/data/look/parts/`) and one menu script. Cinnamon's panel can't be
  split, so the floating bar is a clear panel whose three zones are drawn as
  pieces: a window can't be put between them.
- **Limits.** Paper must be light (the bar may be dark): Cinnamon's Sass
  takes another path for dark themes. Debian has IBM Plex only in contrib,
  which our images don't use, so the spec check refuses it there. Apps built
  with GTK 4 (Calculator, Software) and Flatpaks keep their own looks.
- **A quick preview.** `look-preview.yml` runs Cinnamon on a virtual screen in
  a container and photographs all five starts in about four minutes, against 35 for a
  disc. It found a menu 2^32 pixels high (Cinnamon stores margins as unsigned
  numbers, and one was -8px), which every check had passed. It is also a start
  on previews for the Workshop.

## It boots

| Build (CI, hand-run of `spike.yml` with `only` and `tour`) | Result |
| --- | --- |
| `look-tikihead`, sixth pass ([run 50513528256](https://github.com/Eric-Ness/linuxlive/actions/runs/50513528256)) | **Passed** (98 checks), seen in the tour |
| `look-lawndarts`, sixth pass ([run 50513536527](https://github.com/Eric-Ness/linuxlive/actions/runs/50513536527)) | **Passed** (98 checks), seen in the tour |
| `look-numberstations`, sixth pass ([run 50513544737](https://github.com/Eric-Ness/linuxlive/actions/runs/50513544737)) | **Passed** (99 checks), seen in the tour |
| `look-opensourceintel`, sixth pass ([run 50513552352](https://github.com/Eric-Ness/linuxlive/actions/runs/50513552352)) | **Passed** (98 checks), seen in the tour |
| `look-tikihead`, sixth pass, first try ([run 50508922024](https://github.com/Eric-Ness/linuxlive/actions/runs/50508922024)) | Built, booted and installed, but the menu was 2^32 pixels high (fixed); the one failed check was a JPEG wallpaper, which it can't measure |
| `look-ubuntu`, fifth pass: Welcome at login and unticked, a 40-character name ([run 50503434367](https://github.com/Eric-Ness/linuxlive/actions/runs/50503434367)) | **Passed** (99 checks), seen in the tour |
| `look-ubuntu`, fifth pass: Welcome at login, first try ([run 50500938962](https://github.com/Eric-Ness/linuxlive/actions/runs/50500938962)) | **Passed** (99 checks), but in the tour Shift+Tab missed Welcome's tick box (fixed) |
| `look-ubuntu`, fifth pass: lock screen made readable, Debian's logo gone ([run 50496351001](https://github.com/Eric-Ness/linuxlive/actions/runs/50496351001)) | **Passed** (97 checks), seen in the tour |
| `look-ubuntu`, fifth pass: lock screen, first seen ([run 50494023014](https://github.com/Eric-Ness/linuxlive/actions/runs/50494023014)) | **Passed** (97 checks), but dark words on a dimmed wallpaper and Debian's logo as the user's picture |
| `look-ubuntu`, fifth pass: menu, recent files, pinned Flatpaks ([run 50491058913](https://github.com/Eric-Ness/linuxlive/actions/runs/50491058913)) | **Passed** (97 checks), all seen in the tour |
| `look-ubuntu`, fifth pass: the menu, first try ([run 50431236763](https://github.com/Eric-Ness/linuxlive/actions/runs/50431236763)) | Stopped in finalize: the pinned apps fix read a list that isn't set there (fixed, and its test now runs as strictly as the build) |
| `look-ubuntu`, fifth pass: icons and welcome window ([run 50428254104](https://github.com/Eric-Ness/linuxlive/actions/runs/50428254104)) | **Passed** (97 checks) |
| `look-ubuntu`, fifth pass: windows, panel and wallpaper ([run 50425159348](https://github.com/Eric-Ness/linuxlive/actions/runs/50425159348)) | **Passed** (97 checks) |
| `look-ubuntu`, the look's own folder icons ([run 50405547076](https://github.com/Eric-Ness/linuxlive/actions/runs/50405547076)) | **Passed** (97 checks), seen in Files and the panel |
| `look-ubuntu`, the compact menu and both dividers ([run 50399611436](https://github.com/Eric-Ness/linuxlive/actions/runs/50399611436)) | **Passed** (97 checks), both seen in the tour |
| `look-ubuntu`, fourth pass: panel, menu and its footer ([run 50360222533](https://github.com/Eric-Ness/linuxlive/actions/runs/50360222533)) | **Passed** (97 checks), menu and footer seen in the tour |
| `look-ubuntu`, fourth pass, first try ([run 50354208831](https://github.com/Eric-Ness/linuxlive/actions/runs/50354208831)) | Passed every check, but the panel had no menu: the copied applet still asked for `menu@cinnamon.org`'s settings (fixed) |
| `look-ubuntu`, third pass: square, title bars, wallpaper ([run 50343928667](https://github.com/Eric-Ness/linuxlive/actions/runs/50343928667)) | **Passed**: built, booted five ways, installed, verified (97 checks) |
| `look-ubuntu`, second pass ([run 50308571400](https://github.com/Eric-Ness/linuxlive/actions/runs/50308571400)) | **Passed**: built, booted five ways, installed, verified (96 checks) |
| `look-ubuntu`, first pass ([run 50307207603](https://github.com/Eric-Ness/linuxlive/actions/runs/50307207603)) | **Passed** |
| `look-debian`, first pass ([run 50307212109](https://github.com/Eric-Ness/linuxlive/actions/runs/50307212109)) | **Passed** |
| `look-fedora`, first pass, installing from the stick ([run 50307216898](https://github.com/Eric-Ness/linuxlive/actions/runs/50307216898)) | Built, booted five ways, live session and tour fine; **the unattended install failed** (both UEFI and BIOS): an installer bug, since fixed, see [Fedora's install](#fedoras-install) |
| `look-ubuntu`, very first try | Stopped in finalize: Nemo's desktop font can't be set per desktop (fixed, below) |

"Passed" means every check the other examples get: five firmware and media
boots, the install test and the installed disk's boots, then
`verify-results` (the wallpaper on screen, the boot splash, no failed
services or crashes, the dock settings).

### Fedora's install

On Fedora the image deployed to the disk ("Installation complete!" from
bootc), then the installer stopped in its next step, "Setting up the system",
with no error message, on UEFI and on BIOS alike. The look changes nothing the
installer reads, but that is an argument, not a measurement, so the same
install from the stick ran on the stock Lawn Darts Fedora (no look):
it failed the same way, on UEFI and on BIOS, with every other check passing
([run 50319724306](https://github.com/Eric-Ness/linuxlive/actions/runs/50319724306),
1 of 68 checks failed). The failure is in installing Fedora Cinnamon from the
stick, not in the look. The cause was one unguarded `findmnt` in the
installer under `set -euo pipefail`, which ended the script silently when
bootc left nothing mounted; it is fixed on main by
[#9](https://github.com/Eric-Ness/linuxlive/pull/9), merged into this branch.
The look's Fedora build was not re-run after the third pass: the spike now
builds Ubuntu only.

## Per base: measured

A probe (a workflow since removed, [in the history](https://github.com/Eric-Ness/linuxlive/blob/2f96784/scripts/spike/cinnamon-probe.sh))
installed the catalog's Cinnamon packages in each base's container and printed
what is there; the builds above then ran the same theme on each.

| | Ubuntu 26.04 | Debian 13 | Fedora 44 |
| --- | --- | --- | --- |
| Cinnamon | 6.4.13 | 6.4.10 | **6.6.9** |
| Muffin | 6.4.1 | 6.4.1 | 6.6.3 |
| GTK 3 / libadwaita | 3.24.52 / 1.9.1 | 3.24.49 / 1.7.6 | 3.24.52 / 1.9.4 |
| XApp | 3.2.2 | 2.8.8 | 3.2.2 |
| Stock shell theme | Cinnamon's own (dark) | Cinnamon's own (dark) | **Mint-Y-Dark-Aqua** |
| Stock GTK theme / icons | Adwaita / MATE | Adwaita / GNOME | **Mint-Y-Dark-Aqua / Mint-Y-Aqua** |
| Stock font, panel | Sans 9, 40 px | Sans 9, 40 px | Noto Sans 9, 32 px |
| Papirus | 20250501+git20260316 | 20250501 | 20250501 |
| Inter | `fonts-inter` 4.1 | `fonts-inter` 4.1 | `rsms-inter-fonts` 4.1 |
| Wayland session | "Experimental" | "Experimental" | "Experimental" |

What differs, and what it costs:

- **Ubuntu and Debian are one target.** Both ship Cinnamon 6.4, take the same
  stylesheet, the same applet keys and the same package names; the builds
  logged the same steps on both. Debian's older XApp and libadwaita changed
  nothing visible.
- **Fedora is a second target.** Cinnamon 6.6 rebuilt the menu (a sidebar with
  the avatar and system buttons, new `appmenu-*` style classes, other settings
  keys) and added variables to the Sass. The generator compiles 6.6's own Sass
  as easily as 6.4's, so the cost is not compiling it but *looking at it*:
  every rule in `_linuxlive.scss` has to be checked against both menus, and
  each Cinnamon release can move selectors again.
- **Fedora's 6.6 looks different with the same look.** The menu is 6.6's:
  a sidebar of favourites (Firefox, System Settings, Terminal, Files) with
  lock, log-out and a red power button, category icons and descriptions under
  each app ([screenshot](cinnamon-desktop/v1-fedora-menu.jpg)). Fedora's Nemo
  settings also put Computer, Home and Trash on the desktop. The menu has since
  been fixed: its sidebar is off and the look's rules follow 6.6's names.
- **Fedora's Cinnamon is Mint-Y out of the box.** Fedora's packages pull in
  `mint-themes` and set Mint-Y-Dark-Aqua for the shell, the apps and the login
  screen. Today's "Cinnamon on Fedora" distros therefore look like Linux Mint;
  the look's overrides (a later `zz_` file) replace all of it.
- **Settings that don't travel.** Some keys exist on one version only (6.4's
  `favbox-show`, 6.6's `show-avatar`); finalize sets only the keys the image
  has and logs which. Nemo's desktop font is a translatable key that GSettings
  refuses per desktop, so the look leaves it alone (the pipeline's own
  override check caught this on the first build).
- **No accent API to plug into.** None of the bases' XApp portals has an accent
  colour, and Cinnamon has no accent setting, so the accent has to be baked
  into the generated themes (which is what the compiler does).
- **What the look can't reach.** Flatpak apps (every app linuxlive installs
  from Flathub) don't see host GTK themes; GTK 4 and libadwaita apps ignore GTK
  themes altogether. They follow the portal's prefer-light, so they stay light,
  but in their own blue. Firefox and VLC look as they do everywhere.

To support all three: one palette and one rules file; a stylesheet template
per Cinnamon minor version in use (two today); per-version applet keys (a
small table); per-base package names (a small table). Ubuntu 26.04 is an LTS
and Debian 13 a stable release: both stay on 6.4 for years, while Fedora moves
to a new Cinnamon about once a year.

## Wayland

All three bases ship Cinnamon's Wayland session labelled "Cinnamon on Wayland
(Experimental)"; linuxlive logs in to the X11 session through LightDM, as the
Lawn Darts examples already do. Upstream, Cinnamon 6.8 (November 2026, Linux
Mint 27) drops the experimental label, though Mint still starts on X11 by
default. None of our bases has 6.8: Ubuntu 26.04 and Debian 13 will keep 6.4
for their lifetimes, Fedora gets 6.8 in a later release.

What that means for the look: the shell theme, GTK theme, icons and
GSettings defaults are read by the same Cinnamon in either session, so they
should carry over, but the spike only booted the X11 session; nothing here was
tested on Wayland. The long-term risk is not the theme but the base. An X11 Cinnamon on 6.4 for the life of an LTS, while
upstream and Mint move to Wayland, means our Ubuntu and Debian looks freeze
on the oldest stylesheet, and any Wayland-only fix never reaches them.

## Effort for the full version

| Piece | Estimate | Notes |
| --- | --- | --- |
| Shell theme, finished | 1.5 to 2 weeks | Every corner of 6.4 and 6.6: alt-tab, expo, OSDs, notifications, polkit and run dialogs, desklets, vertical panels; contrast checks; a dark variant only if wanted. |
| GTK 3, title bars and login screen | 1 week | Muffin's frames, Nemo's sidebar and path bar, slick-greeter's own CSS, the lock screen. |
| Layout and defaults | 2 to 3 days | Panel, applets, hot corners, sounds, cursor, terminal colours; per-version key table. |
| The menu applet copy | 2 to 3 days | Footer keyboard navigation, 6.6's own menu (which has a sidebar with these buttons already), translations of the footer. |
| Welcome app | 1 week | First login on installed systems, translations, the distro's links from the spec, a11y. |
| Workshop choice | 1 to 1.5 weeks | Pick a start, then colours, corners, layout, menu and fonts, with a preview drawn in the browser; "Build it for me" needs nothing new. Lives in linuxlive.com. |
| Docs | 2 to 3 days | Spec reference, a page with screenshots, the limits above. |
| Tests | 3 to 5 days | Bootcheck facts (shell theme, GTK theme, icon theme, font in the session), a verify rule, the tour in CI for one example, golden tests. |
| **Total** | **about 6 to 8 weeks** | One person; Fedora's second menu is about a week of it. |

Then about two to three days per new Cinnamon minor version a base adopts:
fetch its Sass, regenerate, check the screenshots, fix the selectors that
moved.

### A theme repository of its own?

Yes, for the full version. The stylesheets are compiled from Cinnamon's Sass
(GPL-2.0-or-later, compatible with this GPL-3.0 repository but a different
licence to keep track of); they follow Cinnamon's releases, not linuxlive's;
and a theme repository could later be packaged for distros that aren't built
with linuxlive. The pipeline would pin a release of it, as distros pin
`linuxlive-ref`, and keep only the compiler side (palette filling, GSettings,
packages, finalize). For the spike everything stays here.

## Risks

- **Following Cinnamon.** Our stylesheet is Cinnamon's with a new palette and a
  layer on top. Each Cinnamon release can rename classes (6.6 did, for the
  menu). The generator makes regenerating cheap; checking is not.
- **Bases on different Cinnamons.** 6.4 and 6.6 today, maybe 6.4 and 6.8
  next year. Two templates is manageable; three is where a theme repository
  stops being optional.
- **The look stops at Flatpak's edge.** Most of a linuxlive distro's apps come
  from Flathub and keep their own styling. The desktop will look like ours;
  the apps won't fully.
- **Looking like Mint.** Avoided in this design, and Fedora's stock Cinnamon is
  more Mint-like than the look. Worth a second opinion before it ships.
- **Papirus and Inter** are external projects in every base's archive today;
  either could lag or be dropped from one. Finalize stops the build if they are
  missing.

## Recommendation

Approved; what happens next is in [the plan](../look-plan.md), which changes points 2 and 3.

**Go**, scoped as:

1. Ship the look as an opt-in `branding.look: linuxlive` on Cinnamon, for
   Ubuntu and Debian first (one stylesheet, already passing every test).
2. Fedora in the same release only if we take on the second stylesheet now;
   otherwise the next release, after a week on 6.6's menu.
3. Move the theme to its own repository before the first release that has it.
4. Keep the Workshop's other desktops as they are: this is a look on
   Cinnamon, not a new desktop, and it should be presented that way.

No-go would make sense if the goal were a desktop that looks the same on all
three bases forever with no upkeep. That isn't on offer from any desktop
linuxlive builds on, and Cinnamon's Sass makes the upkeep smaller than it
looks.

## Follow-ups found on the way

- **Pinned Flatpaks were missing from Cinnamon's panel**, on main too. Its menu
  library calls a Flatpak's launcher `name.desktop:flatpak`, and we pinned
  `name.desktop`. Fixed on this branch (`Plan.panel_pins`), seen on Ubuntu; main
  needs it separately, and Fedora hasn't been tried. CI's dock check
  reads the settings, not the panel, so it passed all along.
- **Debian's logo is every new user's picture.** Cinnamon pulls in Debian's
  `desktop-base`, whose `/etc/skel/.face` it is, and the lock screen shows it
  large, on Ubuntu too. The look removes it; Cinnamon distros on main still
  have it.
- **CI's checks don't see a broken panel.** A build with no menu applet at all
  passed all 97 checks. A bootcheck fact listing the applets Cinnamon actually
  loaded (from its own log or `lookingGlass`), checked against the spec's
  panel, would have caught it.
