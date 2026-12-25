"""Battery readings, charge history, and saved settings. No windows in here."""
import csv
import json
import re
import subprocess
import time
from datetime import date
from pathlib import Path

BAT = Path("/sys/class/power_supply/BAT1")
CHARGER = Path("/sys/class/power_supply/ADP1/online")
DATA = Path.home() / ".local/share/battery-buddy"
SETTINGS = DATA / "settings.json"
HEALTH_LOG = DATA / "health.csv"
UPOWER_DEVICE = "/org/freedesktop/UPower/devices/battery_BAT1"


def _number(name):
    return int((BAT / name).read_text())


def read():
    """Current battery state. Energy is in Wh and power in W."""
    full = _number("energy_full") / 1e6
    now = _number("energy_now") / 1e6
    watts = abs(_number("power_now")) / 1e6
    status = (BAT / "status").read_text().strip()
    plugged = CHARGER.read_text().strip() == "1"
    hours = None
    if watts > 0.5:
        if status == "Discharging" and not plugged:
            hours = now / watts
        elif status == "Charging":
            hours = max(full - now, 0) / watts
    return {
        "percent": _number("capacity"),
        "status": status,
        "plugged": plugged,
        "health": round(100 * full / (_number("energy_full_design") / 1e6)),
        "watts": watts,
        "hours": hours,
    }


def time_left(info, limit):
    """(what we're counting towards, hours). On the charger that's the charge limit."""
    if not info["plugged"]:
        return "left", info["hours"]
    goal = int(limit) if limit in ("70", "80") else 100
    name = "to full" if goal == 100 else f"to {goal}%"
    if info["hours"] is None or info["percent"] >= goal:
        return name, None
    return name, info["hours"] * (goal - info["percent"]) / max(100 - info["percent"], 1)


def describe(info, limit):
    """What the battery is doing, in a couple of words."""
    if info["plugged"] and info["status"] == "Discharging":
        # Above the limit, the laptop runs on battery until it's back down.
        above = limit in ("70", "80") and info["percent"] > int(limit)
        return f"Easing to {limit}%" if above else "Plugged in"
    return {"Discharging": "On battery", "Not charging": "Plugged in"}.get(
        info["status"], info["status"])


def past_limit(info, limit):
    """Still charging above the limit, so the laptop isn't following it."""
    return (limit in ("70", "80") and info["plugged"] and info["status"] == "Charging"
            and info["percent"] >= int(limit) + 2)


def format_hours(hours):
    if hours is None:
        return "--"
    minutes = round(hours * 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


def _history(seconds):
    """[(time, percent, state)] from UPower, oldest first. State 0 marks a restart."""
    result = subprocess.run(
        ["gdbus", "call", "--system", "-d", "org.freedesktop.UPower", "-o", UPOWER_DEVICE,
         "-m", "org.freedesktop.UPower.Device.GetHistory", "charge", str(seconds), "500"],
        capture_output=True, text=True, timeout=5)
    rows = re.findall(r"\((?:uint32 )?(\d+), ([\d.]+), (?:uint32 )?(\d+)\)", result.stdout)
    return sorted((int(t), float(v), int(state)) for t, v, state in rows)


def charge_history(seconds):
    """Lists of (time, percent), split where the laptop was off or asleep."""
    segments, current, last = [], [], None
    for t, value, state in _history(seconds):
        if state == 0 or (last and t - last > 3600):
            if current:
                segments.append(current)
            current = []
        if state != 0:
            current.append((t, value))
            last = t
    if current:
        segments.append(current)
    return segments


def tell_story(points, plugged, now):
    """One sentence about the current stretch on battery or charger."""
    run = []
    for t, value, state in reversed(points):
        if state == 0:
            continue
        if (state != 2) != plugged:
            break
        run.append((t, value))
    if not run:
        return "Just plugged in." if plugged else "Just unplugged."
    since = time.strftime("%H:%M" if now - run[-1][0] < 72000 else "%b %d", time.localtime(run[-1][0]))
    text = f"{'Plugged in' if plugged else 'On battery'} since {since}."
    recent = [run[0]]
    for t, value in run[1:]:  # only the last hour or so, without gaps where it was asleep
        if recent[-1][0] - t > 1200 or now - t > 5400:
            break
        recent.append((t, value))
    hours = (recent[0][0] - recent[-1][0]) / 3600
    change = recent[0][1] - recent[-1][1]
    if hours > 0.2 and abs(change) >= 2:
        text += f" {'Gaining' if change > 0 else 'Using'} about {abs(change) / hours:.0f}% an hour."
    return text


def story(info, limit):
    if info["plugged"] and info["status"] != "Charging":
        if describe(info, limit).startswith("Easing"):
            return f"Plugged in, but using the battery until it's down to your {limit}% limit."
        return "Plugged in and not charging."
    try:
        return tell_story(_history(86400), info["plugged"], time.time())
    except (OSError, subprocess.SubprocessError):
        return ""


def health_story():
    days = health_history()
    if len(days) < 2:
        return "Volt saves one health reading a day, so this fills in over time."
    first, last = days[0], days[-1]
    change = last[1] - first[1]
    start = time.strftime("%b %d", time.localtime(first[0]))
    return (f"Health has held steady since {start}." if abs(change) < 1 else
            f"Health is {'down' if change < 0 else 'up'} {abs(change):.0f}% since {start}.")


def log_health(health):
    """Save one health reading per day, so slow wear shows up over the months."""
    DATA.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    days = HEALTH_LOG.read_text().splitlines() if HEALTH_LOG.exists() else []
    if not days or not days[-1].startswith(today):
        with HEALTH_LOG.open("a", newline="") as f:
            csv.writer(f).writerow([today, health])


def health_history():
    if not HEALTH_LOG.exists():
        return []
    with HEALTH_LOG.open() as f:
        return [(time.mktime(date.fromisoformat(d).timetuple()), float(h)) for d, h in csv.reader(f)]


def load_settings():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


def save_settings(settings):
    DATA.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(settings, indent=2))
