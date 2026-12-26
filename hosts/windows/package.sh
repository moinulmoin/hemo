#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mode=$1 namespace=$2 name=$3 id=$4 icon=$5
x=${XWIN:?set XWIN to an absolute xwin splat path}
export INCLUDE="$x/crt/include;$x/sdk/include/ucrt;$x/sdk/include/shared;$x/sdk/include/um;$x/sdk/include/winrt"
export LIB="$x/crt/lib/x86_64;$x/sdk/lib/um/x86_64;$x/sdk/lib/ucrt/x86_64"
export BLOOD_CC="$PWD/clang-19"
printf '#define APP_ID L"%s"\n' "$id" > identity.h
blood pkg lock
blood build "$namespace.main" --target windows-x64 -o "$name.exe"
