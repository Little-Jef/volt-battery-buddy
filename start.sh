#!/bin/sh
# Starts Volt, and brings him back if he crashes (up to 5 times).
# Pressing Quit in his settings is a normal exit, so he stays closed then.
cd "$(dirname "$0")" || exit 1
python=/usr/bin/python3  # the one your distribution installs PyQt6 for
[ -x "$python" ] || python=python3
for attempt in 1 2 3 4 5; do
    "$python" src/volt_buddy
    result=$?
    case $result in 0|3) exit $result ;; esac  # 3: something's missing, so don't retry
    sleep 2
done
