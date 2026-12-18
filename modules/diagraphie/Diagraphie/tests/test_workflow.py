import copy
import csv
import io
import json
import math
import re
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

from Diagraphie.drillx.parser import DataError, attach_spectra, parse_csv, parse_tfd
from Diagraphie.drillx.processing import process
import Diagraphie.server as server

ROOT = Path(__file__).resolve().parents[1]


class SampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'source/S5_UP.tfd').read_bytes()
        cls.data = parse_tfd(cls.source, 'S5_UP.tfd')
        cls.csv_data = parse_csv((ROOT / 'source/S5_measurements.csv').read_bytes(), 'S5_measurements.csv')

    def test_every_measurement_matches_reference_csv(self):
        self.assertEqual(len(self.data['raw']), 460)
        for actual, expected in zip(self.data['raw'], self.csv_data['raw']):
            self.assertEqual(actual.keys(), expected.keys())
            for key in actual:
                if isinstance(expected[key], float):
                    self.assertAlmostEqual(actual[key], expected[key], places=9, msg=f'{actual["sample"]}: {key}')
                else:
                    self.assertEqual(actual[key], expected[key], f'{actual["sample"]}: {key}')
        first = self.data['raw'][0]
        self.assertAlmostEqual(first['K_pct'], .9914773965)
        self.assertAlmostEqual(first['U_ppm'], 7.4613939285)
        self.assertIsNone(first['GR_API'])
        self.assertAlmostEqual(first['depth_m'], 22.9162521362)

    def test_all_spectra_match_csvs_exactly(self):
        for filename, key, prefix, format_code in [('S5_raw_spectrum.csv', 'spectra', 'ch_', 'H'),
                                                  ('S5_stabilized_spectrum.csv', 'stabilized', 'bin_', 'f')]:
            with (ROOT / 'source' / filename).open() as file:
                rows = list(csv.DictReader(file))
            for row in rows:
                actual = self.data[key][int(row['sample'])]
                expected = [float(row[f'{prefix}{i}']) for i in range(len(actual))]
                if format_code == 'H': expected = [int(v) for v in expected]
                self.assertEqual(struct.pack(f'<{len(actual)}{format_code}', *actual),
                                 struct.pack(f'<{len(expected)}{format_code}', *expected))
            self.assertEqual(len(rows), sum(r is not None for r in self.data[key]))
        self.assertIsNone(self.data['spectra'][0])

    def test_corrections_preserve_source_and_spectra(self):
        before = copy.deepcopy(self.data)
        rows, _, edits = process(self.data, {'smooth_m': .25, 'depth_shift': .3, 'despike': True},
                                 [{'sample': 20, 'field': 'U_ppm', 'value': 12.3, 'reason': 'Verified by operator'}])
        self.assertEqual(self.data, before)
        self.assertEqual(len(rows), 460)
        self.assertAlmostEqual(rows[0]['depth_m'], before['raw'][0]['depth_m']+.3)
        self.assertIsNone(rows[0]['GR_API'])
        self.assertTrue(rows[20]['manual'])
        self.assertEqual(edits[0]['original'], before['raw'][20]['U_ppm'])
        self.assertNotEqual(rows[50]['U_ppm'], before['raw'][50]['U_ppm'])

    def test_manual_edit_is_applied_without_filters(self):
        edits = [{'sample': 2, 'field': 'U_ppm', 'value': 12.3, 'reason': 'Operator check'}]
        rows, _, _ = process(self.data, {}, edits)
        self.assertEqual(rows[2]['U_ppm'], 12.3)
        self.assertEqual(self.data['raw'][2]['U_ppm'], self.csv_data['raw'][2]['U_ppm'])

    def test_invalid_inputs(self):
        for content in [b'', b'\xff'*1000, self.source[:10000], b'not a TFD'*30]:
            with self.assertRaises(DataError): parse_tfd(content, 'bad.tfd')
        for content in [b'', b'depth_m,K_pct\nhello,1', b'depth_m,stuff\n1,2',
                        b'sample,depth_m,K_pct\n0,1,2\n0,2,3']:
            with self.assertRaises(DataError): parse_csv(content, 'bad.csv')
        for options in [{'depth_shift': float('nan')}, {'smooth_m': -1}, {'despike': 'yes'}, {'chi2_limit': 0}]:
            with self.assertRaises(DataError): process(self.data, options)
        with self.assertRaises(DataError):
            process(self.data, {}, [{'sample': 2, 'field': 'U_ppm', 'value': 12, 'reason': ''}])

    def test_attach_spectra_validates_sample_and_depth(self):
        data = copy.deepcopy(self.csv_data)
        count = attach_spectra(data, (ROOT / 'source/S5_raw_spectrum.csv').read_bytes(), 'raw.csv')
        self.assertEqual(count, 459)
        self.assertEqual(data['spectra'], self.data['spectra'])
        with self.assertRaises(DataError):
            attach_spectra(data, b'sample,depth_m,ch_0\n1,99,2\n', 'bad.csv')
        with self.assertRaises(DataError):
            attach_spectra(data, b'sample,depth_m,ch_0\n1,22.86638069,2\n1,22.86638069,3', 'bad.csv')

    def test_smoothing_uses_metres_on_irregular_depths(self):
        data = parse_csv(b'depth_m,K_pct\n0,2\n0.05,4\n2,100\n', 'test.csv')
        rows, _, _ = process(data, {'smooth_m': .25})
        self.assertEqual([r['K_pct'] for r in rows], [3, 3, 100])

    def test_smoothing_does_not_invent_negative_values_from_roundoff(self):
        rows, _, _ = process(self.data, {'smooth_m': .25, 'despike': True})
        for row in rows:
            for field in ('K_pct', 'U_ppm', 'Th_ppm'):
                self.assertGreaterEqual(row[field], 0)
                self.assertNotIn(f'Negative {field}', row['qc_flags'])
        data = parse_csv(b'depth_m,K_pct\n0,0.1\n0.05,0.2\n0.1,0\n0.15,0\n0.2,0', 'test.csv')
        rows, _, _ = process(data, {'smooth_m': .1})
        self.assertEqual(rows[-1]['K_pct'], 0)


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.original_dir = server.DATA_DIR
        server.DATA_DIR = Path(cls.temp.name)
        cls.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.httpd.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()
        server.DATA_DIR = cls.original_dir
        cls.temp.cleanup()

    def request(self, path, body=None, method=None):
        return urlopen(Request(self.base+path, data=body, method=method), timeout=15)

    def test_complete_upload_correct_restore_and_export(self):
        source = (ROOT / 'source/S5_UP.tfd').read_bytes()
        response = self.request('/api/upload?filename=S5_UP.tfd', source)
        self.assertEqual(response.status, 201)
        data = json.load(response)
        path = '/api/datasets/'+data['id']
        request = {'options': {'depth_shift': .5, 'smooth_m': .25},
                   'edits': [{'sample': 1, 'field': 'K_pct', 'value': 2.5, 'reason': 'Operator check'}],
                   'metadata': {'hole_id': 'Verified_S5', 'run_id': 'UP'}}
        processed = json.load(self.request(path+'/process', json.dumps(request).encode()))
        self.assertEqual(len(processed['history']), 2)
        self.assertEqual(processed['spectra'], data['spectra'])
        restored = json.load(self.request(path))
        self.assertEqual(restored, processed)
        output = self.request(path+'/export/csv').read().decode()
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output)))), 460)
        xyz = self.request(path+'/export/xyz?x=100&y=200&z=500').read().decode()
        xyz_rows = [line.split() for line in xyz.splitlines() if not line.startswith('#')]
        self.assertEqual(len(xyz_rows), 460)
        self.assertAlmostEqual(float(xyz_rows[0][2]), 500-processed['processed'][0]['depth_m'])
        self.assertEqual(len(xyz_rows[0]), 7)
        with zipfile.ZipFile(io.BytesIO(self.request(path+'/export/zip').read())) as archive:
            self.assertEqual(archive.read('source/original.tfd'), source)
            self.assertIn('raw_spectra.csv', archive.namelist())
            self.assertIn('stabilized_spectra.csv', archive.namelist())
            roundtrip = copy.deepcopy(data)
            attach_spectra(roundtrip, archive.read('raw_spectra.csv'), 'raw.csv')
            attach_spectra(roundtrip, archive.read('stabilized_spectra.csv'), 'stabilized.csv')
            self.assertEqual(roundtrip['spectra'], data['spectra'])
            self.assertEqual(roundtrip['stabilized'], data['stabilized'])
            history = json.loads(archive.read('processing_history.json'))
            self.assertEqual(history['edits'][0]['reason'], 'Operator check')
        reset = json.load(self.request(path+'/process', b'{"options":{},"edits":[]}'))
        self.assertEqual(reset['processed'][1]['K_pct'], data['raw'][1]['K_pct'])
        self.assertEqual(len(reset['history']), 3)
        with self.assertRaises(HTTPError) as error:
            self.request(path+'/export/xyz')
        self.assertEqual(error.exception.code, 400)

    def test_index_has_three_steps_and_predictions_tab(self):
        page = self.request('/').read().decode()
        self.assertEqual(re.findall(r'data-step="([a-z]+)"', page), ['upload', 'correct', 'export'])
        self.assertEqual(re.findall(r'data-tab="([a-z]+)"', page), ['tracks', 'spectrum', 'table', 'predictions'])
        workspace = page[page.index('id="workspace-view"'):page.index('id="export-view"')]
        self.assertIn('id="prediction-switch"', workspace)
        for removed in ('units-view', 'lab-view', 'phosphate-view', 'interpretation-form', 'Coming soon', 'Planned'):
            self.assertNotIn(removed, page)

    def test_generate_lists_only_three_download_choices(self):
        page = self.request('/').read().decode()
        self.assertEqual(sorted(re.findall(r'data-export="([a-z]+)"', page)),
                         sorted(['xlsx', 'png', 'pdf']))
        export_view = page[page.index('id="export-view"'):]
        for removed in ('/export/csv', '/export/xyz', '/export/zip', '/export/spectra', '/export/json', '/export/svg'):
            self.assertNotIn(removed, export_view)

    def test_dynamic_preview_apply_and_stale_drafts(self):
        data = json.load(self.request('/api/upload?filename=preview.csv', b'depth_m,K_pct,U_ppm\n0,1,2\n0.1,3,4\n0.2,5,6\n'))
        path = '/api/datasets/'+data['id']
        source_bytes = (server.dataset_path(data['id']) / 'dataset.json').read_bytes()
        request = {'expected_revision': len(data['history']), 'actions': [
            {'kind': 'replace', 'field': 'K_pct', 'scope': 'sample', 'sample': 1, 'value': 11.2345, 'reason': 'Verified'},
            {'kind': 'smooth', 'window_m': .4}]}
        preview = json.load(self.request(path+'/preview', json.dumps(request).encode()))
        self.assertEqual(json.load(self.request(path)), data)
        self.assertEqual((server.dataset_path(data['id']) / 'dataset.json').read_bytes(), source_bytes)
        applied = json.load(self.request(path+'/process', json.dumps(request).encode()))
        self.assertEqual([r['K_pct'] for r in applied['processed']], [r['K_pct'] for r in preview['processed']])
        self.assertEqual(applied['processed'][1]['K_pct'], 11.2345)
        self.assertEqual(len(applied['history']), len(data['history'])+1)
        self.assertEqual(applied['history'][-1]['actions'][0]['reason'], 'Verified')
        self.assertEqual(applied['raw'], data['raw'])
        for endpoint in ('preview', 'process'):
            with self.assertRaises(HTTPError) as error:
                self.request(path+'/'+endpoint, json.dumps(request).encode())
            self.assertEqual(error.exception.code, 400)
        invalid = {'expected_revision': len(applied['history']), 'actions': [{'kind': 'smooth', 'window_m': -1}]}
        with self.assertRaises(HTTPError):
            self.request(path+'/process', json.dumps(invalid).encode())
        self.assertEqual(json.load(self.request(path)), applied)
        reset = json.load(self.request(path+'/process', json.dumps({'reset': True, 'expected_revision': len(applied['history'])}).encode()))
        self.assertEqual(reset['edits'], [])
        self.assertEqual([r['K_pct'] for r in reset['processed']], [r['K_pct'] for r in data['raw']])

    def test_clear_upload_errors_and_origin_guard(self):
        with self.assertRaises(HTTPError) as error:
            self.request('/api/upload?filename=bad.tfd', b'\xff'*200)
        self.assertEqual(error.exception.code, 400)
        self.assertIn('filler', json.load(error.exception)['error'])
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(self.base+'/api/sample', data=b'', headers={'Origin':'https://example.com'}))
        self.assertEqual(error.exception.code, 403)


if __name__ == '__main__':
    unittest.main()
