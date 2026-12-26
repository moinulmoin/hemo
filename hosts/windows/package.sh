#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mode=$1 namespace=$2 name=$3 id=$4 icon=$5
if [[ ${OS:-} == Windows_NT ]]; then
    export MSYS2_ARG_CONV_EXCL='*'
    command -v magick >/dev/null
else
    x=${XWIN:?set XWIN to an absolute xwin splat path}
    if [[ $(uname -s) == Darwin ]]; then
        llvm=$(brew --prefix llvm)
        lld=$(brew --prefix lld)
        export PATH="$llvm/bin:$lld/bin:$PATH"
        export BLOOD_WIN_CLANG="$llvm/bin/clang"
    fi
    export INCLUDE="$x/crt/include;$x/sdk/include/ucrt;$x/sdk/include/shared;$x/sdk/include/um;$x/sdk/include/winrt"
    export LIB="$x/crt/lib/x86_64;$x/sdk/lib/um/x86_64;$x/sdk/lib/ucrt/x86_64"
    export BLOOD_CC="$PWD/clang-19"
fi
printf '#define APP_ID L"%s"\n' "$id" > identity.h
image=convert
if command -v magick >/dev/null; then image=magick; fi
if [[ -n $icon ]]; then
    "$image" "png:$icon" -background none -resize 256x256 -gravity center -extent 256x256 logo.png
else
    "$image" -size 256x256 xc:none -fill '#202932' -draw 'roundrectangle 4,4 251,251 54,54' \
        -fill '#ffcc7a' -draw 'roundrectangle 53,39 202,216 14,14' \
        -fill '#202932' -draw 'rectangle 78,82 176,96 rectangle 78,121 176,135 rectangle 78,160 143,174' logo.png
fi
"$image" logo.png -define icon:auto-resize=256,64,48,32,24,16 app.ico
printf '1 ICON "app.ico"\n' > app.rc
llvm-rc /fo app.res app.rc
if [[ $mode == dev ]]; then
    cat agent.in >> editor.blood
    sed -i.bak 's/provide { ui.WindowHost, Storage, Native }/provide { ui.WindowHost, Storage, Native, DevPipe }/' editor.blood
    sed -i.bak 's/symbols: \[/symbols: ["win_request", "win_reply", /;s/c_sources: \[/c_sources: ["dev.c", /' package.blood
    rm editor.blood.bak package.blood.bak
else
    echo 'fn win_frame(mut rt: ui.app.Runner<ui.app.Main, Msg>, r: Runtime) {}' >> editor.blood
fi
if [[ -n ${APP_LOCK:-} ]]; then bash "$APP_LOCK"; else blood pkg lock; fi
if [[ $mode == release ]]; then
    blood build "$namespace.main" --opt z --target windows-x64 -o "$name.exe"
else
    blood build "$namespace.main" --dev --target windows-x64 -o "$name.exe"
fi
if [[ $mode == release ]]; then
    if grep -aq APP_AGENT_TOKEN "$name.exe"; then exit 1; fi
    wc -c "$name.exe"
    if [[ ${6:-installer} == installer ]]; then
        makensis -V2 "-DAPP_NAME=$name" "-DAPP_ID=$id" installer.nsi
    fi
fi
