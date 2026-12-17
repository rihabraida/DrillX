# DrillX 2.0 implementation report

## Scope and provenance
Original archives preserved. Modular foundation from DrillX_Final; teammate's RF feature set, explicit faults, controls and simulation adapted. Approved specification included separately. Version 2.0.0 is a prototype, not a certified release.

## Seven stages
1. Baseline: 38 tests passed; portable Casablanca timezone assertion.
2. Backend: canonical POST ingestion, server-controlled replay, pause/resume/reset, isolated session repositories, SQLite payload history and WebSocket.
3. Benchmark: four held-out boreholes, 635 synthetic records. RF macro F1 selects teammate configuration; nested group calibration selects contextual detector. No geological labels or historical computed hardness used as inputs. Final models fitted on all rows. Selection scores are not independent post-selection estimates.
4. Rules: configurable fluid loss, blockage, stuck tool, deviation, missing sensors; existing limits, anomaly, hardness change retained. Independent counters and advisory escalation; fault recommendations.
5. Endpoint: contiguous identified phosphate-to-limestone transition, two target intervals, boundary and confirmation depth, deduplicated event.
6. Dashboard: combined controls, all sensors, five graphs plus selectable graph and UCS, depth-scaled profile, separate statuses and history. HTML/CSS/JS separated.
7. Tests: 40 passing in container, including endpoint and API replay/fault/duplicate checks. JavaScript syntax checked. Browser smoke attempted but Chromium navigation blocked by administrator; no browser end-to-end pass claimed.

## Benchmark results
- RF ours: accuracy 0.9024, macro F1 0.7907
- RF teammate: accuracy 0.9071, macro F1 0.7946
- Anomaly teammate: {'reference': 0.029921259842519685, 'vibration': 0.06456692913385827, 'injection_pressure': 0.07244094488188976, 'fluid_return': 0.06141732283464567, 'torque': 0.05511811023622047}
- Anomaly global: {'reference': 0.029921259842519685, 'vibration': 0.05826771653543307, 'injection_pressure': 0.07559055118110236, 'fluid_return': 0.05826771653543307, 'torque': 0.05511811023622047}
- Anomaly context: {'reference': 0.029921259842519685, 'vibration': 0.27244094488188975, 'injection_pressure': 0.22362204724409449, 'fluid_return': 0.12125984251968504, 'torque': 0.8283464566929134}

## Defaults and deviations from specification
- Blockage threshold 47.9 bar is a demonstration approximation, not an independently learned fold-specific limit. Generic configured limits retained but empty by default; teammate's complete learned range rules not ported.
- Benchmark compares recalibrated anomaly configurations; original teammate 0.5% training quantile not separately evaluated. Hybrid coverage/latency for the newly selected RF not benchmarked separately. Existing full-data geological signature configuration retained for deployment only.
- SQLite stores JSON readings with embedded lifecycle/geological events rather than normalized incident/session tables. No durable counter restoration or idempotency across server restart. No database migration beyond existing readings table. No automatic stopping or latched critical state.
- Canonical ingestion only; abbreviated teammate payload adapter not implemented. Non-numeric invalid payloads rejected with 422 rather than persisted. No authentication, real machine protocol or concurrent production workers.
- Scheduled fault injection supported via API `at` (zero-based cursor), duration and immediate injection in dashboard. No scheduled-index UI. Replay speed selected at start. Historical session browsing and per-borehole incident totals not fully implemented; dashboard shows current session and source borehole summary. Browser recovery is basic and unverified. Profile shows unknown intervals in gray, gaps as blank; no dedicated boundary marker yet.
- Synthetic data and synthetic fault sensitivity are not field accuracy. Thresholds, UCS coefficient, machine geometry and geological objectives need expert validation. No production safety certification.

## Full API replay
635/635 rows completed in 72.89 seconds (including replay overhead), zero quality flags. No default geological endpoint event occurred on the unmodified workbook with the selected hybrid classifier and strict confirmation policy. The endpoint was verified with controlled identified predictions in the automated test; do not promise a natural endpoint notification in this dataset. The replay report is `docs/merge_replay.json`.
