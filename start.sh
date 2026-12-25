#!/bin/sh
# Starts Volt, and brings him back if he crashes (up to 5 times).
# Pressing Quit in his panel is a normal exit, so he stays closed then.
cd "$(dirname "$0")" || exit 1
for attempt in 1 2 3 4 5; do
    /usr/bin/python3 buddy.py && exit 0
    sleep 2
done
