# DrillX — Phase 2 architecture proposal

**Status: Approved architecture proposal. See implementation report for delivered scope.**

## 1. Decisions

Proposed Python 3.12 modular monolith, hexagonal architecture, SOLID, typed Protocol ports, constructor dependency injection, JSON configuration, pytest. FastAPI, scikit-learn, WebSocket and persistence are later adapters. Avoid distributed infrastructure for MVP.

## 2. Boundaries and dependency rules

- Domain: immutable measurements, parameter definitions, machine configuration, typed analytical results, alerts, maintenance recommendations. Standard library only.
- Application: use cases, processing context, pipeline, ports and event contracts. Depends on domain.
- Infrastructure: Excel/MQTT adapters, ML strategies, persistence, event delivery. Implements inward-facing ports.
- Presentation: API and dashboard adapters. Calls application use cases.
- Bootstrap: composition root selects implementations and validates configuration. Only this outer layer knows concrete implementations.

Runtime flow: source adapter → validation → independent safety checks → operating-state check → features → hardness → lithology → contextual anomaly detection → change detection → alerts → maintenance → processed event → persistence and dashboard. Safety checks must not be suppressed by geological predictions or ML failure.

## 3. Patterns

| Pattern | Purpose | Extension example |
|---|---|---|
| Strategy | Interchangeable algorithms | Isolation Forest → Autoencoder |
| Adapter | Normalize external formats | Excel → MQTT |
| Observer | Independent event consumers | Add notification subscriber |
| Pipeline | Ordered dependent processing | Add feature processor |
| Repository | Isolate persistence | In-memory → SQLite → PostgreSQL |
| Registry/factory | Select registered implementations | Configure detector by name |
| Dependency injection | Depend on contracts | Inject fake detector in tests |

Use small Protocol contracts: DataSource.stream() -> AsyncIterator[DrillingMeasurement]; Processor.process(context) -> ProcessingContext; HardnessEstimator.estimate(context) -> HardnessResult; LithologyClassifier.predict(context) -> LithologyResult; AnomalyDetector.detect(context) -> AnomalyResult; ChangeDetector.detect(context) -> ChangeResult; AlertRule.evaluate(context) -> sequence of alerts; MaintenanceStrategy.analyze(context) -> sequence of recommendations; MeasurementRepository.save/get_recent; EventPublisher.publish. These are proposed signatures, not implemented APIs.

SOLID: single responsibility per module; extend via registration; interchangeable strategies preserve units and semantics; small interfaces; core depends on ports rather than libraries.

## 4. Data model

Stable metadata: measurement_id, machine_id, borehole_id, depth_from, depth_to, timestamp. IDs not supplied by workbook can be assigned by adapter/configuration. Dynamic parameters: immutable or defensively copied Mapping[str, float | None]. Preserve missing values as missing, not zero. Maintain quality flags, source and ingestion time separately. Timestamp timezone policy must be explicit.

Registry defines ID, source aliases, unit, data type, required flag, display label, precision, visualization and optional validation constraints. Initial 12 parameters: penetration_rate, rotation, thrust, torque, rotation_pressure, injection_flow, injection_pressure, fluid_return, vibration, fuel_consumption, inclination, azimuth. Safety limits are separate and require manufacturer approval. Unknown parameters follow explicit registration/quarantine policy.

Adding a parameter should require configuration only for supported generic ingestion/storage/display. Existing models use a versioned feature manifest; new features require compatible training. New types of visualization or protocol may require a new adapter.

## 5. Processing context and results

Context contains raw measurement, quality/operating state, derived features, typed analytical results, alerts and recommendations. Each processor declares required/provided capabilities. Validate dependency order at startup. No global mutable context. Per-machine/borehole history is injected through a history port; no mixing between boreholes. Results distinguish available, unavailable, ambiguous and error states as applicable, with reason and model/config version. Hardness is estimated, not measured UCS. Lithology compatibility is not calibrated probability. Anomaly score is not failure probability.

## 6. Events and reliability

Proposed events: MeasurementReceived, MeasurementRejected, MeasurementProcessed, HardnessChanged, AnomalyDetected, AlertRaised, MaintenanceRecommended, ConnectionLost. Include event ID, measurement ID, machine/borehole ID, timestamp and schema version. In-process bus for MVP; isolate subscriber errors, use bounded queues/backpressure for later streaming, deduplicate by IDs. Persistence/delivery guarantees and retry strategy belong to integration phase. Do not claim exactly-once delivery. Critical safety rules run independently of ML. Stale data is not current data. No automatic machine shutdown from this prototype.

## 7. Proposed package layout

```text
DrillX/
  pyproject.toml
  README.md
  DrillX_ROADMAP.md
  docs/
    DrillX_PHASE_01_AUDIT.md
    DrillX_PHASE_02_ARCHITECTURE.md
  config/
    parameters.json
    machine.json
    pipeline.json
  src/drillx/
    domain/
      measurement.py
      parameter.py
      results.py
      alert.py
      maintenance.py
    application/
      ports/
      context.py
      pipeline.py
      events.py
      use_cases/
    infrastructure/
      registry.py
      event_bus.py
      repositories/
    presentation/
    bootstrap.py
  tests/
    unit/
    contracts/
    architecture/
```

Later phases add source adapters, analytics implementations, API, database and frontend. Avoid empty speculative modules unless needed for an approved contract.

## 8. Phase 2 acceptance tests

- Add a configured numeric parameter without editing measurement/pipeline core.
- Swap fake detector implementations without editing processor.
- Register new fake maintenance strategy without editing engine.
- Add event subscriber without editing publisher.
- Substitute in-memory repository through injection.
- Reject invalid pipeline dependencies/configuration.
- Ensure missing values remain distinguishable from zero and histories are isolated.
- Ensure domain has no infrastructure imports; test contract semantics.

## 9. Scope and blockers

Phase 2 implements foundation and test doubles only after approval: domain models, ports, registry, pipeline, composition root, in-memory event bus/repository and tests. No actual ML training, live streaming, MSE implementation, production database, dashboard or industrial safety logic yet. The exact live protocol, machine identifiers, sampling semantics, validated safety thresholds and field calibration remain unconfirmed. Proposed architecture choices are not user-approved yet. No tests have been executed for Phase 2.

## 10. Approval gate

User must explicitly approve Phase 2 before any application code is written. After implementation, report tests, limitations and updated Markdown, then request approval for Phase 3.
