# Helping Volt

Thanks for wanting to help! You don't need to write code to make a difference.

## Tell us how he does on your laptop

This is the most useful thing you can do. Volt was made on one laptop, so every other model and desktop is a guess until someone tries it. [Fill in a laptop report](https://github.com/Little-Jef/volt-battery-buddy/issues/new?template=laptop-report.yml), even if everything worked.

The form asks for Volt's diagnostics, which only read information and change nothing:

```sh
volt-battery-diagnose                                     # if you installed the .deb or used pipx
python3 ~/.local/share/volt/battery_limit.py diagnose     # if you used install.sh
python3 battery_limit.py diagnose                         # from a checkout
```

They list your laptop model, Linux version, desktop and battery readings. They leave out serial numbers and your name.

## Report a bug or suggest something

[Open an issue](https://github.com/Little-Jef/volt-battery-buddy/issues/new/choose) and pick the form that fits. For a bigger change, please open an issue before writing the code, so we can agree on it first.

## Change the code

Run Volt from a checkout, after quitting any other copy of him:

```sh
sh start.sh
```

Run the tests before you send a pull request. They use a pretend desktop and battery, so they never touch your real one:

```sh
python3 -m unittest discover tests
```

The [README](README.md#for-developers) lists what each file does. A few things to keep in mind:

- **Battery and firmware code needs extra care.** Say which laptop you tested a change on, and add a test with made-up battery files, like the ones in `tests/test_limit.py`.
- **Volt stays private.** He never connects to the internet or reads what's in your windows.
- **Volt stays light.** He runs all day, on battery too, so avoid work that repeats when nothing has changed.
- **He uses only Python and PyQt6,** so he's easy to install.

### Companion data and desktop testing

The companion uses SQLite in the existing user data folder. System samples,
including connection names, are enabled by default and pruned after 30 days
while Volt runs; tasks, reminders and completed focus sessions have separate
lifetimes. Do not collect application or website history. Keep history pause and
deletion behavior consistent, including Volt's separate battery-health CSV.
UPower history and exported files are not managed by the delete control.

Tests should use temporary data, fake counters and simulated hardware, never write
to real firmware, and exercise missing services and storage failures. Test reminder
dialog fallback as well as notifications. Report the desktop, compositor and
session type, and distinguish actual desktop testing from mocks. The native
Wayland fallback is a normal dashboard with an opt-in experimental layer-shell
pet. Its movement and input region were exercised on headless Sway; the
unsupported-compositor fallback was exercised on headless Weston. Neither has
been verified in actual KDE or GNOME desktop sessions. Native global desktop
capabilities must not be claimed without a tested backend. Lenovo `Long_Life`
is an unverified firmware mode, not a guaranteed numerical charge cap.

Companion needs and milestone unlocks live in `mind.json`. Need decay uses
running monotonic time and must pause when locked or screen-off, with no offline
catch-up or friendship penalty. Count treats only on consumption and games only
on completion; exercise cancellation, keyboard alternatives, monitor changes and
write failures. Headless Qt tests do not verify a real desktop's input masks,
stacking or lock detection. Keep native Wayland's unsupported care and play
controls disabled and explicitly labeled.

[Qt documents](https://doc.qt.io/qt-6/application-windows.html#wayland-peculiarities)
that normal XDG Shell clients generally cannot position their top-level windows.
[LayerShellQt](https://invent.kde.org/plasma/layer-shell-qt) targets the
`wlr-layer-shell` protocol, which requires compositor support; it is not a
drop-in, verified PyQt solution for every desktop. The optional pet requires
`wayland-info`, compatible QtQml/QtQuick Python bindings and QML modules, and
the LayerShellQt QML module. Keep the existing XWayland pet as the default where
an X11 display is available until native behavior and packaging are tested on
actual desktops.

## A good first change: a new outfit

1. In `outfits.py`, draw it using the appropriate clothing or headwear hook.
2. Add its key and label to `WARDROBE` and its description to `STORIES`. For an unlockable look, define its
   milestone in `MILESTONES` and show a concise requirement in the wardrobe.
3. Check rendering at different sizes and poses, including the sign and headphones.
4. For a holiday outfit, add its dates to `for_today` in `outfits.py`, and what he says to `FESTIVE` in `buddy.py`.

Please include a picture of him wearing it in your pull request.

By contributing, you agree to share your work under the project's [MIT license](LICENSE).
