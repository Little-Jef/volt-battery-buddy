# Volt, your battery buddy

Volt is a little bat who lives on your Linux desktop. He sits on your windows, naps when you're away, dresses up for the holidays, and holds up a sign with your battery status.

[![Downloads](https://img.shields.io/github/downloads/Little-Jef/volt-battery-buddy/total)](https://github.com/Little-Jef/volt-battery-buddy/releases) [![Tests](https://github.com/Little-Jef/volt-battery-buddy/actions/workflows/tests.yml/badge.svg)](https://github.com/Little-Jef/volt-battery-buddy/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

![Volt on an Xfce desktop: riding a window, hacking, dancing, dressing up for the holidays and showing the battery panel](docs/demo.gif)

![Volt in a Santa hat, as himself, and in a hacker outfit](docs/hero.png)

## What he does

- **Lives on your windows.** He lands on the one you're using, rides along when you move it, and falls off if you yank it.
- **Notices things:** the charger, Wi-Fi dropping, USB devices, a hot processor, notifications, bedtime.
- **Dances** in his headphones when your music player or browser is playing something.
- **Plays.** Pet him, throw him, feed him fireflies, or let him chase your mouse.
- **Has moods**, remembers how you treat him, and dresses up for the holidays.
- **Shows your battery** on his sign: charge, time left, health and charge limit.
- **Can limit charging** to 80% or 70% on some laptops. If yours stays plugged in a lot, this helps the battery last longer.

| Click him | Right-click him |
|---|---|
| ![The battery panel with charge, health, power, limit buttons and a trend chart](docs/panel.png) | ![The menu with tricks, outfits, quiet mode and more](docs/menu.png) |

Double-click for a trick. Choose **Minimize to corner** and he hides until you click him.
On the Volt page, you can also hide his charging cable, battery sign or battery percentage.

## Will it work on my laptop?

**The desktop buddy** needs Linux, Python 3 and PyQt6. This is where he's been tried so far:

| Desktop | Status |
|---|---|
| Xfce on X11 | **Works.** He was made on it |
| GNOME on Wayland | **Partly tested:** he worked in an automated test of GNOME's window manager, but hasn't been tried in everyday use |
| Other X11 desktops (KDE Plasma, Cinnamon, MATE and more) | Should work, not tried yet |
| Other Wayland desktops (KDE Plasma, Sway, Hyprland and more) | Should run, not tried yet |

On Wayland he runs through XWayland, which most desktops include. There he can't see native Wayland windows, so he only sits on windows of apps that use X11. He also can't see your mouse unless it's over him or one of those windows, so he usually can't chase it. He tells you this once, the first time he runs there. He often can't tell when you're away either, so he may not fall asleep by himself.

**The charge limit** depends on the laptop:

| Laptop | How | Status |
|---|---|---|
| Dynabook Portege X40-K | The laptop's own firmware setting | Tested, works |
| Laptops with a `charge_control_end_threshold` file (many ThinkPad, ASUS, Dell, Framework, LG, Samsung and System76 models) | The standard Linux way | **Experimental:** not tried on a real one yet |
| Lenovo laptops with writable `charge_types` modes | `Long_Life` firmware-defined cap or `Standard` | Experimental |
| Others | | Volt works, without the limit |

To see if yours has the standard file:

```sh
ls /sys/class/power_supply/BAT*/charge_control_end_threshold
```

**Tried him on your laptop?** Please [fill in a short report](https://github.com/Little-Jef/volt-battery-buddy/issues/new?template=laptop-report.yml), whether it worked or not. That's how these tables grow.

## Install

**Update your system and restart first.** Volt needs PyQt6, which shares the Qt libraries with KDE Plasma and many apps. Adding it to an outdated system can mix old and new versions of Qt, and then your desktop or apps may not open. If that happens, press Ctrl+Alt+F3, log in, install all updates and restart.

### Debian, Ubuntu, Mint and Kali

This needs Debian 12, Ubuntu 24.04, Mint 22 or newer. (The package was tested on Debian 12 and 13 and Ubuntu 24.04.) Download `volt-battery-buddy_VERSION_all.deb` from the [Releases page](https://github.com/Little-Jef/volt-battery-buddy/releases/latest), open a terminal in that folder and run:

```sh
sudo apt install ./volt-battery-buddy_*_all.deb
```

That installs everything he needs. Open **Volt** from your applications menu, and he starts at login from then on. To update, do the same with the newer version.

If you installed Volt with `install.sh` before, [remove that copy](#remove) first, then tick **Start at login** on his **Volt** page.

### Other distributions

1. Download `volt-VERSION.tar.gz` from the [Releases page](https://github.com/Little-Jef/volt-battery-buddy/releases/latest) and unpack it.
2. Open a terminal in the unpacked folder and run:

   ```sh
   sh install.sh
   ```

   Missing Python/Qt or required X11 libraries stop the install and produce distro-specific package guidance. Without optional `gdbus`/UPower, battery history is unavailable; without `pkexec`, you can't change charge limits from Volt. Volt still installs and runs. The installer only touches your home folder and doesn't need admin rights.
3. Open **Volt** from your applications menu. He starts at login from then on, unless you turn that off on his **Volt** page.

To update, do the same with the newer version.

### Setting a charge limit

**Is your laptop plugged in most of the time?** Then a limit is worth setting. Lithium-ion batteries wear out faster when they're kept full, especially when warm. A limit slows that down, but can't bring back capacity that's already gone.

- **80%** is a good everyday choice.
- **70%** is a little gentler, if you're almost always plugged in.
- **100%** is for when you need the longest time unplugged, such as before a trip.

Click Volt and pick a limit. Your system asks for your password, because changing it needs admin rights.

Many laptops forget the limit when they restart. This installs a small service that sets it again at startup and after sleep:

```sh
sudo sh /usr/share/volt-battery-buddy/install_service.sh 80   # if you installed the .deb
sudo sh ~/.local/share/volt/install_service.sh 80             # if you used install.sh
```

Above the limit, some laptops run on battery while plugged in until they're back down to it. That's normal.

If charging ever goes past your limit, Volt tells you.

### Dynabook Portege X40-K

This model also needs the `acpi_call` kernel module. On Debian, Ubuntu and Kali that's the `acpi-call-dkms` package, plus the headers for your kernel. The script checks for this exact model, uses only the firmware's battery charge setting, and unloads the module afterwards if it loaded it.

### Remove

If you installed the `.deb`, this also removes the charge limit service:

```sh
sudo apt remove volt-battery-buddy
```

If you used `install.sh`:

```sh
sudo sh ~/.local/share/volt/install_service.sh remove   # only if you installed the service
sh ~/.local/share/volt/install.sh remove
```

His memories stay in `~/.local/share/battery-buddy`. Delete that folder too if you want everything gone.

## Focus timer

Right-click Volt and choose **Focus for 25 minutes**. He sits quietly in the corner with the minutes on his sign, and doesn't wander, dance or follow your windows. When the time is up he celebrates and starts a 5-minute break. Keep working through it, and he'll grumble at you.

For a different length, use `volt focus 50` in a terminal. The break is a fifth of that, up to 15 minutes.

## Get ready for the night

Leaving the computer on overnight? Right-click Volt and choose **Get ready for the night**. He lists the heavy programs you have open, and you pick what to do:

- **Close programs.** They're asked to close normally, so they can still offer to save your work. He never forces them. Terminals and code editors start out unticked, as they often have something running.
- **Rest the battery at 70%,** if your laptop supports it. The limit stays there until you change it. While it drops to 70%, some laptops run on battery even though they're plugged in.
- **Turn the screen off, or put the computer to sleep.** Sleep keeps it coolest, but stops everything, including downloads.

If a program stays open, he leaves the screen on, so you can check it for unsaved work. He only sees programs with a window, so servers and other background work keep running. On Wayland he can only list apps that use X11.

## Talk to him from the terminal

While Volt is running, the `volt` command lets you, or any script, talk to him:

```sh
make; volt say "Build finished"   # put a message on his sign
volt trick flip                   # flip, whirl, toss or loop, or leave it out for a surprise
volt outfit santa                 # santa, hacker, none or auto
volt focus 50                     # time 50 minutes of work, or 25 without a number
volt focus stop                   # stop the timer early
volt goodnight                    # open the checklist for the night
volt hide                         # tuck him into the corner
volt show                         # bring him back
volt status                       # how the battery and Volt are doing
```

If you're away or watching something in fullscreen, he holds up your message until you're back. Messages can be up to 240 characters.

From a checkout, use `./volt` instead.

## Privacy

Volt never connects to the internet and has no tracking. He doesn't record what you type or read your notifications: he only checks how long ago you last touched the mouse or keyboard, where a notification popped up, and whether something is playing, but never what. His Computer page lists busy apps while it's open, and saves nothing. The checklist for the night looks at which programs are open, and remembers only which ones you ticked or unticked.

The `volt` command reaches him through a file in his folder that only your user account can open.

What he remembers (settings, mood, counts of cuddles and throws, one battery health reading a day) stays in `~/.local/share/battery-buddy` on your computer.

## How much power he uses

On the laptop he was made on: about 2% of one processor core standing around or hiding, about 6% while charging, and 30 to 40% in short bursts while flying. He stops completely when the screen is off or locked. **Energy: Calm** on his settings page uses the least.

## For developers

Want to help? [CONTRIBUTING.md](CONTRIBUTING.md) has ideas for every skill level.

| File | What it does |
|---|---|
| `buddy.py` | What Volt decides to do |
| `rig.py`, `outfits.py`, `prop.py` | How he moves, what he wears, and his toys |
| `mind.py` | His moods and memory |
| `panel.py`, `menu.py`, `night.py` | The windows |
| `desktop.py`, `senses.py`, `system.py` | What he notices about the computer |
| `remote.py`, `volt` | The `volt` command |
| `battery.py`, `battery_limit.py` | Battery readings and the charge limit |

```sh
python3 -m unittest discover tests   # run the tests
python3 docs/make_pictures.py        # redraw the pictures above (needs Pillow)
sh packaging/make_deb.sh             # build the .deb into dist/
sh make_release.sh 2.2.0             # pack a whole release into dist/
```

To collect read-only battery and desktop compatibility information:

```sh
python3 battery_limit.py diagnose
```

There's also a Python package with the app and diagnostics commands. Most distributions
don't let `pip` install into the system, so use [pipx](https://pipx.pypa.io) from a checkout:

```sh
pipx install .
volt-battery-buddy
volt say "Hello!"
volt-battery-diagnose
```

This way he isn't added to your applications menu; `install.sh` does that. The package
doesn't include system libraries such as libXss and libxcb-cursor, which come from your
distribution.

The tests never touch a real battery or firmware.

## Made with AI help

Volt was built with help from Claude, an AI coding assistant. Commits it helped with are credited in the history.

## License

[MIT](LICENSE). Use it, change it and share it, as long as you keep the copyright notice.

Volt comes with no warranty. Changing battery settings is at your own risk.
