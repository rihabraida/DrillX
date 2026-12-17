# DrillX — Phase 1: Data audit and requirements

Status: audit complete; requirements and Phase 2 approval pending. No application code or model training performed.

## Source and quality

Workbook: DrillX - Base de données paramètres de foration (série phosphatée).xlsx. Five sheets: Mesures (simulées) (635 × 24), Signatures litho (9 × 14), Dictionnaire (20 × 5), Sondages (4 × 11), Paramètres (5 × 3). All are complete (no missing cells in parsed tables). Measurements: zero duplicate rows or borehole/depth keys; 635 intervals of 0.5 m; zero gaps/overlaps in workbook order; all 631 within-borehole timestamp differences positive. Total 317.5 m. Timestamp intervals min 69 s, median 116 s, mean 594.8 s, max 47,510 s. Timezone unspecified. Data explicitly simulated; no confirmed failure labels or maintenance history.

| Sondage   |   rows |   start |   end |
|:----------|-------:|--------:|------:|
| SD-P8-001 |    155 |       0 |  77.5 |
| SD-P8-002 |    162 |       0 |  81   |
| SD-P8-003 |    157 |       0 |  78.5 |
| SD-P8-004 |    161 |       0 |  80.5 |

## Production dictionary

Exactly 16 fields: borehole_id (Sondage), depth_from (De, m), depth_to (À, m), timestamp (Horodatage), and the following 12 parameters. Observed ranges are descriptive, NOT safety limits.

| Source column | Proposed ID | Unit | Min | Max |
|---|---|---|---:|---:|
| Vitesse d'avancement (m/h) | `penetration_rate` | m/h | 1.6 | 25.8 |
| Rotation (tr/min) | `rotation` | rpm | 325 | 990 |
| Poussée sur l'outil (kN) | `thrust` | kN | 3.4 | 35.7 |
| Couple (N·m) | `torque` | N·m | 82 | 419 |
| Pression de rotation (bar) | `rotation_pressure` | bar | 30 | 86 |
| Débit d'injection (L/min) | `injection_flow` | L/min | 42 | 71 |
| Pression d'injection (bar) | `injection_pressure` | bar | 7.9 | 39.9 |
| Retour de fluide (%) | `fluid_return` | % | 60 | 100 |
| Vibrations (g RMS) | `vibration` | g RMS | 0.16 | 4.47 |
| Carburant (L/h) | `fuel_consumption` | L/h | 12.5 | 30 |
| Inclinaison (°) | `inclination` | ° | -89.9 | -88.3 |
| Azimut (°) | `azimuth` | ° | 0 | 360 |

Historical-only fields: Unité (log géologue), Lithologie (log géologue) [target], Énergie spécifique [calculation reference], Dureté estimée UCS [calculation reference], Classe de dureté [reference], Gamma naturel, Récupération carotte, Lithologie interprétée (règles) [baseline]. Exclude all eight from raw production model inputs. The existing rule label agrees exactly with the log on 534/635 rows (84.09%); it uses unavailable gamma and is not a deployable baseline.

## Geological signatures

| Lithologie                            |   Nb mesures | Avancement (m/h)   | Rotation (tr/min)   | Poussée (kN)   | Couple (N·m)   | Pression d'injection (bar)   | Vibrations (g)   | Carburant (L/h)   | Énergie spécifique (MJ/m³)   | UCS estimée (MPa)   |
|:--------------------------------------|-------------:|:-------------------|:--------------------|:---------------|:---------------|:-----------------------------|:-----------------|:------------------|:-----------------------------|:--------------------|
| Recouvrement (limons, croûte)         |           18 | 8.3 – 19.9         | 335 – 378           | 3 – 4          | 86 – 109       | 9 – 10                       | 0.3 – 0.4        | 13 – 14           | 165 – 362                    | 3 – 7               |
| Calcaire                              |           54 | 5.1 – 9.9          | 686 – 808           | 20 – 24        | 288 – 361      | 13 – 18                      | 1.1 – 1.6        | 21 – 24           | 2297 – 4657                  | 46 – 93             |
| Silex                                 |           39 | 2.0 – 3.5          | 855 – 960           | 27 – 33        | 296 – 397      | 13 – 18                      | 2.7 – 3.7        | 23 – 28           | 7968 – 14360                 | 159 – 287           |
| Marne                                 |          199 | 14.3 – 24.4        | 460 – 540           | 8 – 10         | 157 – 197      | 17 – 24                      | 0.4 – 0.6        | 15 – 17           | 319 – 577                    | 6 – 12              |
| Argile                                |           28 | 11.9 – 24.0        | 385 – 433           | 5 – 7          | 152 – 186      | 26 – 35                      | 0.3 – 0.5        | 15 – 16           | 255 – 501                    | 5 – 10              |
| Phosphate meuble                      |          171 | 14.4 – 24.9        | 370 – 435           | 4 – 6          | 99 – 129       | 11 – 16                      | 0.3 – 0.5        | 13 – 15           | 160 – 295                    | 3 – 6               |
| Calcaire marneux                      |           63 | 6.9 – 15.5         | 612 – 685           | 14 – 17        | 229 – 291      | 15 – 23                      | 0.8 – 1.0        | 18 – 21           | 1007 – 2080                  | 20 – 42             |
| Marne phosphatée                      |           29 | 13.4 – 23.5        | 474 – 536           | 8 – 10         | 146 – 205      | 17 – 22                      | 0.4 – 0.6        | 15 – 17           | 345 – 617                    | 7 – 12              |
| Phosphate induré (calcaire phosphaté) |           34 | 6.1 – 13.6         | 615 – 685           | 15 – 19        | 247 – 297      | 16 – 20                      | 0.7 – 1.2        | 19 – 21           | 1258 – 2828                  | 25 – 57             |

Class counts sum to 635. Marne and marne phosphatée overlap mechanically; calcaire marneux and phosphate induré also overlap. Gamma/pXRF unavailable. Recouvrement is surface cover, which the sheet recommends excluding from geological interpretation; retain as an operational context class. Signature intervals are not hard limits or probabilities; their derivation percentile is not verified. Full-workbook signatures may leak test information: rebuild on training folds for evaluation, or use independently sourced signatures.

### Class distribution by borehole

| Lithologie (log géologue)             |   SD-P8-001 |   SD-P8-002 |   SD-P8-003 |   SD-P8-004 |
|:--------------------------------------|------------:|------------:|------------:|------------:|
| Argile                                |           8 |           7 |           6 |           7 |
| Calcaire                              |          14 |          15 |          11 |          14 |
| Calcaire marneux                      |          15 |          16 |          17 |          15 |
| Marne                                 |          50 |          48 |          49 |          52 |
| Marne phosphatée                      |           6 |           9 |           8 |           6 |
| Phosphate induré (calcaire phosphaté) |           8 |           8 |           9 |           9 |
| Phosphate meuble                      |          41 |          43 |          43 |          44 |
| Recouvrement (limons, croûte)         |           5 |           4 |           4 |           5 |
| Silex                                 |           8 |          12 |          10 |           9 |

## Correlations (Pearson, descriptive)

|                    |   penetration_rate |   rotation |   thrust |   torque |   rotation_pressure |   injection_flow |   injection_pressure |   fluid_return |   vibration |   fuel_consumption |   inclination |   azimuth |
|:-------------------|-------------------:|-----------:|---------:|---------:|--------------------:|-----------------:|---------------------:|---------------:|------------:|-------------------:|--------------:|----------:|
| penetration_rate   |               1    |      -0.8  |    -0.78 |    -0.71 |               -0.7  |            -0.01 |                 0.12 |          -0.05 |       -0.72 |              -0.78 |          0.21 |      0.05 |
| rotation           |              -0.8  |       1    |     0.96 |     0.92 |                0.91 |            -0.02 |                -0    |           0.19 |        0.87 |               0.95 |         -0.17 |     -0.04 |
| thrust             |              -0.78 |       0.96 |     1    |     0.95 |                0.94 |            -0.01 |                -0.02 |           0.16 |        0.88 |               0.97 |         -0.2  |     -0.05 |
| torque             |              -0.71 |       0.92 |     0.95 |     1    |                0.99 |             0.02 |                 0.1  |           0.28 |        0.75 |               0.95 |         -0.19 |     -0.03 |
| rotation_pressure  |              -0.7  |       0.91 |     0.94 |     0.99 |                1    |             0.02 |                 0.1  |           0.28 |        0.74 |               0.94 |         -0.19 |     -0.04 |
| injection_flow     |              -0.01 |      -0.02 |    -0.01 |     0.02 |                0.02 |             1    |                 0.2  |           0    |       -0.01 |               0.06 |         -0    |      0.1  |
| injection_pressure |               0.12 |      -0    |    -0.02 |     0.1  |                0.1  |             0.2  |                 1    |           0.58 |       -0.11 |               0.01 |          0.44 |      0.08 |
| fluid_return       |              -0.05 |       0.19 |     0.16 |     0.28 |                0.28 |             0    |                 0.58 |           1    |       -0.03 |               0.16 |          0.06 |      0.05 |
| vibration          |              -0.72 |       0.87 |     0.88 |     0.75 |                0.74 |            -0.01 |                -0.11 |          -0.03 |        1    |               0.85 |         -0.17 |     -0.05 |
| fuel_consumption   |              -0.78 |       0.95 |     0.97 |     0.95 |                0.94 |             0.06 |                 0.01 |           0.16 |        0.85 |               1    |         -0.21 |     -0.04 |
| inclination        |               0.21 |      -0.17 |    -0.2  |    -0.19 |               -0.19 |            -0    |                 0.44 |           0.06 |       -0.17 |              -0.21 |          1    |      0.03 |
| azimuth            |               0.05 |      -0.04 |    -0.05 |    -0.03 |               -0.04 |             0.1  |                 0.08 |           0.05 |       -0.05 |              -0.04 |          0.03 |      1    |

Torque/rotation pressure r=0.99; thrust/fuel r=0.97; rotation/thrust r=0.96. Vibration/estimated UCS r=0.95, penetration rate/UCS r=-0.71. Correlations are not causal and reflect synthetic operating settings. Azimuth is circular and weakly meaningful near vertical; retain for display, exclude initially from geological model along with borehole ID, absolute timestamp and depth (evaluate depth separately to avoid shortcut learning). Inclination primarily trajectory context. Evaluate redundant feature ablations.

## Hardness: corrected physical model

Paramètres confirms HQ outer diameter 96 mm, inner diameter 63.5 mm, annular cutting area 0.004071 m², UCS/MSE factor 0.02 (unvalidated). Use A=π(Do²−Di²)/4, not full disk. MSE=(F/A+2πNT/(Av))/10^6 MJ/m³, F in N, N in rev/s, v in m/s, T in N·m. Recalculation using stored area: mean signed error 0.113 MJ/m³, maximum absolute error 1.725 MJ/m³ versus workbook. UCS=0.02×MSE; max discrepancy 0.04 MPa using stored MSE. This is a simulated calibration, not laboratory UCS. Dictionary thresholds 5/25/50/100 MPa; boundary inclusivity to confirm. Reject invalid/non-drilling denominators. MSE is also affected by wear and settings.

## Proposed requirements and evaluation

- Ingest generic parameter map with units, borehole/depth/timestamp, source, quality and freshness; preserve unknown parameters via registry; validate finite values and ordering. Distinguish original and replay time. Machine ID and actual timezone/configuration are open.
- Real-time dashboard: dynamic sensor cards, time trends, depth log, estimated UCS and hardness class, lithology candidates/ambiguity, anomaly score, alerts and maintenance evidence; show stale/missing/replay state.
- Lithology: interval matcher and Random Forest baseline; leave-one-borehole-out (4 folds), fit preprocessing/signatures on training only; macro-F1, per-class recall, confusion matrix, abstention coverage. No performance claim yet.
- Anomaly: Isolation Forest baseline on presumed normal synthetic data; compare contextual residuals, avoid circular explanation and rare-rock false alarms. Test held-out clean sequences and independently injected labeled faults; report false alerts per 100 intervals, precision/recall on synthetic scenarios. Real failure accuracy unknown.
- Hardness transitions: causal depth rolling median, relative and absolute thresholds, persistence/deduplication; evaluate against log boundaries with proposed ±0.5 m tolerance, precision/recall and detection delay. Distinguish hardness jumps from lithology changes; not every boundary implies a jump.
- Maintenance: condition-based inspection recommendations, not verified diagnosis or remaining useful life. Safety limits independent of ML, require manufacturer validation. No automatic machine control.
- OCP: parameter registry, data-source adapters, processor/estimator/classifier/detector/alert/maintenance interfaces; dependency injection; new sensor display does not require core changes, model feature changes may require retraining.
- Proposed acceptance: no target leakage, reproducible grouped evaluation, correct MSE within workbook rounding tolerance, replay updates without manual refresh, stale data clearly marked, configurable alerts and extension tests. Numerical performance targets to agree after baseline; no invented safety thresholds.

## Open decisions / approval gate

Confirm production machine/crown geometry and whether 2% calibration is acceptable for demo only; actual stream protocol, cadence, timezone, manufacturer limits, failure logs and maintenance history remain unknown. Proposed Python/FastAPI modular monolith and React frontend require Phase 2 approval. Audit complete; requirements acceptance pending. No Phase 2 implementation started.
