# DrillX · Diagraphie (spectral gamma)

A local interface for **Upload → Correct & visualize → Generate**, with measurement import and plot-image digitization. Python's standard library serves a plain HTML/CSS/JavaScript interface. No package installation, API key, or external service is required.

## Workflow

```mermaid
flowchart TD
    A["01 Upload<br/>Excel depth/K/U/Th or digitized plot images"]
    B["02 Correct & visualize<br/>Tabs: Log tracks · Spectrum · Data table · Prédictions<br/>Correction builder beside every tab"]
    C["03 Generate<br/>All downloads: ZIP, CSVs, plots, report, XYZ"]
    A --> B --> C
    B -->|Apply a correction: predictions recalculate| B
```

Original files, readings and spectrum values remain unchanged. Corrections create a separate processed dataset with a saved history.

## Run

Requires Python 3.10 or newer and a modern browser. From the repository root:

```sh
python3 -m Diagraphie.server
```

Open **http://localhost:8000**. To choose another port, run `python3 -m Diagraphie.server --port 8001`. Paths below are relative to `Diagraphie/`.

## Use the workflow

1. **Upload**: choose an Excel (.xlsx) file with Depth / Profondeur, K, U and Th, or choose PNG/JPEG/WebP plot images to digitize. TFD/CSV import, attached spectra and the S5 sample are also available. An example PDF is available in Generate.
2. **Correct & visualize**: one screen with four tabs (**Log tracks**, **Spectrum**, **Data table**, **Prédictions**) and the **Correction builder** beside them. Click a depth or table row, or move the depth slider, to inspect a measurement. Choose a correction, **Add to preview**, check the purple preview curves and changed values, then **Apply draft** to save a revision. **Reset to original readings** clears corrections while keeping the history.
   The **Prédictions** tab shows K, U and Th from the applied data plus one prediction column chosen with the **Lithologie | P₂O₅ | Intervalles** switch; the table under the plot follows the switch. Predictions recalculate automatically when you apply a correction. **Recalculer les prédictions** changes inference options (flagged readings, extrapolation) without retraining.
3. **Generate**: the only place with downloads: result ZIP, corrected measurements CSV, predictions CSV (lithology, P₂O₅ and interval flag per reading), prediction plot SVG (the view selected in the Prédictions tab), log & spectrum PNG, printable PDF report, original raw spectra, processing history JSON, and a vertical-hole XYZ file from collar X, Y and elevation. Prediction downloads are disabled while predictions are stale.

Applied changes are saved in `.drillx/datasets/` and restored on refresh and server restart. The app binds only to `127.0.0.1` and does not transmit data to an external service.

### Excel and image measurements

- **Excel (.xlsx):** one measurement worksheet with **Profondeur (m) / Depth (m), K (%), U (ppm), Th (ppm)**. French/English headers, leading title rows and decimal commas are supported. Percentage-formatted K cells are converted to percentage points (Excel's stored `0.012` displayed as `1.2%` imports as `1.2`). An optional GR_API column is accepted; missing total gamma remains visible as a QC flag but does not exclude otherwise valid K/U/Th predictions. Legacy `.xls` files must be saved as `.xlsx`. The expanded workbook limit is 30 MB and the reader supports approximately 10,000 worksheet rows.
- **Plot images:** choose images on Upload, then **Digitize K / U / Th**. Enter top/bottom depth values and pick their image positions. For each K/U/Th track, enter the left/right axis values, pick their positions, then click trace points or use **Assisted trace** on the curve. Set a sampling step, inspect the extracted table, confirm the review and choose **Use extracted measurements**. Linear interpolation is restricted to the common traced depth range; there is no extrapolation beyond the traced points.
- Image axes must be linear. Calibrate using **metres, K %, U ppm and Th ppm**; convert source-axis values first when a plot uses feet, activity units such as pCi/g, or other units. Grid lines, overlapping curves and scan quality can affect assisted tracing; manual picking and operator review remain necessary. The output is digitized data, not a recovery of the original instrument's measurement precision.
- The original image, pixel calibration and picked trace points are saved with the acquisition. Images can also accompany an Excel/TFD/CSV acquisition as reference plots. Up to eight PNG/JPEG/WebP images, 10 MB each, are supported.

### Global survey report

In **Generate**, the **Global survey report** is already populated from the applied data and current predictions. Download it immediately; editing the two optional sections is not required. The report contains:

1. **Survey header:** default project, borehole/well from the acquisition, organization, report date, preparation label and log type, followed by the source file, reading count, depth range and applied revision. Detailed borehole/logging forms are removed.
2. **Final results and interpretation:** applied-curve statistics, QC/processing summary, current lithology and P₂O₅ predictions, peak predicted P₂O₅ and its depth, above-threshold intervals, an automatic interpretation and conclusions, with optional edits.
3. **Depth-aligned plots:** final GR, K, U and Th curves alongside predicted P₂O₅ and predicted lithology. A uranium–predicted-P₂O₅ relationship plot, predicted-lithology distribution, original source plot images and candidate-interval table follow.

**Preview / PDF** opens a dedicated document with an A4 print/PDF control. **Download report HTML** produces a portable document with embedded plots/images and offline printing. Header/interpretation edits are optional and are saved separately from measurement corrections. Automatic fields regenerate when the applied results change; only explicitly edited fields are stored as overrides. Report intervals follow the prediction settings from the analysis step; there is no additional report threshold input. The result ZIP includes the HTML report, original plot images and digitization provenance.

The Upload screen also provides **Download an example report (PDF)**, which requires no upload or form entry. Only current predictions appear in the final report. Prediction values remain estimates from the saved model; the report does not assert unprovided environmental corrections, instrument verification or laboratory confirmation.

### Corrections

Available corrections:

- **Enter a value:** supply a replacement for GR, K, U or Th. For a single reading, choose the median of up to six nearest valid original neighbors or interpolate between the nearest valid readings above and below, then edit the suggested value if needed. Suggestions are estimates that require operator review; interpolation does not extrapolate beyond the available depths.
- **Offset / multiplier:** enter an additive adjustment or factor for one reading, an original-depth interval (inclusive), or the full log. Manual replacements support these same scopes. A reason is required for numeric changes. Missing values are skipped by offsets and multipliers; replacements can fill them.
- **Smoothing / spike removal:** choose a preset or custom smoothing width in metres, or enable/disable the seven-reading Hampel filter. These operate on all curves across the full log.
- **Depth shift / quality thresholds:** choose a preset or enter the total shift from original depths; customize the Chi² and speed limits. Thresholds flag readings without excluding them from the measurement plots or statistics.

Pending numeric actions run in list order on original input values or existing overrides, before filters. Each global setting replaces its previous value. Explicit replacements stay exact through smoothing and spike removal; offsets and multipliers remain eligible for filtering. Removing an override restores that curve's source value before any active filters. Previews make no saved-data or history changes. Applying recomputes the same plan on the server, records its actions and reasons, and rejects a draft if its processing revision is stale. Pending corrections are held in the browser until applied; refreshing discards the draft.

### Log statistics

The **Log tracks** view includes a **Min / max / average** toggle for GR (API), K (%), U (ppm) and Th (ppm). Dotted vertical guides mark each applied curve's full-log minimum/maximum, and a longer dashed guide marks its arithmetic average; values are printed below each track. These guides and labels are included in plot exports when enabled. Click the graph to inspect a depth.

Statistics refresh after applying corrections. The average is the arithmetic mean over available readings across the full log, without depth weighting; it is a constant reference line, not a depth-varying moving average. Missing and non-finite values are excluded, while numeric flagged readings and zero values are included. The data table's flagged-only filter does not change this full-log summary.

## Predictions

Lithology and P₂O₅ are **model estimates, not laboratory measurements**. The reference workbook trains a reusable model once; it is not exported with results.

The predictor is persisted in `.drillx/datasets/.models/active.json`, independently of acquisition records. It contains OLS coefficients, K/U/Th classifier scaling/centroids, numerical ranges, aggregate evaluation, provenance and a deterministic model version; no workbook rows, reference profiles or spreadsheet bytes. Existing saved acquisitions acquire a separate `predictions` result when their prediction view is opened. Their previous calibration/laboratory histories are preserved locally, without being copied into target exports.

Train or replace the active model from a reference workbook, from the repository root:

```sh
python3 -m Diagraphie.scripts.train_model /path/Forage_F1_Gamma_P2O5_20m.xlsx
python3 -m Diagraphie.server
```

Normal startup reuses the saved model. Only when none exists, it trains once from the bundled normalized F1 training example. A different uploaded target does not retrain or change the saved artifact. The same model version can therefore predict on S5, S10 and future acquisitions. A new model version or gamma correction makes old target results stale; the prediction page automatically recalculates against the current applied measurements. This records automated inference, **not** a geologist review or an applicability declaration.

The supplied F1 workbook has 400 simulated 5 cm intervals over 0–20 m. The deterministic default split uses 318 training / 80 reserved test / 2 buffer rows. P₂O₅ uses training-only ordinary least squares on gamma U. Lithology uses a nearest-centroid baseline on K/U/Th, standardized on training data only, with at least ten training rows and two classes with two examples each. Depth, P₂O₅ and test lithology labels are not classifier inputs. Overlapping sample support and matched-gamma replicates are purged from training. Test MAE/RMSE are P₂O₅ percentage points; R² may be negative or undefined. Synthetic scores, including perfect classification scores, do not validate a real site's lithology or grade. No LLM or external ML dependency is used.

API: `GET /api/trained-model`; `GET/POST /api/datasets/{id}/prediction` (POST requires the current prediction revision, processing revision and model ID); `GET /api/datasets/{id}/export/predictions?threshold=…`.

## Supported inputs

The upload interface supports Excel workbooks, TFD/CSV acquisitions, the S5 sample and plot-image digitization, as described above. The underlying readers retain TFD/CSV compatibility for existing acquisitions and internal digitization output.

- **TFD:** the observed GO4/SGR40 layout in `S5_UP.tfd`. The reader follows linked record boundaries, reads timestamps without a fixed year, validates sizes and spectrum/count totals, and reads K/U/Th and GR calibration from the header. Unsupported configurations return an error instead of guessed values.
- **Measurement CSV:** `depth_m` plus at least one of `GR_API`, `K_pct`, `U_ppm`, `Th_ppm`. Optional columns include `sample`, `timestamp`, `K_pct_err`, `U_ppm_err`, `Th_ppm_err`, `chi2`, `speed_m_min`, `counts`, `live_s`, `dead_s`, `voltage_V`, and `current_mA`. The supplied `*_converted` and `*_candidate` column names are also supported. Missing curves are shown as gaps and flagged. `-999` and non-finite values are interpreted as missing. Duplicate sample IDs and invalid depths are rejected.
- **Spectrum CSV:** matching `sample`, `depth_m`, and consecutive `ch_0…` or `bin_0…` columns. Join uses sample ID **and** a depth tolerance of 0.0001 m; data from a different run is rejected. Measurement CSVs do not silently pick up bundled S5 spectra.

## Processing and exports

Every apply starts from the immutable source rows: numeric adjustments and value overrides → optional 7-reading Hampel filter (3 × 1.4826 × median absolute deviation) → optional centred moving average over the chosen physical depth interval → depth shift → QC flags. Explicit replacement cells retain their entered values through filtering. Missing acquisitions remain missing unless manually corrected. QC thresholds are user-selected review settings, not verified equipment limits. Negative readings and negative corrected depths are flagged. Original acquisition uncertainty is shown separately and is not re-estimated after processing.

Spectra are never smoothed, resampled, or altered. Spectrum CSV exports include both original and corrected depths. The ZIP contains corrected and original measurements, available raw/stabilized spectra, complete processing history, and the original input files. `XYZ` contains `X Y Z GR_API K_pct U_ppm Th_ppm`, with `Z = collar elevation − corrected depth` and missing values represented by `-999.25`. Confirm that convention with the receiving application. Coordinates use a consistent user-supplied reference system and the vertical-hole assumption.

## Additional example data

`source/examples/` contains a clearly labeled synthetic acquisition, **SYNTHETIC02 / UP**: 301 measurements over 15 m, matching raw and rebinned spectra, and deliberate mistakes for correction exercises. Upload the three CSVs together; the folder's README and manifest explain each issue and its generated reference value. A ZIP contains all the files. Regenerate them with `python3 scripts/generate_example.py`. These are interface test data, not real field measurements or calibrated spectra.

## Verified against the available data

The actual supplied CSVs refine some preliminary figures in `TASK2_implementation_spec.md`:

- **460 measurements**, from **22.9162521362 m to 0.0245468654 m** in acquisition order.
- **459 raw spectra**, each containing 512 uint16 channels. The first measurement has no raw spectrum, count/live-time reading or valid GR value.
- **460 stabilized spectra**, each containing 300 float32 bins; the TFD declares a 10 keV step starting at 0 keV.
- Every decoded scalar matches the supplied measurement CSV. Every available spectrum matches its reference CSV in its original binary numeric representation.

GR is derived as `counts / live_s × 0.599799`, using the file header calibration. The interface marks it as a candidate interpretation pending comparison with the acquisition software. Speed and power fields also remain candidate interpretations. Hole ID is inferred from the filename and must be confirmed by the operator.

## Validate

```sh
python3 -m unittest Diagraphie.tests.test_workflow Diagraphie.tests.test_correction_plan Diagraphie.tests.test_model_store \
  Diagraphie.tests.test_target_predictions Diagraphie.tests.test_import_report Diagraphie.tests.test_phosphate Diagraphie.tests.test_lithology Diagraphie.tests.test_laboratory
node --check Diagraphie/static/app.js  # optional JavaScript syntax check
```

## Code layout

```text
server.py                 local HTTP API, persistence, export generation
drillx/parser.py          acquisition and CSV extraction
drillx/processing.py      corrections and QC
drillx/correction_plan.py validated correction drafts and previews
drillx/phosphate.py       regression, held-out evaluation and target estimation
drillx/lithology.py       nearest-centroid K/U/Th lithology classifier
drillx/laboratory.py      workbook/CSV reading used by model training
drillx/model_store.py     train once and persist compact reusable predictor
drillx/prediction.py      versioned prediction runs on new acquisitions
scripts/train_model.py    prepare or replace the trained predictor from the workbook
static/app.js             upload, correct & visualize tabs, generate
static/phosphate.js       Prédictions tab: loads and recalculates predictions
static/target-tracks.js   Prédictions tab: K/U/Th tracks, prediction switch and table
tests/                    data, workflow, prediction and export checks
source/                   supplied reference data (unchanged)
```

TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

## Integrated platform

In the complete platform, run `python start.py` from the platform root and open `http://127.0.0.1:8765/#logging`. The launcher uses port 8767 and `database/diagraphie` for saved acquisitions, and seeds the reusable model from `data/diagraphie/trained_model.json` when no saved model exists. Original data and models are preserved across restarts. The standalone instructions above also remain supported.
