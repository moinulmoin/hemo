#!/bin/bash
set -eu
export XDG_RUNTIME_DIR=$(mktemp -d)
export XDG_CONFIG_HOME=$XDG_RUNTIME_DIR/config
export XDG_CACHE_HOME=$XDG_RUNTIME_DIR/cache
export GSETTINGS_BACKEND=keyfile
mkdir -p "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
export -p | grep -E ' (DBUS_SESSION_BUS_ADDRESS|XDG_RUNTIME_DIR|XDG_CONFIG_HOME|XDG_CACHE_HOME|GSETTINGS_BACKEND|DISPLAY|XAUTHORITY)=' > "$1"
gsettings set org.freedesktop.ibus.engine.hangul initial-input-mode hangul
ibus-daemon -dr --panel disable --emoji-extension disable
exec openbox
