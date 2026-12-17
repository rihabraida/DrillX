"""Readers for the supplied TFD layout and measurement/spectrum CSV files.

TFD is proprietary. This reader deliberately accepts only the observed record
layouts; named objects, bounds, and calibration are checked before decoding.
"""
import csv
import io
import math
import re
import struct
from datetime import datetime
from pathlib import Path

FACTORS = {"K_pct": 0.003165, "U_ppm": 0.081, "Th_ppm": 0.2457}
CURVES = ("GR_API", "K_pct", "U_ppm", "Th_ppm")
MAX_ROWS = 20000


class DataError(ValueError):
    pass


def number(value):
    if value is None or str(value).strip() in ("", "-999", "-999.0"):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def metadata(filename, rows, kind, warnings):
    stem = Path(filename).stem
    hole = re.split(r"[_\-]", stem)[0]
    return {"filename": Path(filename).name, "hole_id": hole,
            "run_id": "UP" if "UP" in stem.upper() or stem.startswith("S5") else "RUN",
            "format": kind, "tool": "GO4 / SGR40" if kind == "TFD" else "Imported measurements",
            "warnings": warnings, "sample_count": len(rows)}


def _calibration(header, channel, default=None):
    match = re.search(r"\[Ch\d+\]\s*Name\s*=\s*" + re.escape(channel)
                      + r"\s*\n(.*?)(?=\n\[|\Z)", header, re.S)
    if match:
        cal = re.search(r"^CalA\s*=\s*([^\r\n]+)", match[1], re.M)
        if cal and number(cal[1]) is not None:
            return float(cal[1])
    if default is not None:
        return default
    raise DataError(f"Missing calibration for {channel} in the TFD header.")


def _scalar(record, producer, name, unit):
    marker = (producer.encode() + b"\0" * 4 + struct.pack("<I", len(name))
              + name.encode() + struct.pack("<I", len(unit)) + unit.encode() + b"\0" * 4)
    pos = record.find(marker)
    if pos < 0 or pos + len(marker) + 8 > len(record):
        return None
    return number(struct.unpack_from("<d", record, pos + len(marker))[0])


def parse_tfd(data, filename):
    if len(data) < 100 or data[:100] == b"\xff" * 100:
        raise DataError("This file is empty or contains only unused filler.")
    rows, spectra, stabilized = [], [], []
    position, header, factors, gr_factor = 0, "", {}, None
    energy_step, energy_start = None, None
    while position + 16 <= len(data):
        if data[position:position + 16] == b"\xff" * 16:
            break
        size, previous, following, record_type = struct.unpack_from("<4I", data, position)
        if size < 16 or size > len(data) - position or following != position + size:
            raise DataError(f"Unsupported or truncated TFD record at byte {position}.")
        record = data[position:following]
        if record_type != 12:
            header += record.decode("latin1", errors="replace").replace("\r", "")
        else:
            if size not in (2165, 4378) or b"StabSpectrum" not in record:
                raise DataError("This TFD uses a different tool layout. Please export a measurement CSV.")
            if not factors:
                factors = {key: _calibration(header, name)
                           for key, name in zip(FACTORS, ("K", "U", "Th"))}
                gr_factor = _calibration(header, "GR")
            try:
                year, month, _, day, hour, minute, second, ms = struct.unpack_from("<8H", record, 42)
                if ms > 999:
                    raise ValueError("invalid milliseconds")
                timestamp = datetime(year, month, day, hour, minute, second, ms * 1000).isoformat()
            except (ValueError, struct.error) as error:
                raise DataError("Invalid timestamp in a measurement record.") from error
            depth = number(struct.unpack_from("<d", record, 26)[0])
            if depth is None or abs(depth) > 100000:
                raise DataError("Invalid depth in a measurement record.")
            row = {"sample": len(rows), "depth_m": depth, "timestamp": timestamp,
                   "speed_m_min": number(struct.unpack_from("<d", record, 60)[0]),
                   "voltage_V": number(struct.unpack_from("<d", record, 92)[0]),
                   "current_mA": number(struct.unpack_from("<d", record, 100)[0]),
                   "chi2": _scalar(record, "SgrProc", "Chi2", "")}
            for key, name in zip(FACTORS, ("K", "U", "Th")):
                value = _scalar(record, "SgrProc", name, "Bq/kg")
                error = _scalar(record, "SgrProc", name + "-Error", "Bq/kg")
                if value is None:
                    raise DataError(f"Missing {name} object in a measurement record.")
                row[key] = value * factors[key]
                row[key + "_err"] = error * factors[key] if error is not None else None
            raw_spectrum = None
            row.update({"counts": None, "live_s": None, "dead_s": None, "GR_API": None})
            if size == 4378:
                # Observed SGR40 packet: uint16 milliseconds, uint32 live/dead/counts,
                # then 512 little-endian uint16 bins. Validate count total per record.
                _, live, dead, counts = struct.unpack_from("<HIII", record, 180)
                raw_spectrum = list(struct.unpack_from("<512H", record, 203))
                if sum(raw_spectrum) != counts:
                    raise DataError("Spectrum/count mismatch: this TFD packet layout is not supported.")
                row.update(counts=counts, live_s=live * 40e-9, dead_s=dead * 40e-9)
                row["GR_API"] = counts / row["live_s"] * gr_factor if live else None
            marker = record.find(b"StabSpectrum")
            energy = record.find(b"\x03\0\0\0keV", marker)
            if energy < 0 or energy + 11 > size:
                raise DataError("Missing stabilized spectrum metadata.")
            bins = struct.unpack_from("<I", record, energy + 7)[0]
            if bins != 300 or energy + 11 + bins * 4 > size:
                raise DataError("Unsupported stabilized spectrum length.")
            values = list(struct.unpack_from(f"<{bins}f", record, energy + 11))
            if not all(math.isfinite(x) and x >= 0 for x in values):
                raise DataError("Invalid stabilized spectrum values.")
            energy_step, energy_start = struct.unpack_from("<ff", record, energy - 8)
            spectra.append(raw_spectrum)
            stabilized.append(values)
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise DataError(f"Please use a file with at most {MAX_ROWS:,} measurements.")
        position = following
    if not rows:
        raise DataError("No supported spectral gamma measurements were found in this file.")
    warnings = ["Prototype TFD decoding validated against the supplied S5 CSVs; validate other acquisitions against the logger.",
                "GR is derived from counts / live time × the header calibration. Speed and power fields remain candidate interpretations.",
                "Elemental factors and the stabilized spectrum's energy step are read from the file; vendor calibration has not been independently verified.",
                "Hole ID is inferred from the filename; confirm it before export. Coordinates are not in the file."]
    return {"metadata": {**metadata(filename, rows, "TFD", warnings),
                         "calibration": {**factors, "GR_factor": gr_factor},
                         "energy_step_keV": energy_step, "energy_start_keV": energy_start},
            "raw": rows, "spectra": spectra, "stabilized": stabilized}


def csv_reader(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise DataError("CSV files must be encoded as UTF-8.") from error
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise DataError("The CSV is empty. Include a header row and measurements.")
    return reader


def parse_csv(data, filename):
    reader = csv_reader(data)
    headers = reader.fieldnames
    if "depth_m" not in headers:
        raise DataError("The CSV must contain a depth_m column (depth in metres).")
    if any(x.startswith(("ch_", "bin_")) for x in headers):
        raise DataError("This is a spectrum file. Upload measurements first, then attach this spectrum CSV.")
    aliases = {"GR_API": ("GR_API", "GR_API_candidate"), "K_pct": ("K_pct", "K_converted"),
               "U_ppm": ("U_ppm", "U_converted"), "Th_ppm": ("Th_ppm", "Th_converted"),
               "K_pct_err": ("K_pct_err", "K-Error_converted"),
               "U_ppm_err": ("U_ppm_err", "U-Error_converted"),
               "Th_ppm_err": ("Th_ppm_err", "Th-Error_converted"),
               "chi2": ("chi2", "Chi2_converted"),
               "speed_m_min": ("speed_m_min", "speed_candidate_m_min"),
               "voltage_V": ("voltage_V", "voltage_candidate_V"),
               "current_mA": ("current_mA", "current_candidate_mA"),
               "live_s": ("live_s",), "dead_s": ("dead_s",), "counts": ("counts",)}
    if not any(h in headers for key in CURVES for h in aliases[key]):
        raise DataError("Include at least one curve: GR_API, K_pct, U_ppm, or Th_ppm (the supplied *_converted columns also work).")
    rows, samples = [], set()
    for index, entry in enumerate(reader):
        if index >= MAX_ROWS:
            raise DataError(f"Please use a file with at most {MAX_ROWS:,} measurements.")
        depth = number(entry.get("depth_m"))
        if depth is None:
            raise DataError(f"Row {index + 2}: depth_m must be a finite number.")
        try:
            sample = int(entry.get("sample", index))
        except (ValueError, TypeError) as error:
            raise DataError(f"Row {index + 2}: sample must be an integer.") from error
        if sample in samples:
            raise DataError(f"Row {index + 2}: duplicate sample ID {sample}.")
        samples.add(sample)
        row = {"sample": sample, "depth_m": depth, "timestamp": entry.get("timestamp", "")}
        for key, choices in aliases.items():
            row[key] = next((number(entry[h]) for h in choices if h in entry), None)
        rows.append(row)
    if not rows:
        raise DataError("The CSV has no measurement rows.")
    return {"metadata": metadata(filename, rows, "CSV", ["Hole ID is inferred from the filename; confirm before export.",
            "CSV units are taken from column names. Candidate columns retain the source's unverified interpretation."]),
            "raw": rows, "spectra": [None] * len(rows), "stabilized": [None] * len(rows)}


def attach_spectra(dataset, data, filename):
    reader = csv_reader(data)
    fields = reader.fieldnames
    prefix = "ch_" if "ch_0" in fields else "bin_" if "bin_0" in fields else None
    if not prefix or not {"sample", "depth_m"}.issubset(fields):
        raise DataError("Spectrum CSV needs sample, depth_m and consecutive ch_0… or bin_0… columns.")
    columns = [name for name in fields if name.startswith(prefix)]
    if columns != [f"{prefix}{i}" for i in range(len(columns))] or not 1 <= len(columns) <= 4096:
        raise DataError("Spectrum columns must be consecutively numbered and limited to 4,096 bins.")
    lookup = {r["sample"]: i for i, r in enumerate(dataset["raw"])}
    output, seen = [None] * len(lookup), set()
    for index, entry in enumerate(reader):
        if index >= MAX_ROWS:
            raise DataError("Too many spectrum rows.")
        try:
            sample = int(entry["sample"])
        except (ValueError, TypeError) as error:
            raise DataError("Spectrum sample IDs must be integers.") from error
        if sample not in lookup or sample in seen:
            raise DataError(f"Spectrum sample {sample} is duplicated or does not match the measurements.")
        seen.add(sample)
        row_index = lookup[sample]
        depth = number(entry["depth_m"])
        if depth is None or abs(depth - dataset["raw"][row_index]["depth_m"]) > 0.0001:
            raise DataError(f"Depth mismatch for spectrum sample {sample}; use files from the same run.")
        # Our exports retain a blank row for a measurement without a spectrum.
        # Keep that gap when the file is imported again.
        if all(not str(entry.get(c) or "").strip() for c in columns):
            continue
        values = [number(entry[c]) for c in columns]
        if any(v is None or v < 0 for v in values):
            raise DataError(f"Invalid spectrum value in sample {sample}.")
        output[row_index] = values
    available = sum(row is not None for row in output)
    if not available:
        raise DataError("The spectrum CSV contains no available spectra.")
    target = "spectra" if prefix == "ch_" else "stabilized"
    dataset[target] = output
    dataset["metadata"].setdefault("attachments", []).append(Path(filename).name)
    return available
