import shutil
import subprocess
from pathlib import Path

import pytest
from machine_stress.counters import counter_delta, watts
from machine_stress.model import Env, Sample
from machine_stress.sampler import WARMUP, Sampler
from machine_stress.sources import rapl
from machine_stress.sources.hwmon import read_hwmon
from machine_stress.sources.nvidia import number, parse_nvidia, read_nvidia, run_nvidia, throttle_names
from machine_stress.sources.power_supply import on_battery, read_power_supply
from machine_stress.sources.rapl import read_rapl

NVIDIA_CSV = "0, NVIDIA GeForce GTX 1070, 45.50, 61, 97, 1683, 4006, 0x0000000000000004\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text)


def blank() -> Sample:
    return Sample(at=0.0, mono=0.0)


def test_number_handles_na() -> None:
    assert number("45.5") == 45.5
    assert number("[N/A]") is None
    assert number("[Not Supported]") is None


def test_parse_nvidia() -> None:
    sample = blank()
    parse_nvidia(NVIDIA_CSV, sample)
    assert sample.values["gpu0.power_w"] == 45.5
    assert sample.values["gpu0.temp_c"] == 61
    assert sample.values["gpu0.util_pct"] == 97
    assert sample.text["gpu0.name"] == "NVIDIA GeForce GTX 1070"
    assert throttle_names(sample.throttle["gpu0"]) == ["sw_power_cap"]


def test_parse_nvidia_unsupported_field_is_unavailable_not_zero() -> None:
    sample = blank()
    parse_nvidia("0, Card, [N/A], 50, 0, 100, 100, 0x0\n", sample)
    assert "gpu0.power_w" not in sample.values
    assert "[N/A]" in sample.unavailable["gpu0.power_w"]


def test_parse_nvidia_empty_output() -> None:
    sample = blank()
    parse_nvidia("", sample)
    assert sample.unavailable["nvidia"] == "nvidia-smi printed no GPU"


def test_counter_delta_plain_wrap_and_reset() -> None:
    assert counter_delta(100, 250, 1000) == 150
    assert counter_delta(900, 50, 1000) == 150  # wrapped once
    assert counter_delta(900, 50, None) is None  # no range: skipped, never guessed
    assert counter_delta(2000, 50, 1000) is None  # previous beyond the range: a reset


def test_watts() -> None:
    assert watts(2_000_000, 2.0) == 1.0
    assert watts(5, 0.0) is None


def test_rapl_permission_denied_is_unavailable_with_hint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path / "intel-rapl:0" / "name", "package-0")

    def denied(path: Path) -> int | None:
        # Raised here, not by file modes, so that a root test run checks the same.
        raise PermissionError(path)

    monkeypatch.setattr(rapl, "read_int", denied)
    sample = blank()
    read_rapl(Env(powercap=tmp_path), sample)
    assert "rapl.package-0.power_w" not in sample.counters
    assert "permission denied" in sample.unavailable["rapl.package-0.power_w"]
    assert "rapl-help" in sample.unavailable["rapl.package-0.power_w"]


def test_rapl_counters_give_watts_across_a_wrap(tmp_path: Path) -> None:
    domain = tmp_path / "intel-rapl:0"
    write(domain / "name", "package-0")
    write(domain / "max_energy_range_uj", "1000000")
    write(domain / "energy_uj", "900000")
    sampler = Sampler(
        Env(
            powercap=tmp_path,
            hwmon=tmp_path / "none",
            power_supply=tmp_path / "none",
            cpufreq=tmp_path / "none",
            nvidia=lambda: None,
        )
    )
    first = sampler.sample()
    assert first.unavailable["rapl.package-0.power_w"] == WARMUP
    write(domain / "energy_uj", "100000")  # wrapped: 200000 uJ used
    second = sampler.sample()
    second_s = second.mono - first.mono
    assert second.energy_j["rapl.package-0.power_w"] == pytest.approx(0.2)
    assert second.values["rapl.package-0.power_w"] == pytest.approx(0.2 / second_s)


def test_hwmon_reads_temps_power_and_skips_unconnected_sensors(tmp_path: Path) -> None:
    chip = tmp_path / "hwmon0"
    write(chip / "name", "k10temp")
    write(chip / "temp1_input", "58250")
    write(chip / "temp1_label", "Tctl")
    chip2 = tmp_path / "hwmon1"
    write(chip2 / "name", "asusec")
    write(chip2 / "temp1_input", "-40000")
    write(chip2 / "temp1_label", "Water_In")
    chip3 = tmp_path / "hwmon2"
    write(chip3 / "name", "amdgpu")
    write(chip3 / "power1_average", "12000000")
    write(chip3 / "power1_input", "99000000")
    write(chip3 / "power1_label", "PPT")
    sample = blank()
    read_hwmon(Env(hwmon=tmp_path), sample)
    assert sample.values["hwmon.k10temp.Tctl_c"] == 58.25
    assert not any("Water_In" in key for key in sample.values)
    assert sample.values["hwmon.amdgpu.PPT_w"] == 12.0


def test_hwmon_lists_a_failing_sensor_and_reads_the_others(tmp_path: Path) -> None:
    chip = tmp_path / "hwmon0"
    write(chip / "name", "k10temp")
    (chip / "temp1_input").mkdir()  # reading a directory raises OSError, also for root
    write(chip / "temp2_input", "41000")
    sample = blank()
    read_hwmon(Env(hwmon=tmp_path), sample)
    assert "hwmon.k10temp.temp1_c" in sample.unavailable
    assert sample.values["hwmon.k10temp.temp2_c"] == 41.0


def test_hwmon_missing_is_unavailable(tmp_path: Path) -> None:
    sample = blank()
    read_hwmon(Env(hwmon=tmp_path / "none"), sample)
    assert "hwmon" in sample.unavailable


def test_power_supply_battery_and_mains(tmp_path: Path) -> None:
    write(tmp_path / "BAT0" / "type", "Battery")
    write(tmp_path / "BAT0" / "capacity", "80")
    write(tmp_path / "BAT0" / "status", "Discharging")
    write(tmp_path / "BAT0" / "power_now", "15000000")
    write(tmp_path / "AC" / "type", "Mains")
    write(tmp_path / "AC" / "online", "0")
    sample = blank()
    read_power_supply(Env(power_supply=tmp_path), sample)
    assert sample.values["battery.capacity_pct"] == 80
    assert sample.values["battery.power_w"] == 15.0
    assert on_battery(sample) is True


def test_no_power_supply_is_unknown_not_false(tmp_path: Path) -> None:
    sample = blank()
    read_power_supply(Env(power_supply=tmp_path / "none"), sample)
    assert on_battery(sample) is None
    assert "power_supply" in sample.unavailable


def test_run_nvidia_returns_none_on_timeout_oserror_and_nonzero_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_which(_name: str) -> str:
        return "/usr/bin/nvidia-smi"

    def raise_timeout(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd=["nvidia-smi"], timeout=10)

    def raise_oserror(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise OSError

    def fail_exit(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=["nvidia-smi"], returncode=1, stdout="", stderr="err")

    monkeypatch.setattr(shutil, "which", fake_which)
    for fake in (raise_timeout, raise_oserror, fail_exit):
        monkeypatch.setattr(subprocess, "run", fake)
        assert run_nvidia() is None
        sample = blank()
        read_nvidia(Env(), sample)
        assert "nvidia" in sample.unavailable
