# Volt, your battery buddy

A little bat who lives on your Linux desktop, holds up your battery status, and can stop your laptop from charging past 80%.

[![Downloads](https://img.shields.io/github/downloads/Little-Jef/volt-battery-buddy/total)](https://github.com/Little-Jef/volt-battery-buddy/releases) [![Tests](https://github.com/Little-Jef/volt-battery-buddy/actions/workflows/tests.yml/badge.svg)](https://github.com/Little-Jef/volt-battery-buddy/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

![Volt in a Santa hat, as himself, and in a hacker outfit](docs/hero.png)

![Volt looking around, changing outfits, typing on his sign and hiding](docs/volt.gif)

## What he does

- **Shows your battery** on his sign: charge, time left, health and charge limit.
- **Limits charging** to 80% or 70%, on laptops that allow it, which helps the battery last more years.
- **Lives on your windows.** He lands on the one you're using, rides along when you move it, and falls off if you yank it.
- **Notices things:** the charger, Wi-Fi dropping, USB devices, a hot processor, notifications, bedtime.
- **Plays.** Pet him, throw him, feed him fireflies, or let him chase your mouse.
- **Has moods**, remembers how you treat him, and dresses up for the holidays.

| Click him | Right-click him |
|---|---|
| ![The battery panel with charge, health, power, limit buttons and a trend chart](docs/panel.png) | ![The menu with tricks, outfits, quiet mode and more](docs/menu.png) |

Double-click for a trick. Choose **Minimize to corner** and he hides until you click him.

## Will it work on my laptop?

**The desktop buddy** needs Linux with an X11 desktop, Python 3 and PyQt6. He was made on Kali with Xfce, and that's the only setup he's been properly tested on. On Wayland he may start, but he can't follow your windows.

**The charge limit** depends on the laptop:

| Laptop | How | Status |
|---|---|---|
| Dynabook Portege X40-K | The laptop's own firmware setting | Tested, works |
| Laptops with a `charge_control_end_threshold` file (many ThinkPad, ASUS, Dell, Framework, LG, Samsung and System76 models) | The standard Linux way | **Experimental:** not tried on a real one yet |
| Others | | Volt works, without the limit |

To see if yours has the standard file:

```sh
ls /sys/class/power_supply/BAT*/charge_control_end_threshold
```

If you try it, please [open an issue](https://github.com/Little-Jef/volt-battery-buddy/issues) and say which laptop you have and whether charging really stopped.

## Install

1. Download `volt-VERSION.tar.gz` from the [Releases page](https://github.com/Little-Jef/volt-battery-buddy/releases/latest) and unpack it.
2. Open a terminal in the unpacked folder and run:

   ```sh
   sh install.sh
   ```

   If something is missing, it tells you what to install. It only touches your home folder and doesn't need admin rights.
3. Open **Volt** from your applications menu. He starts at login from then on, unless you turn that off on his **Volt** page.

To update, do the same with the newer version.

### Setting a charge limit

Click Volt and pick a limit. Your system asks for your password, because changing it needs admin rights.

Many laptops forget the limit when they restart. This installs a small service that sets it again at startup and after sleep:

```sh
sudo sh ~/.local/share/volt/install_service.sh 80
```

Above the limit, some laptops run on battery while plugged in until they're back down to it. That's normal.

If charging ever goes past your limit, Volt tells you.

### Dynabook Portege X40-K

This model also needs the `acpi_call` kernel module. On Debian, Ubuntu and Kali that's the `acpi-call-dkms` package, plus the headers for your kernel. The script checks for this exact model, uses only the firmware's battery charge setting, and unloads the module afterwards if it loaded it.

### Remove

```sh
sudo sh ~/.local/share/volt/install_service.sh remove   # only if you installed the service
sh ~/.local/share/volt/install.sh remove
```

His memories stay in `~/.local/share/battery-buddy`. Delete that folder too if you want everything gone.

## Privacy

Volt never connects to the internet and has no tracking. He doesn't record what you type or read your notifications: he only checks how long ago you last touched the mouse or keyboard, and where a notification popped up. His Computer page lists busy apps while it's open, and saves nothing.

What he remembers (settings, mood, counts of cuddles and throws, one battery health reading a day) stays in `~/.local/share/battery-buddy` on your computer.

## How much power he uses

On the laptop he was made on: about 2% of one processor core standing around or hiding, about 6% while charging, and 30 to 40% in short bursts while flying. He stops completely when the screen is off or locked. **Energy: Calm** on his settings page uses the least.

## For developers

| File | What it does |
|---|---|
| `buddy.py` | What Volt decides to do |
| `rig.py`, `outfits.py`, `prop.py` | How he moves, what he wears, and his toys |
| `mind.py` | His moods and memory |
| `panel.py`, `menu.py` | The windows |
| `desktop.py`, `senses.py`, `system.py` | What he notices about the computer |
| `battery.py`, `battery_limit.py` | Battery readings and the charge limit |

```sh
python3 -m unittest discover tests   # run the tests
python3 docs/make_pictures.py        # redraw the pictures above (needs Pillow)
sh make_release.sh 2.0.0             # pack a release into dist/
```

The tests never touch a real battery or firmware.

## License

[MIT](LICENSE). Use it, change it and share it, as long as you keep the copyright notice.

Volt comes with no warranty. Changing battery settings is at your own risk.
