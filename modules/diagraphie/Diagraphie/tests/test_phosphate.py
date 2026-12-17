import copy
import csv
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from zipfile import ZipFile

from Diagraphie.drillx import laboratory as lab,phosphate as ph
from Diagraphie.drillx.parser import DataError,parse_csv
from Diagraphie.drillx.processing import apply
import Diagraphie.server as server


def gamma():
    rows=['depth_m,GR_API,K_pct,U_ppm,Th_ppm']
    rows += [f'{i*.05+.025:.3f},100,1,{i*.5+1},3' for i in range(60)]
    data=parse_csv('\n'.join(rows).encode(),'TEST_UP.csv');apply(data);return data


def calibration(origin='synthetic',log='F1',count=60):
    return [lab.normalize_record(dict(hole_id=log,sample_id=f'{log}-{i}',kind='interval',from_m=i*.05,to_m=(i+1)*.05,
                                     gamma_depth_m=i*.05+.025,gamma_U_ppm=i*.5+1,P2O5_pct=2*(i*.5+1)+1,origin=origin)) for i in range(count)]


def seeded(rows=None):
    data=gamma();rows=calibration() if rows is None else rows
    ph.commit(data,'import',records=rows,source={'source_file':'synthetic.csv','source_sha256':'test-hash'})
    return data


def config(**changes):return dict(dict(source='file_columns',origin='synthetic',confirm_source_gamma=True),**changes)

def request(data,operation,**values):
    return dict(operation=operation,expected_revision=ph.current(data)['revision'],expected_processing_revision=len(data['history']),
                expected_laboratory_revision=lab.state_for(data)['revision'],**values)


class PhosphateTests(unittest.TestCase):
    def test_linear_fit_has_exact_coefficients_and_separate_test_points(self):
        data=seeded();before=copy.deepcopy(data)
        model=ph.fit(data,config())
        self.assertAlmostEqual(model['slope'],2);self.assertAlmostEqual(model['intercept'],1)
        self.assertAlmostEqual(model['test_metrics']['r2'],1)
        self.assertAlmostEqual(model['test_metrics']['mae'],0,places=12)
        self.assertEqual(model['test_metrics']['n'],12)
        self.assertEqual(len(model['points']),60)
        train=[r for r in model['points'] if r['split']=='train'];test=[r for r in model['points'] if r['split']=='test']
        self.assertLess(max(r['to_m'] for r in train),min(r['from_m'] for r in test))
        self.assertTrue(any(r['split']=='buffer' for r in model['points']))
        self.assertEqual(data,before)
        ph.update(data,request(data,'fit',settings=config()))
        for key in ('raw','processed','history','spectra'):self.assertEqual(data[key],before[key])

    def test_test_values_do_not_influence_regression_coefficients(self):
        data=seeded();model=ph.fit(data,config())
        for row in ph.current(data)['calibration']['records'][-12:]:row['P2O5_pct']=99
        changed=ph.fit(data,config())
        self.assertEqual(model['slope'],changed['slope']);self.assertEqual(model['intercept'],changed['intercept'])
        self.assertIsNone(changed['test_metrics']['r2'])
        self.assertGreater(changed['test_metrics']['mae'],30)

    def test_negative_and_undefined_r2_are_not_reported_as_accuracy(self):
        self.assertLess(ph.metrics([{'P2O5_pct':1,'estimated_P2O5_pct':10},{'P2O5_pct':2,'estimated_P2O5_pct':10}])['r2'],0)
        self.assertIsNone(ph.metrics([{'P2O5_pct':1,'estimated_P2O5_pct':1}])['r2'])
        self.assertAlmostEqual(ph.metrics([{'P2O5_pct':1,'estimated_P2O5_pct':3},{'P2O5_pct':3,'estimated_P2O5_pct':1}])['mae'],2)

    def test_origins_never_mix_and_multi_log_test_is_separate(self):
        records=calibration()+calibration('laboratory','REAL')
        data=seeded(records);model=ph.fit(data,config())
        self.assertEqual({r['origin'] for r in model['points']},{'synthetic'})
        model=ph.fit(data,config(origin='laboratory'))
        self.assertEqual(model['source_log_ids'],['REAL'])
        data=seeded(calibration(log='A')+calibration(log='B'))
        with self.assertRaises(DataError):ph.fit(data,config())
        model=ph.fit(data,config(validation='log_holdout',test_log_id='B'))
        self.assertEqual({r['hole_id'] for r in model['points'] if r['split']=='test'},{'B'})
        self.assertEqual({r['hole_id'] for r in model['points'] if r['split']=='train'},{'A'})

    def test_replicates_and_overlapping_intervals_stay_out_of_training(self):
        records=calibration()
        records.append({**records[-1],'sample_id':'REPLICATE'})
        # Its midpoint is in training, but the physical interval overlaps the test block.
        records.append(lab.normalize_record(dict(hole_id='F1',sample_id='OVERLAP',kind='interval',from_m=0,to_m=2.7,gamma_U_ppm=15,P2O5_pct=31,origin='synthetic')))
        data=seeded(records);model=ph.fit(data,config(buffer_m=0))
        points={r['sample_id']:r for r in model['points']}
        self.assertEqual(points['REPLICATE']['split'],points['F1-59']['split'])
        self.assertEqual(points['OVERLAP']['split'],'buffer')

    def test_laboratory_matching_fit_and_staleness(self):
        data=gamma()
        for row in calibration('laboratory','TEST'):
            lab.mutate(data,'upsert',record={key:value for key,value in row.items() if key not in ('gamma_U_ppm','gamma_depth_m')})
        fitted=ph.update(data,request(data,'fit',settings=config(source='laboratory_pairs',origin='laboratory',confirm_source_gamma=False)))
        self.assertAlmostEqual(fitted['model']['slope'],2)
        self.assertFalse(fitted['model_stale'])
        record=lab.state_for(data)['records'][0]
        lab.mutate(data,'upsert',record={**record,'P2O5_pct':4})
        self.assertTrue(ph.view(data)['model_stale'])
        with self.assertRaises(DataError):ph.update(data,request(data,'review',reviewer='G',confirm_pairing=True))
        with self.assertRaises(DataError):ph.evaluation_csv(data)

    def test_log_id_case_does_not_create_a_false_independent_test_log(self):
        rows=calibration()
        for row in rows[30:]:row['hole_id']='f1'
        data=seeded(rows)
        self.assertEqual(ph.view(data)['available']['file_columns']['synthetic']['log_ids'],['F1'])
        self.assertEqual(ph.fit(data,config())['source_log_ids'],['F1'])
        with self.assertRaises(DataError):ph.fit(data,config(validation='log_holdout',test_log_id='f1'))

    def test_review_required_application_and_range_flags(self):
        data=seeded();ph.update(data,request(data,'fit',settings=config()))
        with self.assertRaises(DataError):ph.update(data,request(data,'apply',confirm_application=True))
        with self.assertRaises(DataError):ph.update(data,request(data,'review',reviewer='G',confirm_pairing=False))
        with self.assertRaises(DataError):ph.update(data,request(data,'review',reviewer='',confirm_pairing=True))
        ph.update(data,request(data,'review',reviewer='Geologist',confirm_pairing=True,note='Synthetic test only'))
        with self.assertRaises(DataError):ph.update(data,request(data,'apply',confirm_application=False))
        original=copy.deepcopy(data['raw']);result=ph.update(data,request(data,'apply',confirm_application=True))
        self.assertGreater(result['application']['counts']['outside_training_range'],0)
        self.assertEqual(result['application']['origin'],'synthetic')
        self.assertEqual(data['raw'],original)
        self.assertTrue(all(r['estimated_P2O5_pct'] is None for r in result['application']['rows'] if r['status']=='outside_training_range'))
        result=ph.update(data,request(data,'apply',confirm_application=True,allow_extrapolation=True))
        self.assertGreater(result['application']['counts']['extrapolation'],0)
        apply(data,{'depth_shift':.5})
        view=ph.view(data);self.assertFalse(view['model_stale']);self.assertTrue(view['application_stale'])
        with self.assertRaises(DataError):ph.prediction_csv(data)

    def test_quality_and_physical_bounds_are_not_silently_clipped(self):
        data=seeded();model=ph.fit(data,config());model['review']={'reviewer':'Test'}
        data['processed'][0]['qc_flags']=['High Chi2'];data['processed'][1]['U_ppm']=None
        data['processed'][2]['U_ppm']=100
        app=ph.apply_model(data,model,{'confirm_application':True,'allow_extrapolation':True})
        self.assertEqual([r['status'] for r in app['rows'][:3]],['quality_excluded','invalid_uranium','outside_physical_range'])
        self.assertIsNone(app['rows'][2]['estimated_P2O5_pct'])
        model['intercept']=-100
        self.assertTrue(all(r['estimated_P2O5_pct'] is None for r in ph.apply_model(data,model,{'confirm_application':True})['rows']))

    def test_invalid_settings_insufficient_data_constant_uranium_atomicity(self):
        data=seeded();before=copy.deepcopy(data)
        for changes in ({'confirm_source_gamma':False},{'origin':'mixed'},{'test_block':True},{'test_block':0},{'buffer_m':-1},{'validation':'random'},{'source':'unknown'}):
            with self.subTest(changes=changes),self.assertRaises(DataError):ph.update(data,request(data,'fit',settings=config(**changes)))
            self.assertEqual(data,before)
        for revision in (True,-1,None):
            with self.assertRaises(DataError):ph.update(data,{**request(data,'fit',settings=config()),'expected_revision':revision})
        with self.assertRaises(DataError):ph.update(data,request(data,'import',records=[],source={}))
        with self.assertRaises(DataError):ph.fit(seeded(calibration(count=15)),config())
        constant=calibration()
        for row in constant:row['gamma_U_ppm']=1
        with self.assertRaises(DataError):ph.fit(seeded(constant),config())

    def test_import_calibration_requires_uranium_and_preserves_french_origin(self):
        content='Forage;ID échantillon;De (m);À (m);Centre (m);U (ppm);P₂O₅ (% masse);Origine\nF1;F1-1;0;0,05;0,025;3,79;0,63;Simulée\n'.encode()
        rows,source=ph.import_calibration(content,'paired.csv','laboratory')
        self.assertEqual(rows[0]['gamma_U_ppm'],3.79);self.assertEqual(rows[0]['origin'],'synthetic')
        self.assertEqual(rows[0]['hole_id'],'F1');self.assertEqual(rows[0]['gamma_depth_m'],.025)
        with self.assertRaises(DataError):ph.import_calibration(b'log_id,sample_id,from_m,to_m,P2O5_pct,origin\nF1,A,0,.05,2,synthetic\n','missing.csv')
        with self.assertRaises(DataError):lab.normalize_record(dict(hole_id='A',sample_id='A',from_m=0,to_m=.05,P2O5_pct=2,origin='synthetic',gamma_U_ppm=3,gamma_depth_m=1))

    def test_correcting_an_assay_interval_detaches_the_old_file_gamma_pair(self):
        data=gamma();row=calibration('laboratory','TEST',count=1)[0]
        lab.mutate(data,'upsert',record=row)
        saved=lab.state_for(data)['records'][0]
        edited={key:value for key,value in saved.items() if key not in ('gamma_U_ppm','gamma_depth_m')}
        edited.update(from_m=.05,to_m=.1)
        lab.mutate(data,'upsert',record=edited)
        current=lab.state_for(data)['records'][0]
        self.assertNotIn('gamma_U_ppm',current)
        self.assertNotIn('gamma_depth_m',current)
        self.assertEqual(lab.state_for(data)['history'][-1]['before'][0]['gamma_U_ppm'],1)
        self.assertEqual(lab.laboratory_view(data)['pairs'][0]['U_ppm'],1.5)

    def test_export_metadata_and_refit_invalidate_review_and_predictions(self):
        data=seeded();ph.update(data,request(data,'fit',settings=config()))
        ph.update(data,request(data,'review',reviewer='G',confirm_pairing=True))
        ph.update(data,request(data,'apply',confirm_application=True))
        evaluation=list(csv.DictReader(io.StringIO(ph.evaluation_csv(data).decode('utf-8-sig'))))
        predictions=list(csv.DictReader(io.StringIO(ph.prediction_csv(data).decode('utf-8-sig'))))
        self.assertEqual({r['origin'] for r in evaluation},{'synthetic'});self.assertEqual(predictions[0]['origin'],'synthetic')
        result=ph.update(data,request(data,'fit',settings=config(test_block=1)))
        self.assertIsNone(result['model']['review']);self.assertIsNone(result['application'])
        self.assertEqual(result['model']['status'],'exploratory')
        self.assertEqual(len(ph.current(data)['history']),5)

