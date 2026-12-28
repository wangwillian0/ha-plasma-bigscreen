// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import org.kde.kwin as WM
import org.kde.plasma.workspace.dbus as DBus

// The receiver owns its name only for the lifetime of one desktop query.
DBus.DBusServiceWatcher {
    id: watcher
    watchedService: "org.homeassistant.PlasmaBigscreen.Focus"
    busType: DBus.BusType.Session

    property WM.DBusCall report: WM.DBusCall {
        service: watcher.watchedService
        path: "/Focus"
        dbusInterface: service
        method: "Observe"
    }

    function identify(w, target, outputs) {
        if (!w || !w.output || (target ? w.output.name !== target : outputs !== 1))
            return "";
        if (w.minimized || w.dialog || w.popupWindow || w.notification || w.onScreenDisplay)
            return "";
        if (!w.normalWindow && !w.desktopWindow)
            return "";
        const app = String(w.desktopFileName || w.resourceClass || "");
        return /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(app) ? app : "";
    }

    onRegisteredChanged: {
        if (!registered)
            return;
        const target = KWin.readConfig("Output", "");
        report.arguments = [identify(WM.Workspace.activeWindow, target, WM.Workspace.screens.length)];
        report.call();
    }
}
