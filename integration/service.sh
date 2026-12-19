#!/bin/bash
# Xenia Manager service - https://github.com/rmach89/xenia-manager-es
# Installed to /userdata/system/services/xenia_manager
#   Batocera: batocera-services enable|start|stop xenia_manager  (or Main menu > System settings > Services)
#   HippOS:   hippos-services  enable|start|stop xenia_manager
#
# start   link Xenia Manager into the system (all links live on /userdata,
#         nothing in /usr is changed), and on HippOS start the launch watcher
# stop    stop the HippOS launch watcher (links are left in place)
# unlink  remove every link (used by the uninstaller)
# status  show what is linked / running

APP_DIR="/userdata/system/xenia-manager"
DATA_DIR="/userdata/system/configs/xenia-manager"
# installed from BUA or HippOS's Content Downloader: that uninstalls it
INSTALLED_BY="${DATA_DIR}/installed-by"
UNINSTALL_ENTRY="/userdata/system/.local/share/applications/xenia-manager-uninstall.desktop"
# HippOS's desktops (KDE Plasma, LXQt, ...) run with HOME=/userdata, so their
# start menu reads /userdata/.local/share/applications, not /userdata/system's
HIPPOS_APPS="/userdata/.local/share/applications"
HIPPOS_UNINSTALL_ENTRY="${HIPPOS_APPS}/xenia-manager-uninstall.desktop"
NETPLAY_ENTRY="xenia-netplay.desktop"
LOGS_DIR="/userdata/system/logs"
INTEG="${APP_DIR}/integration"
PIDFILE="/tmp/xenia-manager-watch.pid"
export HOME="/userdata/system"
# This runs as root at boot: no root-owned __pycache__ in the program folder,
# which the Content Downloader (running as the hippos user) couldn't remove
export PYTHONDONTWRITEBYTECODE=1

if [ -d /usr/lib/hippos ] || [ -x /usr/bin/hippos ]; then OS=hippos; else OS=batocera; fi

user_site() {
    python3 -c 'import site; print(site.getusersitepackages())' 2>/dev/null
}

# mkdir -p; on HippOS the folders it creates belong to the desktop user
# (hippos), as this runs as root at boot and the desktop must still be able
# to add its own menu entries there
make_dir() {
    [ -d "$1" ] && return 0
    make_dir "$(dirname "$1")"
    mkdir "$1" 2>/dev/null || return 0
    if [ "${OS}" = hippos ] && [ "$(id -u)" = 0 ] && id hippos >/dev/null 2>&1; then
        chown hippos:hippos "$1"
    fi
}

# "link target source": replace target with a symlink to source
link() {
    make_dir "$(dirname "$1")"
    if [ -e "$1" ] && [ ! -L "$1" ]; then rm -rf "$1"; fi
    ln -sfn "$2" "$1"
}

# remove target only if it is a link into our app folder
unlink_ours() {
    if [ -L "$1" ] && case "$(readlink "$1")" in "${APP_DIR}"/*) true ;; *) false ;; esac; then
        rm -f "$1"
    fi
}

# Xenia Netplay's Linux build installed by Xenia Manager
netplay_installed() {
    local marker
    if [ "${OS}" = hippos ]; then marker=/userdata/emulators/xenia-netplay/.xm-installed
    else marker=/userdata/system/xenia-netplay/.xm-installed; fi
    grep -q '"platform": "linux"' "${marker}" 2>/dev/null
}

links() {
    # target|source
    # Xenia Netplay in F1 / the desktop's start menu, while it is installed
    if netplay_installed; then
        echo "/userdata/system/.local/share/applications/${NETPLAY_ENTRY}|${INTEG}/desktop/${NETPLAY_ENTRY}"
        [ "${OS}" = hippos ] && echo "${HIPPOS_APPS}/${NETPLAY_ENTRY}|${INTEG}/desktop/${NETPLAY_ENTRY}"
    fi
    echo "/userdata/system/.local/share/applications/xenia-manager.desktop|${INTEG}/desktop/xenia-manager.desktop"
    # installed from BUA or HippOS's Content Downloader: that uninstalls it, no F1 uninstaller
    [ -s "${INSTALLED_BY}" ] || [ -f "${DATA_DIR}/installed-by-bua" ] || \
        echo "${UNINSTALL_ENTRY}|${INTEG}/desktop/xenia-manager-uninstall.desktop"
    if [ "${OS}" = batocera ]; then
        echo "/userdata/system/scripts/xenia-manager.sh|${INTEG}/batocera-gamestart.sh"
        echo "/userdata/roms/ports/Xenia Manager.sh|${INTEG}/ports-bigscreen.sh"
        echo "/userdata/roms/ports/images/xenia-manager.png|${APP_DIR}/assets/boxart.png"
        site="$(user_site)"
        if [ -n "${site}" ]; then
            echo "${site}/xenia_manager_netplay.py|${INTEG}/batocera/xenia_manager_netplay.py"
            echo "${site}/xenia_manager_netplay-1.0.0.dist-info|${INTEG}/batocera/xenia_manager_netplay-1.0.0.dist-info"
        fi
    else
        echo "/userdata/Desktop/xenia-manager.desktop|${INTEG}/desktop/xenia-manager-bigscreen.desktop"
        # the desktop's start menu (KDE Plasma, LXQt, ...)
        # in Accessories (Categories=Utility), not Games
        echo "${HIPPOS_APPS}/xenia-manager.desktop|${INTEG}/desktop/xenia-manager-hippos.desktop"
        [ -s "${INSTALLED_BY}" ] || [ -f "${DATA_DIR}/installed-by-bua" ] || \
            echo "${HIPPOS_UNINSTALL_ENTRY}|${INTEG}/desktop/xenia-manager-uninstall-hippos.desktop"
        # Xenia Netplay as a HippOS emulator (only once Netplay is installed)
        if [ -f /userdata/emulators/xenia-netplay/.xm-installed ]; then
            echo "/userdata/emulators/xenia-netplay/hippos/launcher/xenia_manager_netplay_launcher.py|${INTEG}/hippos/launcher/xenia_manager_netplay_launcher.py"
        fi
    fi
}

do_link() {
    [ -d "${APP_DIR}/xenia_manager" ] || { echo "Xenia Manager is not installed"; return 1; }
    mkdir -p "${DATA_DIR}" "${LOGS_DIR}"
    links | while IFS='|' read -r target source; do
        link "${target}" "${source}"
    done
    if [ -s "${INSTALLED_BY}" ] || [ -f "${DATA_DIR}/installed-by-bua" ]; then
        unlink_ours "${UNINSTALL_ENTRY}"
        unlink_ours "${HIPPOS_UNINSTALL_ENTRY}"
    fi
    if ! netplay_installed; then
        unlink_ours "/userdata/system/.local/share/applications/${NETPLAY_ENTRY}"
        unlink_ours "${HIPPOS_APPS}/${NETPLAY_ENTRY}"
    fi
    return 0
}

do_unlink() {
    links | while IFS='|' read -r target source; do
        unlink_ours "${target}"
    done
    unlink_ours "${UNINSTALL_ENTRY}"
    unlink_ours "${HIPPOS_UNINSTALL_ENTRY}"
    unlink_ours "${HIPPOS_APPS}/xenia-manager.desktop"
    unlink_ours "/userdata/system/.local/share/applications/${NETPLAY_ENTRY}"
    unlink_ours "${HIPPOS_APPS}/${NETPLAY_ENTRY}"
    # the user site path depends on the Python version; catch older ones too
    for f in /userdata/system/.local/lib/python3*/site-packages/xenia_manager_netplay*; do
        unlink_ours "$f"
    done
}

watcher_running() {
    [ -f "${PIDFILE}" ] && kill -0 "$(cat "${PIDFILE}")" 2>/dev/null
}

start_watcher() {
    watcher_running && return 0
    setsid env PYTHONPATH="${APP_DIR}" PYTHONDONTWRITEBYTECODE=1 \
        python3 -m xenia_manager watch </dev/null >>"${LOGS_DIR}/xenia-manager-watch.log" 2>&1 &
    echo $! >"${PIDFILE}"
}

stop_watcher() {
    watcher_running && kill "$(cat "${PIDFILE}")" 2>/dev/null
    rm -f "${PIDFILE}"
}

case "$1" in
    start)
        do_link
        PYTHONPATH="${APP_DIR}" python3 -m xenia_manager recover >/dev/null 2>&1
        # Xenia Netplay in EmulationStation's emulator menu (when installed)
        PYTHONPATH="${APP_DIR}" python3 -m xenia_manager.esmenu >>"${LOGS_DIR}/xenia-manager.log" 2>&1
        [ "${OS}" = hippos ] && start_watcher
        ;;
    stop)
        stop_watcher
        ;;
    restart)
        stop_watcher; do_link
        PYTHONPATH="${APP_DIR}" python3 -m xenia_manager.esmenu >>"${LOGS_DIR}/xenia-manager.log" 2>&1
        [ "${OS}" = hippos ] && start_watcher
        ;;
    unlink)
        stop_watcher; do_unlink
        ;;
    status)
        links | while IFS='|' read -r target source; do
            if [ -L "${target}" ]; then echo "linked   ${target}"; else echo "missing  ${target}"; fi
        done
        if [ "${OS}" = hippos ]; then
            if watcher_running; then echo "watcher  running"; else echo "watcher  stopped"; fi
        fi
        ;;
    *)
        echo "usage: $0 start|stop|restart|unlink|status"
        exit 1
        ;;
esac
exit 0
