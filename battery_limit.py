#!/usr/bin/env python3
"""Set the battery charge limit on a Dynabook Portege X40-K.

Usage:  sudo python3 battery_limit.py status | 100 | 80 | 70 | auto

Uses the laptop firmware's own BatteryChargeMode setting (0x0184) through the
acpi_call kernel module, which is loaded only while this script runs.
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


def firmware(action, value=0):
    """Call the setting and return the value field of the firmware's reply."""
    args = (action, BATTERY_CHARGE_MODE, value, 0, 0, 0)
    # The firmware wants each argument as a 4-byte little-endian buffer.
    CALL.write_text(" ".join([METHOD] + ["b" + a.to_bytes(4, "little").hex() for a in args]))
    reply = CALL.read_text().strip("\0\n ")
    match = re.match(r"\[(0x[0-9a-fA-F]+), [^,{]+, (0x[0-9a-fA-F]+|\{[^}]*\})", reply)
    if not match:
        sys.exit(f"Unexpected firmware reply: {reply}")
    code = (int(match[1], 16) >> 8) & 0xFF
    if code:
        sys.exit(f"Firmware refused: {ERRORS.get(code, hex(code))}")
    return match[2]


def read_mode():
    return int(firmware(READ), 16) & 0xFF


def main():
    command = sys.argv[1].lower().rstrip("%") if len(sys.argv) == 2 else ""
    if command != "status" and command not in MODES:
        sys.exit(__doc__)
    if os.geteuid() != 0:
        sys.exit(f"This needs admin rights. Run: sudo python3 {sys.argv[0]} {command}")
    model = Path("/sys/class/dmi/id/product_name").read_text().strip()
    if model != SUPPORTED_MODEL:
        sys.exit(f"Made for the {SUPPORTED_MODEL}, but this is a {model}. Stopping.")

    was_loaded = CALL.exists()
    if not was_loaded:
        subprocess.run(["/usr/sbin/modprobe", "acpi_call"], check=True)
    try:
        if command != "status":
            firmware(WRITE, MODES[command])
            if read_mode() != MODES[command]:
                sys.exit("The setting did not change.")
        mode = read_mode()
    finally:
        if not was_loaded:
            subprocess.run(["/usr/sbin/rmmod", "acpi_call"], check=False)

    print("Charge limit:", NAMES.get(mode, f"unknown ({mode})"))
    print("Battery:     ", (BATTERY / "capacity").read_text().strip() + "%,",
          (BATTERY / "status").read_text().strip())


if __name__ == "__main__":
    main()
