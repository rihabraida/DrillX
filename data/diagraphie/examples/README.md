# Synthetic source-data example · SYNTHETIC02 / UP

**All values and timestamps are generated for interface testing. They are not field observations, a calibrated instrument simulation, or a validated geological model.** The original S5 files are unchanged.

## Upload

In DrillX, select **Upload file → Choose a file** and choose these three files together:

- `SYNTHETIC02_UP_measurements.csv`: 301 measurements, 15 m → 0 m, every 5 cm; GR, K, U, Th, uncertainties and diagnostic channels.
- `SYNTHETIC02_UP_raw_spectrum.csv`: 300 matching raw spectra, each with 512 integer channels. Sample 240 intentionally has no raw packet.
- `SYNTHETIC02_UP_stabilized_spectrum.csv`: 301 synthetic count-rate spectra with 256 bins, formed by adding adjacent pairs of raw channels and dividing by live time. This filename matches the app's spectrum import convention; these are not manufacturer-stabilized spectra. There is no energy calibration: use channel/bin indices.

Alternatively, upload measurements first, then use **Attach spectra** for the other two CSVs. The ZIP is a convenience download; extract it before uploading. The manifest is reference documentation, not an acquisition file to upload.

## Correction exercises

| Sample | Depth (m) | Deliberate issue | Exercise |
|---|---|---|---|
| 60 | 12.00 | K = −0.4% | Replace with its manifest reference value and record a reason. |
| 100 | 10.00 | Missing U | Verify smoothing leaves a gap; optionally enter the manifest reference value. |
| 120 | 9.00 | GR spike ×4 | Compare the raw and corrected curves after despiking or manual correction. |
| 180 | 6.00 | Chi² = 9 | Inspect the quality flag at the default threshold of 5. |
| 210 | 4.50 | Speed = 8 m/min | Inspect the quality flag at the default absolute-speed threshold of 5. |
| 240 | 3.00 | Missing raw packet and GR | Check that the sample remains in the log and exports; inspect the spectrum gap. |

There are five flagged measurements before corrections: 60, 100, 180, 210, 240. The isolated positive GR spike at sample 120 is a despiking exercise and is not a threshold-based QC flag. `SYNTHETIC02_UP_manifest.json` records each injection and its generated reference value. Reference values are demo ground truth, not recommended corrections for real data.

Try smoothing over 0.25 m and a +0.10 m depth shift. Spectrum values should remain unchanged. For XYZ export, optional fictitious collar coordinates are X = 1000, Y = 2000, elevation = 500 m in an arbitrary local coordinate system.

## Reproduce

Run `python3 scripts/generate_example.py` from the project root. Uses Python's standard library and seed 20261216. The generator rewrites only its named example files. ZIP entries have fixed timestamps for reproducibility.

## Internal F1 training reference

`F1_UP_paired_gamma_P2O5_synthetic.csv` contains the 400 intervals extracted from `Forage_F1_Gamma_P2O5_20m.xlsx`, sheet **Données**. All values and lithologies are **simulated**. K/U/Th, P₂O₅, reference lithology, 0–20 m coverage and the original workbook fingerprint are retained. F1 is the training source, not a new acquisition and not a target result export.

Train once with `python3 -m Diagraphie.scripts.train_model /path/reference.xlsx` from the repository root. If no model exists, server startup uses this normalized example to prepare one. The saved compact predictor is then reused for S5, S10 and future uploaded logs; the workbook is not reimported for each target and is excluded from result bundles.

Default fitting uses 318 training, 80 test and 2 buffer rows. These simulated-data metrics do not establish real-site predictive validity. S5/S10 depths are never joined to F1 depths. No spectra or borehole geometry are supplied by this training table. The SYNTHETIC02 correction exercises remain separate.
