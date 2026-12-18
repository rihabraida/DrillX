# DrillX — Diagraphie

*Hackathon presentation brief for the team*

> **Turn borehole gamma readings into clear depth profiles, phosphate predictions and intervals for geological review.**

## 1. The problem we solve

A raw logging file contains many readings that are difficult to interpret directly. Our module brings data inspection, correction and prediction into one workflow inside **DrillX → Geophysical logging**.

## 2. Main strength: the uranium–P₂O₅ relationship

**P₂O₅ expresses phosphate content.** Phosphate rock can naturally contain uranium, which provides a reason to investigate the uranium signal as an indirect phosphate indicator. [Geological background: US EPA](https://www.epa.gov/radiation/tenorm-fertilizer-and-fertilizer-production-wastes).

In our F1 reference dataset, uranium and P₂O₅ have a positive relationship. We fit a simple, explainable linear model:

**Predicted P₂O₅ (%) = 0.333 × uranium signal (ppm) + 0.698**

For example, **30 ppm → approximately 10.7% predicted P₂O₅** with this reference model. This equation belongs to our calibration; it is not a universal geological rule.

The result is a phosphate prediction along the borehole. A user-selected threshold highlights potentially phosphatic intervals to help the geologist prioritize review and sampling.

**Validation benchmark:** 400 simulated F1 intervals: 318 for training, 80 in a held-out depth block and 2 removed as a buffer. Both baselines below use only training data.

| Test metric | Simple baseline | DrillX model |
| --- | --- | --- |
| P₂O₅ MAE (percentage points) | 9.72 — training mean | **1.63** |
| P₂O₅ RMSE (percentage points) | 10.50 — training mean | **2.67** |
| P₂O₅ R² | −0.022 | **0.934** |
| Lithology accuracy | 40% — training majority class | **100% (80/80)** |

The P₂O₅ model reduces MAE by **83.3%** against the constant baseline on this test block. MAE 1.63 means an average absolute difference of 1.63 P₂O₅ percentage points; it is not a relative error of 1.63%. R² is not a classification accuracy or an error percentage. The lithology test contains **only Phosphorite (32) and Calcaire marneux (48)**, although training covers six classes. These internal simulated-data scores require validation on independent real boreholes and laboratory assays.

**Why these choices:** linear regression makes the U–P₂O₅ calibration easy to explain and inspect. A nearest-centroid classifier gives a simple lithology reference model; standardizing K/U/Th with training-only statistics prevents their different scales from dominating the distances. Holding out a depth block and removing a boundary buffer reduces leakage between neighboring intervals. The saved models are reused after corrections and for new acquisitions, keeping predictions consistent.

## 3. Other strong points

- **More geological context:** view gamma ray, potassium, uranium and thorium curves, spectra and measurement tables together.
- **Correct before interpreting:** preview value changes, smoothing, spike removal and depth shifts before applying them.
- **Two complementary predictions:** K/U/Th support lithology classification; uranium supports the P₂O₅ prediction.
- **Consistent results:** predictions refresh after applied corrections. The saved model is reused for new acquisitions without retraining each time.
- **Traceability:** original readings and spectra remain intact; applied corrections keep a saved history. Readings outside the learned ranges are identified.
- **Practical delivery:** runs locally, preserves applied work and exports results for sharing and further analysis.

## 4. Workflow to show the jury

| Step | What the user does | What to emphasize |
| --- | --- | --- |
| **1. Upload** | Upload an Excel workbook (depth, K, U, Th) or digitize plot images. | A raw acquisition becomes a readable log. The original measurements and source images stay available. |
| **2. Correct & visualize** | Inspect tracks, spectra and tables; preview and apply corrections. Open **Prédictions** and switch between **Lithologie / P₂O₅ / Intervalles**. | Corrections, geological context and updated predictions stay in one workspace. |
| **3. Generate** | Download the automatic survey report with results, interpretation and plots; export CSV, ZIP or XYZ. | The interpretation can be shared and reused outside the application. |

**Suggested demo:** upload Excel → inspect uranium → preview one correction → apply → show the refreshed P₂O₅ prediction → highlight intervals → export.

## 5. Short pitch to say aloud

“Our Diagraphie module turns raw borehole measurements into information a geologist can review. We import the acquisition, inspect and correct the curves, then predict lithology and phosphate content along depth. Our main idea is to use a calibrated relationship between the uranium signal and P₂O₅ to highlight potentially phosphatic intervals. Every applied correction updates the predictions, while the original data stays preserved. The geologist can then export the results and decide where further validation is needed.”

## 6. Report — to complete later

**[Add the report presentation here.]**

- Report purpose and audience: **[to add]**
- Example pages or screenshots: **[to add]**
- Key findings and figures: **[to add]**
- Final interpretation and recommendations: **[to add]**
