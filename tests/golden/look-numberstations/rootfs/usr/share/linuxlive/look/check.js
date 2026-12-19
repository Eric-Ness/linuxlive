// Run inside Cinnamon by the boot test (bootcheck) and the preview job: what
// of the look is missing from the running desktop, or "whole".
(() => {
    let missing = [];
    let sheet = String(imports.ui.main.getThemeStylesheet());
    if (!sheet.includes("/themes/linuxlive/"))
        missing.push("theme (" + sheet + ")");
    let running = uuid => imports.ui.appletManager.getRunningInstancesForUuid(uuid);
    for (let entry of global.settings.get_strv("enabled-applets")) {
        let uuid = entry.split(":")[3];
        if (!running(uuid).length)
            missing.push("applet " + uuid);
    }
    let menu = running("menu@linuxlive")[0];
    if (!menu || !menu._linuxliveHome || !menu._linuxliveHome.tiles)
        missing.push("the menu's front page");
    // All apps, a search and back: where a renamed part of Cinnamon's menu shows.
    for (let step of [m => m.showList(), m => m.showList(true), m => m.showHome()]) {
        try {
            if (menu && menu._linuxliveHome)
                step(menu._linuxliveHome);
        } catch (e) {
            missing.push("the menu's list: " + e.message);
        }
    }
    return missing.length ? "missing: " + missing.join(", ") : "whole";
})()
