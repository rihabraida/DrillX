"""Deterministic corrections; source rows and spectrum values are never modified."""
import copy
import math
import statistics
from datetime import datetime, timezone

from .parser import CURVES, DataError

DEFAULTS = {"depth_shift": 0, "despike": False, "smooth_m": 0,
            "chi2_limit": 5, "speed_limit": 5}


def finite(value, name, low, high):
    if isinstance(value, bool):
        raise DataError(f"{name} must be a number.")
    try:
        value = float(value)
    except (ValueError, TypeError) as error:
        raise DataError(f"{name} must be a number.") from error
    if not math.isfinite(value) or not low <= value <= high:
        raise DataError(f"{name} must be between {low} and {high}.")
    return value


def process(dataset, options=None, edits=None):
    options = {**DEFAULTS, **(options or {})}
    options["depth_shift"] = finite(options["depth_shift"], "Depth shift", -10000, 10000)
    options["smooth_m"] = finite(options["smooth_m"], "Smoothing window", 0, 10)
    options["chi2_limit"] = finite(options["chi2_limit"], "Chi² limit", 0.01, 10000)
    options["speed_limit"] = finite(options["speed_limit"], "Speed limit", 0.01, 10000)
    if not isinstance(options["despike"], bool):
        raise DataError("Despike must be true or false.")
    edits = edits or []
    if not isinstance(edits, list) or len(edits) > len(dataset["raw"]) * len(CURVES):
        raise DataError("Invalid list of manual corrections.")
    rows = copy.deepcopy(dataset["raw"])
    lookup = {r["sample"]: r for r in rows}
    validated, seen = [], set()
    for edit in edits:
        if not isinstance(edit, dict):
            raise DataError("Each correction must specify sample, field, value and a reason.")
        sample, field = edit.get("sample"), edit.get("field")
        if isinstance(sample, bool) or not isinstance(sample, int) or sample not in lookup or field not in CURVES:
            raise DataError("Correction refers to an unknown sample or curve.")
        if (sample, field) in seen:
            raise DataError("Only one correction per sample and curve is allowed.")
        seen.add((sample, field))
        reason = str(edit.get("reason", "")).strip()
        if not reason or len(reason) > 500:
            raise DataError("Add a correction reason (up to 500 characters).")
        value = finite(edit.get("value"), "Corrected value", -1e9, 1e9)
        preserve_value = edit.get("preserve_value", True)
        if not isinstance(preserve_value, bool):
            raise DataError("preserve_value must be true or false.")
        validated.append({"sample": sample, "field": field, "value": value, "reason": reason,
                          "original": lookup[sample][field], "preserve_value": preserve_value})
        lookup[sample][field] = value
    manual_cells = {(edit["sample"], edit["field"]) for edit in validated if edit["preserve_value"]}
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["depth_m"], i))
    despiked = set()
    # Hampel on the nearest seven depth-ordered readings, using a 3-MAD threshold.
    if options["despike"]:
        for field in CURVES:
            values = [rows[i][field] for i in order]
            for p, index in enumerate(order):
                if values[p] is None or (rows[index]["sample"], field) in manual_cells:
                    continue
                neighbours = [v for v in values[max(0, p-3):p+4] if v is not None]
                if len(neighbours) < 3:
                    continue
                median = statistics.median(neighbours)
                mad = statistics.median(abs(v-median) for v in neighbours)
                threshold = 3 * 1.4826 * mad
                if abs(values[p]-median) > max(threshold, 1e-12):
                    rows[index][field] = median
                    despiked.add(index)
    # Window width is a physical interval in metres, including irregular sampling.
    if options["smooth_m"] > 0:
        half = options["smooth_m"] / 2
        source = copy.deepcopy(rows)
        left = right = 0
        totals = {field: 0.0 for field in CURVES}
        counts = {field: 0 for field in CURVES}
        nonzero = {field: 0 for field in CURVES}
        negative = {field: 0 for field in CURVES}
        for index in order:
            depth = source[index]["depth_m"]
            while right < len(order) and source[order[right]]["depth_m"] <= depth + half + 1e-9:
                for field in CURVES:
                    value = source[order[right]][field]
                    if value is not None:
                        totals[field] += value
                        counts[field] += 1
                        nonzero[field] += value != 0
                        negative[field] += value < 0
                right += 1
            while left < right and source[order[left]]["depth_m"] < depth - half - 1e-9:
                for field in CURVES:
                    value = source[order[left]][field]
                    if value is not None:
                        totals[field] -= value
                        counts[field] -= 1
                        nonzero[field] -= value != 0
                        negative[field] -= value < 0
                left += 1
            for field in CURVES:
                # Preserve gaps: smoothing must not invent a missing acquisition.
                if source[index][field] is not None and (rows[index]["sample"], field) not in manual_cells:
                    # Subtraction in a sliding sum can leave tiny negative residuals.
                    # An all-zero or nonnegative window cannot have a negative mean.
                    value = totals[field] / counts[field] if nonzero[field] else 0.0
                    rows[index][field] = max(0.0, value) if not negative[field] else value
    manual_samples = {edit["sample"] for edit in validated}
    for index, row in enumerate(rows):
        flags = []
        for field in CURVES:
            if row[field] is None:
                flags.append(f"Missing {field}")
            elif row[field] < 0:
                flags.append(f"Negative {field}")
        if row.get("chi2") is not None and row["chi2"] > options["chi2_limit"]:
            flags.append("High Chi²")
        if row.get("speed_m_min") is not None and abs(row["speed_m_min"]) > options["speed_limit"]:
            flags.append("High speed (candidate)")
        if row.get("live_s") is not None and row["live_s"] <= 0:
            flags.append("Non-positive live time")
        row["raw_depth_m"] = dataset["raw"][index]["depth_m"]
        row["depth_m"] += options["depth_shift"]
        if row["depth_m"] < 0:
            flags.append("Negative corrected depth")
        row["qc_flags"] = flags
        row["manual"] = row["sample"] in manual_samples
        row["despiked"] = index in despiked
    return rows, options, validated


def apply(dataset, options=None, edits=None):
    rows, options, edits = process(dataset, options, edits)
    dataset["processed"], dataset["options"], dataset["edits"] = rows, options, edits
    dataset.setdefault("history", []).append({"at": datetime.now(timezone.utc).isoformat(),
        "options": options, "edits": edits, "revision": len(dataset.get("history", [])) + 1})
    return dataset
