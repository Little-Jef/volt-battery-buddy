"""How busy the computer is: processor, memory, and which apps are working hardest.

Only used while the panel's Computer page is open.
"""
import os

FRIENDLY = {
    "code": "VS Code", "firefox-esr": "Firefox", "firefox": "Firefox", "Web Content": "Firefox",
    "Isolated Web Co": "Firefox", "WebExtensions": "Firefox", "Privileged Cont": "Firefox",
    "RDD Process": "Firefox", "Utility Process": "Firefox", "Socket Process": "Firefox",
    "Xorg": "Screen drawing", "xfwm4": "Window manager", "xfdesktop": "Desktop",
    "xfce4-panel": "Top panel", "qterminal": "Terminal", "chromium": "Chromium",
    "claude": "Claude", "apt": "Updates", "apt-get": "Updates", "dpkg": "Updates",
}


def _processes():
    """{process id: (app name, processor time used)}"""
    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat") as f:
                start, rest = f.read().rsplit(")", 1)
        except OSError:  # it closed while we were looking
            continue
        name, fields = start.split("(", 1)[1], rest.split()
        if int(pid) == os.getpid():
            name = "Volt"
        elif fields[1] == "2":  # started by the kernel
            name = "Linux itself"
        found[pid] = (FRIENDLY.get(name, name), int(fields[11]) + int(fields[12]))
    return found


def _processor():
    with open("/proc/stat") as f:
        times = [int(n) for n in f.readline().split()[1:9]]
    return sum(times), times[3] + times[4]


class System:
    def __init__(self):
        self.reset()

    def reset(self):
        self.before = (_processor(), _processes())

    def read(self):
        """Usage since the last call. Percentages are of the whole processor."""
        (total, idle), apps = _processor(), _processes()
        (old_total, old_idle), old_apps = self.before
        self.before = ((total, idle), apps)
        passed = max(total - old_total, 1)
        busy = {}
        for pid, (name, used) in apps.items():
            if pid in old_apps and used > old_apps[pid][1]:
                busy[name] = busy.get(name, 0) + used - old_apps[pid][1]
        memory = {}
        with open("/proc/meminfo") as f:
            for line in f:
                key, value = line.split(":")
                memory[key] = int(value.split()[0]) / 1048576
        return {
            "cpu": 100 * (1 - (idle - old_idle) / passed),
            "memory": memory["MemTotal"] - memory["MemAvailable"],
            "memory_total": memory["MemTotal"],
            "apps": sorted(((name, 100 * used / passed) for name, used in busy.items()),
                           key=lambda app: -app[1])[:4],
        }
