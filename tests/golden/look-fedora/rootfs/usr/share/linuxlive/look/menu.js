// ---------------------------------------------------------------------------
// linuxlive look (spike): a front page for Cinnamon's menu. The apps you keep
// (Cinnamon's favourites), the files you had open last, and a footer with the
// distro, Lock, Log out and Power off. "All apps" and typing lead to
// Cinnamon's own list and search.
//
// linuxlive's finalize copies Cinnamon's own menu applet to menu@linuxlive,
// renames its main() to _upstreamMain() and appends this file, so everything
// but this page stays the image's Cinnamon menu. It uses the applet's own
// imports (St, Clutter, Cinnamon, Gio, GLib, Pango, PopupMenu, Util, DocInfo)
// and its appsys and privacy constants. If a part fails, the stock menu stays.

const LINUXLIVE_BRANDING = "/usr/lib/linuxlive/branding.env";
const LINUXLIVE_COLUMNS = 4;
const LINUXLIVE_PINNED = 8;
const LINUXLIVE_RECENT = 3;
const LinuxliveTooltips = imports.ui.tooltips;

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

function _linuxliveIcon(name, size, style_class) {
    return new St.Icon({ icon_name: name, icon_type: St.IconType.SYMBOLIC, icon_size: size,
                         style_class: style_class || '' });
}

function _linuxliveLabel(text, style_class) {
    let label = new St.Label({ text: text, style_class: style_class, y_align: Clutter.ActorAlign.CENTER });
    label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    return label;
}

// The kinds of file worth telling apart at a glance.
function _linuxliveFileIcon(mime) {
    mime = mime || "";
    if (mime.startsWith("image/"))
        return "folder-pictures";
    if (mime.startsWith("video/"))
        return "folder-videos";
    if (mime.startsWith("audio/"))
        return "folder-music";
    if (mime === "inode/directory")
        return "folder";
    return "folder-documents";
}

class LinuxliveHome {
    constructor(applet) {
        this.applet = applet;
        this.items = [];
        this.selected = -1;
        this.actor = new St.BoxLayout({ style_class: 'menu-ll-home', vertical: true });
        this.grid = new St.BoxLayout({ vertical: true });
        this.actor.add(this.grid);

        let bar = new St.BoxLayout({ style_class: 'menu-ll-bar', vertical: false });
        bar.add(_linuxliveLabel(_("Recent"), 'menu-ll-heading'), { expand: true, x_fill: true, y_fill: false });
        this.allApps = this._button('menu-ll-link', () => this.showList());
        let link = new St.BoxLayout({ style_class: 'menu-ll-link-box' });
        link.add(_linuxliveLabel(_("All apps"), ''), { y_fill: false });
        link.add(_linuxliveIcon('linuxlive-arrow', 14), { y_fill: false });
        this.allApps.set_child(link);
        bar.add(this.allApps, { y_fill: false });
        this.actor.add(bar);

        this.recent = new St.BoxLayout({ vertical: true });
        this.actor.add(this.recent);

        // Back from the list of all apps.
        this.back = this._button('menu-ll-link menu-ll-back', () => {
            this.showHome();
            global.stage.set_key_focus(applet.searchEntry);
        });
        let backBox = new St.BoxLayout({ style_class: 'menu-ll-link-box' });
        backBox.add(_linuxliveIcon('go-previous', 14), { y_fill: false });
        backBox.add(_linuxliveLabel(_("Back"), ''), { y_fill: false });
        this.back.set_child(backBox);

        applet.right_box.insert_child_above(this.actor, applet.searchBox);
        applet.right_box.insert_child_above(this.back, applet.searchBox);

        applet.searchEntry.hint_text = _("Search apps and files");
        applet.searchEntry.set_primary_icon(_linuxliveIcon('edit-find', 16, 'menu-search-entry-icon'));
        // The entry's own magnifier on the right would be a second one.
        applet._searchInactiveIcon.opacity = 0;

        applet.searchEntryText.connect('text-changed', () => {
            if (applet.searchEntry.get_text().trim() !== "")
                this.showList(true);
            else if (this.searching)
                this.showHome();
        });
        applet.menu.connect('open-state-changed', (menu, open) => {
            if (open)
                this.refresh();
        });
        applet.menu.connect('menu-animated-closed', () => this.showHome());
        this.refresh();
        this.showHome();
    }

    get visible() {
        return this.actor.visible;
    }

    _button(style_class, action) {
        let button = new St.Button({ style_class: style_class, reactive: true, track_hover: true,
                                     x_fill: true, y_fill: true });
        button.connect('clicked', action);
        return button;
    }

    showHome() {
        this.searching = false;
        this.applet.categoriesApplicationsBox.actor.hide();
        this.back.hide();
        this.actor.show();
        this.select(-1);
    }

    showList(searching = false) {
        this.searching = searching;
        this.actor.hide();
        this.back.visible = !searching;
        // Results come from every category: the column of them has no use then.
        this.applet.categoriesScrollBox.visible = !searching;
        this.applet.categoriesApplicationsBox.actor.show();
    }

    refresh() {
        this.items = [];
        this.grid.destroy_all_children();
        this.recent.destroy_all_children();
        this._pinned();
        this.items.push(this.allApps);
        this._recents();
        this.select(-1);
    }

    _pinned() {
        let apps = global.settings.get_strv('favorite-apps').map(id => appsys.lookup_app(id)).filter(app => app);
        let row = null;
        apps.slice(0, LINUXLIVE_PINNED).forEach((app, i) => {
            if (i % LINUXLIVE_COLUMNS === 0) {
                row = new St.BoxLayout({ style_class: 'menu-ll-row', vertical: false });
                this.grid.add(row);
            }
            let tile = this._button('menu-ll-tile', () => {
                app.open_new_window(-1);
                this.applet.menu.close();
            });
            let box = new St.BoxLayout({ vertical: true, style_class: 'menu-ll-tile-box' });
            box.add(app.create_icon_texture(24), { x_fill: false, x_align: St.Align.MIDDLE });
            box.add(_linuxliveLabel(app.get_name(), 'menu-ll-tile-label'), { x_fill: false, x_align: St.Align.MIDDLE });
            tile.set_child(box);
            tile.set_accessible_name(app.get_name());
            row.add(tile);
            this.items.push(tile);
        });
        this.tiles = this.items.length;
    }

    _recents() {
        let infos = [];
        if (this.applet.privacy_settings.get_boolean(REMEMBER_RECENT_KEY))
            infos = DocInfo.getDocManager()._infosByTimestamp.filter(info => !info.name.startsWith("."));
        if (infos.length === 0) {
            this.recent.add(_linuxliveLabel(_("Files you open will be listed here."), 'menu-ll-empty'));
            return;
        }
        for (let info of infos.slice(0, LINUXLIVE_RECENT)) {
            let row = this._button('menu-ll-file', () => {
                this.applet.menu.close();
                try {
                    Gio.app_info_launch_default_for_uri(info.uri, global.create_app_launch_context());
                } catch (e) {
                    Main.notify(_("This file is no longer available"), e.message);
                }
            });
            let box = new St.BoxLayout({ style_class: 'menu-ll-file-box' });
            box.add(_linuxliveIcon(_linuxliveFileIcon(info.mimeType), 16, 'menu-ll-file-icon'), { y_fill: false });
            box.add(_linuxliveLabel(info.name, 'menu-ll-file-name'), { y_fill: false });
            let parent = Gio.File.new_for_uri(info.uri).get_parent();
            if (parent)
                box.add(_linuxliveLabel(parent.get_basename(), 'menu-ll-file-place'), { y_fill: false });
            row.set_child(box);
            this.recent.add(row);
            this.items.push(row);
        }
    }

    select(index) {
        for (let item of this.items)
            item.remove_style_pseudo_class('selected');
        this.selected = index;
        if (index >= 0)
            this.items[index].add_style_pseudo_class('selected');
    }

    // Keys while the front page shows; the typing cursor stays in the search
    // box, so any other key starts a search. True: dealt with here.
    key(symbol) {
        let at = this.selected, last = this.items.length - 1, all = this.tiles;
        let rtl = St.Widget.get_default_direction() === St.TextDirection.RTL;
        switch (symbol) {
            case Clutter.KEY_Down:
            case Clutter.KEY_KP_Down:
                if (at < 0)
                    this.select(0);
                else if (at < all)
                    this.select(Math.min(at + LINUXLIVE_COLUMNS, all));
                else
                    this.select(Math.min(at + 1, last));
                return true;
            case Clutter.KEY_Up:
            case Clutter.KEY_KP_Up:
                if (at < 0)
                    this.select(all);
                else if (at < all)
                    this.select(at - LINUXLIVE_COLUMNS >= 0 ? at - LINUXLIVE_COLUMNS : -1);
                else
                    this.select(at - 1);
                return true;
            case Clutter.KEY_Left:
            case Clutter.KEY_KP_Left:
            case Clutter.KEY_Right:
            case Clutter.KEY_KP_Right: {
                let forward = (symbol === Clutter.KEY_Right || symbol === Clutter.KEY_KP_Right) !== rtl;
                this.select(Math.max(0, Math.min(last, at + (forward ? 1 : -1))));
                return true;
            }
            case Clutter.KEY_Tab:
                this.select(at >= last ? 0 : at + 1);
                return true;
            case Clutter.KEY_ISO_Left_Tab:
                this.select(at <= 0 ? last : at - 1);
                return true;
            case Clutter.KEY_Return:
            case Clutter.KEY_KP_Enter:
                if (at >= 0)
                    this.items[at].emit('clicked', 0);
                return true;
        }
        return false;
    }
}

// Cinnamon's menu ties its key handler to the search box as it is made, so the
// front page's goes in front of it here, before there is a menu.
if (typeof CinnamonMenuApplet !== 'undefined' && CinnamonMenuApplet.prototype._onMenuKeyPress) {
    const upstream = CinnamonMenuApplet.prototype._onMenuKeyPress;
    CinnamonMenuApplet.prototype._onMenuKeyPress = function (actor, event) {
        if (this._linuxliveHome && this._linuxliveHome.visible && this._linuxliveHome.key(event.get_key_symbol()))
            return true;
        return upstream.call(this, actor, event);
    };
}

function _linuxliveFooter(applet) {
    let branding = _linuxliveBranding();
    let footer = new St.BoxLayout({ style_class: 'menu-ll-footer', vertical: false });

    let about = [branding.LL_NAME, branding.LL_VERSION].filter(s => s).join(" ");
    footer.add(_linuxliveLabel(about, 'menu-ll-footer-label'),
               { expand: true, x_fill: true, y_fill: false, y_align: St.Align.MIDDLE });

    let actions = [
        [_("Lock"), "system-lock-screen", "cinnamon-screensaver-command --lock"],
        [_("Log out"), "system-log-out", "cinnamon-session-quit --logout"],
        [_("Power off"), "system-shutdown", "cinnamon-session-quit --power-off"],
    ];
    for (let [text, icon, command] of actions) {
        let button = new St.Button({ style_class: 'menu-ll-footer-button', child: _linuxliveIcon(icon, 16),
                                     can_focus: true, track_hover: true, reactive: true });
        button.set_accessible_name(text);
        new LinuxliveTooltips.Tooltip(button, text);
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
    // A distro's name may be 40 characters long. The theme gives the button a
    // widest width; Cinnamon's labels don't shorten their text unless told to.
    if (applet._applet_label)
        applet._applet_label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    applet.set_applet_tooltip(_linuxliveBranding().LL_NAME || _("Menu"));
    // The strip kept for the selected app's description: blank most of the time.
    if (applet.selectedAppBox)
        applet.selectedAppBox.hide();
    let parts = {
        "window shadows": () => _linuxliveShadows(),
        "front page": () => { applet._linuxliveHome = new LinuxliveHome(applet); },
        "footer": () => _linuxliveFooter(applet),
    };
    for (let part in parts) {
        try {
            parts[part]();
        } catch (e) {
            global.logError("linuxlive menu: no " + part + ": " + e);
        }
    }
    return applet;
}
