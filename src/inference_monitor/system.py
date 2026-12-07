"""Host statistics from /proc and /sys. Linux only; every read fails soft so a missing file never breaks the dashboard."""

from __future__ import annotations

import glob
import os
import re
import time
from pathlib import Path


def read(path: str, default: str = "") -> str:
    try:
        return Path(path).read_text()
    except OSError:
        return default


def parse_cpu_list(text: str) -> set[int]:
    """'0-11,14' becomes {0..11, 14}, the format of /sys/devices/cpu_core/cpus."""
    out: set[int] = set()
    for part in text.strip().split(","):
        if not part:
            continue
        lo, _, hi = part.partition("-")
        out.update(range(int(lo), int(hi or lo) + 1))
    return out


def detect_topology() -> dict:
    """Which logical CPUs are performance cores and which are efficiency cores (Intel hybrid CPUs).
    Everything else is reported as one kind of core."""
    perf = parse_cpu_list(read("/sys/devices/cpu_core/cpus"))
    eff = parse_cpu_list(read("/sys/devices/cpu_atom/cpus"))
    count = len(re.findall(r"^processor\s*:", read("/proc/cpuinfo"), re.M)) or (os.cpu_count() or 1)
    if not perf and not eff:
        perf = set(range(count))
    return {"count": count, "perf": sorted(perf), "eff": sorted(eff), "hybrid": bool(perf and eff)}


def meminfo() -> dict:
    d = {}
    for line in read("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        d[k] = int(v.split()[0]) * 1024 if v.split() else 0
    return d


def psi() -> float:
    m = re.search(r"some avg10=([\d.]+)", read("/proc/pressure/memory"))
    return float(m.group(1)) if m else 0.0


def cpu_temp() -> float | None:
    for hw in glob.glob("/sys/class/hwmon/hwmon*"):
        if read(hw + "/name").strip() in ("coretemp", "k10temp", "zenpower"):
            v = read(hw + "/temp1_input").strip()
            if v:
                return int(v) / 1000
    return None


def cpu_freq_mhz() -> float | None:
    """Average current clock of all logical CPUs that report one."""
    vals = []
    for f in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq"):
        v = read(f).strip()
        if v.isdigit():
            vals.append(int(v) / 1000)
    return sum(vals) / len(vals) if vals else None


def uptime_seconds() -> float:
    try:
        return float(read("/proc/uptime").split()[0])
    except (ValueError, IndexError):
        return 0.0


def engine_cpus(pid: int | None) -> set[int]:
    """Logical CPUs the engine's threads last ran on (field 39 of /proc/<pid>/task/<tid>/stat)."""
    cpus: set[int] = set()
    if not pid:
        return cpus
    for stat in glob.glob(f"/proc/{pid}/task/*/stat"):
        fields = read(stat).rsplit(")", 1)[-1].split()
        if len(fields) > 36 and fields[36].isdigit():
            cpus.add(int(fields[36]))
    return cpus


class SystemSampler:
    """Keeps the previous counters so each call returns rates since the last one."""

    def __init__(self) -> None:
        self.prev: dict = {}
        self.topology = detect_topology()

    def cores(self) -> list[float]:
        now, out = {}, []
        for line in read("/proc/stat").splitlines():
            if re.match(r"cpu\d+ ", line):
                f = [int(x) for x in line.split()[1:]]
                now[line.split()[0]] = (sum(f), f[3] + f[4])
        for name in sorted(now, key=lambda n: int(n[3:])):
            total, idle = now[name]
            pt, pi = self.prev.get("cpu", {}).get(name, (total, idle))
            out.append(round(100 * (1 - (idle - pi) / (total - pt)), 1) if total > pt else 0.0)
        self.prev["cpu"] = now
        return out

    def rapl(self) -> dict:
        """Package and platform power from the RAPL energy counters, when the kernel lets a normal user read them."""
        out = {}
        for key, node in (("cpu_power", "intel-rapl:0"), ("platform_power", "intel-rapl:1")):
            base = f"/sys/class/powercap/{node}/"
            try:
                e, rng = int(read(base + "energy_uj").strip()), int(read(base + "max_energy_range_uj").strip() or 0)
            except ValueError:
                continue
            p = self.prev.get(key)
            self.prev[key] = (e, time.time())
            if p and time.time() > p[1]:
                d = e - p[0] if e >= p[0] else e + rng - p[0]
                out[key] = round(d / 1e6 / (time.time() - p[1]), 1)
        return out

    def disk_read_bytes(self) -> int:
        """Bytes read from whole physical disks (not partitions), summed."""
        total = 0
        for line in read("/proc/diskstats").splitlines():
            f = line.split()
            if len(f) > 5 and re.fullmatch(r"(nvme\d+n\d+|sd[a-z]+|vd[a-z]+|mmcblk\d+)", f[2]):
                total += int(f[5]) * 512
        return total

    def sample(self) -> dict:
        now = time.time()
        dt = max(now - self.prev.get("t", now - 1), 0.2)
        mem = meminfo()
        disk = self.disk_read_bytes()
        out = {
            "t": now,
            "host": os.uname().nodename if hasattr(os, "uname") else "",
            "uptime_s": uptime_seconds(),
            "ram": {k: mem.get(k, 0) for k in ("MemTotal", "MemAvailable", "MemFree", "Cached", "SwapTotal", "SwapFree", "AnonPages")},
            "psi": psi(),
            "cpu": {"cores": self.cores(), "temp": cpu_temp(), "freq_mhz": cpu_freq_mhz(), "topology": self.topology, **self.rapl()},
            "disk_read_mbs": round((disk - self.prev.get("disk", disk)) / dt / 1e6, 1),
        }
        self.prev["disk"] = disk
        self.prev["t"] = now
        return out
