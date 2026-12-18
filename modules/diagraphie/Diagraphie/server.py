#!/usr/bin/env python3
"""Run with python3 server.py. No third-party dependencies or network services."""
import argparse
import csv
import io
import json
import mimetypes
import re
import threading
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Support both `python3 -m Diagraphie.server` and running inside Diagraphie/.
if __package__ in (None, ""):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from Diagraphie.drillx.parser import CURVES, DataError, attach_spectra, parse_csv, parse_tfd
from Diagraphie.drillx.processing import apply, finite
from Diagraphie.drillx.correction_plan import check_revision, preview_plan
from Diagraphie.drillx import model_store, prediction, acquisition, attachments, reporting, exports

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / ".drillx" / "datasets"
MAX_UPLOAD = 50 * 1024 * 1024
LOCK = threading.RLock()


def active_model():return model_store.load(DATA_DIR/'.models')


def dataset_path(dataset_id):
    if not re.fullmatch(r"[a-f0-9]{32}", dataset_id):
        raise DataError("Invalid dataset ID.")
    return DATA_DIR / dataset_id


def save(dataset):
    folder = dataset_path(dataset["id"])
    folder.mkdir(parents=True, exist_ok=True)
    pending = folder / "dataset.tmp"
    pending.write_text(json.dumps(dataset, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    pending.replace(folder / "dataset.json")


def load(dataset_id):
    path = dataset_path(dataset_id) / "dataset.json"
    if not path.is_file():
        raise DataError("This dataset was not found. Upload the file again or open the sample.")
    return json.loads(path.read_text(encoding="utf-8"))


def create(data, filename):
    suffix = Path(filename).suffix.lower()
    if suffix not in (".tfd", ".csv", ".xlsx"):
        raise DataError("Choose a .tfd acquisition, measurement .csv or .xlsx workbook.")
    dataset = parse_tfd(data, filename) if suffix == ".tfd" else acquisition.parse_workbook(data, filename) if suffix == '.xlsx' else parse_csv(data, filename)
    dataset["id"] = uuid.uuid4().hex
    dataset["history"] = []
    apply(dataset)
    model=active_model()
    if model is not None:prediction.run(dataset,model)
    folder = dataset_path(dataset["id"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ("original" + suffix)).write_bytes(data)
    save(dataset)
    return dataset


def table_csv(rows):
    columns = ["sample", "depth_m", "raw_depth_m", "timestamp", *CURVES,
               "K_pct_err", "U_ppm_err", "Th_ppm_err", "counts", "live_s", "dead_s",
               "chi2", "speed_m_min", "voltage_V", "current_mA", "qc_flags", "manual", "despiked"]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["; ".join(row[c]) if c == "qc_flags" and c in row else row.get(c, "") for c in columns])
    return stream.getvalue().encode("utf-8")


def spectrum_csv(dataset, kind):
    spectra = dataset[kind]
    bins = next((len(row) for row in spectra if row is not None), 0)
    if not bins:
        raise DataError("No spectrum is attached for this format.")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    prefix = "ch" if kind == "spectra" else "bin"
    writer.writerow(["sample", "depth_m", "corrected_depth_m", *[f"{prefix}_{i}" for i in range(bins)]])
    for raw, processed, values in zip(dataset["raw"], dataset["processed"], spectra):
        writer.writerow([raw["sample"], raw["depth_m"], processed["depth_m"], *(values if values is not None else [""] * bins)])
    return stream.getvalue().encode("utf-8")


def xyz_bytes(dataset, query):
    coordinates = [finite(query.get(key, [None])[0], label, -1e10, 1e10)
                   for key, label in (("x", "Collar X"), ("y", "Collar Y"), ("z", "Collar elevation"))]
    x, y, elevation = coordinates
    lines = ["# DrillX vertical-hole XYZ; confirm layout with the receiving application.",
             "# X Y Z GR_API K_pct U_ppm Th_ppm; Z = collar elevation - corrected depth; missing = -999.25"]
    for row in dataset["processed"]:
        values = [x, y, elevation - row["depth_m"], *[row[c] if row[c] is not None else -999.25 for c in CURVES]]
        lines.append(" ".join(f"{v:.8f}" for v in values))
    return ("\n".join(lines) + "\n").encode("utf-8")


def audit(dataset):
    result = {k: dataset[k] for k in ("metadata", "options", "edits", "history")}
    if "predictions" in dataset:
        result["predictions_history"] = dataset["predictions"]["history"]
    for key in ('report', 'digitization', 'plot_images'):
        if key in dataset:
            result[key] = dataset[key]
    return result


def report_html(dataset, threshold=None, strict=True):
    if threshold is None:
        threshold = reporting.interval_threshold(dataset)
    return reporting.render(dataset, active_model(), threshold,
                            image_loader=lambda record: (dataset_path(dataset['id']) / record['storage_name']).read_bytes(), strict=strict)


def bundle(dataset):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("corrected_measurements.csv", table_csv(dataset["processed"]))
        archive.writestr("original_measurements.csv", table_csv(dataset["raw"]))
        archive.writestr("processing_history.json", json.dumps(audit(dataset), indent=2))
        archive.writestr('global_survey_report.html', report_html(dataset, strict=False))
        for image in dataset.get('plot_images', []):
            archive.write(dataset_path(dataset['id']) / image['storage_name'], 'plots/' + image['storage_name'])
        if "predictions" in dataset:
            result=prediction.view(dataset,active_model())
            archive.writestr("prediction_model.json",json.dumps(model_store.compact(result['model']),ensure_ascii=False,indent=2))
            if result['application'] and not result['stale']:
                archive.writestr("phosphate_estimates.csv",prediction.csv_bytes(dataset,active_model()))
        for kind, filename in (("spectra", "raw_spectra.csv"), ("stabilized", "stabilized_spectra.csv")):
            if any(row is not None for row in dataset[kind]):
                archive.writestr(filename, spectrum_csv(dataset, kind))
        for file in dataset_path(dataset["id"]).iterdir():
            if file.name.startswith(("original.", "attachment_")):
                archive.write(file, "source/" + file.name)
        archive.writestr("README.txt", "DrillX spectral gamma first track\n"
            "Corrected curves are derived from original readings. Spectrum values are unchanged.\n"
            "Measurement uncertainty columns describe original acquisition uncertainties, not processed uncertainty.\n"
            "GR and speed from TFD are prototype interpretations; validate with the acquisition software.\n"
            "XYZ coordinates use the user's coordinate reference system and vertical-hole assumption.\n"
            "This bundle contains measurements, spectra, predictions, processing history and original input files.\n"
            "Lithology and P2O5 are model estimates, not laboratory measurements.\n")
    return stream.getvalue()


class Handler(BaseHTTPRequestHandler):
    server_version = "DrillX/0.1"

    def send(self, body, status=200, content_type="application/json; charset=utf-8", filename=None, script_hash=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        scripts = "'self'" + (" 'sha256-"+script_hash+"'" if script_hash else '')
        ancestors = getattr(self.server, "frame_ancestors", "'none'")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src "+scripts+"; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors "+ancestors+"")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def body(self, limit=MAX_UPLOAD):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise DataError("Invalid upload size.") from error
        if not 0 < size <= limit:
            raise DataError(f"Choose a non-empty file smaller than {limit // 1024 // 1024} MB.")
        data = self.rfile.read(size)
        if len(data) != size:
            raise DataError("The upload was incomplete. Please try again.")
        return data

    def do_GET(self):
        try:
            self.get()
        except DataError as error:
            self.send({"error": str(error)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.send({"error": "The request could not be completed. Check the server terminal."}, 500)

    def get(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self.send({"status": "ok"})
        if parsed.path == "/api/trained-model":
            with LOCK:return self.send({'model':active_model()})
        if parsed.path == '/api/example-report.pdf':
            path = ROOT/'static/example-report.pdf'
            if not path.is_file():
                raise DataError('The example PDF is unavailable. Preview the example report instead.')
            return self.send(path.read_bytes(), content_type='application/pdf', filename='DrillX_example_report.pdf')
        if parsed.path == '/api/example-report':
            source = ROOT/'source/S5_UP.tfd'
            dataset = parse_tfd(source.read_bytes(), source.name)
            dataset['id'] = 'example';dataset['history'] = []
            apply(dataset)
            model = active_model()
            if model is not None:
                prediction.run(dataset, model)
            dataset['report'] = {'revision': 0, 'fields': {'project': 'DrillX example survey'}}
            html = reporting.render(dataset, model).encode()
            return self.send(html, content_type='text/html; charset=utf-8', script_hash=reporting.PRINT_SCRIPT_HASH)
        if parsed.path == "/api/phosphate-example":
            raise DataError('The reference workbook is reserved for training and is not exported.')
        report_match = re.fullmatch(r'/api/datasets/([a-f0-9]{32})/report', parsed.path)
        if report_match:
            with LOCK:
                dataset = load(report_match[1])
                threshold = finite(parse_qs(parsed.query).get('threshold', [reporting.interval_threshold(dataset)])[0], 'Report P2O5 threshold', 0, 100)
                return self.send(report_html(dataset, threshold).encode(), content_type='text/html; charset=utf-8', script_hash=reporting.PRINT_SCRIPT_HASH)
        defaults_match = re.fullmatch(r'/api/datasets/([a-f0-9]{32})/report-defaults', parsed.path)
        if defaults_match:
            with LOCK:
                return self.send({'fields': reporting.default_fields(load(defaults_match[1]), active_model())})
        image_match = re.fullmatch(r'/api/datasets/([a-f0-9]{32})/images/([a-f0-9]{32})', parsed.path)
        if image_match:
            with LOCK:
                dataset = load(image_match[1])
                record = next((item for item in dataset.get('plot_images', []) if item['id'] == image_match[2]), None)
                if record is None:
                    return self.send({'error': 'Plot image not found.'}, 404)
                return self.send((dataset_path(dataset['id']) / record['storage_name']).read_bytes(), content_type=record['content_type'])
        prediction_match=re.fullmatch(r"/api/datasets/([a-f0-9]{32})/prediction",parsed.path)
        if prediction_match:
            with LOCK:return self.send(prediction.view(load(prediction_match[1]),active_model()))
        match = re.fullmatch(r"/api/datasets/([a-f0-9]{32})(?:/export/([a-z]+))?", parsed.path)
        if match:
            with LOCK:
                dataset = load(match[1])
            if not match[2]:
                return self.send(dataset)
            kind = match[2]
            name = re.sub(r"[^a-zA-Z0-9_-]", "_", dataset["metadata"]["hole_id"])[:60] or "drillx"
            if kind == "xlsx":
                return self.send(exports.measurement_workbook(dataset), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=name + "_measurements.xlsx")
            if kind == "csv":
                return self.send(table_csv(dataset["processed"]), content_type="text/csv; charset=utf-8", filename=name + "_corrected.csv")
            if kind == 'report':
                threshold = finite(parse_qs(parsed.query).get('threshold', [reporting.interval_threshold(dataset)])[0], 'Report P2O5 threshold', 0, 100)
                return self.send(report_html(dataset, threshold).encode(), content_type='text/html; charset=utf-8', filename=name+'_survey_report.html', script_hash=reporting.PRINT_SCRIPT_HASH)
            if kind == "model":
                model=prediction.state(dataset)['model']
                if not model:raise DataError('No fitted model is available.')
                return self.send(json.dumps({'model':model_store.compact(model)},ensure_ascii=False,indent=2).encode(),filename=name+'_prediction_model.json')
            if kind in ("sourceprofile","evaluation"):
                raise DataError('Training rows are not exported. Download the target predictions instead.')
            if kind == "predictions":
                threshold=parse_qs(parsed.query).get("threshold",[None])[0]
                content=prediction.csv_bytes(dataset,active_model(),threshold)
                return self.send(content, content_type="text/csv; charset=utf-8", filename=name + "_predictions.csv")
            if kind == "xyz":
                return self.send(xyz_bytes(dataset, parse_qs(parsed.query)), content_type="text/plain; charset=utf-8", filename=name + ".xyz")
            if kind in ("spectra", "stabilized"):
                return self.send(spectrum_csv(dataset, kind), content_type="text/csv; charset=utf-8", filename=name + "_" + kind + ".csv")
            if kind == "json":
                return self.send(json.dumps(audit(dataset), indent=2).encode(), filename=name + "_processing.json")
            if kind == "zip":
                return self.send(bundle(dataset), content_type="application/zip", filename=name + "_results.zip")
            raise DataError("Unknown export format.")
        paths = {"/": "index.html", "/app.js": "app.js", "/phosphate.js": "phosphate.js", "/target-tracks.js": "target-tracks.js", "/styles.css": "styles.css", "/favicon.svg": "favicon.svg", '/intake.js': 'intake.js', '/digitizer.js': 'digitizer.js', '/report-builder.js': 'report-builder.js'}
        filename = paths.get(parsed.path)
        if not filename:
            return self.send({"error": "Not found"}, 404)
        path = ROOT / "static" / filename
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send(path.read_bytes(), content_type=mime + "; charset=utf-8")

    def do_POST(self):
        try:
            # Local app only: prevent a different website posting to the local server.
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                return self.send({"error": "Cross-origin requests are not allowed."}, 403)
            with LOCK:
                self.post()
        except (DataError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as error:
            self.send({"error": str(error)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.send({"error": "The file could not be processed. Check the server terminal."}, 500)

    def post(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        special = re.fullmatch(r'/api/datasets/([a-f0-9]{32})/(report|images|digitization)', parsed.path)
        if special:
            dataset = load(special[1])
            if special[2] == 'report':
                result = reporting.update(dataset, json.loads(self.body(100000)))
            elif special[2] == 'images':
                if len(dataset.get('plot_images', [])) >= attachments.MAX_IMAGES:
                    raise DataError('Attach at most eight plot images per acquisition.')
                content = self.body(attachments.MAX_IMAGE)
                result = attachments.image_record(content, query.get('filename', ['plot'])[0])
                (dataset_path(dataset['id']) / result['storage_name']).write_bytes(content)
                dataset.setdefault('plot_images', []).append(result)
            else:
                result = attachments.validate_digitization(json.loads(self.body(2 * 1024 * 1024)), dataset)
                dataset['digitization'] = result
                dataset['metadata']['format'] = 'DIGITIZED'
                warning = 'Readings digitized from an image using operator-calibrated axes and interpolated trace points; review image resolution and tracing accuracy.'
                if warning not in dataset['metadata']['warnings']:
                    dataset['metadata']['warnings'].append(warning)
            save(dataset)
            return self.send(result, 201 if special[2] == 'images' else 200)
        prediction_match=re.fullmatch(r"/api/datasets/([a-f0-9]{32})/prediction",parsed.path)
        if prediction_match:
            dataset=load(prediction_match[1])
            result=prediction.update(dataset,active_model(),json.loads(self.body(1024*1024)))
            save(dataset)
            return self.send(result)
        if parsed.path == "/api/sample":
            path = ROOT / "source" / "S5_UP.tfd"
            if not path.is_file():
                raise DataError("Sample file source/S5_UP.tfd was not found.")
            return self.send(create(path.read_bytes(), path.name), 201)
        if parsed.path == "/api/upload":
            filename = query.get("filename", ["upload"])[0]
            return self.send(create(self.body(), filename), 201)
        match = re.fullmatch(r"/api/datasets/([a-f0-9]{32})/(process|spectra|preview)", parsed.path)
        if not match:
            return self.send({"error": "Not found"}, 404)
        dataset = load(match[1])
        if match[2] == "preview":
            request = json.loads(self.body(2 * 1024 * 1024))
            if not isinstance(request, dict):
                raise DataError("Preview request must be a JSON object.")
            check_revision(dataset, request.get("expected_revision"))
            return self.send(preview_plan(dataset, request.get("actions")))
        if match[2] == "spectra":
            filename = query.get("filename", ["spectrum.csv"])[0]
            data = self.body()
            attach_spectra(dataset, data, filename)
            (dataset_path(dataset["id"]) / ("attachment_" + uuid.uuid4().hex[:8] + ".csv")).write_bytes(data)
        else:
            request = json.loads(self.body(2 * 1024 * 1024))
            if not isinstance(request, dict):
                raise DataError("Processing request must be a JSON object.")
            meta = request.get("metadata", {})
            if not isinstance(meta, dict) or not isinstance(request.get("options", {}), dict):
                raise DataError("Invalid processing settings.")
            for field in ("hole_id", "run_id"):
                value = str(meta.get(field, dataset["metadata"][field])).strip()
                if not value or len(value) > 100:
                    raise DataError(f"{field} must contain 1 to 100 characters.")
                dataset["metadata"][field] = value
            if request.get("reset") is True:
                check_revision(dataset, request.get("expected_revision"))
                apply(dataset, {}, [])
                dataset["history"][-1]["actions"] = [{"kind": "reset"}]
            elif "actions" in request:
                check_revision(dataset, request.get("expected_revision"))
                plan = preview_plan(dataset, request["actions"])
                apply(dataset, plan["options"], plan["edits"])
                dataset["history"][-1]["actions"] = plan["actions"]
                dataset["history"][-1]["action_summaries"] = plan["summaries"]
            else:
                apply(dataset, request.get("options"), request.get("edits"))
        save(dataset)
        self.send(dataset)


def main():
    global DATA_DIR
    parser = argparse.ArgumentParser(description="DrillX local spectral gamma workspace")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, help="Folder for saved acquisitions and the trained predictor")
    parser.add_argument("--workspace-origin", action="append", default=[], help="Local workspace origin allowed to embed logging (repeatable)")
    args = parser.parse_args()
    for origin in args.workspace_origin:
        parsed = urlparse(origin)
        if (parsed.scheme not in ("http", "https") or parsed.hostname not in ("127.0.0.1", "localhost")
                or parsed.netloc != parsed.hostname + (":" + str(parsed.port) if parsed.port else "")
                or parsed.path or parsed.query or parsed.fragment):
            parser.error("--workspace-origin must be a local HTTP origin, e.g. http://127.0.0.1:8765")
    if args.data_dir is not None:
        DATA_DIR = args.data_dir.resolve()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    model_store.ensure_default(DATA_DIR/'.models',ROOT/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv')
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.frame_ancestors = " ".join(["'self'", *args.workspace_origin]) if args.workspace_origin else "'none'"
    print(f"DrillX is ready at http://localhost:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDrillX stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
