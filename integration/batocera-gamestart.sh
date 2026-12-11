#!/bin/bash
# Xenia Manager - Batocera game start hook
# Installed to /userdata/system/scripts/xenia-manager.sh
# Batocera calls: <script> gameStart|gameStop <system> <emulator> <core> <rom>
#
# On Xbox 360 launches it starts a short-lived helper that waits for Batocera
# to write Xenia's config, applies this game's profile, and undoes it when
# the game exits. It returns immediately so the launch is never delayed.

[ "$1" = "gameStart" ] || exit 0
[ "$2" = "xbox360" ] || exit 0

APP_DIR="/userdata/system/xenia-manager"
LOGS_DIR="/userdata/system/logs"
[ -d "${APP_DIR}/xenia_manager" ] || exit 0
mkdir -p "${LOGS_DIR}"

# Batocera 44's launcher (batocera-launch, on uvloop) hands this script extra
# file descriptors: the sockets it reads our output from. If the helper below
# inherits them it keeps them open until the game exits, and the launcher,
# which waits for them to close before starting the emulator, never starts it.
# Close every inherited descriptor above stderr first (255 is bash's own
# handle on this script).
for fd in /proc/$$/fd/*; do
    fd="${fd##*/}"
    case "${fd}" in 0|1|2|255|*[!0-9]*) continue ;; esac
    eval "exec ${fd}>&-" 2>/dev/null
done

setsid env PYTHONPATH="${APP_DIR}" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m xenia_manager hook --emulator "$3" --core "$4" --rom "$5" --pid "$PPID" \
    </dev/null >>"${LOGS_DIR}/xenia-manager-hook.log" 2>&1 &

exit 0
