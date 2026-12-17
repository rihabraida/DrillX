import copy
import csv
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile
from xml.sax.saxutils import escape

from Diagraphie.drillx import laboratory as lab
from Diagraphie.drillx.parser import DataError, parse_csv
from Diagraphie.drillx.processing import apply
import Diagraphie.server as server


def gamma():
    data = parse_csv(b'depth_m,GR_API,K_pct,U_ppm,Th_ppm,chi2\n0.025,10,1,2,3,1\n0.075,10,1,4,3,1\n0.125,10,1,6,3,9\n0.175,10,1,8,3,1\n', 'S10_UP.csv')
    apply(data)
    return data


def assay(**changes):
    return dict(dict(hole_id='S10', sample_id='LAB-001', kind='interval', from_m=0, to_m=.1,
                     P2O5_pct=12.5, origin='laboratory', lab_name='Test laboratory', method='XRF'), **changes)


def workbook():
    """Small French workbook with instruction sheet, title rows and inline strings."""
    stream=io.BytesIO()
    with ZipFile(stream,'w') as z:
        z.writestr('xl/workbook.xml','<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Mode emploi" sheetId="1" r:id="rId1"/><sheet name="Données" sheetId="2" r:id="rId2"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels','<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>')
        rows=[]
        for n, values in [(6,['Forage','ID échantillon','De (m)','À (m)','P₂O₅ (% masse)','Origine']),
                          (7,['F1','F1-001','0','0.05','0.63','Simulée'])]:
            cells=''.join(f'<c r="{chr(65+i)}{n}" t="inlineStr"><is><t>{escape(v)}</t></is></c>' for i,v in enumerate(values))
            rows.append(f'<row r="{n}">{cells}</row>')
        z.writestr('xl/worksheets/sheet2.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+''.join(rows)+'</sheetData></worksheet>')
    return stream.getvalue()


class LaboratoryTests(unittest.TestCase):
    def test_intervals_use_half_open_bounds_and_mean_valid_uranium(self):
        data=gamma();original=copy.deepcopy(data)
        lab.mutate(data,'upsert',record=assay())
        pair=lab.laboratory_view(data)['pairs'][0]
        self.assertEqual(pair['U_ppm'],3)
        self.assertEqual(pair['gamma_samples'],[0,1])
        self.assertEqual(pair['status'],'matched')
        self.assertEqual(data['raw'],original['raw'])
        self.assertEqual(data['processed'],original['processed'])
        self.assertEqual(data['history'],original['history'])
        self.assertEqual(data['spectra'],original['spectra'])
        lab.mutate(data,'upsert',record=assay(sample_id='ENDPOINT',from_m=.075,to_m=.125))
        self.assertEqual(lab.laboratory_view(data)['pairs'][1]['gamma_samples'],[1])

    def test_points_tolerance_zero_and_no_automatic_interpolation(self):
        data=gamma();lab.mutate(data,'upsert',record=assay(kind='point',from_m=.05))
        pair=lab.laboratory_view(data)['pairs'][0]
        self.assertEqual(pair['status'],'matched');self.assertEqual(pair['valid_count'],1)
        self.assertIn(pair['U_ppm'],[2,4])
        lab.mutate(data,'settings',settings={'point_tolerance_m':0})
        self.assertEqual(lab.laboratory_view(data)['pairs'][0]['status'],'outside_tolerance')

    def test_identifiers_quality_and_depth_ranges_are_explicit(self):
        data=gamma()
        inputs=[assay(sample_id='OTHER',hole_id='F1'),assay(sample_id='FLAG',from_m=.1,to_m=.15),
                assay(sample_id='PARTIAL',from_m=0,to_m=1),assay(sample_id='OUT',from_m=5,to_m=6),
                assay(sample_id='GAP',from_m=.03,to_m=.04)]
        for record in inputs:lab.mutate(data,'upsert',record=record)
        view=lab.laboratory_view(data)
        self.assertEqual([p['status'] for p in view['pairs']],['different_borehole','no_valid_uranium','partial_range','outside_range','no_readings'])
        lab.mutate(data,'settings',settings={'exclude_flagged':False})
        self.assertEqual(lab.laboratory_view(data)['pairs'][1]['U_ppm'],6)
        self.assertEqual(lab.laboratory_view(data)['pairs'][1]['flagged_count'],1)

    def test_sparse_intervals_and_zero_signals_are_not_silently_filled(self):
        data = parse_csv(b'depth_m,GR_API,K_pct,U_ppm,Th_ppm\n0.025,1,1,0,1\n0.075,1,1,2,1\n0.125,1,1,4,1\n1.025,1,1,6,1\n1.075,1,1,8,1\n', 'S10_UP.csv')
        apply(data)
        for record in (assay(sample_id='ZERO', kind='point', from_m=.025, origin='synthetic'),
                       assay(sample_id='GAP', from_m=0, to_m=1.1),
                       assay(sample_id='UNCOVERED', from_m=.1, to_m=.8)):
            lab.mutate(data, 'upsert', record=record)
        view = lab.laboratory_view(data)
        self.assertEqual(view['pairs'][0]['U_ppm'], 0)
        self.assertEqual(view['pairs'][0]['status'], 'matched')
        self.assertEqual(view['summary']['synthetic_pairs'], 1)
        self.assertEqual([p['status'] for p in view['pairs'][1:]], ['depth_gap', 'depth_gap'])
        before = copy.deepcopy(data)
        for settings in ({'point_tolerance_m': -1}, {'point_tolerance_m': True}, {'exclude_flagged': 'yes'}, {'depth_reference': 'unknown'}):
            with self.subTest(settings=settings), self.assertRaises(DataError):
                lab.mutate(data, 'settings', settings=settings)
        self.assertEqual(data, before)

    def test_pairing_refreshes_after_processing_and_reference_change(self):
        data=gamma();lab.mutate(data,'upsert',record=assay())
        before=copy.deepcopy(data['laboratory'])
        apply(data,{'depth_shift':1},[dict(sample=0,field='U_ppm',value=10,reason='Verified')])
        self.assertEqual(lab.laboratory_view(data)['pairs'][0]['U_ppm'],7)
        self.assertEqual(data['laboratory'],before)
        lab.mutate(data,'settings',settings={'depth_reference':'applied'})
        self.assertEqual(lab.laboratory_view(data)['pairs'][0]['status'],'outside_range')

    def test_validation_atomic_duplicates_updates_delete_and_history(self):
        data=gamma();lab.mutate(data,'upsert',record=assay(P2O5_pct=0))
        saved=copy.deepcopy(data)
        for changes in ({'P2O5_pct':-1},{'P2O5_pct':101},{'P2O5_pct':True},{'P2O5_pct':'<0.1'},
                        {'P2O5_pct':float('nan')},{'from_m':-1},{'to_m':0},{'sample_id':''},{'origin':''},
                        {'analysis_date':'2026-02-30'},{'hole_id':''}):
            with self.subTest(changes=changes),self.assertRaises(DataError):
                lab.mutate(data,'upsert',record=assay(sample_id='NEW',**changes) if 'sample_id' not in changes else assay(**changes))
            self.assertEqual(data,saved)
        with self.assertRaises(DataError):lab.mutate(data,'import',records=[assay(sample_id='NEW'),assay()])
        self.assertEqual(data,saved)
        old=data['laboratory']['records'][0]
        lab.mutate(data,'upsert',record={**old,'P2O5_pct':20})
        self.assertEqual(len(data['laboratory']['records']),1)
        self.assertEqual(data['laboratory']['history'][-1]['before'][0]['P2O5_pct'],0)
        lab.mutate(data,'delete',record_id=old['id'])
        self.assertEqual(data['laboratory']['records'],[])
        self.assertEqual(data['laboratory']['revision'],3)
        with self.assertRaises(DataError):lab.check_revision(data,True)
        with self.assertRaises(DataError):lab.check_revision(data,2)
        lab.check_revision(data,3)

    def test_csv_decimal_commas_and_explicit_assignment_to_current_log(self):
        content='sample_id;from_m;to_m;P2O5_pct\nA;0;0,05;24,5\n'.encode()
        with self.assertRaises(DataError):lab.import_records(content,'assays.csv','laboratory')
        rows,source=lab.import_records(content,'assays.csv','laboratory','S10')
        self.assertEqual(rows[0]['P2O5_pct'],24.5);self.assertEqual(rows[0]['hole_id'],'S10')
        self.assertEqual(len(source['source_sha256']),64)
        with self.assertRaises(DataError):lab.import_records(content,'assays.csv','','S10')

    def test_french_excel_keeps_synthetic_origin_and_existing_ids(self):
        rows,source=lab.import_records(workbook(),'example.xlsx','laboratory','S10')
        self.assertEqual(len(rows),1);self.assertEqual(source['source_sheet'],'Données')
        self.assertEqual(rows[0]['hole_id'],'F1');self.assertEqual(rows[0]['origin'],'synthetic')
        self.assertEqual(rows[0]['P2O5_pct'],.63)
        data=gamma();lab.mutate(data,'import',records=rows,source=source)
        self.assertEqual(lab.laboratory_view(data)['summary']['laboratory_pairs'],0)
        self.assertEqual(lab.laboratory_view(data)['pairs'][0]['status'],'different_borehole')
        for content,name in [(b'bad','bad.xlsx'),(b'','empty.csv'),(b'depth_m,U_ppm\n0,2','gamma.csv')]:
            with self.subTest(name=name),self.assertRaises(DataError):lab.import_records(content,name)

    def test_template_and_exports_include_identifiers_units_origins_and_matches(self):
        data=gamma();lab.mutate(data,'upsert',record=assay())
        rows=list(csv.DictReader(io.StringIO(lab.pairs_csv(data).decode('utf-8-sig'))))
        self.assertEqual(rows[0]['P2O5_pct'],'12.5');self.assertEqual(rows[0]['U_ppm'],'3.0')
        self.assertEqual(rows[0]['depth_reference'],'original');self.assertEqual(rows[0]['origin'],'laboratory')
        template=list(csv.DictReader(io.StringIO(lab.template_csv(data).decode('utf-8-sig'))))
        self.assertEqual(template[0]['P2O5_pct'],'')

