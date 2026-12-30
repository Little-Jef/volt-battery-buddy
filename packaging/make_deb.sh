#!/bin/sh
# Builds dist/volt-desktop-buddy_VERSION_all.deb for Debian, Ubuntu, Mint and Kali.
# Usage: sh packaging/make_deb.sh     (the version comes from pyproject.toml)
set -e
umask 022
cd "$(dirname "$0")/.."
name=volt-desktop-buddy
version=$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml)
[ -n "$version" ] || { echo "No version found in pyproject.toml."; exit 1; }
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
app=$root/usr/share/$name

mkdir -p "$app" "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications" \
         "$root/usr/share/icons/hicolor/512x512/apps" "$root/usr/share/doc/$name"
(cd src && find volt_buddy -name '*.py' -o -name volt.png) | while read -r file; do
    install -D -m 644 "src/$file" "$app/src/$file"
done
install -m 644 volt-charge-limit.service "$app/"
install -m 755 start.sh install_service.sh volt "$app/"
install -m 644 src/volt_buddy/volt.png "$root/usr/share/icons/hicolor/512x512/apps/$name.png"
sed "s/^Icon=.*/Icon=$name/" packaging/volt.desktop > "$root/usr/share/applications/$name.desktop"

cat > "$root/usr/bin/$name" <<EOF
#!/bin/sh
exec /usr/share/$name/start.sh
EOF
cat > "$root/usr/bin/volt-diagnose" <<EOF
#!/bin/sh
exec /usr/bin/python3 /usr/share/$name/src/volt_buddy/power/battery_limit.py diagnose
EOF
cat > "$root/usr/bin/volt" <<EOF
#!/bin/sh
exec /usr/share/$name/volt "\$@"
EOF
chmod 755 "$root"/usr/bin/*

{
    echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
    echo "Source: https://github.com/Little-Jef/volt-desktop-buddy"
    echo
    echo "Files: *"
    sed -n 's/^Copyright (c) /Copyright: /p' LICENSE
    echo "License: Expat"
    sed '1,/^Copyright/d' LICENSE | sed '/./,$!d; s/^$/./; s/^/ /'
} > "$root/usr/share/doc/$name/copyright"

{
    echo "$name ($version) unstable; urgency=medium"
    echo
    echo "  * See https://github.com/Little-Jef/volt-desktop-buddy/releases"
    echo
    echo " -- Little-Jef <Little-Jef@users.noreply.github.com>  $(date -R)"
} | gzip -9n > "$root/usr/share/doc/$name/changelog.gz"

cat > "$root/DEBIAN/control" <<EOF
Package: $name
Version: $version
Architecture: all
Maintainer: Little-Jef <Little-Jef@users.noreply.github.com>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-pyqt6, libx11-6, libxext6, libxss1
Recommends: libglib2.0-bin, pkexec, upower
Suggests: xwayland
Conflicts: volt-battery-buddy
Replaces: volt-battery-buddy
Provides: volt-battery-buddy
Section: utils
Priority: optional
Homepage: https://github.com/Little-Jef/volt-desktop-buddy
Description: Linux desktop companion with productivity and battery tools
 Volt lives on your desktop, offers tasks and reminders, and shows local system
 and battery information. On supported laptops he can also set charging limits.
EOF

cat > "$root/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e
if [ "\$1" = configure ] && command -v py3compile >/dev/null; then
    py3compile -p $name /usr/share/$name
fi
# People who had version 2 still have this folder in their login entries.
if [ "\$1" = configure ] && [ ! -e /usr/share/volt-battery-buddy ]; then
    ln -sfn $name /usr/share/volt-battery-buddy
fi
EOF
cat > "$root/DEBIAN/prerm" <<EOF
#!/bin/sh
set -e
# Its uninstaller goes away with the package, so the startup service has to go first.
if [ "\$1" = remove ] && [ -e /etc/systemd/system/volt-charge-limit.service ]; then
    sh /usr/share/$name/install_service.sh remove || true
fi
if [ "\$1" = remove ] && [ -L /usr/share/volt-battery-buddy ]; then
    rm -f /usr/share/volt-battery-buddy
fi
if command -v py3clean >/dev/null; then
    py3clean -p $name
fi
EOF
chmod 755 "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"
(cd "$root" && find usr -type f -exec md5sum {} + | sort -k 2) > "$root/DEBIAN/md5sums"

mkdir -p dist
dpkg-deb --root-owner-group -Zxz --build "$root" "dist/${name}_${version}_all.deb"
