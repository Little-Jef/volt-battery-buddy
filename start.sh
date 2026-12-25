#!/bin/sh
# Starts Volt, and brings him back if he crashes (up to 5 times).
# Pressing Quit in his panel is a normal exit, so he stays closed then.
cd "$(dirname "$0")" || exit 1
export QT_QPA_PLATFORM=xcb  # he finds and follows windows the X11 way
for attempt in 1 2 3 4 5; do
    /usr/bin/python3 buddy.py
    result=$?
    case $result in 0|3) exit $result ;; esac  # 3: something's missing, so don't retry
    sleep 2
done
