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
command=$HOME/.local/bin/volt
service=/etc/systemd/system/volt-charge-limit.service

[ "$(id -u)" != 0 ] || { echo "Please run this as yourself, without sudo."; exit 1; }

stop_volt() {  # only the installed copy
    for process in /proc/[0-9]*; do
        [ "$(readlink "$process/cwd" 2>/dev/null)" = "$app" ] || continue
        case "$(tr '\0' ' ' < "$process/cmdline" 2>/dev/null)" in
            *python3\ src/volt_buddy*|*python3\ buddy.py*) kill "${process#/proc/}" 2>/dev/null || true ;;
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
    [ "$(readlink "$command")" != "$app/volt" ] || rm -f "$command"
    echo "Volt is gone. His memories are still in $HOME/.local/share/battery-buddy"
    exit 0
fi

python=/usr/bin/python3  # the one your distribution installs PyQt6 for, as in start.sh
[ -x "$python" ] || python=$(command -v python3 2>/dev/null || true)
[ -n "$python" ] || { echo "Volt needs a working Python 3 interpreter."; exit 1; }
missing=$("$python" - <<'PYTHON'
import ctypes
import os
import shutil
from pathlib import Path

required = []
optional = []
try:
    from PyQt6 import QtDBus, QtWidgets  # noqa: F401
except (ImportError, OSError):
    required.append("PyQt6")
for library in ("libX11.so.6", "libXss.so.1", "libXext.so.6"):
    try:
        ctypes.CDLL(library)
    except OSError:
        required.append(library)
if (os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY")
        and not shutil.which("Xwayland")):
    optional.append("Xwayland")
optional.extend(tool for tool in ("gdbus", "upower", "pkexec") if not shutil.which(tool))

release = {}
try:
    for line in Path("/etc/os-release").read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            release[key] = value.strip().strip('"').strip("'")
except OSError:
    pass
ids = {release.get("ID", "").lower(), *release.get("ID_LIKE", "").lower().split()}
if ids & {"debian", "ubuntu", "linuxmint", "kali"}:
    family = "debian"
    packages = {
        "PyQt6": "python3-pyqt6", "libX11.so.6": "libx11-6",
        "libXss.so.1": "libxss1", "libXext.so.6": "libxext6",
        "Xwayland": "xwayland",
        "gdbus": "libglib2.0-bin", "upower": "upower", "pkexec": "pkexec",
    }
elif ids & {"fedora", "rhel", "centos"}:
    family = "fedora"
    packages = {
        "PyQt6": "python3-pyqt6", "libX11.so.6": "libX11",
        "libXss.so.1": "libXScrnSaver", "libXext.so.6": "libXext",
        "Xwayland": "xorg-x11-server-Xwayland",
        "gdbus": "glib2", "upower": "upower", "pkexec": "polkit",
    }
elif ids & {"arch", "manjaro", "endeavouros"}:
    family = "arch"
    packages = {
        "PyQt6": "python-pyqt6", "libX11.so.6": "libx11",
        "libXss.so.1": "libxss", "libXext.so.6": "libxext",
        "Xwayland": "xorg-xwayland",
        "gdbus": "glib2", "upower": "upower", "pkexec": "polkit",
    }
else:
    family, packages = "other", {}

print("required=" + " ".join(required))
print("optional=" + " ".join(optional))
print("family=" + family)
print("required_packages=" + " ".join(dict.fromkeys(packages[item] for item in required
                                                      if item in packages)))
print("optional_packages=" + " ".join(dict.fromkeys(packages[item] for item in optional
                                                      if item in packages)))
PYTHON
) || { echo "Could not check dependencies using $python."; exit 1; }
required=$(printf '%s\n' "$missing" | sed -n 's/^required=//p')
optional=$(printf '%s\n' "$missing" | sed -n 's/^optional=//p')
family=$(printf '%s\n' "$missing" | sed -n 's/^family=//p')
required_packages=$(printf '%s\n' "$missing" | sed -n 's/^required_packages=//p')
optional_packages=$(printf '%s\n' "$missing" | sed -n 's/^optional_packages=//p')
case "$family" in
    debian) package_command="sudo apt install" ;;
    fedora) package_command="sudo dnf install" ;;
    arch) package_command="sudo pacman -Syu" ;;  # -S alone can mix old and new Qt
    *) package_command="" ;;
esac
if [ -n "$required" ]; then
    echo "Missing required dependencies: $required"
    case "$family $required" in
        debian*PyQt6*)
            if ! apt-cache show python3-pyqt6 >/dev/null 2>&1; then
                echo "This system doesn't offer PyQt6 as a package (Ubuntu 22.04 and Mint 21 don't)."
                echo "Install Volt with pipx instead:"
                echo "    sudo apt install pipx python3-venv libxss1 libegl1 libxkbcommon-x11-0 \\"
                echo "        libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0"
                echo "    pipx install \"$here\" && pipx ensurepath"
                echo "Then open a new terminal and run: volt-desktop-buddy"
                exit 1
            fi ;;
    esac
    case "$family" in
        debian) update="sudo apt update && sudo apt upgrade" ;;
        fedora) update="sudo dnf upgrade --refresh" ;;
        *) update="" ;;
    esac
    case "$family $required" in
        arch*) echo "The command below also updates your whole system. Restart when it's done." ;;
        *PyQt6*)
            echo "Update your whole system and restart first. Mixing old and new versions of Qt"
            echo "can stop your desktop and apps from opening."
            [ -z "$update" ] || echo "Update with: $update" ;;
    esac
    if [ -n "$required_packages" ] && [ -n "$package_command" ]; then
        echo "Install them with: $package_command $required_packages"
    else
        echo "Install them with the package manager of your distribution."
    fi
    if [ -n "$optional" ]; then
        echo "Optional features also need: $optional"
        [ -z "$optional_packages" ] || [ -z "$package_command" ] \
            || echo "For those features: $package_command $optional_packages"
    fi
    exit 1
fi
if [ -n "$optional" ]; then
    echo "Volt can run, but some integrations are unavailable: $optional"
    case " $optional " in
        *" gdbus "*|*" upower "*) echo "Battery history needs gdbus and the UPower service." ;;
    esac
    case " $optional " in
        *" pkexec "*) echo "Changing the charge limit from Volt needs pkexec and PolicyKit." ;;
    esac
    case " $optional " in
        *" Xwayland "*) echo "Without XWayland, Volt uses a limited native dashboard if Qt Wayland is available." ;;
    esac
    if [ -n "$optional_packages" ] && [ -n "$package_command" ]; then
        echo "Install optional integrations with: $package_command $optional_packages"
    fi
fi

if [ "$here" != "$app" ]; then
    stop_volt
    mkdir -p "$app"
    # Up to version 2.2 the code was right in this folder.
    for old in awake battery battery_limit buddy companion_data companion_metrics companion_native \
               companion_overlay companion_panel desktop make_icon menu mind night outfits panel \
               prop remote rig senses system tricks; do
        rm -f "$app/$old.py"
    done
    rm -f "$app/make_release.sh" "$app/volt.png"
    rm -rf "$app/src/volt_buddy" "$app/__pycache__"
    mkdir -p "$app/src"
    cp -r "$here/src/volt_buddy" "$app/src/"
    cp "$here"/*.sh "$here"/volt "$here"/volt-charge-limit.service "$here"/LICENSE "$app/"
    ln -s src/volt_buddy/power/battery_limit.py "$app/battery_limit.py"  # a short path to type
    chmod +x "$app/start.sh" "$app/volt"
fi
mkdir -p "$HOME/.local/bin"
if [ ! -e "$command" ] && [ ! -L "$command" ]; then
    ln -s "$app/volt" "$command"
elif [ "$(readlink "$command")" != "$app/volt" ]; then
    echo "You already have another $command, so that was left alone."
fi
mkdir -p "$data/applications"
cat > "$menu" <<ENTRY
[Desktop Entry]
Type=Application
Name=Volt Desktop Buddy
Comment=Your Linux desktop companion
Exec="$app/start.sh"
Icon=$app/src/volt_buddy/volt.png
Categories=Utility;
ENTRY
if [ -e "$login" ]; then  # an older copy started at login, so point that at this one
    printf '[Desktop Entry]\nType=Application\nName=Volt Desktop Buddy\nExec="%s"\n' "$app/start.sh" > "$login"
fi

echo "Volt is installed. Find him in your applications menu, or run:"
echo "    \"$app/start.sh\" &"
echo
echo "To talk to him from a terminal:  volt say \"Hello!\"   (or volt --help)"
echo "The volt command needs the X11/XWayland pet; it is unavailable in native dashboard mode."
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo "If that isn't found, log out and in again, or run $command" ;;
esac
echo
echo "To keep a charge limit after restarts, on laptops that support one:"
echo "    sudo sh \"$app/install_service.sh\" 80"
