"""An explicit, uncalibrated screening hypothesis, never a phosphate assay."""
import math
import statistics
from datetime import datetime, timezone

from .parser import DataError

DEFAULTS = {"percentile": 80, "min_thickness_m": 0.25, "exclude_flagged": True}
SOURCE = "https://www.epa.gov/environmental-geophysics/natural-gamma-and-spectral-gamma-borehole-logging"
LIMITATION = ("Candidate intervals are a user-adjustable GR/U screening hypothesis. "
              "Radiation can have other geological sources. This does not establish phosphate presence, "
              "P2O5 content, grade or confidence; verify against core descriptions and phosphate assays.")


def settings(values=None):
    if values is not None and not isinstance(values, dict):
        raise DataError("Interpretation settings must be an object.")
    result = {**DEFAULTS, **(values or {})}
    for key, low, high in (("percentile", 50, 99), ("min_thickness_m", 0, 10)):
        value = result[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise DataError(f"{key} must be a number between {low} and {high}.")
    if not isinstance(result["exclude_flagged"], bool):
        raise DataError("exclude_flagged must be true or false.")
    return {key: result[key] for key in DEFAULTS}


def quantile(values, percentile):
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def analyse(rows, values=None):
    config = settings(values)
    ordered = sorted(rows, key=lambda row: (row["depth_m"], row["sample"]))
    annotations, eligible = {}, []
    for row in ordered:
        gr, uranium = row.get("GR_API"), row.get("U_ppm")
        reason = None
        if any(not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in (gr, uranium)):
            reason = "Missing or invalid GR/U; no interpretation."
        elif config["exclude_flagged"] and row.get("qc_flags"):
            reason = "QC flagged; excluded from interpretation only."
        if reason:
            annotations[row["sample"]] = {"phosphate_screening": "unassessed", "phosphate_interval": None,
                                           "phosphate_reason": reason}
        else:
            eligible.append(row)
            annotations[row["sample"]] = {"phosphate_screening": "below_rule", "phosphate_interval": None,
                                           "phosphate_reason": "Below the combined GR/U screening rule; phosphate absence is not established."}
    thresholds, medians = {}, {}
    for field in ("GR_API", "U_ppm"):
        samples = [row[field] for row in eligible]
        thresholds[field] = quantile(samples, config["percentile"]) if samples else None
        medians[field] = statistics.median(samples) if samples else None
    gaps = [b["depth_m"] - a["depth_m"] for a, b in zip(ordered, ordered[1:]) if b["depth_m"] > a["depth_m"]]
    step = statistics.median(gaps) if gaps else 0
    minimum = ordered[0]["depth_m"] if ordered else 0
    maximum = ordered[-1]["depth_m"] if ordered else 0
    # Bound each sample's support by half a nominal step; never fill a data gap.
    supports = {}
    for i, row in enumerate(ordered):
        depth = row["depth_m"]
        previous = depth - ordered[i-1]["depth_m"] if i else step
        following = ordered[i+1]["depth_m"] - depth if i+1 < len(ordered) else step
        supports[row["sample"]] = (max(minimum, depth-min(step, previous)/2),
                                    min(maximum, depth+min(step, following)/2))
    intervals, group = [], []

    def finish():
        if not group:
            return
        top = supports[group[0]["sample"]][0]
        bottom = supports[group[-1]["sample"]][1]
        thickness = bottom - top
        if thickness + 1e-9 >= config["min_thickness_m"]:
            interval_id = len(intervals) + 1
            peak = max(group, key=lambda row: row["U_ppm"])
            intervals.append({"id": interval_id, "top_m": top, "bottom_m": bottom,
                              "thickness_m": thickness, "samples": len(group),
                              "peak_GR_API": max(row["GR_API"] for row in group),
                              "peak_U_ppm": peak["U_ppm"], "peak_sample": peak["sample"],
                              "classification": "candidate_phosphate", "confirmed": False})
            for row in group:
                annotations[row["sample"]].update(phosphate_screening="candidate", phosphate_interval=interval_id,
                    phosphate_reason=f"Candidate interval {interval_id}: high GR and U sustained over {thickness:.3f} m; unconfirmed.")
        else:
            for row in group:
                annotations[row["sample"]].update(phosphate_screening="short_peak",
                    phosphate_reason="High GR/U, but shorter than the chosen minimum thickness; inspect this peak.")
        group.clear()

    eligible_ids = {row["sample"] for row in eligible}
    previous = None
    for row in ordered:
        high = row["sample"] in eligible_ids and all(row[field] >= thresholds[field] and row[field] > medians[field]
                                                      for field in ("GR_API", "U_ppm"))
        if previous is not None and row["depth_m"] - previous > step * 1.5 + 1e-9:
            finish()
        if high:
            group.append(row)
        else:
            finish()
        previous = row["depth_m"]
    finish()
    return {"version": 1, "settings": config, "thresholds": thresholds, "background_medians": medians,
            "method": "Both GR and U at or above their within-log percentile and strictly above their medians; contiguous depth support required.",
            "eligible_samples": len(eligible), "unassessed_samples": len(rows)-len(eligible),
            "nominal_step_m": step, "intervals": intervals, "limitation": LIMITATION, "source": SOURCE}, annotations


def refresh(dataset, values=None):
    if values is None:
        values = dataset.get("interpretation", {}).get("settings")
    result, annotations = analyse(dataset["processed"], values)
    result["processing_revision"] = len(dataset.get("history", []))
    dataset["interpretation"] = result
    dataset.setdefault("interpretation_history", [])
    for row in dataset["processed"]:
        row.update(annotations[row["sample"]])
    return dataset


def configure(dataset, values):
    config = settings(values)
    refresh(dataset, config)
    dataset["interpretation_history"].append({"at": datetime.now(timezone.utc).isoformat(),
        "settings": config, "processing_revision": len(dataset.get("history", [])),
        "revision": len(dataset["interpretation_history"])+1})
    return dataset
