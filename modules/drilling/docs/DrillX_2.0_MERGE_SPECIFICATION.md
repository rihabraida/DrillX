# DrillX 2.0 — Final merge specification

Status: feature selection approved; implementation pending. Version 2.0 is a proposed release name. Sources: DrillX_Final.zip, DrillX-part3.zip, updated api.py and dashboard.html, and the 22 selected decisions. No implementation or benchmark has been performed for this specification.

## 1. Scope and decisions

Use the modular DrillX backend as the foundation. Preserve both contributions through adapters and independent strategies, not by replacing the API wholesale.

| Area | Approved decision |
|---|---|
| Random Forest | Benchmark both |
| Geological signatures | Keep |
| Physical hardness and UCS | Keep |
| Ambiguous lithology | Keep |
| Isolation Forest | Benchmark and recalibrate |
| Abrupt hardness | Keep |
| Explicit fault rules | Combine and configure |
| Persistence | Separate fault counters |
| Status banner | Separate machine and geological statuses |
| Geological endpoint | Implement |
| Maintenance | Keep |
| Architecture | Existing modular architecture |
| Replay | Backend controlled |
| External measurements | Integrate |
| Persistence and transport | SQLite and WebSocket |
| Dashboard | Combined layout |
| Borehole and replay controls | Integrate |
| Fault injection | Integrate with improvements |
| Sensor graphs | Both selectable and simultaneous |
| Vertical geological profile | Improve |
| Hardness graph and log | Keep |
| Alert history and borehole summary | Database backed |

## 2. Architecture

Excel replay, external telemetry and simulated fault adapters feed one validated ProcessMeasurement use case. Feature engineering precedes hardness, lithology, anomaly and change strategies. Independent fault rules, persistence, geological endpoint rules and maintenance strategies produce decisions. A shared service persists results and events before broadcasting them. FastAPI and SQLite remain infrastructure/presentation concerns; domain code does not depend on them. Register strategies at the composition root. Preserve existing interfaces and extend result types additively where practical.

## 3. Data contract

Canonical measurement: measurement_id, machine_id, borehole_id, depth_from, depth_to, timezone-aware timestamp, parameters, session/source metadata. Canonical parameter IDs: penetration_rate, rotation, thrust, torque, rotation_pressure, injection_flow, injection_pressure, fluid_return, vibration, fuel_consumption, inclination, azimuth. Map teammate aliases rop, rpm, flow, pressure, return_pct, fuel, hole, depth at an adapter boundary; never fabricate missing timestamp, depth_to, rotation_pressure or azimuth. Legacy records lacking required metadata need explicit enrichment or rejection. Use UTC storage; require explicit source timezone for naive Excel dates. Validate units, finite numbers, required fields and depth ordering. Invalid records produce persisted quality events and unavailable affected results; no silent imputation. Duplicate identical IDs are idempotent; conflicting duplicates rejected. Separate simulation and external telemetry sessions. Serialize processing per stream, reject or explicitly handle out-of-order input; no counter advancement on duplicates.

## 4. ML benchmark

Use original 635-row simulated workbook after verifying both copies match. Four leave-one-borehole-out folds, same held-out rows for both RF pipelines (original 200-tree/18-feature and teammate 300-tree/9-feature). Fit preprocessing, signatures, learned ranges and thresholds using training folds only. No gamma, historical UCS/MSE, rule labels, depth, ID or timestamps as predictors. Compute MSE/UCS from operational inputs. Compare accuracy, macro F1, per-class recall, confusion matrices, latency, hybrid coverage, conditional accuracy and candidate recall. Keep ambiguity safeguards; select by macro F1 and critical class recall with latency and coverage tradeoffs, not tree count. Fit final model only after selection. If tuning, use inner grouped validation or explicitly label exploratory results; four boreholes limit confidence. Keep deployment signature method consistent with evaluated method, workbook ranges separately documented. No probability calibration claims without evidence.

Compare teammate global Isolation Forest, existing global and peer-conditioned detectors on identical folds and fault scenarios. Fit thresholds on training-only data; use nested grouped calibration where feasible. Report reference flag rate, synthetic detection by scenario/severity, incident-level delay and false alerts per 100 readings. Target <=5% reference flag rate as an engineering goal, not a safety guarantee; report if unmet. No real fault labels. Do not choose a model solely by synthetic recall. Persist feature schema, model version, training config and metrics; load only trusted artifacts.

## 5. Rules and decisions

Separate rule strategies: fluid loss (return <40%), blockage (training-derived upper pressure limit), stuck tool (advance <1 m/h and torque >350 Nm), deviation (absolute difference from configured target >3 degrees), sensor validity and empirical range checks. All numerical values are demo defaults from teammate code, not manufacturer limits. Learned ranges are unusual-behavior indicators, not safety boundaries. Validate inclination even if not in ML features. Run applicable independent rules even if other sensors invalid. Maintenance recommendations describe possible causes and inspection, not confirmed diagnosis.

Track consecutive occurrences by session, machine, borehole and rule ID. Default escalation after three contiguous valid abnormal readings for the same rule; reset on valid normal reading, break continuity on gaps/invalid evidence, never count duplicates. Independently configured critical rules bypass persistence only when validated; demo severity remains advisory. Persist opened/escalated/cleared incidents, count incidents not readings. Machine state NORMAL/WARNING/CRITICAL/DATA_UNAVAILABLE; separate data quality and connection status, preserve active critical alerts when data unavailable. No automatic machine control. Simulation may pause on configured critical advisory, never issue hardware stop.

## 6. Geological endpoint

Configurable source and target classes, default Phosphate meuble -> Calcaire, two consecutive contiguous identified target intervals after an identified source interval in same stream. Ambiguous/unknown or invalid evidence breaks confirmation; no transition across gaps or boreholes. Emit one event per confirmed transition, recording boundary depth_from of first target interval, confirmation depth_to, candidates, scores and rule ID. At 0.5 m sampling, two intervals cover 1 m. Separate geological status MONITORING/PENDING/TARGET_REACHED/UNCERTAIN. Message: « Couche calcaire atteinte après le phosphate meuble. Limite potentielle de la couche cible détectée. Vérifier la nécessité de poursuivre le forage. » Not a universal stopping criterion; operator/geologist decides. Reset state per new session; rearm only after a new confirmed source sequence.

## 7. Replay and API

Server owns replay cursor, speed and fault state. Start, pause, resume, reset (new session, preserve history), select borehole; lifecycle READY/RUNNING/PAUSED/COMPLETED/ERROR. Serialize commands and prevent duplicate replay tasks. Fault injection simulation only, immediate or scheduled, finite duration or explicit clear, original row immutable. Five scenarios: fluid return 10%, injection pressure 60 bar, stuck advance 0.3 and torque 420, vibration null, inclination -83 degrees. Record original/injected values and scenario ID. Never inject into external telemetry.

| Method | Route | Purpose |
|---|---|---|
| GET | / | Dashboard |
| GET | /api/status | Session and connection state |
| GET | /api/parameters | Registry |
| GET | /api/boreholes | Borehole metadata |
| GET | /api/history | Filtered paginated results |
| GET | /api/alerts | Filtered incident history |
| POST | /api/measurements | Canonical external measurement |
| POST | /api/replay/start | Borehole and speed |
| POST | /api/replay/pause | Pause |
| POST | /api/replay/resume | Resume |
| POST | /api/replay/reset | New session |
| POST | /api/simulation/fault | Set or clear simulated fault |
| WS | /ws | Sequenced measurements, status, alerts |

Use typed request schemas, 422 invalid input, 409 conflicting IDs/state, explicit session identifiers. WebSocket reconnect backfills missed sequence numbers via history. Persist before broadcast. Local demo binds localhost; authentication/TLS and production security remain out of scope.

## 8. Storage

Extend SQLite with sessions, measurement/results, incidents and incident events, geological endpoint events and simulation metadata. Use transaction boundaries for measurement and associated events, unique session/measurement key, indexes on session/borehole/depth and sequence. Preserve existing history through versioned migration or documented backup/import; reset never deletes history. Keep raw and derived values distinguishable. Persist model/config version. No claim of industrial durability or multi-worker support until tested.

## 9. Dashboard

Combined dark layout: top borehole, replay speed, start/pause/resume/reset and simulation controls; separate machine, geological and connection/quality indicators; all registered sensor cards; five simultaneous graphs plus selectable graph; UCS by depth; lithology candidates and score labels; depth-scaled vertical geological log including gaps, unknown and ambiguous intervals; endpoint marker; anomaly explanations; maintenance panel; persistent alert history and borehole summary. Graphs use actual depth/time, retain missing samples as gaps, no stale value masquerading as current. Count unique incidents. Responsive layout; use safe text rendering. Browser is observer/controller, not measurement producer. English interface with French geological labels and endpoint message initially.

## 10. Implementation sequence and acceptance

1. Baseline: extract both archives into separate directories, record versions, reproduce tests, correct timezone test using explicit fixed-offset fixture plus separate Casablanca conversion test; investigate tzdata mismatch rather than hide it.
2. Shared ingestion and state: canonical adapter, session isolation, typed endpoints, persistence and replay lifecycle.
3. Benchmark: common grouped RF and anomaly evaluation, select and document models; retain prior artifacts for rollback.
4. Decision engine: independent rules, persistence, endpoint and maintenance integration.
5. Dashboard: controls, simulation, status panels, plots, depth log and history.
6. Verification: full 635-row replay, regression tests, external ingestion, duplicate/out-of-order/missing data, isolated counters, fault injection and recovery, endpoint positive/negative cases, restart and reconnect, browser smoke test, latency profiling. Report actual test counts and failures, not estimates. No automatic stop commands.
7. Deliver cumulative ZIP, README, updated roadmap, benchmark JSON/CSV, test report and Markdown implementation report; preserve originals.

Acceptance: all 22 decisions implemented or explicitly documented as blocked; existing tests pass or justified corrections; full replay completes; model benchmark reproducible; no leakage; fault and geological statuses independent; no missing depth silently removed; replay controls deterministic; simulation isolated; persisted history survives refresh; endpoint event deduplicated; no unverified safety claims. Performance goal: sustain configured replay cadence on measured demo hardware, report p50/p95 processing latency and any backlog.

## 11. Open assumptions and limitations

Two-interval geological confirmation, three-reading fault escalation, 5% reference flag target, endpoint source/target defaults, local single-process deployment and bilingual labels are proposed engineering defaults, not explicit user-selected values. Manufacturer limits, field validation, mission-specific stopping criteria and real telemetry protocol are unavailable. Existing contextual detector has high reference flag rate; model winner remains undecided. Existing final integration and browser tests were incomplete. No production certification, automatic drilling control, failure-time prediction or guaranteed cost savings. Implementation must report blockers rather than silently omit features.
