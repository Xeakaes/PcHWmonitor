import platform
import re
import subprocess
import time
from pathlib import Path

import psutil

from schema import CpuInfo, FanInfo, GpuInfo, PcInfo, RamInfo, StatusMessage

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return None


def _read_number(path: Path) -> float | None:
    text = _read_text(path)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _device_dirs(root: Path) -> list[Path]:
    try:
        return [p for p in sorted(root.iterdir()) if p.is_dir()]
    except Exception:
        return []


def _inputs_with_labels(device_dir: Path, prefix: str) -> list[tuple[float, str | None]]:
    """(value, label) pairs for <prefix>*_input files, label-matched first."""
    found: list[tuple[bool, float, str | None]] = []
    try:
        children = sorted(device_dir.iterdir())
    except Exception:
        return []
    for child in children:
        name = child.name
        if not name.endswith("_input") or not name.startswith(prefix):
            continue
        idx = name[len(prefix) : -len("_input")]
        if not idx.isdigit():
            continue
        label = _read_text(device_dir / f"{prefix}{idx}_label")
        value = _read_number(child)
        if value is None:
            continue
        found.append((label is not None, value, label))
    found.sort(key=lambda item: not item[0])  # label-matched sensors first
    return [(value, label) for _, value, label in found]


def _read_hwmon(root: Path) -> tuple[float | None, list[FanInfo]]:
    temp_c: float | None = None
    fans: list[FanInfo] = []
    for device_dir in _device_dirs(root):
        if temp_c is None:
            temps = _inputs_with_labels(device_dir, "temp")
            if temps:
                temp_c = temps[0][0] / 1000.0  # millidegree -> degree Celsius
        for value, label in _inputs_with_labels(device_dir, "fan"):
            fans.append(FanInfo(label=label, rpm=value))
    return temp_c, fans


def _read_gpu(nvidia_smi: str | None) -> GpuInfo | None:
    if not nvidia_smi:
        return None
    try:
        result = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return None
        numbers = _NUMBER.findall(result.stdout.splitlines()[0])
        if len(numbers) < 4:
            return None
        usage, temp, used, total = (float(n) for n in numbers[:4])
        return GpuInfo(usagePct=usage, tempC=temp, vramUsedMb=used, vramTotalMb=total)
    except Exception:
        return None


class LinuxSource:
    def __init__(self, hwmon_root: Path = Path("/sys/class/hwmon"), nvidia_smi: str | None = "nvidia-smi"):
        self._hwmon_root = hwmon_root
        self._nvidia_smi = nvidia_smi
        # Prime cpu_percent so the first fetch() reports a real value instead of
        # 0.0 (psutil returns 0.0 on the first interval=None call).
        self._psutil_error: str | None = None
        try:
            psutil.cpu_percent(interval=None)
        except Exception as exc:  # psutil itself broken -> report unavailable
            self._psutil_error = str(exc)

    def fetch(self) -> StatusMessage:
        pc = PcInfo(os="Linux", name=platform.node())
        if self._psutil_error is not None:
            return StatusMessage(
                timestamp=int(time.time()), available=False, error=self._psutil_error, pc=pc,
            )
        try:
            usage = psutil.cpu_percent(interval=None)
            freq = psutil.cpu_freq()
            clock = float(freq.max) if (freq is not None and freq.max is not None) else None
            mem = psutil.virtual_memory()
        except Exception as exc:
            return StatusMessage(
                timestamp=int(time.time()), available=False, error=str(exc), pc=pc,
            )
        temp_c, fans = _read_hwmon(self._hwmon_root)
        gpu = _read_gpu(self._nvidia_smi)
        return StatusMessage(
            timestamp=int(time.time()),
            available=True,
            pc=pc,
            cpu=CpuInfo(usagePct=float(usage), tempC=temp_c, clockMhz=clock),
            ram=RamInfo(
                usedGb=round(mem.used / (1024.0 ** 3), 2),
                totalGb=round(mem.total / (1024.0 ** 3), 2),
                usagePct=float(mem.percent),
            ),
            fans=fans if fans else None,
            gpu=gpu,
        )
