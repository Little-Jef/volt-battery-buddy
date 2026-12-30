# Volt, your Linux desktop companion

Volt is a little bat who lives on your Linux desktop. He can help with focus, tasks,
reminders and system information, while keeping his battery features and personality.

**Development branch:** the companion tools described below are unreleased. The
[latest published release](https://github.com/Little-Jef/volt-battery-buddy/releases/latest)
may not include them.

[![Downloads](https://img.shields.io/github/downloads/Little-Jef/volt-battery-buddy/total)](https://github.com/Little-Jef/volt-battery-buddy/releases) [![Tests](https://github.com/Little-Jef/volt-battery-buddy/actions/workflows/tests.yml/badge.svg)](https://github.com/Little-Jef/volt-battery-buddy/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

![Volt on an Xfce desktop: riding a window, hacking, dancing, dressing up for the holidays and showing the battery panel](docs/demo.gif)

![Volt in a Santa hat, as himself, and in a hacker outfit](docs/hero.png)

## What he does

- **Lives on your windows.** He lands on the one you're using, rides along when you move it, and falls off if you yank it.
- **Notices things:** the charger, Wi-Fi dropping, USB devices, a hot processor, notifications, bedtime.
- **Dances** in his headphones when your music player or browser is playing something.
- **Spends time with you.** Pet him, offer treats, play fetch or pop bubbles.
- **Has moods**, remembers your time together, and has a wardrobe to discover.
- **Can show battery information** on his sign: charge, time left, health and charge limit.
- **Helps you focus** with a timer, tasks, reminders and a daily count of completed work.
- **Shows system information** and keeps a local history, including connection names when available.
- **Can turn off the screen** after a one-time countdown on supported X11 desktops.
- **Adjusts built-in display brightness** on supported Linux laptops.
- **Can limit charging** on some laptops, using options supported by their firmware.

| Click him | Right-click him |
|---|---|
| ![The battery panel with charge, health, power, limit buttons and a trend chart](docs/panel.png) | ![The menu with tricks, outfits, quiet mode and more](docs/menu.png) |

Double-click for a trick. Choose **Minimize to corner** and he hides until you click him.
Click Volt to open the unified dashboard. Its sidebar contains battery controls, productivity,
reminders, system information, privacy and Volt's settings. In **Volt settings**,
you can turn on his charging cable, battery sign or battery percentage. These
battery visuals are off by default.
The **Gentler trick animations** setting reduces movement and effects in his tricks
and their previews. Explicitly requested tricks still work during focus and quiet mode.
**Keep screen on**, in the right-click menu and **Volt settings**, stops the screen from
turning off or locking by itself, and the computer from sleeping when idle. It lasts while
Volt is running, and he remembers it for next time. You can still lock the screen yourself,
and closing the lid works as usual. It uses more battery.
In the right-click menu, hover over **Do a trick** or **Focus** to see choices;
keyboard users can open them with Right or Enter and return with Left or Escape.
The battery chart fits the available recordings within the selected range.
Shaded bands mark gaps in recorded charge history, and individual readings
appear when you hover. Its scale expands to include reported health readings.

On the **System** page, set a screen-sleep countdown (1–720 minutes) and start
or cancel it. Starting again replaces the previous countdown. The screen turns
off even if you are active; moving the mouse or pressing a key wakes it. The
computer and programs keep running. Volt must remain running, and the timer is
cancelled when he exits. Time spent with the computer suspended does not count.
This feature requires X11 display power management and is unavailable on
Wayland, including XWayland; some X11 desktops may also reject the request.

The **System** page also has a brightness slider for a built-in backlight.
It needs a readable Linux backlight device, `gdbus`, and a desktop session where
systemd-logind permits brightness changes. External monitors are not supported;
if there are multiple backlights, Volt uses the first one by device name.
Desktop permissions or unavailable services can prevent changes.

### Care, play and wardrobe

On X11/XWayland, open **Care & play** in the dashboard or Volt's right-click
menu. Pet him with the button or by stroking his head. Choose a firefly, berry
or star biscuit, then drag it to Volt or let him catch it. A treat counts only
when he eats it; **Remove waiting treat** cancels it. Quiet mode prevents
starting new treats and games; the
firefly from the older right-click action can still be manually fed.

Play fetch by dragging and releasing the toy, or use **Keyboard fetch**.
For bubbles, click all three or use **Pop next bubble** with the keyboard.
The **Trick showcase** lets you choose any trick, preview it on request, or ask
Volt for a surprise. Previews stop when you leave the page or close the dashboard.
Some tricks need extra space, and the showcase explains when they cannot run.
The right-click trick menu offers shortcuts and a link to the full showcase.
The dashboard also offers mouse chase. Games can be cancelled in
the dashboard and end after 30 seconds; interrupted games do not earn credit.
Focus, quiet mode, detected locks and unavailable screens stop active games.
Fetch also needs **Stay here** turned off. Fullscreen and lock detection depend
on the desktop; in particular, XWayland may not detect native Wayland windows.

**Wardrobe**, also available from Volt's right-click menu, previews each look.
Explorer, Little chef, Garden pal, Little artist and Cloud dreamer are available
immediately, along with the existing looks and manually selectable Party and
Witch. Unlock Aviator with five cuddles,
Stargazer with three completed games, Rainy day with three eaten treats, and
Cozy scarf by visiting on two different days. Unlocks remain yours, and an
already selected outfit is kept. Holiday auto still follows the calendar.

Fullness and playfulness are simulated companion needs, not battery health.
Each starts at 70/100 and falls by five points per 30 minutes while Volt runs
and is not known to be locked or screen-off. A consumed treat adds 20 fullness;
a completed game adds 20 playfulness, up to 100. Below 30, Volt may show a
mild temporary mood change. Needs do not age while Volt is closed or the
computer is suspended, and time away does not reduce friendship. Detected
locks and screen-off states pause care, but lock detection is not guaranteed.
When Volt is grumpy, he keeps that expression, including during size changes.
There is no punishment or permanent loss for neglecting a need.

The native Wayland dashboard does not support these care, game, wardrobe or
desktop trick actions, including with the experimental pet. Trick previews remain
available in the dashboard, but do not perform an action on the desktop.

## Will it work on my laptop?

**The desktop buddy** needs Linux, Python 3 and PyQt6. This is where he's been tried so far:

| Desktop | Status |
|---|---|
| Xfce on X11 | **Works.** He was made on it |
| GNOME on Wayland | The existing XWayland pet was tried in an automated window-manager test, not everyday use |
| Other X11 desktops (KDE Plasma, Cinnamon, MATE and more) | Not verified across desktops |
| Other Wayland desktops (KDE Plasma, Sway, Hyprland and more) | Not verified across desktops |

With an X11 display Volt uses XWayland on Wayland, and behavior depends on the
compositor. If there is no X11 display, Volt opens a limited native Wayland
dashboard instead, provided Qt's Wayland platform plugin is installed.

| Capability | X11 | Wayland through XWayland |
|---|---|---|
| Pet placement, overlay and shaped input | Uses X11; window-manager behavior varies | XWayland placement and stacking vary by compositor |
| Perching and night checklist | Sees X11 windows | Does not see native Wayland windows |
| Pointer and idle detection | Uses X11 | May not see the pointer outside XWayland or detect idle |
| Fullscreen detection | Uses X11 window information | Native Wayland windows may not be detected |
| Lock detection | Listens for supported desktop screensaver signals | Depends on desktop-provided signals; not guaranteed |
| Reminders | In-app dialog; optional desktop notification | Same approach through XWayland; delivery depends on the desktop |

In native dashboard mode, tasks, reminders, a 25-minute focus timer and system
history are available. An **experimental**, opt-in pet can walk along one screen
edge on compositors advertising `wlr-layer-shell`. Start it from the dashboard;
when active, you can hide the dashboard and click Volt to reopen it. Closing the
dashboard exits Volt. The pet pauses during focus and hides when a supported
desktop reports a lock; lock detection is not guaranteed.

The experimental pet additionally needs `wayland-info`, PyQt6's QtQml and
QtQuick bindings, Qt Quick QML modules, and the LayerShellQt QML module. Install
versions compatible with your Qt/PyQt installation using your distribution's
packages. If a dependency or protocol is unavailable, Volt reports the problem
and keeps the dashboard available. Advertising the protocol does not guarantee
that a compositor works. The pet and its input region were exercised on
headless Sway; the unsupported fallback was exercised on headless Weston.
Neither is a substitute for testing real desktop sessions, including GNOME
and KDE. The native pet does not provide window perching, global pointer access
or fullscreen detection; battery controls, the night checklist and the `volt`
terminal command require X11/XWayland. Native behavior is not equivalent to the
existing pet.

**The charge limit** depends on the laptop:

| Laptop | How | Status |
|---|---|---|
| Dynabook Portege X40-K | The laptop's own firmware setting | Tested, works |
| Laptops with a `charge_control_end_threshold` file (many ThinkPad, ASUS, Dell, Framework, LG, Samsung and System76 models) | The standard Linux way | **Experimental:** not tried on a real one yet |
| Lenovo laptops with writable `charge_types` modes | `Long_Life` or `Standard` firmware mode | Experimental; not verified on real Lenovo hardware |
| Others | | Volt works, without the limit |

To see if yours has the standard file:

```sh
ls /sys/class/power_supply/BAT*/charge_control_end_threshold
```

**Tried him on your laptop?** Please [fill in a short report](https://github.com/Little-Jef/volt-battery-buddy/issues/new?template=laptop-report.yml), whether it worked or not. That's how these tables grow.
Lenovo's `Long_Life` behavior is firmware-defined: it may affect the charging rate
and/or maximum charge. Volt does not promise a particular percentage for it.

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

Updating an installed release does not install unreleased branch changes. When a
future release includes them, update using the same installation method and restart
Volt. Existing settings and memories remain in the data folder; system history
recording will default to on, as described below.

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

Right-click Volt and choose **Focus for 25 minutes**. He sits quietly in the corner and doesn't wander, dance or follow your windows. The Productivity dashboard counts down in minutes and seconds with a gentle dropping-number transition. Volt also holds up the countdown during focus and break, even if his battery sign is disabled; the sign hides again when the timer ends. When focus time is up he celebrates and starts a 5-minute break. Keep working through it, and he'll grumble at you.

For a different length, use `volt focus 50` in a terminal. The break is a fifth of that, up to 15 minutes.
In native dashboard mode, use the Productivity tab instead; the timer is fixed
at 25 minutes with a five-minute break.

## Companion tools

- **Overview:** see Volt's current mood, friendship and remembered interactions
  alongside battery and processor readings. Battery health is the reported full
  capacity as a percentage of design capacity, not a diagnosis. Volt's feelings
  and memories are available with the X11/XWayland pet; the native dashboard
  shows them as unavailable. On X11/XWayland, battery, computer and Volt settings
  are available in the same sidebar.
- **Productivity:** add, edit, complete, reopen or delete tasks. The daily summary
  counts tasks currently marked complete that day and naturally finished work
  intervals. Stopped focus sessions do not count. It is not a measure of all your work.
- **Reminders:** schedule one-time reminders, edit or delete pending ones, and
  choose Done or snooze for ten minutes when alerted. Volt must be running to alert
  on time; overdue reminders appear after startup. Choosing Later or closing the alert
  leaves it pending. Desktop notifications can be turned off; the
  in-app reminder dialog remains available.
- **System:** view CPU and memory use, available CPU temperature, free space in your
  home filesystem, battery percentage and interface status. An active interface
  does not prove internet access. History shows averages and measured traffic;
  readings may be unavailable, and gaps are not filled in. The connection name
  shown is the last recorded one and can be stale, especially while recording is paused.
  An optional warning, off by default, checks the home filesystem while Volt is
  running and alerts when less than 5% and at most 5 GiB is free. It is suppressed
  during quiet mode or a detected lock, and appears at most once per hour per run.
- **History & privacy:** pause recording, delete history or export recorded system
  samples as CSV. Exported files contain connection names when recorded; protect
  and delete copies separately.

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
volt trick flip                   # omit the name for a surprise
volt outfit santa                 # choose an unlocked outfit; omit the name for available choices
volt focus 50                     # time 50 minutes of work, or 25 without a number
volt focus stop                   # stop the timer early
volt goodnight                    # open the checklist for the night
volt hide                         # tuck him into the corner
volt show                         # bring him back
volt status                       # how the battery and Volt are doing
```

Trick names are `flip`, `whirl`, `toss`, `loop`, `skywriting`, `juggle`,
`wingdance`, `vanish` and `swoop`. Use `volt trick --help` to list them.

If you're away or watching something in fullscreen, he holds up your message until you're back. Messages can be up to 240 characters.

From a checkout, use `./volt` instead.

## Privacy

Volt itself does not connect to the internet or record what you type, websites,
application usage history, window titles, or notification contents. He checks
idle time, notification position and whether something is playing. His Computer
page lists busy apps while open without saving that list. The night checklist
looks at open programs and remembers which ones you ticked or unticked. System
services used by Volt, such as desktop notifications, have their own behavior.

The `volt` command reaches him through a file in his folder that only your user account can open.

Settings, character memories, tasks, reminders and focus completions stay in
`~/.local/share/battery-buddy`. Tasks, reminders, completed focus sessions and
system samples are stored in `companion.sqlite3`; the database is private to your
user account. Productivity data is not automatically deleted after 30 days.
Companion needs, interaction counts, visit dates and outfit unlocks are stored
locally in `mind.json`; the most recent interaction shown on the dashboard is
only kept for the current session.

**System and network history is on by default**, including for existing users.
While Volt runs and is not known to be locked or screen-off, it samples roughly
every five minutes in five-minute buckets: CPU use, memory use, available CPU temperature, free home
filesystem space, battery percentage, interface status, connection name when
NetworkManager provides one, and measured received/sent bytes when a reliable
single-interface comparison is available. It retains samples for up to 30 days,
pruning while Volt is running and on startup. It does not reconstruct missing
intervals; multiple interfaces, sleep, counter resets and connection changes can
leave gaps. Connection names may reveal sensitive information; names are omitted
from a bucket when the association changes within it.

Use **History & privacy** to pause new system samples and new Volt battery-health
CSV readings, or delete recorded system/network samples and Volt's separate
`health.csv`. Existing tasks, reminders, focus sessions, settings and memories
are kept. The older `health.csv` does not otherwise expire automatically. UPower
maintains its own battery history, which Volt does not control or delete.
Exported CSV copies are not removed by Volt's delete action. Lock detection
depends on the desktop and is not guaranteed, so it is not a privacy boundary.

## How much power he uses

Earlier measurements of the battery-focused version are not representative of
this update until remeasured. **Energy: Calm** reduces mascot activity. The mascot
pauses when Volt detects a lock or screen-off state, but companion timers remain active.

## For developers

Want to help? [CONTRIBUTING.md](CONTRIBUTING.md) has ideas for every skill level.

| File | What it does |
|---|---|
| `buddy.py` | What Volt decides to do |
| `rig.py`, `outfits.py`, `prop.py` | How he moves, what he wears, and his toys |
| `mind.py` | His moods and memory |
| `panel.py`, `menu.py`, `night.py` | The windows |
| `companion_panel.py`, `companion_native.py`, `companion_overlay.py`, `companion_data.py`, `companion_metrics.py` | Companion tools, native dashboard and experimental pet, local storage and system sampling |
| `desktop.py`, `senses.py`, `system.py` | What he notices about the computer |
| `awake.py` | Keeping the screen on |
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
