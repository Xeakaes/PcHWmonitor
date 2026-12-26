import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # noqa: E402

from adapters.linux_source import LinuxSource  # noqa: E402


def _write_hwmon_tree(root: Path) -> Path:
    hwmon = root / "hwmon0"
    hwmon.mkdir(parents=True)
    (hwmon / "temp1_input").write_text("45000")
    (hwmon / "fan1_input").write_text("1200")
    (hwmon / "name").write_text("coretemp")
    return hwmon


def test_reads_cpu_temp_and_fans_from_hwmon_tree(tmp_path):
    _write_hwmon_tree(tmp_path)
    source = LinuxSource(hwmon_root=tmp_path, nvidia_smi=None)
    message = source.fetch()

    assert message.available is True
    assert message.error is None
    assert message.pc is not None
    assert message.pc.os == "Linux"
    assert message.cpu is not None
    assert message.cpu.tempC == 45.0
    assert message.fans is not None
    assert any(fan.rpm == 1200 for fan in message.fans)
    # Sections the Linux source does not fill stay None (SystemAdapter composite fills them).
    assert message.gpu is None
    assert message.disk is None
    assert message.net is None
    assert message.fps is None


def test_missing_hwmon_and_nvidia_smi_still_available(tmp_path):
    (tmp_path / "hwmon").mkdir()
    source = LinuxSource(hwmon_root=tmp_path / "hwmon", nvidia_smi=None)
    message = source.fetch()

    assert message.available is True
    assert message.error is None
    assert message.pc is not None and message.pc.os == "Linux"
    assert message.cpu is not None
    assert message.cpu.tempC is None
    assert message.fans is None
    assert message.gpu is None
    assert message.disk is None
    assert message.net is None
    assert message.fps is None


def test_nvidia_smi_parses_usage_and_temp(tmp_path, monkeypatch):
    (tmp_path / "hwmon").mkdir()
    script = tmp_path / "nvidia-smi"
    script.write_text("#!/bin/sh\necho '67, 55, 1234, 8192'\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    source = LinuxSource(hwmon_root=tmp_path / "hwmon", nvidia_smi=str(script))
    message = source.fetch()

    assert message.available is True
    assert message.gpu is not None
    assert message.gpu.usagePct == 67.0
    assert message.gpu.tempC == 55.0
    assert message.gpu.vramUsedMb == 1234.0
    assert message.gpu.vramTotalMb == 8192.0


def test_nvidia_smi_failure_degrades_to_none_gpu(tmp_path, monkeypatch):
    (tmp_path / "hwmon").mkdir()

    def boom(*args, **kwargs):
        raise RuntimeError("nvidia-smi is broken")

    monkeypatch.setattr(subprocess, "run", boom)
    source = LinuxSource(hwmon_root=tmp_path / "hwmon", nvidia_smi="nvidia-smi")
    message = source.fetch()

    assert message.available is True
    assert message.gpu is None
