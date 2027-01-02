import json
from pathlib import Path

import pytest
from machine_stress import store
from machine_stress.model import Sample
from machine_stress.schema import RunRecord, SampleRecord, SourceOk, SourceUnavailable
from machine_stress.stats import Accumulator
from pydantic import BaseModel, TypeAdapter

TOP_KEYS = {"schema_version", "machine", "at", "run_id", "sources", "text", "throttle", "on_battery"}


def reading(at: float = 1_700_000_000.0) -> Sample:
    sample = Sample(at=at, mono=at)
    sample.values["gpu0.power_w"] = 45.5
    sample.values["gpu0.temp_c"] = 61.0
    sample.energy_j["gpu0.power_w"] = 4.55
    sample.unavailable["rapl.package-0.power_w"] = "permission denied: /sys/x"
    sample.throttle["gpu0"] = 0x04
    return sample


class Wire(BaseModel):
    """Just the `sources` part of a line, as plain JSON."""

    sources: dict[str, dict[str, object]]


def wire_of(model: BaseModel) -> dict[str, object]:
    """Return the record as a plain JSON object, the way another tool reads the line."""
    return TypeAdapter(dict[str, object]).validate_json(model.model_dump_json())


def sources_of(model: BaseModel) -> dict[str, dict[str, object]]:
    """Return the record's `sources` object as plain JSON."""
    return Wire.model_validate_json(model.model_dump_json()).sources


def test_sample_record_schema_on_the_wire() -> None:
    record = store.sample_record(reading(), machine="box", run_id=None)
    wire = wire_of(record)
    sources = sources_of(record)
    assert set(wire) == TOP_KEYS
    assert wire["schema_version"] == 1
    assert wire["machine"] == "box"
    assert wire["at"] == "2023-11-14T22:13:20.000Z"
    assert wire["run_id"] is None
    assert sources["gpu0.power_w"] == {"status": "ok", "value": 45.5, "unit": "W", "energy_j": 4.55}
    assert sources["gpu0.temp_c"]["energy_j"] is None
    assert wire["throttle"] == {"gpu0": ["sw_power_cap"]}


def test_missing_source_is_unavailable_with_reason_never_zero() -> None:
    sources = sources_of(store.sample_record(reading(), machine="box", run_id=None))
    assert sources["rapl.package-0.power_w"] == {
        "status": "unavailable",
        "reason": "permission denied: /sys/x",
    }
    assert "value" not in sources["rapl.package-0.power_w"]


def test_append_writes_one_object_per_line_and_roundtrips(tmp_path: Path) -> None:
    path = tmp_path / "state" / "samples.jsonl"
    records = [store.sample_record(reading(1_700_000_000.0 + i), machine="box", run_id="r1") for i in range(3)]
    assert store.append(path, records) == 3
    lines = path.read_text().splitlines()
    assert len(lines) == 3
    assert all(isinstance(json.loads(line), dict) for line in lines)
    back = store.read_samples(path)
    assert back == records
    assert isinstance(back[0].sources["gpu0.power_w"], SourceOk)
    assert isinstance(back[0].sources["rapl.package-0.power_w"], SourceUnavailable)


def test_read_samples_skips_garbage_and_filters_by_time(tmp_path: Path) -> None:
    path = tmp_path / "samples.jsonl"
    _ = store.append(path, [store.sample_record(reading(1_700_000_000.0), machine="box", run_id=None)])
    with path.open("a") as handle:
        _ = handle.write("not json\n")
    _ = store.append(path, [store.sample_record(reading(1_700_001_000.0), machine="box", run_id=None)])
    assert len(store.read_samples(path)) == 2
    assert len(store.read_samples(path, since=1_700_000_500.0)) == 1


def test_prune_drops_old_samples(tmp_path: Path) -> None:
    path = tmp_path / "samples.jsonl"
    old = store.sample_record(reading(1_700_000_000.0), machine="box", run_id=None)
    new = store.sample_record(reading(1_700_100_000.0), machine="box", run_id=None)
    _ = store.append(path, [old, new])
    assert store.prune(path, older_than=1_700_050_000.0) == 1
    assert store.read_samples(path) == [new]


def test_prune_keeps_a_line_it_cannot_parse(tmp_path: Path) -> None:
    path = tmp_path / "samples.jsonl"
    _ = store.append(path, [store.sample_record(reading(1_700_000_000.0), machine="box", run_id=None)])
    with path.open("a") as handle:
        _ = handle.write("not json\n")
    assert store.prune(path, older_than=1_700_050_000.0) == 1
    assert path.read_text() == "not json\n"


def test_run_record_roundtrip() -> None:
    busy = Accumulator()
    busy.add(reading())
    record = RunRecord(
        machine="box",
        run_id="abc",
        started=store.iso_utc(1_700_000_000.0),
        seconds=10.0,
        mode="cpu",
        threads=4,
        backend="python",
        stopped_by="completed",
        exit_code=0,
        cpu_limit_c=90.0,
        gpu_limit_c=85.0,
        summary=store.summary_rows(busy.rows()),
        throttle_events=dict(busy.events),
        unavailable={},
    )
    wire = wire_of(record)
    assert wire["throttle_events"] == {"gpu0:sw_power_cap": 1}
    assert RunRecord.model_validate_json(record.model_dump_json()) == record


def test_unknown_field_is_rejected() -> None:
    wire = wire_of(store.sample_record(reading(), machine="box", run_id=None))
    wire["extra"] = 1
    with pytest.raises(ValueError, match="extra"):
        _ = SampleRecord.model_validate(wire)


def test_default_state_dir_follows_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", "/x/state")
    assert store.default_state_dir() == Path("/x/state/machine-stress")
