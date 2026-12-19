# Plan: ship the linuxlive look

Approved 2026-12-19. The look is linuxlive's own design for Cinnamon: five styles
(Paper, Atlas, Playful, Typewritten, Workbench), each open to changes in colours, bar, menu,
corners, fonts, icons and folders. What was tried and why is in
[the spike's write-up](spikes/cinnamon-desktop.md).

It works on **Cinnamon only**, on Ubuntu, Debian and Fedora. GNOME and KDE Plasma distros
stay as they are, and so does a Cinnamon distro whose spec has no `branding.look`.

## Stages

| | Stage | Where | Done when |
| --- | --- | --- | --- |
| 1 | The look on all three bases (done) | #8 | All 15 previews (five styles on three bases) look right; a full disc build passes on each base |
| 2 | The Workshop's Look step | linuxlive-site, `feat/look-step` | Site checks pass; the site's styles match the compiler's over a sweep; a kit with a style opens again unchanged |
| 3 | First release, marked experimental | this repository | The full `spike.yml`, with a styled disc on each base, green on the release commit; tagged v0.11.0 |
| 4 | Roll out | template, Library, builder, site, docs | In the order below |
| 5 | Finish the corners | this repository | The list below |

## Roll-out order

Merging the site's branch publishes the new step, and a distro made with it only builds where
the pipeline knows `branding.look`. So the site goes last:

1. Release linuxlive: version in `pyproject.toml` and `linuxlive-ref` in `build.yml` together.
2. The template (linuxlive-distro) and the Library's two workflows move to that release.
3. The AX41 builder is rebuilt on that release. This touches the shared server, so it needs
   Eric's word first.
4. The site: `npm run sync:pipeline -- <release commit>`, all checks, then merge `feat/look-step`.
5. docs.linuxlive.com: the styles on the Workshop's Look page and in the spec reference.

Before step 4, a test build of one styled distro on the builder and one through the template.

## Left out of the first release

Known, and fine under an "experimental" label:

- Alt-tab, expo, on-screen volume, notifications and password dialogs have the colours but
  have not been designed or looked at one by one.
- The menu's footer buttons cannot be reached with the keyboard.
- The menu, footer and welcome window are in English only.
- No dark windows; the bar can be dark.
- Cinnamon sometimes crashes soon after login where graphics run in software, as in most
  virtual machines. It is older than the look (about one boot in eight on Ubuntu in October,
  #4) and any build can fail on it. In this branch's 34 full runs it was seen once, on Debian.
  `COGL_DEBUG=disable-atlas` might avoid it, but is unproven: 331 starts in a container without
  it never crashed either, so the next test has to boot real virtual machines.
- Real computers: everything so far ran in virtual machines.
- Debian's archive has no IBM Plex: three styles use the nearest font there.

## Decisions

- **One repository for now.** The write-up suggested moving the theme to its own before the
  first release. Shipping it here first is simpler: one version to pin, and nobody else uses
  the theme yet. Move it when a third Cinnamon version or an outside user appears.
- **Fedora ships in the same release.** Its newer menu needed three small fixes rather than
  the week allowed for.
- **Plain Cinnamon stays a choice**, so opening an older distro never restyles it.

## Upkeep

Each new Cinnamon version a base adopts costs about two to three days: regenerate the
stylesheet, run the previews, fix what moved. The boot test asks the running desktop whether
the theme, every panel applet and the menu loaded, so a break fails a build.
