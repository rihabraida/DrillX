# DrillX — Situation 2: additional boreholes

This standalone folder retains the **original team anisotropic Hybrid GP (RBF + Matérn 1.5)** and the original sequential acquisition design. It starts with measured boreholes and scores whole candidate holes via **Integrated Variance Reduction (IVR)** or **Mutual Information (MI)**. The existing-campaign Greedy + Branch-and-Bound is in Situation 1, where a fully measured reference is available; it is not an appropriate certificate for unmeasured grades.

## Run in PowerShell from this folder

```powershell
python -m pip install -r requirements.txt
python main.py simulate --dataset silver --initial 5 --rounds 11
python main.py simulate --dataset phosphate --initial 15 --rounds 5
```

Defaults: batch size 1, seed 42, fold 1, IVR and MI, fixed kernel fit on initial known holes, target 80% reduction of initial mean latent variance. After each selection the newly revealed grades update the posterior. The historical test fold is untouched by selection. `--rounds` is a maximum, not a requirement; the algorithm can stop earlier. Use `--methods ivr` or `--methods mi` to run just one. `--update refit` enables the original team's hyperparameter refit option; fixed is the original stable covariance-audited default. `--no-voxels` skips export and `python main.py voxels --dataset silver` regenerates from saved decisions.

## Open included results (no rerun needed)

```powershell
ii benchmarks/silver/historical_benchmark.png
ii benchmarks/phosphate/historical_benchmark.png
ii results/silver/simulation/historical_benchmark.png
ii results/silver/voxels/ivr/views/voxel_viewer.html
ii results/silver/voxels/mi/views/voxel_viewer.html
ii results/phosphate/voxels/ivr/views/voxel_viewer.html
ii results/phosphate/voxels/mi/views/voxel_viewer.html
ii benchmarks/silver/summary.csv
ii benchmarks/phosphate/summary.csv
```

Each viewer uses true regular 3D cells: initial versus after-selection estimated grade, uncertainty and grade difference; axes in actual metres, collar IDs and hover coordinates, different markers for initial/added/held-out/other holes, zoom, rotation, top view, grade filter and cutaway. The physical phosphate display interpolates the supplied historical flattened geometry within its 3D hull; it is provisional. `blocks.csv` and `blocks.vti` can be loaded for analysis/ParaView. These shared-envelope cell-center predictions include extrapolation outside the individual training-hull flags. Viewer markers depict collar positions, not surveyed downhole paths.

## Benchmark evidence

`benchmarks/silver/` and `benchmarks/phosphate/` compare random, farthest-first, maximum variance, IVR, MI and beam on the same initial set, held-out test fold, candidate geometry, fixed initial kernel, budget and stopping rule per dataset. Raw logs, selections, split and covariance audits are included. Summary reports final held-out RMSE/MAE, interval calibration and width, added holes/metres, total selection time and latent variance reduction. Terminal borehole counts may differ because the target stop is active; compare curves at common counts as well as terminal costs.

```powershell
python main.py benchmark --dataset silver --initial 5 --rounds 11
python main.py benchmark --dataset phosphate --initial 15 --rounds 5
```

Silver, one historical replay: IVR adds 5 to reach 80.43% reduction (10 holes, RMSE 3.27 g/t); MI adds 6 to reach 81.44% (11 holes, RMSE 2.93 g/t). Farthest-first is also competitive; random adds 7 with higher RMSE. Observed interval coverage is below nominal, so the 80% rule does not imply proven predictive accuracy or optimality. Phosphate: with 15 initially and five more, IVR reduces mean latent variance by 36.17% and MI by 33.47%; their RMSEs are 14.88 and 15.42 BPL percentage points. Neither reaches target; the run ends at its round limit. Historical stratigraphic alignment and candidate geometry are known in this replay and would not automatically be available in a new field. This is not an approved geological planning decision. The silver expanded estimator benchmark is included in Situation 1 rather than duplicated here.

## Plan new candidate positions (without pretending to know future grades)

The original team planning mode also remains available, using only measured grades and hypothetical candidate sampling trajectories:
```powershell
python -m optimization.run --mode plan --dataset silver --model Hybrid --methods mi --batch-size 5 --target-reduction 0.8 --inside-hull
```
For actual campaigns, supply your measured composites/collars via `--composites` and `--collars`, candidate spacing, domain and depth. This is a provisional plan; actual geological/access constraints need expert approval. The original `optimization.update` module can append newly measured holes into a new folder without overwriting inputs. Run its `--help` for arguments. Never reveal future assays to the acquisition algorithm.

## Organization

- `estimation/`: team GP.
- `optimization/`: team candidate geometry, acquisition, update, replay; new viewer adapter.
- `data/`: standalone copy of silver and phosphate datasets.
- `benchmarks/`: isolated comparison reports, no alternative default pipeline.
- `geological_model/`: physical cell and browser/VTK export.
- `results/`: precomputed IVR/MI selections and voxel models.

No revised prospective-safe estimator, adaptive phosphate or historical model variants are deployed. This preserves the team's approach, rather than claiming to have resolved its limitations.

## Historical comparison with the certified 15-hole optimum (silver)

This is a separate benchmark; the original sequential simulation and real planning modes are unchanged.

```bash
python main.py historical-comparison --dataset silver --initial 5 --seeds 42 43 44 45 46 47 48 49 50 51
```

For each of the ten initial sets, IVR and MI acquire one hole at a time. Acquisition fits a Hybrid GP using **only the five initial measured holes**, then conditions on each revealed hole with the kernel held fixed. The candidate selector receives geometry only. It never receives the full-campaign kernel, the reference grade map, unseen grades or the preservation evaluator's results.

After recording each complete path, the evaluator conditions the **archived fitted 20-hole kernel** on each acquired subset, on the same 720 grid points, and measures all six Situation 1 criteria. It identifies the first prefix that satisfies them simultaneously. This isolates subset selection quality from hyperparameter differences and allows comparison to the 15-hole certificate. The evaluator reproduces the saved certified subset metrics before running. It does not claim that the initial-only fitted GP itself passes the same limits. Unlike the original held-out simulation, all 20 holes here are candidate boreholes; this is a map-preservation benchmark, not independent prediction validation or a stopping rule available in a new field.

Results in `benchmarks/historical_silver/`:
- `summary.csv`: aggregate first-passing counts, optimality gaps, metres and acquisition scoring time.
- `runs.csv`: initial sets, selected subsets, first passing metrics, and the 80% uncertainty target for comparison on this common grid and candidate pool.
- `trajectories.csv`: every prefix, pass/fail and failed constraints, acquisition gains and variance reduction.
- `comparison.png`, `preservation_curves.png`: distribution and metric curves.
- `settings.json`: assumptions, seeds, exact reference kernel parameters and tolerances.

The reference source and archived settings/certificate are included for standalone execution of this benchmark. Selection time excludes fitting, conditioning and evaluation. A score of 15 matches the certified minimum cardinality; it need not identify the exact same subset. A score above 15 is a heuristic optimality gap, not a new global optimum.
