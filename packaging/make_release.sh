#!/bin/sh
# Packs the current commit into dist/, as a .tar.gz and a .deb.  Usage: sh packaging/make_release.sh 2.2.0
set -e
[ -n "$1" ] || { sed -n 2p "$0"; exit 1; }
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first."; exit 1; }
grep -qx "version = \"$1\"" pyproject.toml || { echo "pyproject.toml has another version."; exit 1; }
mkdir -p dist
git archive --format=tar.gz --prefix="volt-$1/" -o "dist/volt-$1.tar.gz" HEAD
sh packaging/make_deb.sh
cd dist
for file in "volt-$1.tar.gz" "volt-battery-buddy_$1_all.deb"; do
    sha256sum "$file" | tee "$file.sha256"
done
