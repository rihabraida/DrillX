"""Laboratory assay entry/import and explicit depth matching; no phosphate prediction."""
import bisect
import copy
import csv
import hashlib
import io
import math
import posixpath
import re
import statistics
import unicodedata
import uuid
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from .parser import DataError
from .processing import finite

MAX_ASSAYS = 10000
MAX_FILE = 10 * 1024 * 1024
DEFAULT_SETTINGS = {"depth_reference": "original", "point_tolerance_m": .025, "exclude_flagged": True}
FIELDS = ("hole_id", "sample_id", "kind", "from_m", "to_m", "P2O5_pct", "origin",
          "lab_name", "method", "reference", "analysis_date", "lithology", "notes", "gamma_U_ppm", "gamma_depth_m", "gamma_K_pct", "gamma_Th_ppm")
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def now():
    return datetime.now(timezone.utc).isoformat()


def normalize_name(value):
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", text)


ALIASES = {
    "hole_id": ("hole_id", "log_id", "acquisition_id", "levé", "borehole", "forage", "sondage"),
    "sample_id": ("sample_id", "sample", "sample id", "ID échantillon", "échantillon"),
    "kind": ("kind", "sample_type", "sampling_type", "type"),
    "from_m": ("from_m", "top_m", "depth_from_m", "De (m)", "début (m)"),
    "to_m": ("to_m", "bottom_m", "depth_to_m", "À (m)", "fin (m)"),
    "depth_m": ("depth_m", "point_depth_m", "profondeur (m)"),
    "P2O5_pct": ("P2O5_pct", "P2O5 (%)", "P₂O₅ (% masse)", "P₂O₅ (% massique)", "P2O5"),
    "gamma_U_ppm": ("gamma_U_ppm", "U (ppm)", "U_ppm", "gamma uranium ppm"),
    "gamma_K_pct": ("gamma_K_pct", "K (% masse)", "K (%)", "K_pct", "potassium (%)"),
    "gamma_Th_ppm": ("gamma_Th_ppm", "Th (ppm)", "Th_ppm", "thorium ppm"),
    "gamma_depth_m": ("gamma_depth_m", "Centre (m)", "center_m", "mid_m"),
    "origin": ("origin", "origine", "data_origin"),
    "lab_name": ("lab_name", "laboratory", "laboratoire"),
    "method": ("method", "méthode", "analysis_method"),
    "reference": ("reference", "certificate", "certificat", "report_reference"),
    "analysis_date": ("analysis_date", "date analyse", "date"),
    "lithology": ("lithology", "lithologie", "lithologie simulée"),
    "notes": ("notes", "commentaire", "comment"),
}
COLUMN_NAMES = {normalize_name(alias): name for name, aliases in ALIASES.items() for alias in aliases}


def text(value, name, required=False, limit=200):
    if value is None:
        value = ""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise DataError(f"{name} must be text.")
    value = str(value).strip()
    if (required and not value) or len(value) > limit:
        raise DataError(f"{name} must contain {'1' if required else '0'} to {limit} characters.")
    return value


def numeric(value, name, low, high):
    # French decimal commas are accepted in semicolon-separated imports/manual entry.
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    return finite(value, name, low, high)


def normalize_record(entry):
    if not isinstance(entry, dict):
        raise DataError("Each laboratory record must be an object.")
    result = {"hole_id": text(entry.get("hole_id"), "Log ID", True, 100),
              "sample_id": text(entry.get("sample_id"), "Sample ID", True, 100)}
    origin = normalize_name(entry.get("origin", ""))
    origins = {"laboratory": "laboratory", "lab": "laboratory", "laboratoire": "laboratory",
               "measured": "laboratory", "mesuree": "laboratory", "reelle": "laboratory",
               "synthetic": "synthetic", "simulated": "synthetic", "simulee": "synthetic", "simule": "synthetic"}
    if origin not in origins:
        raise DataError("Choose the data origin: laboratory or synthetic. Simulated values are not laboratory assays.")
    result["origin"] = origins[origin]
    kind = normalize_name(entry.get("kind", ""))
    if not kind:
        kind = "point" if entry.get("depth_m") not in (None, "") else "interval"
    kind = {"intervalle": "interval", "ponctuel": "point"}.get(kind, kind)
    if kind not in ("point", "interval"):
        raise DataError("Sampling type must be point or interval.")
    start = entry.get("depth_m") if kind == "point" and entry.get("depth_m") not in (None, "") else entry.get("from_m")
    result.update(kind=kind, from_m=numeric(start, "Sample depth", 0, 100000))
    result["to_m"] = result["from_m"] if kind == "point" else numeric(entry.get("to_m"), "Interval end", 0, 100000)
    if kind == "interval" and result["to_m"] <= result["from_m"]:
        raise DataError("Interval end must be greater than its start. Choose Point for a single depth.")
    result["P2O5_pct"] = numeric(entry.get("P2O5_pct"), "P2O5 (% mass)", 0, 100)
    if entry.get("gamma_U_ppm") not in (None, ""):
        result["gamma_U_ppm"] = numeric(entry["gamma_U_ppm"], "Paired gamma uranium (ppm)", 0, 1e9)
    for field, high in (("gamma_K_pct", 100), ("gamma_Th_ppm", 1e9)):
        if entry.get(field) not in (None, ""):
            result[field] = numeric(entry[field], field, 0, high)
    if entry.get("gamma_depth_m") not in (None, ""):
        depth = numeric(entry["gamma_depth_m"], "Gamma reading depth", 0, 100000)
        if not result["from_m"]-1e-9 <= depth <= result["to_m"]+1e-9:
            raise DataError("The gamma reading depth must be inside its sample interval.")
        result["gamma_depth_m"] = depth
    for field in ("lab_name", "method", "reference", "lithology", "notes"):
        result[field] = text(entry.get(field), field.replace("_", " "), limit=1000 if field == "notes" else 200)
    result["analysis_date"] = text(entry.get("analysis_date"), "Analysis date", limit=10)
    if result["analysis_date"]:
        try:
            result["analysis_date"] = date.fromisoformat(result["analysis_date"]).isoformat()
        except ValueError as exc:
            raise DataError("Analysis date must use YYYY-MM-DD.") from exc
    return result


def normalized_settings(settings):
    if not isinstance(settings, dict):
        raise DataError("Invalid laboratory matching settings.")
    result = {**DEFAULT_SETTINGS, **settings}
    if result["depth_reference"] not in ("original", "applied"):
        raise DataError("Choose original or applied gamma depths.")
    result["point_tolerance_m"] = numeric(result["point_tolerance_m"], "Point tolerance", 0, 1)
    if not isinstance(result["exclude_flagged"], bool):
        raise DataError("Quality exclusion must be enabled or disabled.")
    return {key: result[key] for key in DEFAULT_SETTINGS}


def state_for(dataset):
    return dataset.get("laboratory", {"revision": 0, "records": [], "settings": dict(DEFAULT_SETTINGS), "history": []})


def check_revision(dataset, revision):
    if isinstance(revision, bool) or not isinstance(revision, int) or revision != state_for(dataset)["revision"]:
        raise DataError("Laboratory data changed in another session. Refresh the laboratory table before saving.")


def _key(record):
    return record["hole_id"].casefold(), record["sample_id"].casefold()


def mutate(dataset, operation, *, record=None, record_id=None, records=None, settings=None, source=None):
    """Validate the full change before assigning state; failures leave the dataset unchanged."""
    current = state_for(dataset)
    updated = copy.deepcopy(current)
    by_id = {entry["id"]: entry for entry in updated["records"]}
    before, after = [], []
    if operation == "upsert":
        clean = normalize_record(record)
        record_id = record.get("id")
        if record_id is not None and (not isinstance(record_id, str) or record_id not in by_id):
            raise DataError("This laboratory sample no longer exists. Refresh the table.")
        previous = by_id.get(record_id)
        if any(_key(entry) == _key(clean) and entry["id"] != record_id for entry in updated["records"]):
            raise DataError("This sample ID already exists for that borehole. Edit the existing record.")
        if previous:
            before = [copy.deepcopy(previous)]
            clean = {**previous, **clean, "updated_at": now()}
            if any(clean[key] != previous[key] for key in ("kind", "from_m", "to_m")) and "gamma_U_ppm" not in record:
                # A corrected sample interval no longer certifies the original file's gamma pairing.
                clean.pop("gamma_U_ppm", None)
                clean.pop("gamma_depth_m", None)
                clean.pop("gamma_K_pct", None)
                clean.pop("gamma_Th_ppm", None)
            updated["records"] = [clean if entry["id"] == record_id else entry for entry in updated["records"]]
        else:
            clean.update(id=uuid.uuid4().hex, created_at=now(), updated_at=now(), source_file="Manual entry", source_sha256="")
            updated["records"].append(clean)
        after = [copy.deepcopy(clean)]
    elif operation == "delete":
        if not isinstance(record_id, str) or record_id not in by_id:
            raise DataError("Choose an existing laboratory record to remove.")
        before = [by_id[record_id]]
        updated["records"] = [entry for entry in updated["records"] if entry["id"] != record_id]
    elif operation == "import":
        if not isinstance(records, list) or not records:
            raise DataError("No assay rows were found.")
        keys = {_key(entry) for entry in updated["records"]}
        for entry in records:
            clean = normalize_record(entry)
            if _key(clean) in keys:
                raise DataError(f"Duplicate sample {clean['sample_id']} for {clean['hole_id']}. No rows imported; edit the existing record or use a new sample ID.")
            keys.add(_key(clean))
            clean.update(id=uuid.uuid4().hex, created_at=now(), updated_at=now(), **(source or {}))
            updated["records"].append(clean)
            after.append(copy.deepcopy(clean))
    elif operation == "settings":
        before = [dict(updated["settings"])]
        updated["settings"] = normalized_settings(settings)
        after = [dict(updated["settings"])]
    else:
        raise DataError("Choose a supported laboratory action.")
    if len(updated["records"]) > MAX_ASSAYS:
        raise DataError(f"Keep at most {MAX_ASSAYS:,} laboratory records per acquisition.")
    updated["revision"] += 1
    updated["history"].append({"revision": updated["revision"], "at": now(), "operation": operation,
                               "before": before, "after": after})
    dataset["laboratory"] = updated
    return updated


def _csv_rows(data):
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DataError("Save laboratory CSVs as UTF-8, or import the Excel workbook.") from exc
    try:
        delimiter = csv.Sniffer().sniff(decoded[:8192], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ";" if ";" in decoded.partition("\n")[0] else ","
    return list(csv.reader(io.StringIO(decoded), delimiter=delimiter))


def _xlsx_sheets(data):
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise DataError("This is not a readable .xlsx workbook.") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > 2000 or sum(item.file_size for item in infos) > 30 * 1024 * 1024:
            raise DataError("The expanded workbook is too large (maximum 30 MB).")
        try:
            strings = []
            if "xl/sharedStrings.xml" in archive.namelist():
                strings = ["".join(node.itertext()) for node in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            targets = {node.get("Id"): node.get("Target") for node in rels if node.get("TargetMode") != "External"}
            sheets = workbook.find("s:sheets", NS)
            if sheets is None:
                raise DataError("The workbook has no worksheets.")
            ordered = sorted(sheets, key=lambda node: normalize_name(node.get("name", "")) not in ("donnees", "data", "assays"))
            for sheet in ordered:
                target = targets.get(sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"))
                if not target:
                    continue
                path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/"+target)
                if not path.startswith("xl/"):
                    continue
                root = ET.fromstring(archive.read(path))
                rows = []
                for row in root.findall("s:sheetData/s:row", NS):
                    row_number = int(row.get("r", len(rows)+1))
                    if not 1 <= row_number <= MAX_ASSAYS + 100:
                        raise DataError("The worksheet contains too many rows.")
                    while len(rows) < row_number-1:
                        rows.append([])
                    cells = {}
                    for cell in row.findall("s:c", NS):
                        ref = cell.get("r", "")
                        match = re.fullmatch(r"([A-Z]{1,3})\d+", ref)
                        if not match:
                            continue
                        index = 0
                        for letter in match[1]:
                            index = index*26 + ord(letter)-64
                        if index > 256:
                            continue
                        value = cell.find("s:v", NS)
                        value = value.text if value is not None else ""
                        if cell.get("t") == "s":
                            value = strings[int(value)]
                        elif cell.get("t") == "inlineStr":
                            value = "".join(cell.find("s:is", NS).itertext())
                        cells[index-1] = value or ""
                    rows.append([cells.get(i, "") for i in range(max(cells)+1)] if cells else [])
                yield sheet.get("name", ""), rows
        except (KeyError, IndexError, ValueError, TypeError, AttributeError, ET.ParseError, zipfile.BadZipFile) as exc:
            raise DataError("The Excel workbook could not be read. Save a new .xlsx copy or use the CSV template.") from exc


def import_records(data, filename, default_origin="", default_log_id=""):
    if not data or len(data) > MAX_FILE:
        raise DataError("Choose a non-empty laboratory file smaller than 10 MB.")
    suffix = Path(filename).suffix.lower()
    if suffix not in (".xlsx", ".csv"):
        raise DataError("Import laboratory results as .xlsx or .csv.")
    sheets = _xlsx_sheets(data) if suffix == ".xlsx" else [("CSV", _csv_rows(data))]
    for sheet_name, rows in sheets:
        header_index, columns = None, None
        for index, row in enumerate(rows[:100]):
            candidate = {i: COLUMN_NAMES.get(normalize_name(value)) for i, value in enumerate(row)}
            names = set(candidate.values())
            if {"sample_id", "P2O5_pct"}.issubset(names) and ("depth_m" in names or {"from_m", "to_m"}.issubset(names)):
                recognized = [name for name in candidate.values() if name]
                if len(recognized) != len(set(recognized)):
                    raise DataError("Multiple columns identify the same assay field. Keep a single column for each field.")
                header_index, columns = index, candidate
                break
        if header_index is None:
            continue
        records = []
        for row_index, row in enumerate(rows[header_index+1:], header_index+2):
            if not any(str(value).strip() for value in row):
                continue
            entry = {name: row[index] if index < len(row) else "" for index, name in columns.items() if name}
            if not entry.get("origin"):
                entry["origin"] = default_origin
            if not entry.get("hole_id"):
                if not default_log_id:
                    raise DataError("The file has no log ID. Confirm that it belongs to the current acquisition before importing.")
                entry["hole_id"] = default_log_id
            try:
                record = normalize_record(entry)
            except DataError as exc:
                raise DataError(f"{sheet_name}, row {row_index}: {exc}") from exc
            records.append(record)
            if len(records) > MAX_ASSAYS:
                raise DataError("Too many laboratory rows.")
        if not records:
            raise DataError("The assay table has no data rows.")
        keys = [_key(record) for record in records]
        if len(keys) != len(set(keys)):
            raise DataError("The file contains duplicate sample IDs for the same borehole. No rows imported.")
        return records, {"source_file": Path(filename).name[:200], "source_sheet": sheet_name,
                         "source_sha256": hashlib.sha256(data).hexdigest()}
    raise DataError("No assay table found. Include sample_id, P2O5_pct and either depth_m or from_m/to_m. French headers from the supplied workbook are supported.")


def laboratory_view(dataset, records=None):
    current = state_for(dataset)
    settings = normalized_settings(current["settings"])
    records = current["records"] if records is None else records
    source = dataset["raw"] if settings["depth_reference"] == "original" else dataset["processed"]
    ordered = sorted(((r["depth_m"], i) for i, r in enumerate(source)), key=lambda item: (item[0], item[1]))
    depths = [d for d, i in ordered]
    positive_steps = [b-a for a, b in zip(depths, depths[1:]) if b-a > 1e-9]
    half_step = statistics.median(positive_steps)/2 if positive_steps else 0
    lower, upper = depths[0]-half_step, depths[-1]+half_step
    pairs = []
    for record in records:
        start, end = record["from_m"], record["to_m"]
        result = {"record_id": record.get("id"), "sample_id": record["sample_id"], "hole_id": record["hole_id"],
                  "origin": record["origin"], "kind": record["kind"], "from_m": start, "to_m": end,
                  "P2O5_pct": record["P2O5_pct"], "U_ppm": None, "reading_count": 0, "valid_count": 0,
                  "flagged_count": 0, "distance_m": None, "status": "matched", "gamma_samples": []}
        indices = []
        if record["hole_id"].casefold() != dataset["metadata"]["hole_id"].strip().casefold():
            result["status"] = "different_borehole"
        elif record["kind"] == "point":
            pos = bisect.bisect_left(depths, start)
            candidates = ordered[max(0, pos-1):min(len(ordered), pos+1)]
            distance, index = min((abs(d-start), i) for d, i in candidates)
            result["distance_m"] = distance
            if distance <= settings["point_tolerance_m"] + 1e-9:
                indices = [index]
            else:
                result["status"] = "outside_tolerance"
        else:
            a = bisect.bisect_left(depths, start-1e-9)
            b = bisect.bisect_left(depths, end-1e-9)
            indices = [i for d, i in ordered[a:b]]
            if start < lower-1e-9 or end > upper+1e-9:
                result["status"] = "partial_range" if indices else "outside_range"
            elif not indices:
                result["status"] = "no_readings"
            elif positive_steps:
                chosen_depths = depths[a:b]
                if (chosen_depths[0]-start > 3*half_step+1e-9 or end-chosen_depths[-1] > 3*half_step+1e-9
                        or any(y-x > 3*half_step+1e-9 for x, y in zip(chosen_depths, chosen_depths[1:]))):
                    result["status"] = "depth_gap"
        readings = [dataset["processed"][i] for i in indices]
        valid = [row for row in readings if row.get("U_ppm") is not None and math.isfinite(row["U_ppm"]) and row["U_ppm"]>=0
                 and (not settings["exclude_flagged"] or not row.get("qc_flags"))]
        result.update(reading_count=len(readings), valid_count=len(valid),
                      flagged_count=sum(bool(row.get("qc_flags")) for row in readings),
                      gamma_samples=[row["sample"] for row in valid])
        if valid:
            # Scale before summing to keep finite CSV extremes from overflowing.
            scale = max(row["U_ppm"] for row in valid)
            result["U_ppm"] = (sum(row["U_ppm"]/scale for row in valid)/len(valid))*scale if scale else 0.0
        elif result["status"] == "matched":
            result["status"] = "no_valid_uranium"
        pairs.append(result)
    matched = [pair for pair in pairs if pair["status"] == "matched"]
    return {"revision": current["revision"], "settings": settings, "records": records, "pairs": pairs,
            "processing_revision": len(dataset.get("history", [])), "hole_id": dataset["metadata"]["hole_id"],
            "summary": {"total": len(records), "matched": len(matched), "unmatched": len(records)-len(matched),
                        "laboratory_pairs": sum(pair["origin"] == "laboratory" for pair in matched),
                        "synthetic_pairs": sum(pair["origin"] == "synthetic" for pair in matched)},
            "depth_range_m": [depths[0], depths[-1]],
            "method": "Intervals: arithmetic mean of valid applied U readings inside [from, to). Points: closest gamma depth within tolerance, without interpolation. Original or applied gamma depths are explicitly selected. Matched does not mean geologically validated."}


def records_csv(records):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=(*FIELDS, "source_file", "source_sheet", "source_sha256"), extrasaction="ignore")
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue().encode("utf-8-sig")


def pairs_csv(dataset):
    view = laboratory_view(dataset)
    fields = ("hole_id", "sample_id", "origin", "kind", "from_m", "to_m", "P2O5_pct", "U_ppm", "status",
              "reading_count", "valid_count", "flagged_count", "distance_m", "gamma_samples", "depth_reference", "processing_revision", "laboratory_revision")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for pair in view["pairs"]:
        writer.writerow({**pair, "gamma_samples": ";".join(map(str,pair["gamma_samples"])),
                         "depth_reference": view["settings"]["depth_reference"], "processing_revision": view["processing_revision"], "laboratory_revision": view["revision"]})
    return stream.getvalue().encode("utf-8-sig")


def template_csv(dataset):
    first = min(dataset["raw"], key=lambda row: row["depth_m"])
    return records_csv([{ "hole_id": dataset["metadata"]["hole_id"], "sample_id": "LAB-001", "kind": "point",
                          "from_m": first["depth_m"], "to_m": first["depth_m"], "P2O5_pct": "",
                          "origin": "laboratory", "notes": "Replace the example ID/depth and enter your measured P2O5 (% mass)."}])
