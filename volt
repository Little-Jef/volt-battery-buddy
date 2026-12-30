#!/bin/sh
# Talks to Volt while he's running.  Usage: volt say "Build done!"   (volt --help lists the rest)
python=/usr/bin/python3
[ -x "$python" ] || python=python3
exec "$python" "$(dirname "$(readlink -f "$0")")/src/volt_buddy/remote.py" "$@"
