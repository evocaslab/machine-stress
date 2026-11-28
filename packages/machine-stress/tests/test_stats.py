import pytest
from machine_stress.engines.cpu import parse_kernels
from machine_stress.engines.gpu import Listing
from machine_stress.model import Sample
from machine_stress.stats import Accumulator, cpu_power, cpu_temp, integrate_wh


def test_cpu_temp_prefers_the_package_sensor_over_a_ccd_spike() -> None:
    values = {"hwmon.k10temp.Tctl_c": 80.0, "hwmon.k10temp.Tccd1_c": 95.0, "hwmon.nvme.Composite_c": 99.0}
    assert cpu_temp(values) == 80.0


def test_cpu_temp_falls_back_to_the_hottest_cpu_sensor() -> None:
    assert cpu_temp({"hwmon.coretemp.Core 0_c": 60.0, "hwmon.coretemp.Core 1_c": 64.0}) == 64.0
    assert cpu_temp({"hwmon.nvme.Composite_c": 50.0}) is None


def test_cpu_power_prefers_rapl_and_never_takes_the_igpu() -> None:
    assert cpu_power({"rapl.package-0.power_w": 90.0, "hwmon.amdgpu.PPT_w": 12.0}) == ("rapl.package-0.power_w", 90.0)
    assert cpu_power({"hwmon.amdgpu.PPT_w": 12.0}) is None


def test_accumulator_uses_exact_joules_for_counters_and_a_trapezoid_otherwise() -> None:
    acc = Accumulator()
    first = Sample(at=0.0, mono=0.0)
    first.values.update({"rapl.package-0.power_w": 10.0, "gpu0.power_w": 40.0})
    first.energy_j["rapl.package-0.power_w"] = 3600.0
    second = Sample(at=10.0, mono=10.0)
    second.values.update({"gpu0.power_w": 60.0})
    acc.add(first)
    acc.add(second)
    rows = {row.key: row for row in acc.rows()}
    assert rows["rapl.package-0.power_w"].energy_wh == pytest.approx(1.0)
    assert rows["gpu0.power_w"].energy_wh == pytest.approx(10 * 50 / 3600)
    assert rows["gpu0.power_w"].avg == 50.0


def test_accumulator_counts_a_throttle_episode_once() -> None:
    acc = Accumulator()
    for at, mask in enumerate((0, 4, 4, 0, 4)):
        sample = Sample(at=float(at), mono=float(at))
        sample.throttle["gpu0"] = mask
        acc.add(sample)
    assert acc.events["gpu0:sw_power_cap"] == 2
    assert acc.throttled["gpu0"] == 3


def test_missing_lists_only_sources_that_never_read() -> None:
    acc = Accumulator()
    sample = Sample(at=0.0, mono=0.0)
    sample.values["gpu0.temp_c"] = 50.0
    sample.unavailable.update({"gpu0.temp_c": "x", "rapl.core.power_w": "permission denied"})
    acc.add(sample)
    assert acc.missing() == {"rapl.core.power_w": "permission denied"}


def test_integrate_wh_skips_gaps() -> None:
    points = [(0.0, 100.0), (10.0, 100.0), (500.0, 100.0), (510.0, 100.0)]
    assert integrate_wh(points, max_gap_s=30.0) == pytest.approx(2000 / 3600)


def test_parse_kernels() -> None:
    assert parse_kernels("int,mem") == ("int", "mem")
    with pytest.raises(ValueError, match="kernels are"):
        _ = parse_kernels("int,bogus")


def test_ollama_listing_parses_and_ignores_extra_fields() -> None:
    listing = Listing.model_validate_json('{"models":[{"name":"a:1b","size":5,"digest":"x"},{"name":"b"}]}')
    assert [(m.name, m.size) for m in listing.models] == [("a:1b", 5), ("b", 0)]
