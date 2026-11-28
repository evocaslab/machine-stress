# User stories: machine-stress

Reviewed against the code on 2026-11-28.

One entry per goal a person or agent reaches with machine-stress, the Given/When/Then lines that confirm it, and the
test that proves it. Status: `built` (every line names a test that exists), `partial`, `planned`, `gap`.

## Index

| Id | Goal | Actor | Status |
| --- | --- | --- | --- |
| US-1 | refuse a run that would overheat the machine | machine owner | built |
| US-2 | keep one run at a time | machine owner | built |
| US-3 | read the readings of a run as versioned JSON lines | tool or AI agent | built |
| US-4 | measure CPU power from the energy counter | machine owner | built |

## US-1: refuse a run that would overheat the machine

```yaml
schema: 1
id: US-1
actor: machine owner
goal: refuse a run that would overheat the machine
why: so that a stress test never starts on, or keeps running on, a hot machine
status: built
accept:
  - gwt: Given the CPU at its limit, when a run is asked for with --force, then it is refused.
    test: test_cpu_at_limit_is_a_hard_refusal_even_with_force
  - gwt: Given a sensor that cannot be read, when a run is asked for, then it is refused.
    test: test_unreadable_sensor_is_refused_because_the_limit_could_not_be_enforced
  - gwt: Given a running load, when a temperature reaches its limit, then the run stops.
    test: test_over_limit_while_running
proof:
  cmd: just q-test
```

## US-2: keep one run at a time

```yaml
schema: 1
id: US-2
actor: machine owner
goal: keep one run at a time
why: so that two loads never stack on the same machine
status: built
accept:
  - gwt: Given a run holds the lock, when a second run starts, then it is refused and names the holder.
    test: test_run_refused_when_the_lock_is_held
proof:
  cmd: just q-test
```

## US-3: read the readings of a run as versioned JSON lines

```yaml
schema: 1
id: US-3
actor: tool or AI agent
goal: read the readings of a run as versioned JSON lines
why: so that a reader can trust the shape and tell a missing sensor from a zero
status: built
accept:
  - gwt: Given a sample, when it is written, then it has schema_version and the documented fields.
    test: test_sample_record_schema_on_the_wire
  - gwt: Given a missing source, when it is written, then it is unavailable with a reason, never zero.
    test: test_missing_source_is_unavailable_with_reason_never_zero
  - gwt: Given a line with an unknown field, when it is read, then it is rejected.
    test: test_unknown_field_is_rejected
proof:
  cmd: just q-test
```

## US-4: measure CPU power from the energy counter

```yaml
schema: 1
id: US-4
actor: machine owner
goal: measure CPU power from the energy counter
why: so that the CPU energy is exact joules, not a guess
status: built
accept:
  - gwt: Given the counter is root-only, when it is read, then it is unavailable with the one-time fix named.
    test: test_rapl_permission_denied_is_unavailable_with_hint
  - gwt: Given the counter wraps, when two reads are taken, then the watts are still right.
    test: test_rapl_counters_give_watts_across_a_wrap
proof:
  cmd: just q-test
```

## Retired

None.
