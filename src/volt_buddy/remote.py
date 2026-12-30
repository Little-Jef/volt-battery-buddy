#!/usr/bin/env python3
"""The volt command: talk to Volt from a terminal or a script.

It leaves its request at a socket in Volt's folder, which only you can open. Nothing here
loads Qt, so it answers quickly.
"""
import argparse
import json
import os
import socket
import sys
import time
from pathlib import Path

if __name__ == "__main__" and not __package__:  # started by its path, as the volt script does
    sys.path[0] = str(Path(__file__).resolve().parent.parent)

from volt_buddy.character.tricks import TRICK_LIST  # noqa: E402
from volt_buddy.power import battery  # noqa: E402


def address():
    return battery.DATA / "volt.sock"


def listen():
    """Volt's end. Only call this while holding his lock, as it replaces an old socket."""
    address().unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX)
    before = os.umask(0o177)  # so nobody else can open it, not even for a moment
    try:
        server.bind(str(address()))
    except OSError:
        server.close()
        raise
    finally:
        os.umask(before)
    server.listen(8)
    server.setblocking(False)
    return server


def receive(connection):
    data = b""
    while not data.endswith(b"\n") and len(data) < 65536:
        part = connection.recv(65536)
        if not part:
            break
        data += part
    return json.loads(data)


def answer(server, handle):
    """Take one request, and send back whether it worked and what to print."""
    try:
        connection, _ = server.accept()
    except OSError:  # they already hung up
        return
    with connection:
        connection.settimeout(0.3)  # he can't move while he's waiting for this
        try:
            words = receive(connection)
            if not (isinstance(words, list) and words and all(isinstance(w, str) for w in words)):
                raise ValueError
            reply = handle(*words)
        except (ValueError, RecursionError):
            reply = False, "Volt didn't understand that."
        except OSError:
            return
        try:
            connection.sendall(json.dumps(reply).encode() + b"\n")
        except OSError:
            pass


def ask(*words, patience=0):
    """Your end. Returns (worked, text), or None if Volt isn't there.

    Patience is how many seconds to keep trying, in case he's only just starting.
    """
    give_up = time.monotonic() + patience
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(5)
        try:
            while connection.connect_ex(str(address())):
                if time.monotonic() >= give_up:
                    return None
                time.sleep(0.05)
            connection.sendall(json.dumps(words).encode() + b"\n")
            worked, text = receive(connection)
        except (OSError, ValueError):
            return None
    return worked, text


def battery_line():
    info, limit = battery.read(), battery.load_settings().get("limit")
    parts = [f"{info['percent']}%", battery.describe(info, limit).lower()]
    if info["health"]:
        parts.append(f"health {info['health']}%")
    if limit == "long_life":
        parts.append("Long Life charge mode")
    elif limit == "standard":
        parts.append("Standard charge mode")
    elif battery.goal(limit):
        parts.append(f"limit {limit}%")
    return "Battery: " + ", ".join(parts)


def main():
    parser = argparse.ArgumentParser(prog="volt", description="Talk to Volt, your battery buddy.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    say = commands.add_parser("say", help="put a message on his sign")
    say.add_argument("text", nargs="+")
    trick = commands.add_parser("trick", help="do a trick: "
                                + ", ".join(item.name for item in TRICK_LIST) + ", or a surprise")
    trick.add_argument("name", nargs="?", help="one of: "
                       + ", ".join(item.name for item in TRICK_LIST) + "; omit for a surprise")
    outfit = commands.add_parser("outfit", help="change clothes, or list what he has")
    outfit.add_argument("name", nargs="?")
    focus = commands.add_parser("focus", help="time some work and then a break, or: focus stop")
    focus.add_argument("name", nargs="?", metavar="MINUTES")
    commands.add_parser("goodnight", help="get the computer ready for the night")
    commands.add_parser("hide", help="hide in the corner")
    commands.add_parser("show", help="come back out")
    commands.add_parser("status", help="how the battery and Volt are doing")
    chosen = parser.parse_args()

    if chosen.command == "status":
        print(battery_line())
    extra = " ".join(chosen.text) if chosen.command == "say" else getattr(chosen, "name", None)
    reply = ask(chosen.command, *([extra] if extra is not None else []),
                patience=0 if chosen.command == "status" else 3)
    if reply is None:
        print("Volt isn't running. If you just updated him, quit him and start him again.",
              file=sys.stderr)
        sys.exit(1)
    worked, text = reply
    if text:
        print(text, file=sys.stdout if worked else sys.stderr)
    sys.exit(0 if worked else 1)


if __name__ == "__main__":
    main()
