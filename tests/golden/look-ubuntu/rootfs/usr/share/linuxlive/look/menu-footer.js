
// ---------------------------------------------------------------------------
// linuxlive look (spike): the menu's footer, with the distro and its version,
// then Lock, Log out and Power off. linuxlive's finalize copies Cinnamon's own
// menu applet to menu@linuxlive, renames its main() to _upstreamMain() and
// appends this file, so the menu itself stays the image's Cinnamon menu. It
// uses the applet's own imports (St, Clutter, PopupMenu, Util, GLib).

const LINUXLIVE_BRANDING = "/usr/lib/linuxlive/branding.env";

// branding.env is shell: KEY=value or KEY='quoted value', with ' as '\''.
function _linuxliveBranding() {
    let values = {};
    try {
        let [ok, bytes] = GLib.file_get_contents(LINUXLIVE_BRANDING);
        if (!ok)
            return values;
        for (let line of imports.byteArray.toString(bytes).split("\n")) {
            let m = line.match(/^([A-Z_][A-Z0-9_]*)=(.*)$/);
            if (!m)
                continue;
            let value = m[2];
            if (value.startsWith("'") && value.endsWith("'") && value.length >= 2)
                value = value.slice(1, -1).split("'\\''").join("'");
            values[m[1]] = value;
        }
    } catch (e) {
        global.logError("linuxlive menu: could not read " + LINUXLIVE_BRANDING + ": " + e);
    }
    return values;
}

function _linuxliveFooter(applet) {
    let branding = _linuxliveBranding();
    let footer = new St.BoxLayout({ style_class: 'menu-ll-footer', vertical: false });

    let about = [branding.LL_NAME, branding.LL_VERSION].filter(s => s).join(" ");
    let label = new St.Label({ style_class: 'menu-ll-footer-label', text: about,
                               y_align: Clutter.ActorAlign.CENTER });
    footer.add(label, { expand: true, x_fill: true, y_fill: false, y_align: St.Align.MIDDLE });

    let actions = [
        [_("Lock"), "cinnamon-screensaver-command --lock"],
        [_("Log out"), "cinnamon-session-quit --logout"],
        [_("Power off"), "cinnamon-session-quit --power-off"],
    ];
    for (let [text, command] of actions) {
        let button = new St.Button({ style_class: 'menu-ll-footer-button', label: text,
                                     can_focus: true, track_hover: true, reactive: true });
        button.connect('clicked', () => {
            applet.menu.close();
            Util.spawnCommandLine(command);
        });
        footer.add(button, { y_fill: false, y_align: St.Align.MIDDLE });
    }

    let section = new PopupMenu.PopupMenuSection();
    applet.menu.addMenuItem(section);
    section.addActor(footer, { expand: true, span: -1 });
}

// Window shadows: wider and fainter than Muffin's. Muffin draws them itself, so
// no theme can set them; this runs inside Cinnamon, which can.
function _linuxliveShadows() {
    const Meta = imports.gi.Meta;
    let factory = Meta.ShadowFactory.get_default();
    for (let name of ['normal', 'dialog', 'modal_dialog', 'utility', 'border']) {
        for (let [focused, radius, y, opacity] of [[true, 24, 12, 72], [false, 14, 6, 44]]) {
            let params = factory.get_params(name, focused);
            params.radius = radius;
            params.y_offset = y;
            params.opacity = opacity;
            factory.set_params(name, focused, params);
        }
    }
}

function main(metadata, orientation, panel_height, instance_id) {
    let applet = _upstreamMain(metadata, orientation, panel_height, instance_id);
    // The panel button: the distro's mark and name (theme rules).
    applet.actor.add_style_class_name('menu-ll-button');
    // The strip kept for the selected app's description: blank most of the time.
    if (applet.selectedAppBox)
        applet.selectedAppBox.hide();
    try {
        _linuxliveShadows();
    } catch (e) {
        global.logError("linuxlive menu: window shadows left as they were: " + e);
    }
    try {
        _linuxliveFooter(applet);
    } catch (e) {
        global.logError("linuxlive menu: no footer: " + e);
    }
    return applet;
}
