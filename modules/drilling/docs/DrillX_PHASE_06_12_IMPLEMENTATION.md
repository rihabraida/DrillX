# DrillX — Phases 6–12 implementation report

User approved all remaining phases together. Version 1.0.0 is a local replay prototype.

## Phase 6 — anomaly screening
Global Isolation Forest and peer-conditioned Isolation Forest. Each sensor is predicted by a random forest regressor using the other nine sensors, then residuals are scaled and scored. This captures operating/geological correlations indirectly; lithology status is reported but not used as a model input. This differs from explicit lithology-conditioned residuals and avoids circular reliance on the predicted class. Models trained on simulated reference data, not confirmed healthy data. Four held-out boreholes; synthetic faults multiply one sensor at a time. Weighted flag rates (%):

| Scenario | Global | Peer-conditioned |
|---|---:|---:|
| Reference | 3.94 | 23.31 |
| Vibration ×3 | 7.72 | 72.28 |
| Injection pressure ×2 | 8.82 | 82.83 |
| Fluid return ×0.35 | 7.09 | 53.23 |
| Torque ×2 | 6.93 | 99.53 |

High reference flag rate is a major limitation; thresholds need independent calibration. Peer regressors and residual forest are fit on the same training fold; residual overfit can contribute. No real failure accuracy is established. The three largest residuals are indicators, not causal explanations.

## Phase 7 — hardness transitions
Causal median of previous completed intervals within 2.5 m, minimum three samples, both 60% relative and 15 MPa absolute change. No persistence filter or gap reset; not independently validated against boundaries.

## Phase 8 — alerts
Independent configured limit rule, anomaly warning, geological transition information. No manufacturer limits supplied: default limits empty. API records opened/cleared changes per borehole, not operator acknowledgment. No automatic control or safety guarantee.

## Phase 9 — maintenance
Configurable sensor-specific inspection recommendations via MaintenanceEngine strategies. No RUL, failure diagnosis or automatic work orders.

## Phase 10 — API
FastAPI, SQLite JSON history, bounded WebSocket queues, replay status and parameter registry. Localhost only; no authentication, TLS, durable event delivery, or physical machine adapter. SQLite history persists but analytical history is in memory; use a new database for a fresh replay. Reconnect recovery limited to latest 1000 rows. Single process only.

## Phase 11 — dashboard
Dependency-free HTML/CSS/JS with live parameter cards, selectable sensor trend, UCS trend, geological candidates, alerts and recommendations. Chosen instead of React to simplify local deployment. Browser visual testing not performed. Depth chart uses equally spaced samples; appropriate for supplied 0.5 m intervals. Staleness heuristic is five seconds. No user acknowledgment controls.

## Phase 12 — verification
38 automated tests passed (33 prior + 5 new). Tests cover independent limits, strategy extension, simultaneous analytical alerts, SQLite persistence, API routes and WebSocket status. Full replay attempt timed out in execution environment; partial output is not a complete integration pass. No physical machine or browser end-to-end test. Model inference performance needs profiling before production. OCP extension via configuration, existing ports and processor composition; new ML features require retraining.

## Run
From project root: `python -m pip install -e ".[test]"`, then `python -m pytest -q`. Start `python -m drillx.presentation.api data/drilling.xlsx --timezone Africa/Casablanca --delay 1` and open http://127.0.0.1:8000. Original simulated workbook included. Train anomaly model with `python scripts/train_anomaly.py data/drilling.xlsx --timezone Africa/Casablanca`. Load only trusted joblib files.

Partial replay captured 543 measurements before timeout.
