# DrillX — Development Roadmap

## 1. Project objective

Build an extensible real-time drilling monitoring platform that provides remote visualization, ML-based anomaly detection, estimated rock hardness, abrupt hardness transition alerts, lithology prediction and condition-based maintenance recommendations.

## 2. Approval workflow

User explicitly approved all remaining phases 6–12. Implementation delivered; full integration verification remains incomplete. See final implementation report.

## 3. Available production data

| Column | Unit |
|---|---|
| Sondage | Borehole identifier |
| De | m |
| À | m |
| Vitesse d'avancement | m/h |
| Rotation | tr/min |
| Poussée sur l'outil | kN |
| Couple | N·m |
| Pression de rotation | bar |
| Débit d'injection | L/min |
| Pression d'injection | bar |
| Retour de fluide | % |
| Vibrations | g RMS |
| Carburant | L/h |
| Inclinaison | ° |
| Azimut | ° |
| Horodatage | Timestamp |

Only these 12 operational parameters, two depth fields, identifier and timestamp are confirmed production inputs. Blank or unavailable columns must not become required inputs. Historical geological labels, estimated UCS and signature intervals may be used for training or reference if verified in the workbook, but unavailable columns must not leak into production features.

## 4. Architectural principles

- Open/Closed Principle: generic measurement schema, configurable parameter registry, interchangeable analytical strategies, alert rules, maintenance strategies and data-source adapters.
- Dependency inversion: analytical core depends on interfaces, not transport or UI implementations.
- Single responsibility: ingestion, features, inference, alerting, storage and visualization remain separate.
- New sensors can be registered without rewriting the core; using them in trained models may require retraining.
- Separate measured, derived, estimated and unavailable values. Track timestamps, freshness and uncertainty.
- Geological context must never suppress an independently validated critical safety alert.

Proposed stack, subject to approval: Python, Pandas, scikit-learn, FastAPI, WebSocket, React/TypeScript, Plotly, SQLite or PostgreSQL, JSON configuration. Start with a modular monolith.

## 5. Implementation phases

### Phase 1 — Data audit and requirements
- [x] Obtain and inspect the actual workbook and signature sheet; verify column names, units, missing values, duplicates, borehole counts, depth continuity and timestamps.
- [x] Verify historical targets, signature ranges, simulated versus observed data, and availability of failure labels and bit diameter.
- [ ] Agree on input schema, output requirements and evaluation criteria.

**Deliverable:** data dictionary, audit report and approved requirements. **Gate:** user approval before Phase 2.

### Phase 2 — Extensible architecture and project foundation
- [ ] Propose directory structure, domain objects, interfaces and dependency injection.
- [ ] Define generic measurement and parameter registry, data-source and processor contracts, analytical result and alert schemas.
- [ ] Establish configuration, dependencies and unit-test structure.

**Deliverable:** tested architectural skeleton. **Gate:** user approval before Phase 3.

### Phase 3 — Data ingestion and real-time replay
- [ ] Implement Excel/CSV replay adapter exposing only production columns.
- [ ] Validate units, timestamps, missing values and ordering per borehole.
- [ ] Support replay pacing, connection state and data freshness; distinguish replay and original timestamps.

**Deliverable:** validated measurement stream with replay tests. **Gate:** user approval before Phase 4.

### Phase 4 — Feature engineering and hardness estimation
- [x] Implement reusable feature transformations: penetration per revolution, rotary power, fuel per meter, pressure/flow ratio, fluid loss and causal rolling statistics.
- [x] Calculate mechanical specific energy (MSE) using confirmed workbook HQ annular cutting area (96 mm outer, 63.5 mm inner; verify production geometry): MSE = F/A + 2πNT/(Av), using SI units.
- [x] Assess UCS calibration or use a clearly labeled relative resistance indicator if calibration is unavailable.
- [x] Handle non-drilling states, invalid denominators and missing inputs.

**Deliverable:** tested feature pipeline and hardness estimator. **Gate:** user approval before Phase 5.

### Phase 5 — Lithology inference
- [ ] Convert verified signature intervals into configuration.
- [ ] Implement interval compatibility scoring, including ambiguous and unknown outputs.
- [ ] Train a Random Forest classifier if suitable historical lithology labels exist.
- [ ] Split by borehole; derive reference statistics from training data only when evaluating held-out boreholes.
- [ ] Evaluate with macro-F1, per-class metrics and confusion matrix; avoid presenting compatibility scores as probabilities.

**Deliverable:** evaluated lithology inference strategies. **Gate:** user approval before Phase 6.

### Phase 6 — ML anomaly detection
- [ ] Establish normal-behavior reference data and operating context.
- [ ] Train Isolation Forest as a baseline; consider contextual residuals and alternative models.
- [ ] Avoid treating rare but normal lithologies as faults. Avoid circular reasoning from predicted lithology.
- [ ] Evaluate on unseen boreholes and separately labeled synthetic fault scenarios if real failure labels are unavailable.

**Deliverable:** anomaly model, feature contract, threshold rationale and evaluation report. **Gate:** user approval before Phase 7.

### Phase 7 — Abrupt hardness change detection
- [ ] Implement causal rolling median or alternative online change detector using depth-based windows.
- [ ] Configure relative and absolute change thresholds, persistence and alert deduplication.
- [ ] Evaluate transition detection against available geological boundaries and document false positives and delay.

**Deliverable:** hardness transition events with depth and magnitude. **Gate:** user approval before Phase 8.

### Phase 8 — Alert and decision engine
- [ ] Combine analytical outputs into geological, anomaly, safety, maintenance and data-quality alerts.
- [ ] Implement configurable rules, severity, explanations and event lifecycle.
- [ ] Preserve independent manufacturer-approved safety limits; do not invent operational safety thresholds.

**Deliverable:** tested extensible alert engine. **Gate:** user approval before Phase 9.

### Phase 9 — Maintenance recommendations
- [ ] Implement condition-based maintenance strategy and persistent anomaly tracking.
- [ ] Provide possible causes and inspection recommendations with supporting evidence.
- [ ] Define extension points for preventive, corrective and predictive strategies.
- [ ] Do not claim remaining useful life prediction without suitable failure and maintenance history.

**Deliverable:** explainable maintenance recommendations. **Gate:** user approval before Phase 10.

### Phase 10 — Backend API, storage and WebSocket
- [ ] Expose machine/borehole state, measurements, predictions, alerts and history.
- [ ] Implement live event delivery, persistence, reconnection and stale-state handling.
- [ ] Define authentication and authorization requirements for remote monitoring.

**Deliverable:** tested backend integration. **Gate:** user approval before Phase 11.

### Phase 11 — Real-time dashboard
- [ ] Display configurable sensor cards, time-series charts and a depth-aligned geological log.
- [ ] Display estimated hardness, lithology ambiguity, anomaly scores, alert history and maintenance recommendations.
- [ ] Clearly distinguish live, replayed, stale and estimated data.

**Deliverable:** working remote-monitoring dashboard. **Gate:** user approval before Phase 12.

### Phase 12 — Integration, OCP verification and demonstration
- [ ] Test normal drilling, hard-layer transition, simulated machine anomaly and connection loss.
- [ ] Demonstrate adding a sensor and a maintenance strategy without modifying the analytical core.
- [ ] Measure processing latency and document model performance, limitations and deployment instructions.
- [ ] Prepare the hackathon demonstration and presentation narrative.

**Deliverable:** end-to-end proof of concept and final report.

## 6. Known constraints and open decisions

- Workbook verified: 635 simulated records, four boreholes, nine lithologies, five sheets. See DrillX_PHASE_01_AUDIT.md.
- Workbook HQ geometry and 0.02 UCS factor verified; production geometry, live connection, laboratory calibration, failure labels, maintenance history and manufacturer safety limits remain unconfirmed.
- MSE is a drilling resistance/efficiency indicator, not a direct rock hardness measurement.
- Mechanically similar lithologies may not be distinguishable with the available sensors.
- Synthetic fault testing does not establish real-world fault detection accuracy.
- The proposed stack, algorithms, phase ordering and project name are provisional design choices.
- The platform is decision support, not a replacement for certified machine safety systems.

## 7. Current status

**Phase 1 audit complete; requirements acceptance and Phase 2 approval pending.**

Audit calculations performed; no application implementation or model training started.

## Progress update
Phase 2 foundation implemented; 12 tests passed on Python 3.13.5. Phase 3 awaits approval. See docs/DrillX_PHASE_02_IMPLEMENTATION.md.

## Phase 3 progress update (supersedes earlier status)
Phase 3 approved and implemented. 17 tests passed; 635 actual workbook rows replayed. See docs/DrillX_PHASE_03_IMPLEMENTATION.md. Phase 4 awaits approval.

## Phase 4 progress update
Phase 4 implemented; 26 tests passed; 635 workbook estimates verified, 634 class matches. See docs/DrillX_PHASE_04_IMPLEMENTATION.md. Phase 5 awaits approval.

## Phase 5 progress update
Phase 5 implemented; 33 tests passed, 635 replayed, RF held-out accuracy 90.24%. See docs/DrillX_PHASE_05_IMPLEMENTATION.md. Phase 6 awaits approval.

## Final status
Phases 6–11 implemented as local prototype; Phase 12 partial verification (38 tests passed, full replay and browser verification outstanding).
