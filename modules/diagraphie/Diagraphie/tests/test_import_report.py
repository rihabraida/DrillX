import base64
import copy
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape
from zipfile import ZipFile

from Diagraphie import server
from Diagraphie.drillx import acquisition, attachments, model_store, prediction, reporting
from Diagraphie.drillx.parser import DataError, parse_csv
from Diagraphie.drillx.processing import apply

ROOT = Path(__file__).resolve().parents[1]
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aWQAAAABJRU5ErkJggg==')


def workbook(headers=None, rows=None, percent=False, duplicate_sheet=False):
    headers = headers or ['Profondeur (m)', 'K (%)', 'U (ppm)', 'Th (ppm)']
    rows = rows or [['0', '0.012' if percent else '1,2', '10', '5'], ['0,1', '0.02' if percent else '2', '20', '6']]
    output = io.BytesIO()
    with ZipFile(output, 'w') as archive:
        sheet_nodes = '<sheet name="Données" sheetId="1" r:id="s1"/>' + ('<sheet name="Second" sheetId="2" r:id="s2"/>' if duplicate_sheet else '')
        archive.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+sheet_nodes+'</sheets></workbook>')
        archive.writestr('xl/_rels/workbook.xml.rels', '<Relationships><Relationship Id="s1" Target="worksheets/sheet1.xml"/>'+('<Relationship Id="s2" Target="worksheets/sheet2.xml"/>' if duplicate_sheet else '')+'</Relationships>')
        archive.writestr('xl/styles.xml', '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="9"/></cellXfs></styleSheet>')
        xml_rows = ['<row r="3">'+''.join(f'<c r="{chr(65+i)}3" t="inlineStr"><is><t>{escape(value)}</t></is></c>' for i, value in enumerate(headers))+'</row>']
        for number, values in enumerate(rows, 4):
            cells = []
            for index, value in enumerate(values):
                if percent and index == 1:
                    cells.append(f'<c r="B{number}" s="1"><v>{value}</v></c>')
                else:
                    cells.append(f'<c r="{chr(65+index)}{number}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
            xml_rows.append(f'<row r="{number}">'+''.join(cells)+'</row>')
        sheet = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+''.join(xml_rows)+'</sheetData></worksheet>'
        archive.writestr('xl/worksheets/sheet1.xml', sheet)
        if duplicate_sheet:
            archive.writestr('xl/worksheets/sheet2.xml', sheet)
    return output.getvalue()


class WorkbookImportTests(unittest.TestCase):
    def test_french_columns_decimal_commas_and_percent_formatted_cells(self):
        ordinary = acquisition.parse_workbook(workbook(), 'F2_UP.xlsx')
        formatted = acquisition.parse_workbook(workbook(percent=True), 'F2_UP.xlsx')
        self.assertEqual([row['K_pct'] for row in ordinary['raw']], [1.2, 2])
        self.assertEqual([row['K_pct'] for row in formatted['raw']], [1.2, 2])
        self.assertEqual(ordinary['raw'][1]['depth_m'], .1)
        self.assertEqual(ordinary['metadata']['worksheet'], 'Données')
        self.assertEqual(ordinary['metadata']['format'], 'XLSX')
        self.assertTrue(all(value is None for value in ordinary['spectra']))

    def test_ambiguous_sheets_wrong_units_invalid_values_are_rejected(self):
        for data in [workbook(duplicate_sheet=True), workbook(headers=['Depth (ft)', 'K (%)', 'U (ppm)', 'Th (ppm)']),
                     workbook(headers=['Depth (m)', 'K (ppm)', 'U (ppm)', 'Th (ppm)']),
                     workbook(rows=[['0', 'not numeric', '10', '5']]), b'not an Excel file']:
            with self.subTest(size=len(data)), self.assertRaises(DataError):
                acquisition.parse_workbook(data, 'invalid.xlsx')


class ReportAndImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        source = ROOT/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv'
        cls.model = model_store.train(cls.temp.name, source.read_bytes(), source.name)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def dataset(self):
        data = parse_csv(b'depth_m,K_pct,U_ppm,Th_ppm,GR_API,chi2\n0,1,10,5,100,1\n0.1,1,20,5,110,1\n0.2,1,200,5,120,1\n0.3,1,,5,100,1\n0.4,1,30,5,100,99\n', 'F2_UP.csv')
        apply(data);prediction.run(data, self.model)
        return data

    def test_report_uses_final_readings_current_predictions_and_escaped_user_text(self):
        data = self.dataset()
        reporting.update(data, {'expected_revision': 0, 'expected_processing_revision': 1,
                               'fields': {'project': '<script>bad()</script>', 'interpretation': 'Geologist note: review the high-U interval.'}})
        image = attachments.image_record(PNG, 'log.png');data['plot_images'] = [image]
        original = copy.deepcopy(data)
        html = reporting.render(data, self.model, 5, image_loader=lambda image: PNG)
        self.assertIn('Log Header', html);self.assertIn('Final Results, Analysis & Interpretation', html)
        self.assertIn('&lt;script&gt;bad()&lt;/script&gt;', html)
        self.assertNotIn('<script>bad()</script>', html)
        self.assertIn('Geologist note: review', html)
        self.assertIn('data:image/png;base64,', html)
        self.assertIn('simulated F1 data', html)
        self.assertNotIn('src="/report-view.js"', html)
        self.assertIn('Model-based interpretation', html)
        self.assertEqual(data, original)
        result = reporting.summary(data, self.model, 5)
        self.assertEqual(result['estimated_count'], 2)
        self.assertAlmostEqual(result['peak']['estimated_P2O5_pct'], self.model['slope']*20+self.model['intercept'])
        self.assertEqual(len(result['intervals']), 1)
        apply(data, {'depth_shift': 1})
        with self.assertRaises(DataError):reporting.render(data, self.model)
        fallback = reporting.render(data, self.model, strict=False)
        self.assertIn('No current P₂O₅ predictions', fallback)

    def test_report_settings_have_independent_revision_and_do_not_reprocess(self):
        data = self.dataset();history = copy.deepcopy(data['history'])
        request = {'expected_revision': 0, 'expected_processing_revision': 1, 'fields': {'project': 'Hackathon', 'log_date': '2026-12-17', 'threshold_pct': '0'}}
        self.assertEqual(reporting.update(data, request)['revision'], 1)
        self.assertEqual(data['report']['fields']['threshold_pct'], '0')
        self.assertEqual(data['history'], history)
        with self.assertRaises(DataError):reporting.update(data, request)
        for fields in [{'log_date': 'bad'}, {'water_depth_m': '-1'}, {'analyst': ['invalid']}, {'threshold_pct': '101'}, {'threshold_pct': 'nan'}]:
            with self.assertRaises(DataError):reporting.update(data, {'expected_revision': 1, 'expected_processing_revision': 1, 'fields': fields})

    def test_automatic_report_needs_no_manual_fields_and_follows_applied_results(self):
        data = self.dataset()
        first = reporting.default_fields(data, self.model)
        for field in ('project', 'borehole', 'company', 'analysis_date', 'analyst', 'log_type', 'interpretation', 'conclusions'):
            self.assertTrue(first[field], field)
        self.assertIn('7.36%', first['interpretation'])
        apply(data, edits=[{'sample': 1, 'field': 'U_ppm', 'value': 40, 'reason': 'Verified reading'}])
        prediction.run(data, self.model, {'threshold_pct': 9})
        updated = reporting.default_fields(data, self.model)
        self.assertIn('14.03%', updated['interpretation'])
        self.assertEqual(reporting.interval_threshold(data), 9)
        html = reporting.render(data, self.model)
        self.assertIn('14.03%', html)
        self.assertIn('selected threshold of 9.00%', html)
        self.assertIn('Uranium–P₂O₅ relationship', html)
        self.assertIn('Predicted lithology distribution', html)
        for removed in ('Borehole information', 'Logging information', 'Water depth', 'Casing diameter', 'Not provided'):
            self.assertNotIn(removed, html)
        self.assertEqual(reporting.settings(data)['fields'], {})

    def test_image_validation_and_complete_digitization_provenance(self):
        image = attachments.image_record(PNG, '../plot.png')
        self.assertEqual(image['filename'], 'plot.png')
        for data in [b'<svg>script</svg>', b'not an image']:
            with self.assertRaises(DataError):attachments.image_record(data, 'fake.png')
        dataset = self.dataset();dataset['plot_images'] = [image]
        track = {'left_px': 10, 'right_px': 100, 'left_value': 0, 'right_value': 100, 'points': [[20, 10], [30, 90]]}
        value = {'image_id': image['id'], 'depth': {'top_px': 10, 'bottom_px': 90, 'top_m': 0, 'bottom_m': 10, 'image_width': 200, 'image_height': 100},
                 'tracks': {key: copy.deepcopy(track) for key in ['K_pct', 'U_ppm', 'Th_ppm']}}
        clean = attachments.validate_digitization(value, dataset)
        self.assertEqual(clean['depth']['image_width'], 200)
        self.assertIn('no extrapolation', clean['method'])
        value['tracks']['K_pct']['points'][0] = [500, 10]
        with self.assertRaises(DataError):attachments.validate_digitization(value, dataset)


class ImportReportApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory();cls.before = server.DATA_DIR;server.DATA_DIR = Path(cls.temp.name)
        source = ROOT/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv'
        model_store.train(server.DATA_DIR/'.models', source.read_bytes(), source.name)
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True);cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.http.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join();server.DATA_DIR = cls.before;cls.temp.cleanup()

    def call(self, path, body=None):
        return urlopen(Request(self.base+path, data=json.dumps(body).encode() if isinstance(body, dict) else body), timeout=20)

    def test_measurement_excel_exports_applied_values_and_missing_cells(self):
        original = workbook(rows=[['0', '1.2', '10', '5'], ['0.1', '', '20', '']])
        dataset = json.load(self.call('/api/upload?filename=Final_UP.xlsx', original))
        route = '/api/datasets/'+dataset['id']
        dataset = json.load(self.call(route+'/process', {
            'expected_revision': 1,
            'actions': [{'kind': 'replace', 'scope': 'sample', 'sample': dataset['raw'][0]['sample'],
                         'field': 'U_ppm', 'value': 45, 'reason': 'Validated reading'}]}))
        response = self.call(route+'/export/xlsx')
        self.assertIn('spreadsheetml.sheet', response.headers['Content-Type'])
        self.assertIn('Final_measurements.xlsx', response.headers['Content-Disposition'])
        exported = acquisition.parse_workbook(response.read(), 'Final_UP.xlsx')
        for actual, expected in zip(exported['raw'], dataset['processed']):
            for key in ('depth_m', 'K_pct', 'U_ppm', 'Th_ppm'):
                self.assertEqual(actual[key], expected[key])
        self.assertEqual(exported['raw'][0]['U_ppm'], 45)
        self.assertEqual(exported['raw'][1]['Th_ppm'], None)
        self.assertEqual(json.load(self.call(route))['raw'][0]['U_ppm'], 10)

    def test_excel_image_header_report_and_bundle_roundtrip(self):
        original = workbook()
        dataset = json.load(self.call('/api/upload?filename=F2_UP.xlsx', original));route = '/api/datasets/'+dataset['id']
        self.assertEqual((server.dataset_path(dataset['id'])/'original.xlsx').read_bytes(), original)
        self.assertEqual(len(dataset['predictions']['application']['rows']), 2)
        self.assertEqual(dataset['predictions']['application']['counts']['estimated'], 2)
        self.assertTrue(all('Missing GR_API' in row['qc_flags'] for row in dataset['processed']))
        image = json.load(self.call(route+'/images?filename=plot.png', PNG))
        self.assertEqual(self.call(route+'/images/'+image['id']).read(), PNG)
        report = json.load(self.call(route+'/report', {'expected_revision': 0, 'expected_processing_revision': 1, 'fields': {'project': 'Team demo', 'analyst': 'Reviewer', 'threshold_pct': '3'}}))
        self.assertEqual(report['revision'], 1)
        self.assertIn('Team demo', self.call(route+'/report?threshold=3').read().decode())
        self.assertIn('selected threshold of 5.00%', self.call(route+'/report').read().decode())
        self.assertIn('attachment;', self.call(route+'/export/report').headers['Content-Disposition'])
        self.assertIn('sha256-'+reporting.PRINT_SCRIPT_HASH, self.call(route+'/report').headers['Content-Security-Policy'])
        with ZipFile(io.BytesIO(self.call(route+'/export/zip').read())) as bundle:
            self.assertIn('global_survey_report.html', bundle.namelist())
            self.assertIn('selected threshold of 5.00%', bundle.read('global_survey_report.html').decode())
            self.assertEqual(bundle.read('source/original.xlsx'), original)
            self.assertEqual(bundle.read('plots/'+image['storage_name']), PNG)
            self.assertEqual(json.loads(bundle.read('processing_history.json'))['report']['fields']['analyst'], 'Reviewer')
        with self.assertRaises(HTTPError):self.call(route+'/report?threshold=nan')

    def test_restored_upload_and_no_data_example_report(self):
        page = self.call('/').read().decode()
        self.assertIn('accept=".tfd,.csv,.xlsx"', page)
        self.assertIn('id="choose-plot-images"', page)
        self.assertNotIn('/api/example-report.pdf', page)
        self.assertIn('/api/example-report.pdf', (server.ROOT/'static/report-builder.js').read_text())
        for restored in ('id="load-sample"', 'id="attach-button"', 'id="spectrum-input"', 'TFD · CSV'):
            self.assertIn(restored, page)
        before = sorted(path.name for path in server.DATA_DIR.iterdir())
        example = self.call('/api/example-report').read().decode()
        self.assertIn('DrillX example survey', example)
        self.assertIn('Analysis & Prediction Plots', example)
        self.assertNotIn('Not provided', example)
        self.assertEqual(before, sorted(path.name for path in server.DATA_DIR.iterdir()))
        dataset = json.load(self.call('/api/upload?filename=F2_UP.xlsx', workbook()))
        defaults = json.load(self.call('/api/datasets/'+dataset['id']+'/report-defaults'))['fields']
        self.assertEqual(defaults['borehole'], 'F2')
        self.assertTrue(defaults['interpretation'])
