Volt has grown up, and so has his name: he's now **Volt Desktop Buddy**. He still sits on your windows and looks after your battery, but now he also has a dashboard, games, a wardrobe and tools to help you through the day.

See him in action: download `volt-desktop-buddy.mp4` below. It has sound.

## New

- **A dashboard.** Click him to see his mood, your tasks and reminders, your battery and how busy the computer is.
- **Care and play.** Give him treats, play fetch or pop bubbles.
- **Tricks and outfits.** Five new tricks and nine new outfits, four of which you earn by spending time with him.
- **Keep screen on.** A switch in his menu that stops the screen from turning off or locking by itself.
- **Get ready for the night.** Leaving the computer on? He helps you close heavy programs, rest the battery, and turn the screen off.
- **Brightness and a screen-off countdown** on the dashboard's System page.
- **More charge options.** Experimental support for the `Long_Life` charge mode on some Lenovo laptops.
- **Just the bat, if you like.** You can hide his sign, his cable and the battery percentage.

## If you already have Volt

**With the `.deb`:** the new package replaces the old one. That also removes the service that keeps your charge limit after a restart. If you used it, [install it again](https://github.com/Little-Jef/volt-desktop-buddy/blob/main/docs/CHARGE-LIMIT.md#keep-the-limit-after-a-restart).

**With `install.sh`:** run it again from the new version.

**With pipx:** run `pipx uninstall volt-battery-buddy` first.

Then quit Volt and open him again. Your settings and his memories are kept. You'll notice a few differences:

- **His battery sign and cable are off at first.** Turn them back on in **Volt settings**. He still brings the sign out for your messages, the focus timer and warnings.
- **The command `volt-battery-diagnose` is now `volt-diagnose`,** and `volt-battery-buddy` is now `volt-desktop-buddy`. The `volt` command is the same.

## Good to know

- **Wayland is still limited.** Volt can't see most windows there, so he can't sit on them. [What works on Wayland](https://github.com/Little-Jef/volt-desktop-buddy/blob/main/docs/WAYLAND.md)
- **The charge limit** has only been confirmed on a Dynabook Portege X40-K. On other laptops it's experimental.
- **Privacy.** Volt never connects to the internet. He can keep a history of your system on your computer, but it's off until you turn it on. [Everything he stores](https://github.com/Little-Jef/volt-desktop-buddy/blob/main/docs/PRIVACY.md)

## Install

**Debian 12, Ubuntu 24.04, Mint 22 or newer, and Kali:** update your system, download `volt-desktop-buddy_3.0.0_all.deb` below, open a terminal in that folder and run:

```sh
sudo apt install ./volt-desktop-buddy_3.0.0_all.deb
```

**Other distributions:** download `volt-3.0.0.tar.gz`, unpack it, and run `sh install.sh` in its folder.

Tried him on your laptop? Please [send a short report](https://github.com/Little-Jef/volt-desktop-buddy/issues/new?template=laptop-report.yml). Thank you to everyone who already has!
