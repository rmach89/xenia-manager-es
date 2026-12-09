#!/bin/bash
# Xenia Manager installer for Batocera and HippOS
# https://github.com/rmach89/xenia-manager-es  -  MIT License
#
#   curl -fsSL https://raw.githubusercontent.com/rmach89/xenia-manager-es/main/install.sh | bash
#
# Options (environment variables):
#   XM_REF=v1.0.0   install a specific tag or branch (default: main)
#
# Running it again updates an existing install and keeps your profiles.

set -euo pipefail

REPO="rmach89/xenia-manager-es"
REF="${XM_REF:-main}"
# A release tag (v1.16.3, as HippOS's Content Downloader passes) installs that
# release; Xenia Manager's own updates then follow main, like every other install.
case "${REF}" in
    v[0-9]*) TRACK_REF="main" ;;
    *)       TRACK_REF="${REF}" ;;
esac
USERDATA="/userdata"
APP_DIR="${USERDATA}/system/xenia-manager"
DATA_DIR="${USERDATA}/system/configs/xenia-manager"
INBOX_DIR="${USERDATA}/xbox360-content"
PORTS_DIR="${USERDATA}/roms/ports"
PORT_SCRIPT="Xenia Manager.sh"

# ---- Batocera Unofficial Add-ons (BUA) ---------------------------------------
# BUA's Updater runs this script with BUA_REGISTRATION_ONLY=1 to learn the
# latest version (nothing is installed then), and gives it bua_register to
# record what an install put on disk. The installed version is read from
# bua-version.json, which every install and update writes (Xenia Manager's
# own updater runs this script too), so BUA sees self-updates. The identity
# never changes: BUA offers an update only for a higher version number.
BUA_VERSION_FILE="${APP_DIR}/bua-version.json"
# Who uninstalls it when not the F1 uninstaller: "bua" or "hippos-store".
INSTALLED_BY="${DATA_DIR}/installed-by"
BUA_IDENTITY="xenia-manager-es:${TRACK_REF}"
xm_bua_register() {
    declare -F bua_register >/dev/null 2>&1 || return 0
    bua_register "$1" "github_branch" "${REPO%%/*}" "${REPO#*/}" "reinstall" \
        "json" "${BUA_VERSION_FILE}" "version" "${BUA_IDENTITY}"
}
if [ "${BUA_REGISTRATION_ONLY:-0}" = "1" ]; then
    latest="$(curl -fsSL --max-time 20 \
        "https://raw.githubusercontent.com/${REPO}/${REF}/app/xenia_manager/__init__.py" 2>/dev/null \
        | sed -n 's/^__version__ = "\(.*\)"$/\1/p')" || latest=""
    if [ -z "${latest}" ]; then
        echo "Could not look up the latest Xenia Manager version." >&2
        exit 1
    fi
    xm_bua_register "${latest}"
    exit $?
fi

# colours only in a terminal (the in-app updater shows this output as text)
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    C_OK=$'\033[1;32m'; C_WARN=$'\033[1;33m'; C_ERR=$'\033[1;31m'; C_OFF=$'\033[0m'
else
    C_OK=""; C_WARN=""; C_ERR=""; C_OFF=""
fi
say()  { printf '%s==>%s %s\n' "${C_OK}" "${C_OFF}" "$*"; }
warn() { printf '%s[!]%s %s\n' "${C_WARN}" "${C_OFF}" "$*"; }
die()  { printf '%s[x]%s %s\n' "${C_ERR}" "${C_OFF}" "$*" >&2; exit 1; }

# ---- platform ----------------------------------------------------------------
if [ -d /usr/lib/hippos ] || [ -x /usr/bin/hippos ]; then
    OS="hippos"; OS_LABEL="HippOS"
elif [ -d /usr/share/batocera ] || [ -x /usr/bin/batocera-version ]; then
    OS="batocera"; OS_LABEL="Batocera"
else
    die "This installer is for Batocera or HippOS. No supported system detected."
fi
[ -d "${USERDATA}" ] && [ -w "${USERDATA}" ] || die "${USERDATA} is not writable."

# HippOS: the Content Downloader and Xenia Manager's own updates run this as the
# hippos user. Files an earlier install as root (or the boot-time service) left
# are taken back with sudo, which that user has without a password.
if [ "${OS}" = "hippos" ] && [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then
    for p in "${APP_DIR}" "${DATA_DIR}" "${USERDATA}/system/logs/xenia-manager-install.log"; do
        if [ -e "${p}" ] && [ -n "$(find "${p}" ! -user "$(id -u)" -print -quit 2>/dev/null)" ]; then
            sudo -n chown -hR "$(id -u):$(id -g)" "${p}" 2>/dev/null || true
        fi
    done
fi

# Keep a copy of everything printed in the system log folder.
LOGS_DIR="${USERDATA}/system/logs"
mkdir -p "${LOGS_DIR}"
exec > >(tee >(sed -u 's/\x1b\[[0-9;]*m//g' >>"${LOGS_DIR}/xenia-manager-install.log")) 2>&1
echo "--- install $(date '+%Y-%m-%d %H:%M:%S') ---"

say "Installing Xenia Manager on ${OS_LABEL}"

command -v python3 >/dev/null 2>&1 || die "python3 was not found."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || die "Python 3.11 or newer is needed (found $(python3 -V 2>&1))."
if ! python3 -c 'import pygame' >/dev/null 2>&1; then
    warn "pygame is missing: the manager window won't open, but launch integration still works."
fi

xenia_found=0
for p in /usr/xenia /usr/xenia-canary /usr/bin/xenia-edge /userdata/emulators/xenia-canary /userdata/emulators/xenia-edge; do
    [ -e "$p" ] && xenia_found=1
done
[ "${xenia_found}" -eq 1 ] || warn "No Xenia build found on this system. Xenia Manager uses the Xenia that ships with ${OS_LABEL}."

# ---- fetch -------------------------------------------------------------------
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

# a working folder that can actually be written to: /tmp can be full (an
# AppImage unpacks itself there while running) or missing in a container
TMP=""
for base in "${TMPDIR:-/tmp}" /tmp /var/tmp "${USERDATA}/system/.cache"; do
    mkdir -p "${base}" 2>/dev/null || continue
    t="$(mktemp -d "${base}/xm-install.XXXXXX" 2>/dev/null)" || continue
    if head -c 1048576 /dev/zero > "${t}/.probe" 2>/dev/null; then
        rm -f "${t}/.probe"; TMP="${t}"; break
    fi
    rm -rf "${t}"
done
[ -n "${TMP}" ] || die "No folder to work in: /tmp, /var/tmp and ${USERDATA}/system/.cache can't be written to (disk full?)."
trap 'rm -rf "${TMP}"' EXIT

if [ -n "${SCRIPT_DIR}" ] && [ -d "${SCRIPT_DIR}/app/xenia_manager" ]; then
    SRC="${SCRIPT_DIR}"
    say "Using local files in ${SRC}"
else
    AREF="${XM_ARCHIVE_REF:-${REF}}"    # the updater passes the exact commit
    URL="https://github.com/${REPO}/archive/${AREF}.tar.gz"
    URL2="https://codeload.github.com/${REPO}/tar.gz/${AREF}"
    say "Downloading ${REPO} (${REF})"
    # GitHub's archive downloads fail now and then: retry, try its second
    # address, then Python, and report the real error if all of them fail
    ERR="${TMP}/download.err"
    : > "${ERR}"
    # fetch URL FILE: curl, else wget, else Python; errors go to ${ERR}
    fetch() {
        mkdir -p "$(dirname "$2")"
        if command -v curl >/dev/null 2>&1; then
            curl -fsSL -S --retry 3 --retry-delay 2 --connect-timeout 20 "$1" -o "$2" 2>>"${ERR}" && return 0
        fi
        if command -v wget >/dev/null 2>&1; then
            wget -q --tries=3 --timeout=20 "$1" -O "$2" 2>>"${ERR}" && return 0
        fi
        if command -v python3 >/dev/null 2>&1; then
            python3 -c 'import sys, urllib.request
req = urllib.request.Request(sys.argv[1], headers={"User-Agent": "xenia-manager-es"})
data = urllib.request.urlopen(req, timeout=60).read()
open(sys.argv[2], "wb").write(data)' "$1" "$2" 2>>"${ERR}" && return 0
        fi
        return 1
    }
    SRC=""
    # 1. the whole repository as one archive
    for u in "${URL}" "${URL2}"; do
        if fetch "${u}" "${TMP}/src.tar.gz" && tar -xzf "${TMP}/src.tar.gz" -C "${TMP}" 2>>"${ERR}"; then
            SRC="$(dirname "$(find "${TMP}" -maxdepth 3 -type d -name xenia_manager -path '*/app/*' | head -n1)")"
            SRC="$(dirname "${SRC}")"
            [ -d "${SRC}/app/xenia_manager" ] && break
            SRC=""
        fi
    done
    # 2. file by file from raw.githubusercontent.com (where this installer came
    #    from, so it's reachable even when github.com's archives aren't)
    if [ -z "${SRC}" ]; then
        warn "Couldn't download the archive; fetching the files one by one."
        RAWBASE="https://raw.githubusercontent.com/${REPO}/${AREF}"
        SRC="${TMP}/files"
        if fetch "${RAWBASE}/MANIFEST.txt" "${SRC}/MANIFEST.txt"; then
            while IFS= read -r f; do
                [ -n "${f}" ] || continue
                fetch "${RAWBASE}/${f}" "${SRC}/${f}" || { SRC=""; break; }
            done < "${SRC}/MANIFEST.txt"
        else
            SRC=""
        fi
    fi
    if [ -z "${SRC}" ] || [ ! -d "${SRC}/app/xenia_manager" ]; then
        reason="$(grep -v '^ *$' "${ERR}" 2>/dev/null | tail -n 1)"
        [ -n "${reason}" ] || reason="nothing could be saved in ${TMP}, free there: $(df -h "${TMP}" 2>/dev/null | awk 'NR==2{print $4}')"
        die "Download failed: ${URL} (${reason}). Check the internet connection and try again."
    fi
fi

# ---- program files -----------------------------------------------------------
say "Copying program files to ${APP_DIR}"
if [ -d "${APP_DIR}" ] && [ -x "${APP_DIR}/bin/xenia-manager" ]; then
    "${APP_DIR}/bin/xenia-manager" recover >/dev/null 2>&1 || true
fi
rm -rf "${APP_DIR}.new"
mkdir -p "${APP_DIR}.new"
cp -r "${SRC}/app/xenia_manager" "${SRC}/app/bin" "${SRC}/assets" "${APP_DIR}.new/"
cp "${SRC}/uninstall.sh" "${SRC}/LICENSE" "${SRC}/CREDITS.md" "${SRC}/README.md" "${SRC}/CHANGELOG.md" "${APP_DIR}.new/"
cp -r "${SRC}/integration" "${APP_DIR}.new/"
find "${APP_DIR}.new" -name '__pycache__' -type d -prune -exec rm -rf {} +
chmod +x "${APP_DIR}.new/bin/xenia-manager" "${APP_DIR}.new/uninstall.sh" "${APP_DIR}.new/integration/"*.sh \
    "${APP_DIR}.new/integration/desktop/"*.desktop
VERSION="$(PYTHONPATH="${APP_DIR}.new" python3 -c 'import xenia_manager; print(xenia_manager.__version__)')"
echo "${VERSION} (${TRACK_REF})" >"${APP_DIR}.new/VERSION"
printf '{"version": "%s", "ref": "%s"}\n' "${VERSION}" "${TRACK_REF}" >"${APP_DIR}.new/bua-version.json"
rm -rf "${APP_DIR}"
mv "${APP_DIR}.new" "${APP_DIR}"

XM="${APP_DIR}/bin/xenia-manager"
ICON="${APP_DIR}/assets/icon.png"
mkdir -p "${DATA_DIR}" "${INBOX_DIR}"
cat >"${INBOX_DIR}/README.txt" <<'EOF'
Xenia Manager drop folder
-------------------------
Copy Xbox 360 DLC and title update packages here (any sub-folder is fine).
Then open Xenia Manager > "Install from drop folder", or a game's
"Title updates" / "DLC" page. Installed files are moved into Xenia.
EOF

pyx() { PYTHONPATH="${APP_DIR}" python3 -m xenia_manager.integration "$@"; }

# ---- service: links everything into place ----------------------------------
# No changes to /usr. The xenia_manager service creates symlinks on /userdata
# (game-start hook, menu entries, Ports / Desktop entry, Netplay emulator
# plugin) every time it starts; the uninstaller removes them.
SERVICES_DIR="${USERDATA}/system/services"
SERVICE="${SERVICES_DIR}/xenia_manager"
say "Installing the xenia_manager service"
mkdir -p "${SERVICES_DIR}"
rm -f "${SERVICE}"
# Who uninstalls it: BUA or HippOS's Content Downloader, when one of them
# installed it (then the F1 uninstaller entry is left out). Xenia Manager's own
# updates keep this as it is; a plain install (the curl command) takes it back.
mkdir -p "${DATA_DIR}"
if [ -f "${DATA_DIR}/installed-by-bua" ]; then           # 1.16.2's name for it
    [ -s "${INSTALLED_BY}" ] || echo bua >"${INSTALLED_BY}"
    rm -f "${DATA_DIR}/installed-by-bua"
fi
if declare -F bua_register >/dev/null 2>&1; then
    echo bua >"${INSTALLED_BY}"
elif [ "${XM_INSTALLED_BY:-}" = "hippos-store" ]; then
    echo hippos-store >"${INSTALLED_BY}"
elif [ "${XM_SELF_UPDATE:-0}" != "1" ]; then
    rm -f "${INSTALLED_BY}"
fi

ln -s "${APP_DIR}/integration/service.sh" "${SERVICE}"
chmod +x "${APP_DIR}/integration/service.sh"

if [ "${OS}" = "batocera" ]; then
    command -v batocera-services >/dev/null 2>&1 && batocera-services enable xenia_manager >/dev/null 2>&1 || true
    bash "${SERVICE}" start
else
    if command -v hippos-services >/dev/null 2>&1; then
        hippos-services enable xenia_manager >/dev/null 2>&1 || true
        hippos-services stop xenia_manager >/dev/null 2>&1 || true
        hippos-services start xenia_manager >/dev/null 2>&1 || bash "${SERVICE}" start
    else
        bash "${SERVICE}" stop; bash "${SERVICE}" start
        warn "hippos-services not found; started the service for this session only."
    fi
fi

DESC="Manage Xbox 360 DLC, title updates, patches, per-game settings, saves and Xenia Netplay. Changes apply when you start a game from EmulationStation."
if [ "${OS}" = "batocera" ]; then
    pyx gamelist-add "${PORTS_DIR}/gamelist.xml" "./${PORT_SCRIPT}" "Xenia Manager" "${DESC}" "./images/xenia-manager.png" \
        || warn "Could not update the Ports game list (the entry still appears after a rescan)."
fi

if command -v curl >/dev/null 2>&1; then
    curl -fs -m 3 http://127.0.0.1:1234/reloadgames >/dev/null 2>&1 || true
fi

# Batocera Unofficial Add-ons: record the installed version (only when BUA runs this)
xm_bua_register "${VERSION}" || true

say "Xenia Manager ${VERSION} installed."
cat <<EOF

  Open it:
    - EmulationStation: $( [ "${OS}" = "batocera" ] && echo "Ports > Xenia Manager" || echo "Desktop Shortcuts > Xenia Manager" ) (Big Screen mode)
    - Desktop (F1):     Applications > Xenia Manager
  Drop DLC / title updates in: ${INBOX_DIR}
  Update:    Xenia Manager > Check for updates, or: ${XM} update
$( if [ "$(cat "${INSTALLED_BY}" 2>/dev/null)" = bua ]; then
     echo "  Uninstall: from Batocera Unofficial Add-ons (BUA)"
   elif [ "$(cat "${INSTALLED_BY}" 2>/dev/null)" = hippos-store ]; then
     echo "  Uninstall: from the Content Downloader"
   else
     echo "  Uninstall: Xenia Manager > Uninstall, the \"Xenia Manager Uninstaller\" desktop entry,"
     echo "             or: bash ${APP_DIR}/uninstall.sh"
   fi )

  Start each Xenia build once from EmulationStation so it creates its config.
  The xenia_manager service keeps everything linked; leave it enabled
  ($( [ "${OS}" = "batocera" ] && echo "Main menu > System settings > Services" || echo "hippos-services" )).
EOF
