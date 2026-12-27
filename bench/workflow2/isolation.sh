#!/bin/bash
set -euo pipefail
root=$(realpath "$1")
test -x "$root/start"
test "$root" != /tmp
case "$root" in /tmp/*) ;; *) exit 2 ;; esac
cd /
sudo unshare --mount --propagation private bash -eu -c '
root=$1
mount -t tmpfs tmpfs /mnt
mkdir /mnt/stage
mount --bind "$root" /mnt/stage
for path in /home /workspace /usr/local /tmp; do
    mount -t tmpfs tmpfs "$path"
done
chmod 1777 /tmp
mkdir -p "$root"
mount --bind /mnt/stage "$root"
umount /mnt/stage
exec runuser -u "$2" -- env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$root/home" \
    xvfb-run -a dbus-run-session -- bash -eu -c '"'"'
    openbox >/dev/null 2>&1 &
    "$1/start" build
    "$1/start" run >"$1/smoke.log" 2>&1 &
    pid=$!
    sleep 4
    xdotool search --onlyvisible --name "^[Nn]otes$"
    kill "$pid"
    '"'"' check "$root"
' check "$root" "$(id -un)"
