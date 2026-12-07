"""GPU statistics. NVIDIA through nvidia-smi, AMD through sysfs. No GPU: an empty dict and the panel says so."""

from __future__ import annotations

import glob
import re
import shutil
import subprocess
from pathlib import Path

NVIDIA_QUERY = ("name,memory.total,memory.used,utilization.gpu,utilization.memory,power.draw,power.limit,temperature.gpu,"
                "clocks.sm,clocks.max.sm,clocks.mem,pstate,pcie.link.gen.current,pcie.link.width.current,"
                "clocks_throttle_reasons.active,fan.speed")
THROTTLE = ((1, "idle"), (2, "app clocks"), (4, "power cap"), (8, "hw slowdown"), (32, "sw thermal"), (64, "hw thermal"), (128, "power brake"))


def _num(v: str) -> float | None:
    return float(v) if re.fullmatch(r"[\d.]+", v) else None  # "[N/A]" becomes None


def parse_nvidia(csv_line: str) -> dict:
    v = [x.strip() for x in csv_line.strip().split(",")]
    if len(v) < 16:
        return {}
    mask = int(v[14], 16) if v[14].startswith("0x") else 0
    mib = lambda x: x * 2**20 if x is not None else None  # noqa: E731
    return {
        "vendor": "nvidia", "name": re.sub(r"^NVIDIA (GeForce )?", "", v[0]), "vram_total": mib(_num(v[1])), "vram_used": mib(_num(v[2])),
        "util": _num(v[3]), "mem_util": _num(v[4]), "power": _num(v[5]), "power_limit": _num(v[6]), "temp": _num(v[7]),
        "clock": _num(v[8]), "clock_max": _num(v[9]), "clock_mem": _num(v[10]), "pstate": v[11], "pcie": f"Gen{v[12]} x{v[13]}",
        "throttle": [name for bit, name in THROTTLE if mask & bit and name != "idle"], "fan_pct": _num(v[15]),
    }


def nvidia() -> dict:
    if not shutil.which("nvidia-smi"):
        return {}
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={NVIDIA_QUERY}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4).stdout
        return parse_nvidia(out.splitlines()[0]) if out.strip() else {}
    except (OSError, subprocess.SubprocessError, IndexError):
        return {}


def amd() -> dict:
    for dev in sorted(glob.glob("/sys/class/drm/card[0-9]/device")):
        vendor = Path(dev, "vendor")
        if not vendor.exists() or vendor.read_text().strip() != "0x1002":
            continue

        def rd(name: str) -> str:
            try:
                return Path(dev, name).read_text().strip()
            except OSError:
                return ""

        hw = glob.glob(dev + "/hwmon/hwmon*")
        hwd = hw[0] if hw else ""

        def hv(name: str, scale: float = 1.0) -> float | None:
            try:
                return int(Path(hwd, name).read_text().strip()) / scale
            except (OSError, ValueError):
                return None

        total, used = rd("mem_info_vram_total"), rd("mem_info_vram_used")
        if not total.isdigit():
            continue
        return {
            "vendor": "amd", "name": rd("product_name") or "AMD GPU", "vram_total": float(total), "vram_used": float(used or 0),
            "util": float(rd("gpu_busy_percent") or 0), "mem_util": None, "power": hv("power1_average", 1e6), "power_limit": hv("power1_cap", 1e6),
            "temp": hv("temp1_input", 1000), "clock": hv("freq1_input", 1e6), "clock_max": None, "clock_mem": None, "pstate": "", "pcie": "",
            "throttle": [], "fan_pct": None,
        }
    return {}


def sample() -> dict:
    return nvidia() or amd()
