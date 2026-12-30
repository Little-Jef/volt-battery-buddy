# Volt's guide

- [Getting around](#getting-around)
- [Care, play and tricks](#care-play-and-tricks)
- [Wardrobe](#wardrobe)
- [Focus timer](#focus-timer)
- [Tasks and reminders](#tasks-and-reminders)
- [Keeping the screen on, or turning it off](#keeping-the-screen-on-or-turning-it-off)
- [Your computer](#your-computer)
- [Get ready for the night](#get-ready-for-the-night)
- [Talk to him from the terminal](#talk-to-him-from-the-terminal)

Two topics have their own pages: [charge limits](CHARGE-LIMIT.md) and [Wayland](WAYLAND.md). This guide is about X11. On Wayland some of it works differently or not at all.

## Getting around

- **Click him** to open the dashboard. In a small window its sidebar shows only icons. Point at one to see its name.
- **Right-click him** for his menu. Point at **Do a trick** or **Focus** for more choices. With the keyboard, Right or Enter opens them, and Left or Escape goes back.
- **Double-click him** for a trick.
- **Drag or throw him** to move him. **Stay here** keeps him where you put him.
- **Minimize to corner** hides him until you click him.
- **Quiet mode** stops him wandering, chasing and dancing.

In **Volt settings** you can also show his battery sign, battery percentage and charging cable, which are off at first. With the sign off, he still brings it out for your messages, the focus timer and warnings. **Gentler trick animations** makes his tricks calmer. **Energy: Calm** makes him move less, which saves power.

He pauses when he notices that the screen is off or locked. Reminders and timers keep running.

## Care, play and tricks

Open **Care & play** from his menu or the dashboard.

**Petting.** Use the button, or stroke his head with the mouse.

**Treats.** Choose a firefly, berry or star biscuit, then drag it to him or let him catch it. It counts once he's eaten it. **Remove waiting treat** takes it back.

**Games.** Drag and let go of the toy for fetch, or use **Keyboard fetch**. For bubbles, click all three or use **Pop next bubble**. He'll also chase your mouse. A game ends after 30 seconds, and only counts if you finish it.

**Tricks.** The trick showcase shows every trick, with a preview. Some need space around him, and it tells you when there isn't enough.

Quiet mode, the focus timer, a locked screen and fullscreen apps stop games, and you can't start new treats or games in quiet mode or while focusing. Tricks you ask for still work. Fetch, and tricks that fly around, need **Stay here** off.

### Fullness and playfulness

These are about Volt, not your battery. Each starts at 70 out of 100 and drops by 5 every half hour while he's running and the screen is on and unlocked. A treat adds 20 fullness and a finished game adds 20 playfulness. Below 30, his mood may dip a little.

Nothing bad happens if you're away: they don't drop while he's closed or the computer sleeps, and he doesn't like you any less.

## Wardrobe

Open **Wardrobe** from his menu or the dashboard to preview each look. Most are ready to wear. Four are earned, and stay yours:

| Outfit | How to earn it |
|---|---|
| Aviator | Give him 5 cuddles |
| Stargazer | Finish 3 games |
| Rainy day | Share 3 treats |
| Cozy scarf | Visit him on 2 days |

**Holiday auto** dresses him for the season.

![Volt in a Santa hat, as himself, and in a hacker outfit](hero.png)

## Focus timer

Right-click Volt and choose **Focus for 25 minutes**, or point at it for other lengths. He sits quietly and holds up the countdown, even if his battery sign is off. When time is up he celebrates and starts a break, which is a fifth of the time you worked, up to 15 minutes. Keep working through it, and he'll grumble at you.

For any other length, use `volt focus 50` in a terminal.

## Tasks and reminders

**Productivity** has your tasks and a count for today: the tasks marked done and the focus sessions you finished. Sessions you stopped early don't count.

**Reminders** go off once, at the time you choose. You can mark one done, snooze it for ten minutes, or leave it for later. Volt has to be running, and he shows any you missed the next time he starts. You can turn off desktop notifications and still get the reminder in his own window.

## Keeping the screen on, or turning it off

**Keep screen on**, in his menu and in **Volt settings**, stops the screen from turning off or locking by itself, and the computer from sleeping when you're not using it. It lasts while Volt is running, and he remembers it for next time. You can still lock the screen yourself. It uses more battery.

**Turning it off later.** On the **System** page you can set a countdown of 1 to 720 minutes. The screen then turns off even if you're using the computer, and wakes when you move the mouse or press a key. Your programs keep running. The countdown stops if you quit Volt, and doesn't count time the computer spends asleep. It needs X11, and some desktops don't allow it.

## Your computer

**Overview** shows his mood and your battery and processor at a glance. Battery health is how much a full charge holds now, compared with when the battery was new.

**Battery** has a chart of your charge. Shaded parts are gaps in the recording. Point at the line to see a reading.

**Computer** shows what's busy right now.

**System** shows processor, memory, temperature, free space and your network, with averages from [system history](PRIVACY.md#system-history) if you've turned that on. "One interface up" means you're on a network, not that the internet works, and the network name is the last one in that history. You can also:

- **Change the brightness** of the built-in screen, if your system allows it. It doesn't work with external monitors, and needs `gdbus`. With more than one built-in backlight, he uses the first by name.
- **Get a warning when your disk is nearly full:** less than 5% and no more than 5 GiB free in your home folder. It's off at first, shows up at most once an hour, and not in quiet mode or while the screen is locked.

## Get ready for the night

Leaving the computer on overnight? Right-click Volt and choose **Get ready for the night**. He lists the heavy programs you have open, and you pick what to do:

- **Close programs.** They're asked to close normally, so they can still offer to save your work. He never forces them. Terminals and code editors start out unticked, as they often have something running.
- **Rest the battery at 70%,** if your laptop supports it. The limit stays there until you change it. While it drops to 70%, some laptops run on battery even though they're plugged in.
- **Turn the screen off, or put the computer to sleep.** Sleep keeps it coolest, but stops everything, including downloads.

If a program stays open, he leaves the screen on, so you can check it for unsaved work. He only sees programs with a window, so servers and other background work keep running.

## Talk to him from the terminal

While Volt is running, the `volt` command lets you, or any script, talk to him:

```sh
make; volt say "Build finished"   # put a message on his sign
volt trick flip                   # leave out the name for a surprise
volt outfit santa                 # leave out the name to see your choices
volt focus 50                     # time 50 minutes of work, or 25 without a number
volt focus stop                   # stop the timer early
volt goodnight                    # open the checklist for the night
volt hide                         # tuck him into the corner
volt show                         # bring him back
volt status                       # how the battery and Volt are doing
```

`volt trick --help` lists his tricks. Messages can be up to 240 characters. If you're away or watching something in fullscreen, he holds them until you're back.
