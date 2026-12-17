# DrillX — Situation 1: reduce an existing campaign

This standalone folder uses the original **team Hybrid Gaussian Process (anisotropic RBF + Matérn 1.5)**, with the original team log-grade transformation and fitted hyperparameters. The primary search is **Greedy + Branch-and-Bound** (width=1 greedy incumbent, then exact cardinality search using monotone posterior-variance pruning). The block covariance downdate speeds evaluation without refitting each candidate. All original team preservation limits are retained.

## Run in PowerShell from this folder

```powershell
python -m pip install -r requirements.txt
python main.py optimize --dataset silver
python main.py optimize --dataset phosphate --seconds 25
```

Silver searches to completion by default. For phosphate, 25 seconds is the default *exact-refinement* budget (fitting + greedy + verification take additional time). Increase it, e.g. `--seconds 120`, or use `--seconds 0` for an unlimited search; full certification of 53 holes may be impractically expensive. A timeout yields a directly checked feasible incumbent, **not a proven minimum**. Specify `--no-voxels` to skip display export. Regenerate displays afterward with `python main.py voxels --dataset silver` (or phosphate).

## Included results: no need to rerun

```powershell
ii benchmarks/estimation_silver/comparison_report.html
ii benchmarks/optimization_silver/runtime.png
ii benchmarks/optimization_silver/preservation.png
ii benchmarks/optimization_phosphate/comparison.png
ii results/silver/voxels/views/voxel_viewer.html
ii results/phosphate/voxels/views/voxel_viewer.html
Get-Content results/silver/optimization/selection.json
Get-Content results/phosphate/optimization/selection.json
Get-Content results/phosphate/optimization/refit_check.json
```

The 3D browser viewer has a field selector (full campaign, reduced fixed-kernel, reduced refitted, uncertainty and differences), common color scales, X/Y/Z axes in metres, borehole collars with IDs and hover coordinates, top view, rotation, zoom, a minimum-grade display filter and corner cutaway. It opens offline; WebGL is required. Each voxel has a CSV cell record and optional ParaView-compatible `blocks.vti` (true regular 3D cells, not surface stacks). Predictions refer to cell centers. Vertical exaggeration is a display control. Training hull flags identify extrapolation. The physical phosphate display uses a provisional interpolation from historical physical coordinates to the supplied flattened coordinates, restricted to their 3D hull; this does not validate the shape of geological boundaries.

## Benchmarks and choice

- `benchmarks/estimation_silver/`: original expanded repeated whole-borehole CV study; model selection report, point metrics, calibration, per-hole predictions, folds and diagnostic CSVs. RBF interpolation has the best point RMSE (3.456 g/t), vs Original Hybrid 3.835 g/t, R² .912 and 93.6% nominal 95% coverage. Ordinary Kriging is a competitive probabilistic comparator. Hybrid is the selected compatible GP: provides a covariance for KL, downdate and sequential information gain; no eligible GP challenger satisfied the 5% RMSE improvement, 90% coverage and fold-wins rule. N/A means no native predictive distribution, **not** poor accuracy. The comparison uses repeated partitions of the same 20 holes; no independent new-site validation.
- `benchmarks/optimization_silver/`: direct vs fast paired evaluation, greedy, beam, swaps, random and exhaustive subsets, preservation plots and checked certificate coverage. Greedy fast found the same 15 as direct at about 10x speed on the archived run; full search certificate establishes no smaller passing fixed-reference subset. Runtime depends on hardware.
- `benchmarks/optimization_phosphate/`: original team's log-BPL reference benchmark, 53 holes; matched limited-depth timing (approximately 136x downdate speedup in the saved test), greedy found 35, beam width 2 found 33. Beam is only a comparator, not the selected pipeline; timings for a limited prefix are not complete exact-search timings. The current 25-second greedy + B&B run retains 35, passes fixed-reference limits, is **not certified**, and fails independent refit KL and map-RMSE limits. This is exploratory map preservation, not a safe reduction recommendation. The supplied historical flattened coordinates used the whole site, so this does not establish new-site prediction accuracy.

Re-run benchmarks (can take minutes):
```powershell
python main.py benchmark-estimation --dataset silver --workers 4
python main.py benchmark-optimization --dataset silver --repeats 3
python main.py benchmark-optimization --dataset phosphate --repeats 1
```
The production run does not import the competing estimators in `benchmarks/estimation_study/`.

## Preservation limits and current run

Mean pointwise KL ≤ 0.1 nats; relative global mean-grade change ≤ 10%; normalized voxel/map RMSE ≤ 10%; mean latent variance ratio ≤ 1.25; local p95 variance ratio ≤ 1.5; maximum local variance ratio ≤ 3. These are the team's limits (not a blanket 90% prediction accuracy claim). The optimization certificate applies to the original fixed-reference grid and fixed kernel only. Independent refitting is a separate check. Display voxels are a finer grid and not used for the certificate.

Silver: 20 → 15; removed AG02, AG05, AG08, AG09, AG12; 600 m avoided, map NRMSE 1.25%, mean variance +8.3%; refit passes. Phosphate: 53 → 35 in the time-limited run, 844.4 m avoided; fixed map NRMSE 4.69%; refit map NRMSE 20.93% (fails). No global minimum claim for phosphate.

## Organization

- `estimation/`: team estimator and exact fixed posterior.
- `optimization/`: original search, downdate, B&B, phosphate adapter and workflow.
- `data/`: local silver and phosphate inputs; separate copies enable standalone operation.
- `geological_model/`: physical cells, VTK, interactive viewer.
- `benchmarks/`: reproducible comparison tools and saved results, not alternative production pipelines.
- `results/`: latest selection, per-grid predictions, separate refit criteria, and voxel exports.

No adaptive estimation, revised raw-phosphate estimator, or old dashboard is in the runnable project. The only search modification is optional timeout handling around the team's exact refinement; visualization and launchers are new adapters.
