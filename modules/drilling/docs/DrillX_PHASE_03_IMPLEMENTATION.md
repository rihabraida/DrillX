# Phase 3 — Data ingestion and real-time streaming

Approved and implemented. Phase 4 requires separate approval.

## Implementation
- `infrastructure/ingestion/excel.py`: implements the existing asynchronous DataSource port. Reads the actual `Mesures (simulées)` sheet, maps four metadata fields and registered sensor aliases, excludes historical-only columns, validates required values and detects duplicate or out-of-order intervals per borehole.
- `application/streaming.py`: source-independent ProcessStream use case, calls existing ProcessMeasurement, returns context, reception time and subscriber errors.
- `presentation/replay.py`: JSON Lines terminal demonstration, with configurable delay, borehole, machine, timezone and limit.
- `config/parameters.json`: added straight-apostrophe thrust alias; no domain model changes.
- `pyproject.toml`: added openpyxl and tzdata dependencies, version 0.3.0.

## Run
From project root, with Python 3.12+:

```bash
python -m pip install -e ".[test]"
python -m pytest -q
python -m drillx.presentation.replay "path/to/workbook.xlsx" --timezone Africa/Casablanca --borehole SD-P8-001 --delay 1 --limit 5
```

The original workbook is not bundled; use your existing copy. The timezone must be supplied explicitly because Excel timestamps are naive. Africa/Casablanca was assumed for the verification run, not confirmed by the source. Original timestamps are normalized to UTC; received_at is separate replay reception time. Machine ID defaults to configured DEMO. IDs are deterministic per machine, borehole, interval and timestamp.

## Verification
Python 3.13.5: 17 tests passed (12 existing + 5 new). Actual workbook replay: 635 records, all with 12 sensor parameters, no quality flags or subscriber errors. Counts: 155, 162, 157, 161 across the four boreholes. Tests cover mapping, target exclusion, selection, timezone, stable IDs, repository integration, malformed rows and duplicate intervals.

## Decisions and limitations
Replay uses a fixed configurable delay, not original time gaps. The small workbook is preloaded off the event loop before replay; this is not a scalable live acquisition implementation. Default malformed-row behavior is fail-fast; an optional callback allows skipping and reporting bad rows. Missing/ambiguous required headers fail immediately. Depth gaps are allowed; physical plausibility and freshness checks are not yet implemented. Source order is preserved, not globally sorted; overlapping or non-increasing intervals within a borehole are rejected. No MQTT/OPC UA connection, WebSocket, ML, dashboard, durable persistence or safety thresholds implemented. In-memory processing is synchronous and intended for demo workloads. Replaying a measurement in a new run can emit events again. Python 3.12 and Windows not independently tested. New parameters can be registered by configuration; models will still require compatible features and retraining.

## Next phase (not started)
Feature engineering and physical hardness estimation: SI conversions, annular cutting area, MSE and calibrated UCS estimate, hardness classes, operating-state guards, tests against workbook historical targets. Await explicit approval.
