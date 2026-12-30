# Helping Volt

Thanks for wanting to help! You don't need to write code to make a difference.

- **[Tell us how he does on your laptop](#tell-us-how-he-does-on-your-laptop).** The most useful thing you can do.
- **[Report a bug or suggest something](https://github.com/Little-Jef/volt-battery-buddy/issues/new/choose).** Pick the form that fits.
- **[Change the code](#change-the-code).** Start with [a new outfit](#a-new-outfit) or [a new trick](#a-new-trick).

## Tell us how he does on your laptop

Volt was made on one laptop, so every other model and desktop is a guess until someone tries it. [Fill in a laptop report](https://github.com/Little-Jef/volt-battery-buddy/issues/new?template=laptop-report.yml), even if everything worked.

The form asks for Volt's diagnostics, which only read information and change nothing:

```sh
volt-battery-diagnose                                        # if you installed the .deb or used pipx
python3 ~/.local/share/volt/battery_limit.py diagnose        # if you used install.sh
python3 src/volt_buddy/power/battery_limit.py diagnose       # from a checkout
```

They list your laptop model, Linux version, desktop and battery readings. They leave out serial numbers and your name.

## Change the code

For a bigger change, please open an issue first, so we can agree on it before you write it.

### 1. Get him running

You need Linux, Python 3.10 or newer, and PyQt6 from your distribution. Update your system before installing PyQt6: mixing old and new versions of Qt can stop your desktop from opening.

```sh
sudo apt install python3-pyqt6 libxss1     # Debian, Ubuntu, Mint, Kali
sudo dnf install python3-pyqt6 libXScrnSaver   # Fedora
sudo pacman -Syu python-pyqt6 libxss       # Arch
```

[Fork the project](https://github.com/Little-Jef/volt-battery-buddy/fork), clone your fork, and start Volt from it. Quit any other copy of him first, as only one can run at a time.

```sh
sh start.sh
```

He uses the same settings and memories as an installed Volt, and the first time he starts he also adds himself to the programs that start at login. To leave all that alone, give him an empty home folder:

```sh
XAUTHORITY=${XAUTHORITY:-$HOME/.Xauthority} HOME=$(mktemp -d) sh start.sh
```

### 2. Find the right place

| I want to change... | Look in |
|---|---|
| What Volt does, and when (one file per kind of behavior) | `src/volt_buddy/behavior/` |
| Starting up, timing, and what he does when he's bored | `src/volt_buddy/buddy.py` |
| How he looks, moves and feels, his outfits and tricks | `src/volt_buddy/character/` |
| His right-click menu, battery and settings pages, night checklist | `src/volt_buddy/windows/` |
| The dashboard (one file per page in `pages/`) | `src/volt_buddy/dashboard/` |
| What he notices: windows, Wi-Fi, USB, music, the screen | `src/volt_buddy/computer/` |
| Battery readings and the charge limit | `src/volt_buddy/power/` |
| The version for Wayland without XWayland | `src/volt_buddy/wayland/` |
| The `volt` terminal command | `src/volt_buddy/remote.py` |
| The `.deb` and releases | `packaging/` |

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains how these fit together.

### 3. Run the tests

They use a pretend desktop and battery, so they never touch your real ones. They take about a minute.

```sh
QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests               # everything
QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests -p test_mood.py   # one area
```

Test files are named after the area they cover. For anything Volt does, start your test class from `VoltCase` in `tests/support.py`. If you change the battery code, Wayland or stored data, read [docs/TESTING.md](docs/TESTING.md) too.

### 4. Check the style

[Ruff](https://docs.astral.sh/ruff/) finds unused names, likely bugs and messy imports. Its rules are in `pyproject.toml`.

```sh
pipx run ruff check          # show what it finds
pipx run ruff check --fix    # fix the simple ones for you
```

You need [pipx](https://pipx.pypa.io), or install `ruff` any way you like. Volt himself doesn't use it.

### 5. Send a pull request

Keep it to one change, say how you tried it, and add a picture if it changes how something looks. The tests and the style check run on every pull request.

## Other handy commands

```sh
python3 docs/make_pictures.py           # redraw the pictures in the docs (needs Pillow)
python3 docs/make_pictures.py windows   # only the dashboard and menu
python3 docs/make_icon.py               # redraw his icon
sh packaging/make_deb.sh                # build the .deb into dist/
sh packaging/make_release.sh 2.2.0      # pack a whole release into dist/
./volt say "Hello!"                     # the volt command, from a checkout
```

You can also install a checkout as a Python package with [pipx](https://pipx.pypa.io): `pipx install .`, then run `volt-battery-buddy`. This doesn't add him to your applications menu, and system libraries such as libXss and libxcb-cursor have to come from your distribution.

## What to keep in mind

- **Battery and firmware code needs extra care.** Say which laptop you tested a change on, and add a test with made-up battery files, like the ones in `tests/test_limit.py`.
- **Volt stays private.** He never connects to the internet or reads what's in your windows.
- **Volt stays light.** He runs all day, on battery too, so avoid work that repeats when nothing has changed.
- **He uses only Python and PyQt6,** so he's easy to install.

## Good first changes

### A new outfit

All in `src/volt_buddy/character/outfits.py`:

1. Draw it. Things on his head go in `draw_companion_accessory`; add the name to the list in `draw_headwear` too. Clothes go in `draw_body_accessory`. If they cover the bolt on his belly, add their colors to `GARMENT_COLORS`; if not, add the name to the list at the top of `draw_body_accessory`.
2. Add its key and label to `WARDROBE`, and a short description to `STORIES`.
3. To make people earn it, add it to `MILESTONES`.
4. For a holiday, add its dates to `for_today`, and what he says to `FESTIVE` in `buddy.py`.

Check it at every size, while he's moving, and with his sign and headphones. Then add it to the names in `test_companion_outfits_draw_details_on_the_body_in_both_rendering_paths` if it has clothes, run `test_outfits.py`, and put a picture in your pull request.

### A new trick

1. In `src/volt_buddy/character/tricks.py`, add it to `TRICK_LIST` and describe its movement in `trick_frame`. It has to end where it began, and `gentle` should be a calmer version.
2. In `src/volt_buddy/behavior/`, give him a pose for it in `pose` in `posing.py`. If it needs room, say so in `trick_unavailable` in `performing.py`.
3. If it has props, draw them in `paint_trick_effects` in `character/prop.py`, and add its name beside `"skywriting", "juggle", "vanish"` in `do_trick` and `step_trick` in `behavior/performing.py`.

The dashboard, the `volt trick` command and the surprise trick pick it up from `TRICK_LIST` by themselves. Run `test_tricks.py` and `test_volt_tricks.py`, which check every trick on the list.

By contributing, you agree to share your work under the project's [MIT license](LICENSE).
