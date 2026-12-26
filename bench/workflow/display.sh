#!/bin/bash
set -eu
cd "$1"
exec xvfb-run -a -s '-screen 0 1100x760x24 -nolisten tcp' dbus-run-session -- bash -c '
set -eu
umask 077
openbox >/dev/null 2>&1 &
wm=$!
until xdotool get_desktop >/dev/null 2>&1; do sleep .1; done
export -p | grep -E "declare -x (DISPLAY|XAUTHORITY|DBUS_SESSION_BUS_ADDRESS)=" >display
while [[ ! -f stop ]]; do sleep 1; done
kill "$wm"
'
