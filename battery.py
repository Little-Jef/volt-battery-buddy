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
    hours = None
    if watts > 0.5:
        if status == "Discharging":
            hours = now / watts
        elif status == "Charging":
            hours = max(full - now, 0) / watts
    return {
        "percent": _number("capacity"),
        "status": status,
        "plugged": CHARGER.read_text().strip() == "1",
        "health": round(100 * full / (_number("energy_full_design") / 1e6)),
        "watts": watts,
        "hours": hours,
    }


def format_hours(hours):
    if hours is None:
        return "--"
    minutes = round(hours * 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


def charge_history(seconds):
    """Lists of (time, percent) from UPower, split where the laptop was off or asleep."""
    result = subprocess.run(
        ["gdbus", "call", "--system", "-d", "org.freedesktop.UPower", "-o", UPOWER_DEVICE,
         "-m", "org.freedesktop.UPower.Device.GetHistory", "charge", str(seconds), "500"],
        capture_output=True, text=True, timeout=5)
    rows = re.findall(r"\((?:uint32 )?(\d+), ([\d.]+), (?:uint32 )?(\d+)\)", result.stdout)
    points = sorted((int(t), float(v), int(state)) for t, v, state in rows)
    segments, current, last = [], [], None
    for t, value, state in points:
        if state == 0 or (last and t - last > 3600):  # state 0 marks a UPower restart
            if current:
                segments.append(current)
            current = []
        if state != 0:
            current.append((t, value))
            last = t
    if current:
        segments.append(current)
    return segments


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
