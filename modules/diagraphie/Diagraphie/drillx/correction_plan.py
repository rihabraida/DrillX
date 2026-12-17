"""Validate correction choices and preview them without mutating a dataset."""
from .parser import CURVES, DataError
from .processing import DEFAULTS, finite, process

KINDS = {"replace", "offset", "scale", "remove_manual", "smooth", "despike", "depth", "qc"}


def compile_plan(dataset, actions):
    if not isinstance(actions, list) or len(actions) > 100:
        raise DataError("Choose at most 100 corrections per draft.")
    options = {**DEFAULTS, **dataset.get("options", {})}
    edits = {(edit["sample"], edit["field"]): dict(edit) for edit in dataset.get("edits", [])}
    applied = {row["sample"]: row for row in dataset["processed"]}
    normalized, summaries = [], []
    for position, action in enumerate(actions):
        if not isinstance(action, dict) or not isinstance(action.get("kind"), str) or action["kind"] not in KINDS:
            raise DataError("Choose a supported correction type.")
        kind = action["kind"]
        reason = str(action.get("reason", "")).strip()
        if len(reason) > 500:
            raise DataError("Correction reasons are limited to 500 characters.")
        clean = {"kind": kind, "reason": reason}
        skipped = 0
        if kind in {"replace", "offset", "scale", "remove_manual"}:
            field, scope = action.get("field"), action.get("scope", "sample")
            if not isinstance(field, str) or field not in CURVES or not isinstance(scope, str) or scope not in {"sample", "interval", "all"}:
                raise DataError("Choose a measurement curve and a valid correction scope.")
            if kind != "remove_manual" and not reason:
                raise DataError("Enter a reason for changing measurement values.")
            clean.update(field=field, scope=scope)
            if scope == "sample":
                sample = action.get("sample")
                if isinstance(sample, bool) or not isinstance(sample, int) or sample not in applied:
                    raise DataError("Select an existing measurement.")
                clean["sample"] = sample
                targets = [row for row in dataset["raw"] if row["sample"] == sample]
                scope_label = f"sample #{sample}"
            elif scope == "interval":
                top = finite(action.get("top_m"), "Interval top", -1e6, 1e6)
                bottom = finite(action.get("bottom_m"), "Interval bottom", -1e6, 1e6)
                if top > bottom:
                    raise DataError("Interval top must be less than or equal to interval bottom.")
                clean.update(top_m=top, bottom_m=bottom)
                targets = [row for row in dataset["raw"] if top-1e-9 <= row["depth_m"] <= bottom+1e-9]
                scope_label = f"{top:g}–{bottom:g} m (original depths)"
            else:
                targets = dataset["raw"]
                scope_label = "full log"
            if not targets:
                raise DataError("No measurements fall inside the selected interval.")
            value = None
            if kind != "remove_manual":
                value = finite(action.get("value"), "Correction value", -1e9, 1e9)
                clean["value"] = value
            affected = 0
            for row in targets:
                key = (row["sample"], field)
                if kind == "remove_manual":
                    affected += key in edits
                    edits.pop(key, None)
                    continue
                # Numeric adjustments operate on input readings, then filters run once.
                original = edits[key]["value"] if key in edits else row[field]
                if kind != "replace" and original is None:
                    skipped += 1
                    continue
                corrected = value if kind == "replace" else original+value if kind == "offset" else original*value
                corrected = finite(corrected, "Resulting reading", -1e9, 1e9)
                edits[key] = {"sample": row["sample"], "field": field, "value": corrected,
                              "reason": reason, "preserve_value": kind == "replace"}
                affected += 1
            if kind != "remove_manual" and not affected:
                raise DataError("No numeric readings are available for this adjustment. Use Enter a value to fill a missing reading.")
            labels = {"replace": "Enter a value", "offset": "Add an offset", "scale": "Multiply readings", "remove_manual": "Remove manual override"}
            detail = f"{field} · {scope_label}" + (f" · {value:g}" if value is not None else "")
            summaries.append({"index": position, "label": labels[kind], "detail": detail,
                              "affected": affected, "skipped": skipped})
        elif kind == "smooth":
            window = finite(action.get("window_m"), "Smoothing window", 0, 10)
            options["smooth_m"] = window
            clean["window_m"] = window
            summaries.append({"index": position, "label": "Smoothing", "detail": f"{window:g} m · full log, all curves"})
        elif kind == "despike":
            enabled = action.get("enabled", True)
            if not isinstance(enabled, bool):
                raise DataError("Spike removal must be enabled or disabled.")
            options["despike"] = enabled
            clean["enabled"] = enabled
            summaries.append({"index": position, "label": "Spike removal", "detail": f"{'Enabled' if enabled else 'Disabled'} · Hampel, 7 readings"})
        elif kind == "depth":
            value = finite(action.get("value"), "Depth shift", -10000, 10000)
            options["depth_shift"] = value
            clean["value"] = value
            summaries.append({"index": position, "label": "Depth shift", "detail": f"{value:+g} m from original depths"})
        elif kind == "qc":
            chi2 = finite(action.get("chi2_limit"), "Chi² limit", .01, 10000)
            speed = finite(action.get("speed_limit"), "Speed limit", .01, 10000)
            options.update(chi2_limit=chi2, speed_limit=speed)
            clean.update(chi2_limit=chi2, speed_limit=speed)
            summaries.append({"index": position, "label": "Quality thresholds", "detail": f"Chi² {chi2:g} · speed {speed:g} m/min"})
        normalized.append(clean)
    return options, list(edits.values()), normalized, summaries


def preview_plan(dataset, actions):
    options, edits, actions, summaries = compile_plan(dataset, actions)
    rows, options, edits = process(dataset, options, edits)
    changes, changed_samples, changed_cells = [], set(), 0
    for before, after in zip(dataset["processed"], rows):
        for field in (*CURVES, "depth_m"):
            if before[field] != after[field]:
                changed_samples.add(after["sample"])
                changed_cells += 1
                if len(changes) < 100:
                    changes.append({"sample": after["sample"], "depth_m": before["depth_m"],
                                    "field": field, "before": before[field], "after": after[field]})
    return {"processed": rows, "options": options, "edits": edits, "actions": actions,
            "summaries": summaries, "base_revision": len(dataset.get("history", [])),
            "changed_samples": len(changed_samples), "changed_cells": changed_cells,
            "flagged_samples": sum(bool(row["qc_flags"]) for row in rows), "changes": changes}


def check_revision(dataset, expected):
    if isinstance(expected, bool) or not isinstance(expected, int) or expected != len(dataset.get("history", [])):
        raise DataError("This acquisition changed in another session. Reload it before applying the draft.")
