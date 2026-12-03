#!/usr/bin/env bash
set -euo pipefail
apk="$(find candidate -type f -name '*.apk' -print -quit)"
test -n "$apk"
adb install "$apk"
adb shell pm path com.powergram.original.web | grep -q '^package:'
adb shell cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER com.powergram.original.web | grep 'com.powergram.original.web'
