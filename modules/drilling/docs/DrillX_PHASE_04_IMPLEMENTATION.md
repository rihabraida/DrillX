# DrillX — Phase 4 implementation

Status: approved, implemented and tested. Phase 5 awaits explicit approval.

## Architecture
`FeatureEngineeringProcessor` requires measurement and provides features. `HardnessProcessor` requires features and delegates to the existing `HardnessEstimator` strategy contract. `build_analytics_application` wires both to the same repository; the original foundation builder remains unchanged. Replay now emits features, typed hardness result and operating state. No ML, alerts or transition detection implemented.

## Features and units
- Penetration per revolution: 1000 × rate / (60 × rpm), mm/rev.
- Rotary power: 2π × rpm × torque / 60000, kW.
- Torque/thrust: torque / (1000 × thrust), m.
- Fuel per meter: L/h divided by m/h, L/m.
- Fluid loss: 100 minus return percentage, percentage points.
- Injection pressure/flow: bar·min/L (proxy, not physical hydraulic resistance).
- Prior mean, median and population standard deviation for penetration, torque, vibration and fuel; 2.5 m configurable window, previous completed intervals only, same machine and borehole, earlier timestamp. No current/future observations. Standard deviation omitted with fewer than two observations; missing ratios omitted rather than zero-filled.

## Physical model
A = π/4 × (0.096² − 0.0635²) = 0.0040713077295 m². MSE = (F/A + 2πNT/(Av))/1e6, with F in N, N in rev/s, T in N·m, v in m/s. MSE in MPa equals MJ/m³ numerically. Estimated UCS = 0.02 × MSE. Geometry and factor from workbook Paramètres; not field calibrated. Classes configured in config/hardness.json: boundaries 5, 25, 50, 100 MPa; lower inclusive. Classification uses unrounded UCS. Positive penetration, rotation, thrust and torque required; otherwise result unavailable. Unknown machine geometry also unavailable. Operating state is a heuristic, not verified machine status.

## Verification
26 tests passed (17 regression + 9 new cases). Offline comparison via scripts/verify_hardness.py against actual workbook: 635/635 available; MSE MAE 0.253133 MJ/m³, maximum 0.498928; UCS MAE 0.024574 MPa, maximum 0.049962; 634/635 class matches. One discrepancy: SD-P8-002 at 40.5–41 m, unrounded UCS 4.975176 versus stored 5.0; our class Très tendre versus workbook Tendre. Reference labels are read separately only for offline verification. These errors measure agreement with synthetic formulas, not geological accuracy.

## Run
From project root after `python -m pip install -e ".[test]"`:

```bash
python -m pytest -q
python -m drillx.presentation.replay data/drilling.xlsx --timezone Africa/Casablanca --delay 1
python scripts/verify_hardness.py data/drilling.xlsx --timezone Africa/Casablanca
```

## Limitations and decisions
Python 3.13 environment tested; workbook not bundled. Timezone assumed for replay. Rolling history scans repository per measurement; suitable for MVP, not large production streams. Window is depth-based and equally weights overlapping prior intervals, not length-weighted. No gap reset or explicit machine state telemetry. Missing required raw fields are still rejected by Phase 2 validation. Only configured DEMO geometry is supported by the default estimator. No validated safety limits, real machine connection or laboratory UCS calibration. New sensor registration remains generic; new derived features require code and future ML models require retraining. Phase 5 not started.
