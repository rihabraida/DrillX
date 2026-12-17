#!/usr/bin/env python3
"""Generate a reproducible, explicitly synthetic DrillX upload example.

Uses only the Python standard library. Nothing is inferred from or copied from
the real S5 acquisition. These simplified signals are for interface testing.
"""
import csv
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import random
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "source" / "examples"
NAME = "SYNTHETIC02_UP"
SEED = 20261216
SAMPLES = 301
CHANNELS = 512
GR_FACTOR = 0.599799


def peak(value, centre, width):
    return math.exp(-0.5 * ((value - centre) / width) ** 2)


def poisson(rng, mean):
    """Small-mean Poisson sampler for nonnegative integer channel counts."""
    limit, product, count = math.exp(-mean), 1.0, 0
    while product > limit:
        product *= rng.random()
        count += 1
    return max(0, count - 1)


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def generate():
    rng = random.Random(SEED)
    start = datetime(2026, 3, 26, 9, 0, 0)
    measurements, spectra, rebinned, anomalies = [], [], [], []
    for sample in range(SAMPLES):
        depth = round(15 - sample * 0.05, 2)
        k = round(max(0.05, 0.8 + 1.5 * peak(depth, 12.2, 0.8)
                      + 0.18 * math.sin(depth * 1.7) + rng.gauss(0, 0.055)), 6)
        u = round(max(0.1, 3 + 27 * peak(depth, 9, 1.0)
                      + 13 * peak(depth, 3.8, 0.55) + rng.gauss(0, 0.4)), 6)
        th = round(max(0.1, 6 + 19 * peak(depth, 5.8, 0.9)
                       + 2 * math.sin(depth * 0.7) + rng.gauss(0, 0.45)), 6)
        live = round(1.48 + rng.uniform(-0.008, 0.008), 6)
        dead = round(1.5 - live, 6)
        # A deliberately simplified signal mixture, not an instrument response
        # model or a geological interpretation. Channel indices are not energy.
        weights = [0.12 * math.exp(-channel / 65)
                   + k * 0.12 * peak(channel, 245, 9)
                   + u * 0.022 * peak(channel, 295, 11)
                   + th * 0.025 * peak(channel, 440, 13)
                   for channel in range(CHANNELS)]
        expected_counts = (30 + 12 * k + 4 * u + 3 * th) / GR_FACTOR * live
        scale = expected_counts / sum(weights)
        raw = [poisson(rng, weight * scale) for weight in weights]
        counts = sum(raw)
        gr = round(counts / live * GR_FACTOR, 8)
        row = {"sample": sample, "depth_m": depth,
               "timestamp": (start + timedelta(seconds=sample * 1.5)).isoformat(timespec="milliseconds"),
               "GR_API": gr, "K_pct": k, "U_ppm": u, "Th_ppm": th,
               "K_pct_err": round(max(0.05, k * 0.08), 6),
               "U_ppm_err": round(max(0.3, u * 0.08), 6),
               "Th_ppm_err": round(max(0.4, th * 0.1), 6),
               "chi2": round(rng.uniform(0.3, 1.6), 6), "speed_m_min": -2.0,
               "counts": counts, "live_s": live, "dead_s": dead,
               "voltage_V": round(rng.uniform(119.5, 120.5), 4),
               "current_mA": round(rng.uniform(46, 50), 4), "data_origin": "synthetic"}
        for target, field, value, description in [
            (60, "K_pct", -0.4, "Negative potassium reading; practise a manual replacement."),
            (100, "U_ppm", "", "Missing uranium reading; filters must preserve this gap."),
            (120, "GR_API", round(gr * 4, 8), "Isolated gamma transcription spike; detector counts remain unchanged."),
            (180, "chi2", 9.0, "High fit-quality statistic; expected to trigger the default Chi² flag."),
            (210, "speed_m_min", 8.0, "Erroneous speed diagnostic; expected to trigger the default speed flag."),
        ]:
            if sample == target:
                anomalies.append({"sample": sample, "depth_m": depth, "field": field,
                                  "injected_value": value if value != "" else None,
                                  "reference_value": row[field], "description": description})
                row[field] = value
        # Retain this measurement and its synthetic rebinned spectrum, but omit
        # the raw packet and detector scalars to exercise acquisition gaps.
        if sample == 240:
            anomalies.append({"sample": sample, "depth_m": depth, "field": "GR_API",
                              "injected_value": None, "reference_value": gr,
                              "description": "Missing raw packet, counts, live/dead time and GR; retain the gap."})
            for field in ("GR_API", "counts", "live_s", "dead_s"):
                row[field] = ""
        else:
            spectra.append([sample, depth, *raw])
        # Pairwise rebinning preserves the total count rate. These 256 bins are
        # synthetic cps values, not manufacturer-stabilized/calibrated spectra.
        rebinned.append([sample, depth, *[(raw[i] + raw[i + 1]) / live for i in range(0, CHANNELS, 2)]])
        measurements.append(row)

    DESTINATION.mkdir(parents=True, exist_ok=True)
    names = [NAME + "_measurements.csv", NAME + "_raw_spectrum.csv",
             NAME + "_stabilized_spectrum.csv", NAME + "_manifest.json", "README.md"]
    columns = list(measurements[0])
    write_csv(DESTINATION / names[0], columns, ([r[c] for c in columns] for r in measurements))
    write_csv(DESTINATION / names[1], ["sample", "depth_m", *[f"ch_{i}" for i in range(CHANNELS)]], spectra)
    write_csv(DESTINATION / names[2], ["sample", "depth_m", *[f"bin_{i}" for i in range(CHANNELS // 2)]], rebinned)
    manifest = {"synthetic": True, "purpose": "DrillX interface testing only; not field measurements or instrument calibration.",
                "generator": "scripts/generate_example.py", "seed": SEED, "hole_id": "SYNTHETIC02", "run_id": "UP",
                "samples": SAMPLES, "depth_range_m": [0, 15], "depth_step_m": 0.05,
                "timestamp_interval_s": 1.5, "timestamps_are_fictional": True,
                "raw_spectra": len(spectra), "raw_channels": CHANNELS,
                "rebinned_spectra": len(rebinned), "rebinned_bins": CHANNELS // 2,
                "energy_calibration": None, "demo_gr_factor": GR_FACTOR,
                "anomalies": anomalies,
                "example_collar": {"synthetic": True, "x": 1000, "y": 2000, "elevation_m": 500,
                                   "coordinate_system": "Arbitrary local demo coordinates; not a real geographic location."}}
    (DESTINATION / names[3]).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    readme = """# Synthetic source-data example · SYNTHETIC02 / UP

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
"""
    (DESTINATION / "README.md").write_text(readme, encoding="utf-8")
    archive_path = DESTINATION / (NAME + "_example.zip")
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=(2026, 3, 26, 9, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (DESTINATION / name).read_bytes())
    return manifest, archive_path


if __name__ == "__main__":
    example, archive = generate()
    print(f"Generated {example['samples']} synthetic measurements, {example['raw_spectra']} raw spectra, "
          f"and {example['rebinned_spectra']} rebinned spectra in {DESTINATION}")
    print(f"Bundle: {archive}")
