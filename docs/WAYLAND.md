# Volt on Wayland

Volt was made for X11. On Wayland, programs can't see each other's windows, so he can do less. How much depends on whether your desktop has XWayland, which most do.

**Expect him to be limited.** One person has told us they tried him, on Fedora with KDE Plasma: he ran, but not as well as they'd hoped. On GNOME he's only been tried in an automated test of its window manager. If you try him, please [tell us how it went](https://github.com/Little-Jef/volt-desktop-buddy/issues/new?template=laptop-report.yml).

## With XWayland

This is what Volt uses when he can.

| | X11 | Wayland, through XWayland |
|---|---|---|
| Staying where he should, above other windows | Depends on the window manager | Varies between desktops |
| Sitting on windows, and the night checklist | Works with X11 windows | Only sees apps that use X11 |
| Seeing your mouse, and noticing you're away | Works | He may not see the mouse outside X11 apps, or notice you're away |
| Noticing fullscreen apps | Works | May miss Wayland apps |
| Noticing a locked screen | Works on desktops that announce it | The same, so it's not guaranteed |
| Reminders | In his window, and as notifications | The same, but notifications depend on the desktop |
| Turning the screen off after a countdown | Works on most desktops | Not available |

## Without XWayland

Volt opens a smaller dashboard instead, if Qt's Wayland plugin is installed. It has tasks, reminders, system history, and a focus timer of 25 minutes with a 5-minute break. You can preview tricks, but Volt himself isn't on the desktop, so care, games and the wardrobe are off. So are the battery controls, the night checklist and the `volt` command. Closing the dashboard quits Volt.

### The experimental pet

On some desktops you can start a simpler Volt from that dashboard. He walks along one edge of the screen, pauses while you focus, and hides when the desktop says it's locked, if it does. You can then hide the dashboard and click him to bring it back. He can't sit on windows, follow your mouse or notice fullscreen apps.

He needs a desktop that supports `wlr-layer-shell`, and these from your distribution, in versions that match your Qt:

- `wayland-info`
- PyQt6's QtQml and QtQuick parts, and the Qt Quick QML modules
- the LayerShellQt QML module

If something is missing, Volt tells you and the dashboard keeps working. Support for the protocol doesn't guarantee that he'll work: he was tried on Sway without a real screen, and the "not supported" message on Weston.
