# How Volt fits together

This is a map for people changing the code. For setting up and running him, see [CONTRIBUTING.md](../CONTRIBUTING.md).

```
src/volt_buddy/
  __main__.py      starts Volt
  buddy.py         decides what Volt does. Everything else reports to it
  remote.py        the volt command, and the socket it talks through
  character/       Volt himself. Knows nothing about the computer
    rig.py           his body: joints on springs, face, particles
    outfits.py       what he wears
    tricks.py        how each trick moves
    prop.py          his toys, and things drawn around him
    mind.py          mood and memory, saved in mind.json
  windows/         small windows around him
    menu.py          the right-click menu
    panel.py         battery, computer and settings pages
    night.py         the checklist for the night
  dashboard/       the big window
    window.py        the window itself, and refreshing the pages
    pages/           one file per page
    widgets.py       portraits, countdown, trick preview
    style.py         colors and icons
    data.py          tasks, reminders and history, in SQLite
    metrics.py       reads processor, memory and network totals
  computer/        what he can notice or ask for
    desktop.py       windows, idle time and screen power, through X11
    senses.py        Wi-Fi, USB, charger, lock screen, music, heat
    system.py        busiest programs
    awake.py         keeping the screen on
  power/
    battery.py       battery readings, and the settings file
    battery_limit.py changes the charge limit. Runs as root, see below
  wayland/         a limited dashboard and pet, without X11
```

## One frame of Volt's life

`Buddy` in `buddy.py` is a small see-through window with Volt drawn in it. A timer calls `tick`, which calls `step`:

1. **Notice.** `sense` and `watch` check the battery and the window he's on, every so often rather than every frame.
2. **Act.** He's always in one state, such as `stand`, `walk`, `fly`, `trick` or `sleep`. Each has its own method: `step_stand`, `step_walk` and so on. `go("walk")` changes state.
3. **Pose.** `pose` turns the state into targets for his joints, and `rig.step` moves the joints there on springs.
4. **Draw.** `paintEvent` paints the rig.

`pace` then picks how long to wait for the next frame: 16 ms while he flies, up to 250 ms while he rests. This is what keeps him light, so check it if you add something that moves.

While standing he can also perform an **act**, a short gesture like stretching. `do("stretch", 2)` starts one, and `pose_act` says how it looks.

## How the parts talk

- **Outside events** arrive as Qt signals from `Senses`. `react` queues them, and `REACTIONS` says which matter most.
- **Windows** emit signals too, and `Buddy.__init__` connects them. Where a window needs to ask Volt something, `Buddy` gives it a function to call, such as `panel.about`. The windows never import `Buddy`.
- **Settings** are one dictionary, saved as `settings.json`. `Panel.set_option` changes one and saves it, then `Buddy.setting_changed` responds.
- **The dashboard** is one class, `CompanionPanel`, put together from the classes in `pages/`. They share everything on `self`, so names must be unique across pages.

## Two things to be careful with

**`power/battery_limit.py` runs as root.** It must keep working as a single file with only Python's standard library, because `install_service.sh` copies it alone to `/usr/local/lib/volt`. Never import the rest of Volt from it.

**Volt can be started in several ways:** from a checkout, by `install.sh`, from the `.deb` and through pip. If you move files, check `start.sh`, `volt`, `install.sh`, `install_service.sh`, `packaging/make_deb.sh` and `pyproject.toml`.

## Where his things are kept

Everything is in `~/.local/share/battery-buddy`: `settings.json`, `mind.json`, `health.csv` and `companion.sqlite3`. Nothing leaves the computer.
