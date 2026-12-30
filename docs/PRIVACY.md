# What Volt knows and keeps

Volt never connects to the internet. Everything he keeps is in `~/.local/share/battery-buddy` on your computer.

## What he never records

What you type, the websites you visit, the apps you use, window titles, or what your notifications say.

He does look at a few things without keeping them: how long since you used the mouse or keyboard, where a notification appeared, and whether something is playing. The **Computer** page shows busy apps while it's open, and doesn't save the list. The night checklist looks at your open programs, and remembers only which ones you ticked or unticked.

System services he uses, such as desktop notifications, may keep their own records.

## What he keeps

| File | What's in it | How long |
|---|---|---|
| `settings.json` | Your settings, and your choices on the night checklist | Until you delete it |
| `mind.json` | His mood, counts of cuddles, treats and games, the days you visited, and outfits you've earned | Until you delete it |
| `companion.sqlite3` | Tasks, reminders and finished focus sessions | Until you delete them |
| `companion.sqlite3` | System history, described below | Up to 30 days |
| `health.csv` | Battery health readings | Until you delete the history |

Only your user account can open the database, and the file the `volt` command uses to reach him.

## System history

**This is on by default.** While Volt is running, about every five minutes, he records:

- processor and memory use, and the processor's temperature
- free space in your home folder
- battery percentage
- whether you're connected, **the name of your network**, and how much was sent and received

Network names can say something about where you've been. He leaves the name out if it changed during those five minutes, and leaves out traffic he can't measure reliably, such as with several connections at once. Gaps are never filled in.

He stops recording when he notices the screen is off or locked. Not every desktop tells him, so don't rely on that for privacy.

Under **History & privacy** in the dashboard you can:

- **Pause it.** This also pauses the battery health readings.
- **Delete it,** including the battery health readings. Your tasks, reminders, focus sessions, settings and his memories stay.
- **Export it** as a CSV file. Exports can contain network names, and deleting the history doesn't delete them.

Your system also keeps a battery history of its own, through UPower. Volt shows it but doesn't control it.
