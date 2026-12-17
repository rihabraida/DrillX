# DrillX — Integrated exploration workspace

A local, unified exploration application assembled from the three team repositories.
The scientific engines, trained machine-learning artifacts, original datasets and archived experimental outputs remain intact. The new workspace adds a single navigation, project selector, asynchronous planning jobs, measured assay snapshots, review decisions, and reports.

## Start

Use Python **3.12** (3.13 is also suitable if all dependencies have compatible wheels).
No Node.js, npm, external database, cloud API or HPC account is required.

Linux / macOS:
```bash
cd DrillX
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python start.py
```

Windows PowerShell:
```powershell
cd DrillX
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python start.py
```

Open **http://127.0.0.1:8765** if the browser doesn't open automatically.
Use Ctrl+C in the terminal to stop the local services. Ports 8765, 8766 and 8767 must be free.
Use a WebGL-capable browser for the voxel explorer. No internet connection is required once dependencies are installed.

The launcher creates missing legacy data directory links; on a system that cannot create symbolic links, it copies the canonical data folders. The data source in `data/` is authoritative. The separate Python processes deliberately avoid collisions between the original modules named `drillx`, `estimation` and `optimization`.

## Presentation flow

1. **Projects** — Select silver or phosphate. Review the supplied historical results.
2. **Intelligent planning** — Choose one of three modes:
   - Historical optimization: original Hybrid GP, Greedy width 1 + Branch-and-Bound. Silver can use the original parallel exact solver on Linux/macOS. Windows uses serial exact search. Phosphate exact refinement has a 25-second limit and must not be advertised as globally optimal unless the result explicitly certifies it.
   - Historical replay: reveal actual archived hole assays by batches, with MI or IVR; compare held-out RMSE and coverage over rounds. Fixed-kernel conditioning is the default. The final replay volume is reconstructed from measured training holes and the selected updates.
   - New batch planning: use actual measured assays and a uniform candidate grid. Propose virtual holes using MI or IVR. Default geometry uses the supplied dataset; the optional hull constraint limits extrapolation. An overly coarse grid or a large minimum spacing can yield no eligible candidate. Reduce spacing or adjust the geometry and rerun. No new geological grades are simulated.
3. **Review** — Record a geologist's approval or revision request with notes. These are local review records, not authorization to execute physical drilling.
4. **Live monitoring** — Start a historical Excel drilling replay, pause/resume/reset or inject a simulated fault. Original API, trained lithology and anomaly models, safety-rule logic, session history and WebSocket transport are preserved. This is an independent example dataset and **not** a validated machinery control or safety system.
5. **Geophysical logging** — Upload TFD/CSV or an Excel workbook with depth, K, U and Th, open the S5 sample, or calibrate and digitize plot images using reviewed K/U/Th traces. Inspect and correct the curves, explore lithology / P₂O₅ / interval predictions, then download a global survey report with an automatic header, final results, interpretation, conclusions, depth-aligned plots, prediction charts and original source images. The optional text is already filled from the applied results. An example PDF is available in Generate without entering report data. Reports export as printable A4/PDF or portable HTML; digitization calibration and source images remain in the result ZIP.
6. **3D modeling** — Explore reference / fixed reduced / refitted fields; select actual progressive models, rotate, zoom, adjust clipping, grade filter, visible collars and uncertainty fields. Original scientific grid and display voxels are distinct.
7. **Reports** — Access the real archived charts and tabulated model/optimizer benchmarks, review records and export a JSON summary. Browser Print → Save as PDF provides a local report.

### Progressive measured-data update

For a future campaign, collect an initial measured dataset and import it under New batch planning → Import validated cumulative measurements. Supply **two CSV files**: composites and collars, in the same format as the official inputs. Silver grade column: AG_GT; model elevation Z_M. Phosphate grade column: BPL; model elevation Z_FLAT_M. Required collar fields: HOLE_ID, X_M, Y_M, TOTAL_DEPTH_M. Required composite fields: HOLE_ID, FROM_M, TO_M, X_M, Y_M, positive grade, model elevation. Include all known, validated measurements; don't submit fabricated grades or replace laboratory assays with uncalibrated log readings.

After drilling and validating a selected batch, submit the next cumulative measured snapshot and select it in the planner. Each version is immutable and saved separately. The new batch planner fits the existing Hybrid GP to the selected data snapshot. This is a deliberate manual handoff; the demo drilling workbook and logging acquisition are unrelated to the Ag/BPL data and cannot be automatically merged by ID. No automatic machine STOP or autonomous geological approval is implemented.

## Structure

```
DrillX/
  frontend/                    Unified dark dashboard and navigation
  backend/                     FastAPI orchestration and runner adapter
  modules/
    planning/
      retrospective/           Existing campaign GP and search
      prospective/             Sequential acquisition GP, design and replay
    drilling/                  Original monitoring package, trained jobs and configs
    diagraphie/Diagraphie/     Original spectral gamma server and processing
  data/
    silver/
    phosphate/
    drilling/
    diagraphie/
  database/                    Runtime review/monitoring/logging/assay snapshots
  results/                     Outputs of new runs, isolated by run ID
  benchmarks/                  Integration verification and archive index
  start.py
  requirements.txt
```

The original planning engines have different posterior implementations and import namespaces. They are preserved as separate packages to avoid changing the validated algorithms. Shared exact-duplicate input datasets were consolidated. Original benchmark scripts and result archives stay within their corresponding engine because they use relative paths.

### Logging integration

Open **http://127.0.0.1:8765/#logging**, or select **Geophysical logging** in the sidebar. The embedded workflow uses compact step navigation, while the platform sidebar controls the other modules. Switching sections keeps the loaded acquisition and pending corrections available.

`start.py` starts the logging service on port 8767 with `--data-dir database/diagraphie`. Acquisitions and their history stay there; the reusable predictor is saved at `database/diagraphie/.models/active.json`. The launcher seeds it from `data/diagraphie/trained_model.json` only when no saved predictor exists, preserving the trained model from the current Diagraphie workspace and its workbook provenance. Existing logging records remain readable. The server explicitly allows embedding by the local workspace on port 8765; direct standalone starts keep embedding disabled.

The source data link points to `data/diagraphie`, including the current normalized F1 training reference. See `modules/diagraphie/Diagraphie/README.md` for supported corrections, prediction behavior and exports. Its standalone startup instructions use module-local storage; `--data-dir` selects the platform storage instead.

To replace the platform's saved predictor with another reference workbook:

```sh
cd modules/diagraphie
python -m Diagraphie.scripts.train_model /path/reference.xlsx --data-dir ../../database/diagraphie
```

## Provenance and boundaries

- Source projects: DrillX_Team_Historical_Comparison(1), DrillX-part3_1, DrillX-Diagraphie.
- In the supplied silver archive and integration rerun, minimum retained cardinality is 15 of 20, with the same five holes removed. Certification is for the fitted GP under active tolerances, not confirmation of the true orebody or future campaign success.
- New results never overwrite archived validation. Run outputs and logs are saved under results/<run-id>.
- The monitoring and logging services remain embedded local tools with harmonized styling, rather than rewrites of the scientific UI. They keep their original operational and geophysical controls. The workspace shell plus embedded services run on loopback only; this build is not hardened for public or multi-user production deployment.
- The logging integration has been checked in Chromium at desktop and mobile widths, including sidebar navigation, correction previews, prediction refresh and downloads. Other module verification remains as recorded in benchmarks/INTEGRATION.md.
- No virtual environment, Toubkal scripts, temporary caches or generated test sessions are included.

See benchmarks/INTEGRATION.md for the verified run outcomes and archive locations.
