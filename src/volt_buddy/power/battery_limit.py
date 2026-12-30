#!/usr/bin/env python3
"""Set the battery charge limit.

Usage:  sudo python3 battery_limit.py status | 100 | 80 | 70 | auto | standard | long_life
        sudo python3 battery_limit.py restore | diagnose

Two ways of doing it, picked automatically:

  standard   Linux's own charge_control_end_threshold file, which many ThinkPad, ASUS,
             Dell, Framework, LG, Samsung, System76 and other laptops offer.
  dynabook   The Dynabook Portege X40-K has no such file, so this uses its firmware's
             BatteryChargeMode setting (0x0184) through the acpi_call kernel module,
             which is loaded only while this script runs. It's locked to that exact model.

Many laptops forget the limit when they restart. If the startup service is
installed (install_service.sh), it runs "restore" to set your last choice again.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

SUPPORTED_MODEL = "PORTEGE X40-K"
METHOD = r"\_SB.VALZ.GHCI"
READ, WRITE = 0xF300, 0xF400
BATTERY_CHARGE_MODE = 0x0184
MODES = {"100": 0, "80": 1, "auto": 2, "70": 3}
NAMES = {0: "100% (no limit)", 1: "80%", 2: "Auto (firmware decides)", 3: "70%"}
ERRORS = {0x80: "not supported", 0x83: "invalid value", 0x84: "write protected"}

CALL = Path("/proc/acpi/call")
POWER = Path("/sys/class/power_supply")
DMI = Path("/sys/class/dmi/id")
END, START = "charge_control_end_threshold", "charge_control_start_threshold"
SAVED = Path("/etc/volt-charge-limit")  # exists only when the startup service is installed


def read_text(path):
    try:
        return path.read_text().strip()
    except (OSError, ValueError):
        return ""


def batteries():
    """The laptop's own batteries, not the ones in a wireless mouse or headset."""
    found = sorted(POWER.glob("*")) if POWER.exists() else []
    return [b for b in found if read_text(b / "type") == "Battery"
            and read_text(b / "scope") != "Device"]


def method():
    """How this laptop's limit can be set: "dynabook", "standard", "lenovo" or None."""
    if read_text(DMI / "product_name") == SUPPORTED_MODEL:
        return "dynabook"
    if any((b / END).exists() for b in batteries()):
        return "standard"
    if any(lenovo_modes(b) for b in batteries()):
        return "lenovo"
    return None


def options():
    how = method()
    if how == "lenovo":
        available = []
        for battery in batteries():
            modes = lenovo_modes(battery)
            if modes:
                available.append(modes)
        return tuple(mode for mode in ("standard", "long_life")
                     if available and all(mode in modes for modes in available))
    return {"dynabook": ("100", "80", "70", "auto"),
            "standard": ("100", "80", "70")}.get(how, ())


def lenovo_modes(battery):
    """Modes supported by Lenovo's Linux charge_types battery attribute."""
    text = read_text(battery / "charge_types")
    modes = set(re.findall(r"[A-Za-z_]+", text))
    return {mode.lower() for mode in ("Standard", "Long_Life") if mode in modes}


def lenovo_current_mode():
    for battery in batteries():
        text = read_text(battery / "charge_types")
        if not text:
            continue
        active = re.findall(r"\[([A-Za-z_]+)\]", text)
        if active:
            return active[0].lower()
        if text.strip() in ("Standard", "Long_Life", "Fast", "Adaptive", "Custom", "Trickle"):
            return text.strip().lower()
    return None


def set_lenovo(mode):
    targets = [(battery, lenovo_modes(battery)) for battery in batteries()
               if lenovo_modes(battery)]
    if not targets or any(mode not in modes for _battery, modes in targets):
        sys.exit(f"This laptop doesn't have the {mode} charge mode.")
    name = {"standard": "Standard", "long_life": "Long_Life"}[mode]
    for battery, _modes in targets:
        try:
            (battery / "charge_types").write_text(name)
        except OSError as error:
            sys.exit(f"This laptop refused the {name} charge mode ({error.strerror}).")
    now = lenovo_current_mode()
    if now != mode:
        sys.exit(f"The laptop chose {now or 'an unknown'} charge mode instead of {name}.")


# --- the standard Linux way --------------------------------------------------
def standard_limit():
    return next((int(text) for text in (read_text(b / END) for b in batteries())
                 if text.isdigit()), None)


def set_standard(limit):
    for battery in batteries():
        end, start = battery / END, battery / START
        if not end.exists():
            continue
        try:
            begin = read_text(start)
            if begin.isdigit() and int(begin) >= limit:  # must stay below the end
                start.write_text(str(limit - 5))
            end.write_text(str(limit))
        except OSError as error:
            sys.exit(f"This laptop refused a {limit}% limit ({error.strerror}).")
    now = standard_limit()
    if now != limit:
        sys.exit(f"The laptop chose {now}% instead of {limit}%. It may only accept certain limits.")


# --- the Dynabook way --------------------------------------------------------
def split_reply(reply):
    """Split "[0x0, {0x84, 0x01}, 0x3]" into its items, as numbers.

    The firmware mixes plain numbers with {little-endian byte lists}: reading gives
    mostly numbers, while writing echoes our own request back as bytes.
    """
    if not re.fullmatch(r"\[.*\]", reply):
        sys.exit(f"Unexpected firmware reply: {reply}")
    items = []
    for number, data in re.findall(r"(0x[0-9a-fA-F]+)(?![^{]*\})|\{([^}]*)\}", reply):
        items.append(int(number, 16) if number else
                     int.from_bytes(bytes(int(b, 16) for b in data.split(",") if b.strip()), "little"))
    if len(items) != 6:
        sys.exit(f"Unexpected firmware reply: {reply}")
    return items


def firmware(action, value=0):
    """Call the setting and return the value field of the firmware's reply."""
    args = (action, BATTERY_CHARGE_MODE, value, 0, 0, 0)
    # The firmware wants each argument as a 4-byte little-endian buffer.
    CALL.write_text(" ".join([METHOD] + ["b" + a.to_bytes(4, "little").hex() for a in args]))
    reply = CALL.read_text().strip("\0\n ")
    items = split_reply(reply)
    code = (items[0] >> 8) & 0xFF
    if code:
        sys.exit(f"Firmware refused: {ERRORS.get(code, hex(code))}")
    return items[2]


def read_mode():
    return firmware(READ) & 0xFF


def saved_choice():
    try:
        choice = SAVED.read_text().strip()
    except OSError:
        sys.exit("No saved limit to restore.")
    if choice not in MODES and choice not in ("standard", "long_life"):
        sys.exit(f"{SAVED} holds an unsupported charge setting: {choice}.")
    return choice


def diagnose():
    """Print read-only system and battery capability information."""
    distro = {}
    os_release = Path("/etc/os-release")
    if os_release.exists():
        for line in read_text(os_release).splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                distro[key] = value.strip('"')

    print("Volt hardware diagnostics")
    print("Distribution:", distro.get("PRETTY_NAME") or distro.get("NAME") or "Unknown")
    print("Desktop session:", os.environ.get("XDG_CURRENT_DESKTOP")
          or os.environ.get("XDG_SESSION_DESKTOP")
          or os.environ.get("DESKTOP_SESSION") or "Unknown")
    print("Session type:", os.environ.get("XDG_SESSION_TYPE") or "Unknown")
    print("Qt platform:", os.environ.get("QT_QPA_PLATFORM") or "Auto")
    print("Charge method:", method() or "none")
    # Lenovo puts the name people know in product_version, and a code in product_name.
    names = (read_text(DMI / name) for name in
             ("sys_vendor", "product_name", "product_version", "product_family"))
    print("Laptop:", " / ".join(dict.fromkeys(filter(None, names))) or "Unknown")

    found = batteries()
    if not found:
        print("Batteries: none")
    for battery in found:
        print(f"Battery: {battery.name}")
        for name in ("capacity", "status", "charge_control_start_threshold",
                     "charge_control_end_threshold", "charge_types",
                     "charge_full", "charge_full_design", "energy_full", "energy_full_design"):
            value = read_text(battery / name)
            if value:
                print(f"  {name}: {value}")
    print("Options:", ", ".join(options()) or "none")


def diagnose_main():
    diagnose()


def main():
    command = sys.argv[1].lower().rstrip("%") if len(sys.argv) == 2 else ""
    if command not in ("status", "restore", "diagnose", "standard", "long_life") \
            and command not in MODES:
        sys.exit(__doc__)
    if command == "diagnose":
        diagnose()
        return
    how = method()
    if how is None:
        sys.exit("This laptop doesn't offer a charge limit that Volt knows how to set.")
    if os.geteuid() != 0 and not (how in ("standard", "lenovo") and command == "status"):
        sys.exit(f"This needs admin rights. Run: sudo python3 {sys.argv[0]} {command}")
    restoring = command == "restore"
    if restoring:
        command = saved_choice()
    if command != "status" and command not in options():
        sys.exit(f"This laptop doesn't have the {command} setting.")
    if how == "standard":
        limit = use_standard(command, restoring)
    elif how == "lenovo":
        limit = use_lenovo(command, restoring)
    else:
        limit = use_dynabook(command, restoring)
    if command != "status" and not restoring and SAVED.exists():
        SAVED.write_text(command + "\n")
    print("Charge mode:" if how == "lenovo" else "Charge limit:", limit)
    for battery in batteries()[:1]:
        print("Battery:     ", read_text(battery / "capacity") + "%,", read_text(battery / "status"))


def use_standard(command, restoring):
    if restoring:
        print(f"Before:       {standard_limit()}%")
    if command != "status":
        set_standard(int(command))
    now = standard_limit()
    return "unknown" if now is None else "100% (no limit)" if now == 100 else f"{now}%"


def use_lenovo(command, restoring):
    if restoring:
        print(f"Before:       {lenovo_current_mode()}")
    if command != "status":
        set_lenovo(command)
    return lenovo_current_mode() or "unknown"


def use_dynabook(command, restoring):
    was_loaded = CALL.exists()
    if not was_loaded:
        subprocess.run(["/usr/sbin/modprobe", "acpi_call"], check=True)
    try:
        if restoring:
            before = read_mode()
            print("Before:      ", NAMES.get(before, f"unknown ({before})"))
        if command != "status":
            firmware(WRITE, MODES[command])
            if read_mode() != MODES[command]:
                sys.exit("The setting did not change.")
        mode = read_mode()
    finally:
        if not was_loaded:
            subprocess.run(["/usr/sbin/rmmod", "acpi_call"], check=False)

    return NAMES.get(mode, f"unknown ({mode})")


if __name__ == "__main__":
    main()
