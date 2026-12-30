# Volt Desktop Buddy

Volt is a little bat who lives on your Linux desktop. He sits on your windows, keeps you company, helps you focus, and looks after your battery.

[![Downloads](https://img.shields.io/github/downloads/Little-Jef/volt-desktop-buddy/total)](https://github.com/Little-Jef/volt-desktop-buddy/releases) [![Tests](https://github.com/Little-Jef/volt-desktop-buddy/actions/workflows/tests.yml/badge.svg)](https://github.com/Little-Jef/volt-desktop-buddy/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

<picture>
  <source type="image/avif" srcset="docs/demo.avif">
  <img src="docs/demo.webp" alt="Volt on Kali, Debian, Xubuntu and Linux Mint: riding a window, showing a message from a script, trying on outfits, dancing, doing tricks, changing size, sulking after being thrown until he gets a treat, and keeping the screen on">
</picture>

**[Install](#install)** · **[Guide](docs/GUIDE.md)** · **[Privacy](docs/PRIVACY.md)** · **[Help Volt](CONTRIBUTING.md)**

> This page describes the development version. The [latest release](https://github.com/Little-Jef/volt-desktop-buddy/releases/latest) may not have the dashboard, games and newer tools yet.

## What he does

**Keeps you company.** He lands on the window you're using, rides along when you move it, and falls off if you yank it. Pet him, feed him, play fetch or ask for a trick. He has moods, remembers your time together, and has a wardrobe to discover.

**Notices things.** The charger, Wi-Fi dropping, USB devices, a hot processor, notifications and bedtime. He dances when your music is playing.

**Helps you work.** A focus timer, tasks, reminders, a switch to keep the screen on, and a checklist for leaving the computer on overnight.

**Looks after your laptop.** Battery charge, health and history, processor and memory use, screen brightness, and on some laptops a charge limit that helps the battery last longer.

| Click him | Right-click him |
|---|---|
| ![The dashboard, with Volt's mood and battery and processor readings](docs/dashboard.png) | ![The menu, with tricks, the wardrobe, quiet mode, keeping the screen on and more](docs/menu.png) |

Double-click him for a trick, or drag and throw him. The [guide](docs/GUIDE.md) covers everything he can do.

## Will it work on my laptop?

He needs Linux, Python 3.10 or newer, and PyQt6.

| Desktop | Status |
|---|---|
| Xfce on X11 | **Works.** He was made on it |
| Other X11 desktops (KDE Plasma, Cinnamon, MATE and more) | Not tried yet |
| Wayland desktops (GNOME, KDE Plasma, Sway and more) | **Limited.** He can't see most windows, and has hardly been tried. [What works on Wayland](docs/WAYLAND.md) |

The charge limit depends on the laptop. It's tested on the Dynabook Portege X40-K, and experimental on many ThinkPad, ASUS, Dell, Framework, LG, Samsung, System76 and other Lenovo models. Everything else works without it. [Check your laptop](docs/CHARGE-LIMIT.md#will-it-work-on-my-laptop)

**Tried him on yours?** Please [fill in a short report](https://github.com/Little-Jef/volt-desktop-buddy/issues/new?template=laptop-report.yml), whether it worked or not. That's how these lists grow.

## Install

**Update your system and restart first.** Volt needs PyQt6, which shares the Qt libraries with KDE Plasma and many apps. Adding it to an outdated system can mix old and new versions of Qt, and then your desktop or apps may not open. If that happens, press Ctrl+Alt+F3, log in, install all updates and restart.

### Debian, Ubuntu, Mint and Kali

You need Debian 12, Ubuntu 24.04, Mint 22 or newer. Download `volt-desktop-buddy_VERSION_all.deb` from the [Releases page](https://github.com/Little-Jef/volt-desktop-buddy/releases/latest), open a terminal in that folder and run:

```sh
sudo apt install ./volt-desktop-buddy_*_all.deb
```

If you installed Volt with `install.sh` before, [remove that copy](#remove) first, then tick **Start at login** in his settings.

### Other distributions

Download `volt-VERSION.tar.gz` from the [Releases page](https://github.com/Little-Jef/volt-desktop-buddy/releases/latest), unpack it, open a terminal in the unpacked folder and run:

```sh
sh install.sh
```

It only touches your home folder and doesn't need admin rights. If something is missing, it tells you what to install.

### Start and update

Open **Volt Desktop Buddy** from your applications menu. He starts at login from then on, unless you turn that off in **Volt settings**.

To update, install the newer version the same way and restart Volt. Your settings and his memories are kept.

**Coming from version 2?** He used to be called Volt Battery Buddy. The new `.deb` replaces the old one, but that removes the service that [keeps your charge limit after a restart](docs/CHARGE-LIMIT.md#keep-the-limit-after-a-restart). If you used it, install it again. If you used pipx, run `pipx uninstall volt-battery-buddy` first.

### Remove

If you installed the `.deb`, this also removes the charge limit service:

```sh
sudo apt remove volt-desktop-buddy
```

If you used `install.sh`:

```sh
sudo sh ~/.local/share/volt/install_service.sh remove   # only if you installed the service
sh ~/.local/share/volt/install.sh remove
```

His memories stay in `~/.local/share/battery-buddy`. Delete that folder too if you want everything gone.

## Privacy

Volt never connects to the internet, and doesn't record what you type, the websites you visit or the apps you use.

If you turn on **system history**, he also notes things like processor use, battery level and the name of your network every five minutes or so, and keeps them on your computer for up to 30 days. It's off until you choose it, under **History & privacy**. [Everything he stores](docs/PRIVACY.md)

## Help Volt

You don't need to write code: a report from your laptop helps the most. [CONTRIBUTING.md](CONTRIBUTING.md) covers that, and gets you from a fresh copy of the code to your first change.

Volt was built with help from Claude, an AI coding assistant. Commits it helped with are credited in the history.

## License

[MIT](LICENSE). Use it, change it and share it, as long as you keep the copyright notice.

Volt comes with no warranty. Changing battery settings is at your own risk.
