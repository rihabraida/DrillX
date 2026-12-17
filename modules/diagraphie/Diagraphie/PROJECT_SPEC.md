# DrillX — Project Context & Agent Specification

## 1. Agent mission

DrillX is a hackathon project for geological data management and drilling decision support. It consists of three independently testable tasks. **Your implementation scope is Task 2 (spectral gamma logging / diagraphie), my assigned module.** Tasks 1 and 3 are context for future interoperability, not instructions to implement those modules.

Read `README.md` for the detailed Task 2 implementation plan. Inspect the existing repository and data before writing code; reuse existing components and avoid unnecessary infrastructure. This specification summarizes the supplied project guide and adds proposed implementation constraints, not new official hackathon requirements.

## 2. Global project requirements

| Task | Objective | Input | Expected outcome |
|---|---|---|---|
| 1 — Borehole optimization | Reduce 20 boreholes to 15 or fewer while preserving geological model reliability | Synthetic silver assays, collars, surveys, composites | Recommended borehole subset, 3D model comparison and uncertainty assessment |
| **2 — Spectral gamma logging (MY TASK)** | **Test acquisition-file connectivity and compatibility, visualize data live, apply standard corrections and export without losing spectral information** | **Mount Sopris QL40-SGR-2G / Logger `S5_UP.tfd`** | **Working logging module with validated ingestion, interactive logs, spectra, replay, corrections and exports** |
| 3 — Integrated drilling data | Convert rig operational measurements into useful geological interpretations | Rig sensor records; not yet received according to project guide | Quality-controlled drilling data, geological interpretation and layer boundaries for 3D modeling |

### Task 1 — Context only

The synthetic dataset includes `collars.csv` (20 vertical 120 m holes), `surveys.csv` (40 stations), `assays_ag.csv` (2,400 silver measurements), and `composites_ag.csv` (480 five-metre averages). The objective is to reduce drilling while maintaining geological information. Official model settings, validation folds and tolerances are missing; do not assume a 15-hole solution is validated.

### Task 3 — Context only

The drilling rig (sondeuse) records operational parameters during drilling, unlike the spectral gamma probe (sonde de diagraphie), generally used after drilling. The intended workflow is collection, quality control, cleaning, depth alignment, geological interpretation, visualization and export of layer tops/bottoms. Expected channels include penetration speed, torque, pressure, rotation and flow, but actual schema is unconfirmed. Real-time acquisition is to be simulated in the absence of live data, according to the project guide. Rig files, data dictionary and matching geological logs are still needed.

## 3. Task 2 — Primary implementation scope

### Business objective

Make proprietary spectral gamma data accessible and reusable in a web platform. Complement existing Logger/WellCAD-style workflows rather than recreating the manufacturer's entire processing engine. Preserve raw and manufacturer-processed data separately; enable geologists to inspect measurements, apply traceable corrections and export results.

### Available acquisition

- `S5_UP.tfd`: proprietary Logger binary, recorded 25 March 2026 with QL40-SGR-2G.
- One up-log from roughly 23 m toward the surface; nominal spacing 5 cm; 460 processed records.
- Existing reverse-engineered extraction (not vendor validated): `S5_extracted/S5_measurements.csv`, `S5_raw_spectrum.csv`, `S5_stabilized_spectrum.csv`, `channel_configuration.txt`, `README.txt`. These may also be distributed in `S5_extracted_data.zip`.
- Extraction reports 459 raw packets, 512 raw channels and 300 stabilized bins. One processed record has no identified raw packet. Inspect actual files and metadata; do not hardcode these dimensions for other acquisitions.
- Project guide quotes 22.87 m as starting depth; extraction README reports a depth range of 22.916252–0.024547 m. Preserve actual decoded depths and reconcile conventions against Logger rather than forcing agreement.

| Channel group | Content | Use |
|---|---|---|
| Geological | GR, K, U, Th | Depth-aligned logs |
| Spectral | Raw counts and stabilized spectra | Heatmap, selected-depth spectrum, spectral export |
| Quality | K/U/Th errors, Chi2 | Uncertainty and fit-quality flags |
| Detector | Counts, LiveTime, DeadTime | Normalization and diagnostics |
| Position/time | Depth, acquisition time, speed | Depth alignment and chronological replay |
| Equipment | Voltage, current | Optional diagnostics |
| Metadata | Units, calibration coefficients, channel configuration | Provenance and validation |

### Required workflow

```mermaid
flowchart TD
    A[TFD upload / acquisition adapter] --> B[Decode and preserve source]
    B --> C[Validate and prepare data]
    C --> D[Store logs, spectra and metadata]
    D --> E[Interactive depth logs and spectral views]
    D --> F[Chronological real-time replay]
    E --> G[Configurable validated corrections]
    G --> H[Compare original and corrected]
    E --> I[Export images and XYZ plus spectra]
    H --> I
```

### Functional acceptance criteria

- [ ] Import the supplied TFD and report decoding status, unsupported fields and warnings; a CSV fallback alone does not demonstrate TFD compatibility.
- [ ] Preserve original binary, raw spectra, processed values, metadata and provenance; no silent data loss.
- [ ] Validate units, missing values, sample matching and depth ordering; retain acquisition order separately.
- [ ] Display synchronized vertical GR/K/U/Th tracks with depth increasing downward; expose uncertainty where available.
- [ ] Display spectral heatmap and spectrum at selected depth; label channel/bin axes unless energy calibration is verified.
- [ ] Replay recorded samples in acquisition order via WebSocket or equivalent; explicitly label simulation, not live hardware connectivity.
- [ ] Offer configurable, scientifically justified corrections with before/after comparison and processing history. Never overwrite original measurements.
- [ ] Export images and a documented provisional XYZ format, plus full spectral arrays and metadata if XYZ cannot represent them. Do not claim official compatibility before schema confirmation.
- [ ] Test decoder, sample alignment, corrections, replay and spectral export round-trip.

### Scientific guardrails

The extraction README reports raw spectrum sums matching Counts and stored GR matching Counts/LiveTime for 459 packets. These are useful internal consistency checks, not manufacturer certification. Candidate API conversion and elemental unit conversions require validation. Speed, voltage/current and energy calibration conventions remain provisional. Treat missing sentinels as null only in analytical views; preserve originals. Normalize raw spectral counts by LiveTime where appropriate; avoid duplicate dead-time or stabilization corrections. Do not infer lithology from uranium alone. Do not invent missing data or present simulated results as real measurements.

## 4. Additional value — optional, after the base workflow

| Aspect | Practical Task 2 feature | Dependency |
|---|---|---|
| Integration | Standardized ingestion adapter and shared borehole/depth schema | Verified metadata |
| Automation | Quality checks, anomaly flags, reusable correction presets | Validated rules and parameters |
| Accessibility | Browser-based study workspace, interactive plots and portable exports | Base module |
| Decision support | Statistical anomalies, candidate change points, explainable interval reports | Current data; expert review for geological meaning |
| Expert interpretation | Rule engine or optional RAG assistant with cited domain documents | Approved geological knowledge |
| Predictive geology | Lithology classifier or drilling-signal prediction | Multiple matched and annotated boreholes, independent validation |

Prioritize anomaly detection and candidate boundary detection over ML training. One logging acquisition cannot establish a generalizable predictive model. Recommendations should state evidence, uncertainty and suggested verification, not assert geological diagnoses.

## 5. Integration contract with other tasks (proposed)

Use a shared `borehole_id`, depth in metres with explicit reference/datum, acquisition ID, source, units and provenance. Represent interval observations with top/bottom depths and point observations with measured depth. Preserve timestamps and original sampling. Do not join unrelated datasets by depth alone. Confirm matching boreholes, depth reference and alignment tolerance before correlating Task 2 and Task 3.

Potential future link: combine radiometric profiles and rig signals for the same borehole, validate against geological logs, then learn to estimate formations from rig signals during future drilling. Task 1 may consume validated layer information for spatial modeling. No cross-task integration is required to deliver Task 2 independently.

## 6. Proposed implementation approach

Use the existing stack if established; otherwise the Task 2 README proposes Python/NumPy/Pandas/SciPy, FastAPI, PostgreSQL, React/TypeScript, Plotly, WebSockets and Docker Compose. Local file storage is sufficient for the MVP. Keep decoder, validation, corrections, analytics, streaming and export separate and testable. No distributed processing or ML infrastructure is needed for the supplied file.

Implementation order: inspect repository and fixtures → decoder and validation → storage/API → depth logs and spectra → replay → corrections → exports → tests → optional intelligence. Document commands to run and test the module. Report blockers and assumptions explicitly.

## 7. Open questions for organizers

1. Can we obtain Logger documentation and an official export of S5 for decoder and calibration validation?
2. Which standard corrections are required, and which are already applied by the instrument/software?
3. What is the exact XYZ schema and how should full spectra be delivered?
4. What is the actual live acquisition interface (growing file, network protocol, SDK or export)?
5. Which geological rules and thresholds should be used for interpretation?
6. Can we obtain rig datasets, data dictionaries and matching lithological logs? Do any boreholes have both gamma and rig data?

## 8. Source and scope notes

Project requirements are summarized from `DrillX Hackathon Utility and Data of the Three Tasks.md` (15 December 2026). Extraction details come from `S5_extracted/README.txt`; the extraction is reverse-engineered and unvalidated. `README.md` contains the detailed proposed Task 2 implementation plan. The original official challenge sheet is not independently verified here. If official documentation conflicts with this spec, flag the conflict and follow confirmed requirements. Task 1 and Task 3 are explicitly outside the agent's implementation scope unless the user requests otherwise.
