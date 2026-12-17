# Task 2 — Spectral gamma log: platform compatibility test

Implementation spec for the DrillX hackathon. Written from what was actually found in the sample file `S5_UP.tfd`. Anything not verified is marked **(verify)**.

---

## 1. Goal (from the task text)

Check that the future platform can:

1. **Open** the acquisition file (compatibility / connectivity).
2. **Visualize** the data, ideally in real time.
3. **Apply standard corrections and processing** before export.
4. **Export** images and `.xyz` files.
5. **Preserve the spectral information** (do not reduce everything to one GR curve).

Equipment named in the brief: Mount Sopris QL40-SGR-2G (spectral gamma probe). It records the full gamma energy spectrum, from which K, U and Th are computed.

---

## 2. What the sample file contains

| Item | Value |
|---|---|
| File | `S5_UP.tfd` (three uploads were byte-identical) |
| Size | about 17.5 MB, of which only about 2.02 MB is real data; the rest is `0xFF` filler (pre-allocated) |
| Run | one hole, one up-log (`UP`), depth 22.87 m → 0 m |
| Samples | 460 records, 5 cm depth step (458 of 459 steps are exactly −0.05 m, one is −0.025 m) |
| Time | 25 March 2026, about 15:26 → 15:37, 0.5 s time sampling |
| Header | about 7 KB of readable text, then binary records |
| Tool stack in header | GO4 + SGR40 + PLUG-40 (consistent with the QL40-SGR-2G; confirm software name **(verify)**) |
| Folder in header | `Diagraphie Youssoufia\S1099` (hole ID unclear: S5 or S1099 **(verify)**) |

### 2.1 Channels declared in the header (17)

| # | Channel | Unit | Meaning | Decoded? |
|---|---|---|---|---|
| 1 | Time | s | Time of reading | Yes (SYSTEMTIME in each record) |
| 2 | LiveTime | s | Detector counting time | **No** |
| 3 | DeadTime | s | Detector busy time | **No** |
| 4 | Counts | – | Total counts in the interval | **No** |
| 5 | Spectrum | – | Counts per energy channel (blob) | **No** |
| 6 | K | % | Potassium | Yes (stored as Bq/kg, converted) |
| 7 | U | ppm | Uranium | Yes (Bq/kg, converted) |
| 8 | Th | ppm | Thorium | Yes (Bq/kg, converted) |
| 9 | A1 | – | Internal fit parameter | Not needed |
| 10 | Chi2 | – | Spectral-fit quality | Name located, value not extracted |
| 11–13 | K / U / Th error | same | Statistical uncertainty | Yes |
| 14 | GR | API | Total gamma = Counts ÷ LiveTime × calibration factor (about 0.5998 in header **(verify)**) | **No** (derived from channels 2 and 4) |
| 15 | Speed | m/min | Probe speed | **No** |
| 16 | ToolPowerVoltage | V | Probe supply | **No** |
| 17 | ToolPowerCurrent | mA | Probe supply | **No** |

Depth is not a numbered channel; it is stored as a `float64` at 16 bytes before each record's timestamp (a duplicate appears 8 bytes before **(verify)**).

### 2.2 Conversion factors found in the header

| Curve | Raw unit in file | Factor | Result |
|---|---|---|---|
| K | Bq/kg | × 0.003165 | % |
| U | Bq/kg | × 0.081 | ppm |
| Th | Bq/kg | × 0.2457 | ppm |

Energy windows declared in the header **(verify)**: K about 1.37–1.57 MeV (K-40 at 1.46), U about 1.66–1.86 MeV (Bi-214 at 1.76), Th about 2.41–2.81 MeV (Tl-208 at 2.61).

Logger default display: tracks GR (0–250 API), K (blue), U (green), Th (red).

---

## 3. Binary layout (reverse-engineered)

```
[ text header  ~7142 bytes ]   INI-style: channels, calibration, display settings
[ binary records ... ]         460 records, fixed spacing 4378 bytes
[ 0xFF filler   ~15 MB ]       unused pre-allocated space
```

Per-record facts found so far:

- Record spacing is exactly **4378 bytes** (459 of 459 gaps).
- Each record contains a Windows `SYSTEMTIME` structure: 8 × `uint16` = year, month, day-of-week, day, hour, minute, second, millisecond.
- Depth: `float64` at `timestamp_offset − 16`.
- Named values are serialized objects. Pattern for K/U/Th and their errors:

```
"SgrProc" 00 00 00 00 <1 byte index> 00 00 00 <name>  05 00 00 00 "Bq/kg" 00 00 00 00 <float64 little-endian>
```

- The `Spectrum` blob and the count/time channels are in the same records but **not decoded yet**. This is the top priority of the work (see section 8).

**Live acquisition note:** the file is pre-allocated at constant size, so file size and modification time are not reliable change signals. A live watcher must detect new records by checking whether the next 4378-byte block is still `0xFF` filler.

---

## 4. Reference parser (tested on `S5_UP.tfd`)

```python
import re, struct
import numpy as np
import pandas as pd

BQ_TO = {"K": 0.003165, "U": 0.081, "Th": 0.2457}   # Bq/kg -> %, ppm, ppm (header)
REC = 4378

# SYSTEMTIME with plausible fields. Adjust the year bytes for other years (2026 = EA 07).
TS_PAT = re.compile(
    rb"\xea\x07\x03\x00[\x00-\x06]\x00[\x01-\x1f]\x00[\x00-\x17]\x00"
    rb"[\x00-\x3b]\x00[\x00-\x3b]\x00[\x00-\xff][\x00-\x03]"
)
NAMES = ["K", "U", "Th", "K-Error", "U-Error", "Th-Error"]

def parse_tfd(path):
    d = open(path, "rb").read()
    ts = np.array([m.start() for m in TS_PAT.finditer(d) if m.start() > 9000])
    chi = [m.start() for m in re.finditer(b"Chi2", d)][1:]
    rows = []
    for c in chi:
        seg = d[c - 20:c + REC - 20]
        r = {}
        for n in NAMES:
            m = re.search(
                b"SgrProc\x00\x00\x00\x00.\x00\x00\x00" + re.escape(n.encode())
                + b"\x05\x00\x00\x00Bq/kg\x00\x00\x00\x00", seg, re.S)
            if m:
                r[n] = struct.unpack_from("<d", seg, m.end())[0]
        t = ts[(ts > c) & (ts < c + REC)]
        if len(t) == 0 or "K" not in r:
            continue
        y, mo, _, dd, h, mi, s, ms = struct.unpack_from("<8H", d, t[0])
        r["time"] = pd.Timestamp(y, mo, dd, h, mi, s, ms * 1000)
        r["depth_m"] = struct.unpack_from("<d", d, t[0] - 16)[0]
        rows.append(r)
    df = pd.DataFrame(rows)
    df["K_pct"] = df["K"] * BQ_TO["K"]
    df["U_ppm"] = df["U"] * BQ_TO["U"]
    df["Th_ppm"] = df["Th"] * BQ_TO["Th"]
    return df
```

### Test vectors (use as unit tests)

| Check | Expected |
|---|---|
| Records parsed | 460 |
| Depth range | 0 → about 22.866 m, step −0.05 m |
| First record (raw, Bq/kg) | K ≈ 313.26, U ≈ 92.12, Th ≈ 4.87 |
| First record (converted) | K ≈ 0.99 %, U ≈ 7.5 ppm, Th ≈ 1.2 ppm |
| Uranium zones | about 6–10.5 m and 14.5–18.5 m, peak about 160 ppm near 16 m |
| Potassium peak | about 4.7 % near 17 m |
| Thorium peak | about 53 ppm near 16.2 m |

---

## 5. Platform design

```
 file / stream
      |
 [1 Reader]  parse_tfd()  ->  canonical table + spectra array
      |
 [2 Store]   Parquet (curves) + NPZ/HDF5 (spectra), keyed by hole_id + run + depth
      |
 [3 Process] QC flags -> despike -> smoothing -> depth shift -> optional re-derivation
      |
 [4 View]    live tracks (WebSocket) + spectrum heat map + QC panel
      |
 [5 Export]  PNG/PDF, .xyz, LAS 2.0 (optional), spectra (NPZ/CSV)
```

Suggested stack: Python backend (FastAPI + WebSocket), Pandas/NumPy/SciPy, Plotly or a lightweight JS chart library in the browser.

### 5.1 Canonical data model

| Field | Type | Note |
|---|---|---|
| `hole_id` | str | Must come from the user if not reliable in the file |
| `run_id` | str | e.g. `UP`, `DOWN` (one hole can have several runs) |
| `depth_m` | float | Positive downward |
| `time` | datetime | |
| `GR_API`, `K_pct`, `U_ppm`, `Th_ppm` | float | |
| `K_err`, `U_err`, `Th_err` | float | |
| `counts`, `live_s`, `dead_s` | float | Once decoded |
| `spectrum` | float[n_channels] | Stored apart, indexed by row |
| `qc_flag` | int | Bit flags: spike, low-live-time, bad-chi2, fast-speed |

---

## 6. Features to implement

### 6.1 Visualization (real-time replay)

- Four side-by-side tracks sharing one depth axis: **GR | K | U | Th**, with error bands on K, U and Th.
- Depth axis increasing downward, 0 at top.
- Spectrum panel: heat map (depth × energy) and a single spectrum at the selected depth.
- QC panel: Chi2, speed, live-time and flags.
- **Live mode:** a replay generator emits records at the real 0.5 s rate (with a speed multiplier slider) over WebSocket; the chart appends points. A second mode watches a growing file using the `0xFF` check in section 3.

### 6.2 Standard corrections and processing

Implement in this order and keep the raw data untouched (processing creates new columns):

1. **QC flags:** non-finite values, negative concentrations, high Chi2, probe speed above the recommended limit (**verify** limit with the tool manual).
2. **Count rate:** `cps = Counts / LiveTime` (this accounts for dead time). Needs channels 2 and 4 decoded.
3. **Despike:** Hampel filter or median filter (window of 5–7 samples).
4. **Smoothing:** moving average or Savitzky–Golay, window defined in metres (for example 0.25 m = 5 samples), not in samples.
5. **Depth shift:** user-set offset in metres, and alignment of UP vs DOWN runs by cross-correlation.
6. **Environmental corrections (optional, later):** borehole diameter, fluid and casing, if the parameters are provided.
7. **Optional re-derivation of K/U/Th** from the spectrum by window stripping, to prove the spectrum is usable. Compare with the file's own K/U/Th.

### 6.3 Export

| Output | Content |
|---|---|
| **PNG / PDF** | The four-track log, plus the spectrum heat map |
| **`.xyz`** | One line per sample: `X Y Z value(s)`. For a vertical hole: `X = collar X`, `Y = collar Y`, `Z = collar elevation − depth`. Columns: `X Y Z GR K U Th`. Confirm the exact format with the organizers. |
| **LAS 2.0** | Optional, for use in standard log software |
| **Spectra** | NPZ or CSV, one row per depth sample |

Collar coordinates are not in the file, so the export form must ask for them.

---

## 7. Test plan and acceptance criteria

| # | Test | Pass condition |
|---|---|---|
| 1 | Open `S5_UP.tfd` | 460 records, no crash, test vectors in section 4 match |
| 2 | Re-open an empty/filler-only file | Clear error, no crash |
| 3 | Visual check against Logger | Curves overlay the Logger display (same shapes, same peaks) |
| 4 | Live replay | Chart updates smoothly at 1× and at 10× |
| 5 | Despike and smoothing | Raw curve still available; processed curve smoother; sample count unchanged |
| 6 | Export `.xyz` | Row count = sample count; Z = collar elevation − depth; opens in a text editor and in GIS/3D software |
| 7 | Export PNG/PDF | Readable tracks, axis labels, units, hole and run in the title |
| 8 | Spectrum preserved | After processing and export, the spectrum array is bit-identical to the one in the file |

---

## 8. Work plan

| Step | Task | Depends on |
|---|---|---|
| 1 | Run the reference parser, build the canonical table, add unit tests | – |
| 2 | **Decode Counts, LiveTime, DeadTime, GR, Speed and the Spectrum blob** (inspect the record bytes after the SgrProc objects; try int16/int32/float32 arrays whose length matches the channel count in the header) | Step 1 |
| 3 | Static viewer: four tracks, error bands | Step 1 |
| 4 | Processing pipeline and QC flags | Step 2 |
| 5 | Live replay over WebSocket; growing-file watcher | Step 3 |
| 6 | Exports (PNG/PDF, `.xyz`, optional LAS) | Steps 3–4 |
| 7 | Spectrum heat map and window-stripping check | Step 2 |
| 8 | Compatibility report: what worked, what did not, what the acquisition software should export | All |

---

## 9. Open questions (ask the organizers)

1. Which acquisition software wrote the `.tfd` file, and can it export LAS/CSV to validate the decoding?
2. What is the hole ID: S5 or S1099?
3. Exact `.xyz` column layout expected.
4. How will live data reach the platform (file that grows, network stream, manual upload)?
5. Collar coordinates (X, Y, Z) for the logged hole.
6. Is a DOWN run (or other runs) available for the same hole?
7. Are borehole diameter, fluid and casing known, for environmental corrections?

---

## 10. Known risks

- The format is proprietary and reverse-engineered from one file. Another file from a different tool configuration may use different offsets. Treat the parser as a prototype and validate it on a second file.
- The year bytes in the `SYSTEMTIME` pattern are hard-coded for 2026.
- The raw spectrum is not decoded yet, so the "preserve spectral information" requirement is not demonstrated until step 2 is done.
