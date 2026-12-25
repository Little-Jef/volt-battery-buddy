#!/bin/sh
# Installs Volt for you alone, in your home folder. No admin rights needed.
# Usage:  sh install.sh            install or update
#         sh install.sh remove     remove Volt (your settings are kept)
set -e
data=${XDG_DATA_HOME:-$HOME/.local/share}
app=$data/volt
menu=$data/applications/battery-buddy.desktop
login=$HOME/.config/autostart/battery-buddy.desktop
here=$(dirname "$(readlink -f "$0")")
service=/etc/systemd/system/volt-charge-limit.service

[ "$(id -u)" != 0 ] || { echo "Please run this as yourself, without sudo."; exit 1; }

stop_volt() {  # only the installed copy
    for process in /proc/[0-9]*; do
        [ "$(readlink "$process/cwd" 2>/dev/null)" = "$app" ] || continue
        case "$(tr '\0' ' ' < "$process/cmdline" 2>/dev/null)" in
            *python3\ buddy.py*) kill "${process#/proc/}" 2>/dev/null || true ;;
        esac
    done
}

if [ "$1" = remove ]; then
    [ ! -e "$service" ] || {
        echo "First remove the charge limit service:"
        echo "    sudo sh \"$app/install_service.sh\" remove"
        exit 1
    }
    stop_volt
    rm -rf "$app"
    rm -f "$menu" "$login"
    echo "Volt is gone. His memories are still in $HOME/.local/share/battery-buddy"
    exit 0
fi

missing=$(/usr/bin/python3 - <<'PYTHON'
import ctypes
import shutil
missing = []
try:
    from PyQt6 import QtDBus, QtWidgets  # noqa: F401
except ImportError:
    missing.append("PyQt6")
for library in ("libX11.so.6", "libXss.so.1", "libXext.so.6"):
    try:
        ctypes.CDLL(library)
    except OSError:
        missing.append(library)
missing += [tool for tool in ("gdbus", "pkexec") if not shutil.which(tool)]
print(" ".join(missing))
PYTHON
) || { echo "Volt needs Python 3 at /usr/bin/python3."; exit 1; }
if [ -n "$missing" ]; then
    echo "Volt still needs: $missing"
    echo "Install them, then run this again:"
    echo "  Debian, Ubuntu, Kali, Mint:"
    echo "    sudo apt install python3-pyqt6 libxss1 libxext6 libglib2.0-bin pkexec upower"
    echo "  Fedora:"
    echo "    sudo dnf install python3-pyqt6 libXScrnSaver libXext glib2 polkit upower"
    echo "  Arch:"
    echo "    sudo pacman -S python-pyqt6 libxss libxext glib2 polkit upower"
    exit 1
fi

if [ "$here" != "$app" ]; then
    stop_volt
    mkdir -p "$app"
    cp "$here"/*.py "$here"/*.sh "$here"/volt.png "$here"/volt-charge-limit.service \
       "$here"/LICENSE "$app/"
    chmod +x "$app/start.sh"
fi
mkdir -p "$data/applications"
cat > "$menu" <<ENTRY
[Desktop Entry]
Type=Application
Name=Volt
Comment=Your battery buddy
Exec="$app/start.sh"
Icon=$app/volt.png
Categories=Utility;
ENTRY
if [ -e "$login" ]; then  # an older copy started at login, so point that at this one
    printf '[Desktop Entry]\nType=Application\nName=Battery Buddy\nExec="%s"\n' "$app/start.sh" > "$login"
fi

echo "Volt is installed. Find him in your applications menu, or run:"
echo "    \"$app/start.sh\" &"
echo
echo "To keep a charge limit after restarts, on laptops that support one:"
echo "    sudo sh \"$app/install_service.sh\" 80"
