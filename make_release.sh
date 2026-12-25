#!/bin/sh
# Packs the current commit into dist/volt-VERSION.tar.gz.  Usage: sh make_release.sh 2.0.0
set -e
[ -n "$1" ] || { sed -n 2p "$0"; exit 1; }
cd "$(dirname "$0")"
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first."; exit 1; }
mkdir -p dist
git archive --format=tar.gz --prefix="volt-$1/" -o "dist/volt-$1.tar.gz" HEAD
(cd dist && sha256sum "volt-$1.tar.gz" | tee "volt-$1.tar.gz.sha256")
