# Integration verification

Checks executed during packaging (Python 3.12, scikit-learn 1.8.0):

- All three local servers started and responded.
- Silver/phosphate archived historical outputs, silver replay results and benchmark API served successfully.
- Silver historical rerun via parallel width-1 optimizer: 20 initial holes, 15 retained; global minimum cardinality certified; 600.0 metres saved; KL 0.03323191863473006 nats; independent refit passed all active constraints. Actual voxel export generated 4080 display cells, 3648 supported.
- Silver historical MI replay, starting with five known holes, two rounds of one hole each: 5 → 6 → 7, held-out RMSE approximately 9.787 → 9.712 → 4.480 g/t for this specific split. Not a cross-validation average.
- Silver new batch plan (1000 m square, 100 m spacing, inside measured hull, 50 m separation, three hole cap): selected three holes, joint MI 6.140753852078404 nats and expected mean posterior variance reduction 21.5576%. Conditional model estimate, not a field outcome.
- Drilling historical workbook replay accepted, processed and persisted five queried recent measurements; reset succeeded.
- The original spectral logging sample endpoint parsed the S5_UP acquisition successfully and returned HTTP 201.
- Measured-data snapshot import accepted the supplied silver data (20 holes, 480 composites); review note persisted and was retrieved. QA records were removed from the distributable.
- JavaScript entry point syntax checked with Node; Python entry points compiled.
- Full browser/WebGL visual QA unavailable: the installed Chromium launcher lacked an actual browser executable. Check locally after launching.

## Archived benchmark paths

- modules/planning/retrospective/benchmarks/estimation_silver
- modules/planning/retrospective/benchmarks/optimization_silver
- modules/planning/retrospective/benchmarks/optimization_phosphate
- modules/planning/prospective/benchmarks/historical_silver
- modules/planning/prospective/benchmarks/silver
- modules/planning/prospective/benchmarks/phosphate

The original archives record their own historical runtimes; do not compare the new integration-run timing directly unless measurement conditions are matched.

## Current Diagraphie sidebar integration (2026-12-17)

The Geophysical logging sidebar entry now embeds the updated Upload → Correct & visualize → Generate workflow. It uses compact horizontal workflow steps and explicitly permits the two local workspace origins in the logging response's frame policy. Standalone logging continues to block embedding.

The active F1 predictor from the Diagraphie workspace is bundled as data/diagraphie/trained_model.json. The launcher copies it to database/diagraphie/.models/active.json only if no saved predictor exists. Acquisitions use the existing database/diagraphie location. The normalized fallback training reference was updated with the current source.

Verification:

- All 67 Diagraphie regression tests passed, including parsing, correction previews, persistence, shared predictor inference, stale revisions and exports.
- The full platform's three services started successfully using the declared Python requirements.
- Chromium browser checks opened Logging through the platform sidebar, loaded all 460 S5 readings, switched the three prediction views, previewed/applied a depth correction and observed automatic prediction refresh.
- Navigating to Projects and back retained the acquisition and revision. CSV predictions and the result ZIP downloaded successfully.
- Desktop and mobile layout checks verified the compact workflow navigation and absence of page-level horizontal overflow.
- Python compilation and JavaScript syntax checks passed for the changed entry points.

These checks cover software integration; the predictor remains the existing model trained on synthetic F1 data.

## Excel, image digitization and global survey reports (2026-12-17)

- 73 regression tests pass, including Excel percentage formats, French headers, decimal commas, ambiguous/wrong-unit imports, image validation, digitization provenance, report revisions, saved report thresholds and portable exports.
- Browser verification imported 201 readings from a real .xlsx file with French headers and percentage-formatted K cells. All 201 readings received P₂O₅ estimates without requiring total GR.
- A synthetic known-curve image was calibrated and digitized through the UI. The assisted traces produced 200 readings; mean absolute extraction errors on that fixture were approximately 0.0067 K percentage points, 0.413 U ppm and 0.043 Th ppm. This is a software fixture check, not accuracy established for arbitrary scanned logs.
- The source image, calibration dimensions/axes and trace points persisted with the new acquisition. Original numerical inputs and images remain unchanged.
- The global report was populated with a project header and interpretation, exported with its source image and current model predictions, and printed to a five-page A4 PDF. The downloaded HTML report's print control also worked when opened offline.
- Desktop/mobile upload and digitizer layouts were checked in Chromium.

Images require linear-axis calibration and review; assisted tracing can follow grid lines or overlapping curves. Calibration values must use metres, K %, U ppm and Th ppm. Reports identify digitized data and retain the synthetic-model limitation.
