"""Battery readings, charge history, and saved settings. No windows in here."""
import csv
import json
import re
import subprocess
import time
from datetime import date
from pathlib import Path

from volt_buddy.power import battery_limit
from volt_buddy.power.battery_limit import read_text

DATA = Path.home() / ".local/share/battery-buddy"  # his first name, kept so nobody loses their data
SETTINGS = DATA / "settings.json"
HEALTH_LOG = DATA / "health.csv"


def _number(folder, name):
    try:
        return int(read_text(folder / name))
    except ValueError:
        return None


def _plugged():
    """Whether a charger is connected, or None if nothing says so."""
    chargers = {"Mains": [], "USB": []}
    for supply in sorted(battery_limit.POWER.glob("*")):
        kind = read_text(supply / "type")
        if kind in chargers:
            chargers[kind].append(read_text(supply / "online") == "1")
    known = chargers["Mains"] or chargers["USB"]
    return any(known) if known else None


def _energy(battery, name):
    """Watt-hours. Some laptops only report amp-hours, which need the voltage as well."""
    energy = _number(battery, "energy_" + name)
    if energy is not None:
        return energy / 1e6
    charge = _number(battery, "charge_" + name)
    volts = _number(battery, "voltage_min_design") or _number(battery, "voltage_now")
    return charge / 1e6 * volts / 1e6 if charge is not None and volts else None


def _watts(battery):
    power = _number(battery, "power_now")
    if power is None:
        amps, volts = _number(battery, "current_now"), _number(battery, "voltage_now")
        power = amps * volts / 1e6 if amps is not None and volts else 0
    return abs(power) / 1e6


def read():
    """Current battery state. Power is in W. Laptops leave out different things, so
    health and hours can be None."""
    batteries = battery_limit.batteries()
    if not batteries:
        return {"percent": 100, "status": "No battery", "plugged": True, "health": None,
                "watts": 0.0, "hours": None}
    bat = batteries[0]
    full, now, watts = _energy(bat, "full"), _energy(bat, "now"), _watts(bat)
    design = _energy(bat, "full_design")
    status = read_text(bat / "status") or "Unknown"
    plugged = _plugged()
    if plugged is None:
        plugged = status != "Discharging"
    percent = _number(bat, "capacity")
    if percent is None:
        percent = round(100 * now / full) if full and now is not None else 0
    hours = None
    if watts > 0.5 and full and now is not None:
        if status == "Discharging" and not plugged:
            hours = now / watts
        elif status == "Charging":
            hours = max(full - now, 0) / watts
    return {
        "percent": max(0, min(percent, 100)),
        "status": status,
        "plugged": plugged,
        "health": round(100 * full / design) if full and design else None,
        "watts": watts,
        "hours": hours,
    }


def goal(limit):
    """The limit as a number, or None if charging goes all the way."""
    return int(limit) if limit and limit.isdigit() and int(limit) < 100 else None


def time_left(info, limit):
    """(what we're counting towards, hours). On the charger that's the charge limit."""
    if not info["plugged"]:
        return "left", info["hours"]
    if limit == "long_life":
        return "to firmware limit", None
    end = goal(limit) or 100
    name = "to full" if end == 100 else f"to {end}%"
    if info["hours"] is None or info["percent"] >= end:
        return name, None
    return name, info["hours"] * (end - info["percent"]) / max(100 - info["percent"], 1)


def describe(info, limit):
    """What the battery is doing, in a couple of words."""
    if info["plugged"] and info["status"] == "Discharging":
        # Above the limit, the laptop runs on battery until it's back down.
        above = goal(limit) and info["percent"] > goal(limit)
        return f"Easing to {limit}%" if above else "Plugged in"
    return {"Discharging": "On battery", "Not charging": "Plugged in",
            "Unknown": "Plugged in" if info["plugged"] else "On battery"}.get(
        info["status"], info["status"])


def past_limit(info, limit):
    """Still charging above the limit, so the laptop isn't following it."""
    return bool(goal(limit) and info["plugged"] and info["status"] == "Charging"
                and info["percent"] >= goal(limit) + 2)


def format_hours(hours):
    if hours is None:
        return "--"
    minutes = round(hours * 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


def _history(seconds):
    """[(time, percent, state)] from UPower, oldest first. State 0 marks a restart."""
    batteries = battery_limit.batteries()
    if not batteries:
        return []
    device = "/org/freedesktop/UPower/devices/battery_" + re.sub(r"\W", "_", batteries[0].name)
    result = subprocess.run(
        ["gdbus", "call", "--system", "-d", "org.freedesktop.UPower", "-o", device,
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
    if info["status"] == "No battery":
        return "No battery found, so Volt is just here to keep you company."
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
