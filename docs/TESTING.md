# Testing the delicate parts

Most changes only need the steps in [CONTRIBUTING.md](../CONTRIBUTING.md#3-run-the-tests). Read this if you're changing stored data, the battery code, care and games, or Wayland.

## Stored data

The dashboard keeps its data in SQLite, in `companion.sqlite3` in the existing user data folder. System samples,
including connection names, are off by default and pruned after 30 days
while Volt runs; tasks, reminders and completed focus sessions have separate
lifetimes. Do not collect application or website history. Keep history pause and
deletion behavior consistent, including Volt's separate battery-health CSV.
UPower history and exported files are not managed by the delete control.

## What tests should cover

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

## Care and games

Companion needs and milestone unlocks live in `mind.json`. Need decay uses
running monotonic time and must pause when locked or screen-off, with no offline
catch-up or friendship penalty. Count treats only on consumption and games only
on completion; exercise cancellation, keyboard alternatives, monitor changes and
write failures. Headless Qt tests do not verify a real desktop's input masks,
stacking or lock detection. Keep native Wayland's unsupported care and play
controls disabled and explicitly labeled.

## Wayland

[Qt documents](https://doc.qt.io/qt-6/application-windows.html#wayland-peculiarities)
that normal XDG Shell clients generally cannot position their top-level windows.
[LayerShellQt](https://invent.kde.org/plasma/layer-shell-qt) targets the
`wlr-layer-shell` protocol, which requires compositor support; it is not a
drop-in, verified PyQt solution for every desktop. The optional pet requires
`wayland-info`, compatible QtQml/QtQuick Python bindings and QML modules, and
the LayerShellQt QML module. Keep the existing XWayland pet as the default where
an X11 display is available until native behavior and packaging are tested on
actual desktops.

## Pointer tests

Two tests in `tests/test_menu.py` move a real mouse pointer, so they're skipped unless you ask for them on a separate display:

```sh
VOLT_X11_POINTER_TESTS=1 QT_QPA_PLATFORM=xcb xvfb-run -a python3 -m unittest discover tests -p test_menu.py
```

They need `xvfb` and `xdotool`.
