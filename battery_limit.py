#!/usr/bin/env python3
"""Set the battery charge limit on a Dynabook Portege X40-K.

Usage:  sudo python3 battery_limit.py status | 100 | 80 | 70 | auto | restore

Uses the laptop firmware's own BatteryChargeMode setting (0x0184) through the
acpi_call kernel module, which is loaded only while this script runs.

The firmware forgets the limit when the laptop restarts. If the startup service is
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
BATTERY = Path("/sys/class/power_supply/BAT1")
SAVED = Path("/etc/volt-charge-limit")  # exists only when the startup service is installed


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
    if choice not in MODES:
        sys.exit(f"{SAVED} should hold 100, 80, 70 or auto.")
    return choice


def main():
    command = sys.argv[1].lower().rstrip("%") if len(sys.argv) == 2 else ""
    if command not in ("status", "restore") and command not in MODES:
        sys.exit(__doc__)
    if os.geteuid() != 0:
        sys.exit(f"This needs admin rights. Run: sudo python3 {sys.argv[0]} {command}")
    model = Path("/sys/class/dmi/id/product_name").read_text().strip()
    if model != SUPPORTED_MODEL:
        sys.exit(f"Made for the {SUPPORTED_MODEL}, but this is a {model}. Stopping.")

    restoring = command == "restore"
    if restoring:
        command = saved_choice()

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
            if SAVED.exists() and not restoring:
                SAVED.write_text(command + "\n")
        mode = read_mode()
    finally:
        if not was_loaded:
            subprocess.run(["/usr/sbin/rmmod", "acpi_call"], check=False)

    print("Charge limit:", NAMES.get(mode, f"unknown ({mode})"))
    print("Battery:     ", (BATTERY / "capacity").read_text().strip() + "%,",
          (BATTERY / "status").read_text().strip())


if __name__ == "__main__":
    main()
