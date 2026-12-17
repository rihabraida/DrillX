# DrillX Phase 5 — Lithology prediction

Implemented and approved scope: nine workbook signatures, supervised Random Forest, hybrid abstention, model persistence, replay integration and tests.

## Architecture
`application/analytics/lithology.py` contains the signature matcher, hybrid decision and processor. `infrastructure/ml/lithology.py` wraps sklearn and loads the trusted joblib bundle. Bootstrap injects the strategy; the generic pipeline and measurement model are unchanged. `LithologyResult` exposes candidates and three score maps. `available` means identified, `ambiguous` means multiple candidates, `unavailable` means unknown or invalid input.

## Algorithm
For each of nine signature features, normalized distance is max(lower-x,0,x-upper)/max(upper-lower,0.05*abs(lower),1e-6). Compatibility is exp(-mean(squared distances)). It is not a probability. The hybrid averages compatibility and RF vote probability. Unknown if maximum compatibility <0.35; ambiguous if winning RF score <0.55, winning compatibility <0.35, combined margin <0.15, or RF and hybrid winners differ. If the hybrid winner is Marne or Marne phosphatée, return both because gamma is unavailable. Missing features or non-drilling state return unavailable. Thresholds are heuristic, not calibrated. Surface recouvrement is retained as a monitoring label, not a geological interpretation.

RF: 200 trees, balanced class weights, min_samples_leaf=2, seed 42. 18 features: nine signature features (including recomputed MSE/UCS), rotation pressure, injection flow, fluid return and six derived features. No geological labels, gamma, core recovery, stored MSE/UCS, depth, borehole ID, timestamps, orientation or rolling statistics as predictors. Historical geological label is target only.

## Evaluation
Leave-One-Borehole-Out, 635 simulated rows. Fold signature bounds are 10th/90th percentiles of training rows only; final deployed signatures come from workbook sheet, so cross-validation evaluates a related but not identical signature configuration. RF accuracy 90.24%, macro F1 79.07%; signature accuracy 85.98%, macro F1 80.20%. Hybrid 362 identified (347 correct), 273 ambiguous, zero unknown; conditional accuracy 95.86%, coverage 57.01%, true label in candidates 97.32%. RF recall for Marne phosphatée 0%, phosphate induré 44.12%. Full confusion matrix and per-class metrics in `docs/lithology_validation.json`. Final model trained on all 635 rows; full replay yielded 393 identified and 242 ambiguous (not independent evaluation).

## Run
From repository root:
```bash
python -m pip install -e ".[test]"
python -m pytest -q
python scripts/train_lithology.py data/drilling.xlsx --timezone Africa/Casablanca
python -m drillx.presentation.replay data/drilling.xlsx --timezone Africa/Casablanca --delay 1
```
Model included; retraining optional. Only load trusted joblib files; sklearn version pinned to 1.8.0. Training script writes config, model and validation report relative to repository root. Original workbook not bundled.

## Tests and limitations
33 tests passed (26 regression + 7 new). Full 635-row replay succeeded. Simulated data, four groups, no external validation, no calibrated probabilities, no real unknown examples; unknown behavior tested synthetically. Thresholds, equal weights, quantile bounds and feature selection are implementation choices. Python 3.13 environment tested; Windows/Python 3.12 not independently tested. No machine safety inference. Phase 6 anomaly detection awaits explicit approval.
