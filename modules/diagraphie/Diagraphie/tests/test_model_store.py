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

from Diagraphie.drillx import model_store,prediction
from Diagraphie.drillx.parser import DataError,parse_csv
from Diagraphie.drillx.processing import apply
import Diagraphie.server as server

SOURCE=Path(__file__).resolve().parents[1]/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv'
GAMMA=b'depth_m,K_pct,U_ppm,Th_ppm,GR_API\n50,1.97,3.79,11.66,100\n50.05,1.8,4,11,110\n50.1,.3,50,2,120\n'


class ReusableModelTests(unittest.TestCase):
    def test_artifact_has_parameters_and_metrics_without_workbook_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            model=model_store.train(temp,SOURCE.read_bytes(),SOURCE.name)
            self.assertEqual(model['training_record_count'],400)
            self.assertEqual(model['origin'],'synthetic')
            self.assertEqual(model['test_metrics']['n'],80)
            self.assertEqual(model,model_store.load(temp))
            for key in ('points','records','calibration','history','review'):self.assertNotIn(key,model)
            self.assertEqual([p.name for p in Path(temp).iterdir()],['active.json'])
            before=(Path(temp)/'active.json').read_bytes()
            self.assertEqual(model_store.ensure_default(temp,Path('/missing/reference.xlsx'))['id'],model['id'])
            self.assertEqual((Path(temp)/'active.json').read_bytes(),before)

    def test_one_model_predicts_two_new_logs_without_retraining_or_fake_review(self):
        with tempfile.TemporaryDirectory() as temp:
            model=model_store.train(temp,SOURCE.read_bytes(),SOURCE.name)
            for name in ('S5','S10'):
                data=parse_csv(GAMMA,name+'_UP.csv');apply(data);before=copy.deepcopy(data)
                output=prediction.run(data,model)
                self.assertEqual(output['application']['log_id'],name)
                self.assertEqual(output['model']['id'],model['id'])
                self.assertEqual(output['model']['source_log_ids'],['F1'])
                self.assertFalse(output['application']['options']['confirm_application'])
                self.assertNotIn('review',output['model'])
                self.assertTrue(any(r['predicted_lithology'] for r in output['application']['rows']))
                self.assertNotIn('phosphate',data)
                for key in ('raw','processed','spectra','history'):self.assertEqual(data[key],before[key])

    def test_corrections_invalidate_only_target_predictions(self):
        with tempfile.TemporaryDirectory() as temp:
            model=model_store.train(temp,SOURCE.read_bytes(),SOURCE.name)
            data=parse_csv(GAMMA,'S5_UP.csv');apply(data);prediction.run(data,model)
            apply(data,{'depth_shift':.5})
            self.assertTrue(prediction.view(data,model)['stale'])
            with self.assertRaises(DataError):prediction.csv_bytes(data,model)
            view=prediction.view(data,model)
            prediction.update(data,model,{'model_id':model['id'],'expected_revision':view['revision'],'expected_processing_revision':view['processing_revision']})
            self.assertFalse(prediction.view(data,model)['stale'])
            self.assertEqual(data['predictions']['application']['rows'][0]['depth_m'],50.5)
            with self.assertRaises(DataError):prediction.update(data,model,{'model_id':'forged','expected_revision':2,'expected_processing_revision':2})


class SharedPredictorApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.old=server.DATA_DIR;server.DATA_DIR=Path(cls.temp.name)
        cls.model=model_store.train(server.DATA_DIR/'.models',SOURCE.read_bytes(),SOURCE.name)
        cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start();cls.base=f'http://127.0.0.1:{cls.http.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join();server.DATA_DIR=cls.old;cls.temp.cleanup()
    def call(self,path,body=None):return urlopen(Request(self.base+path,data=json.dumps(body).encode() if isinstance(body,dict) else body),timeout=20)

    def test_upload_predicts_automatically_and_second_upload_reuses_the_model(self):
        model_before=(server.DATA_DIR/'.models/active.json').read_bytes()
        for name in ('S5','S10'):
            data=json.load(self.call('/api/upload?filename='+name+'_UP.csv',GAMMA))
            self.assertEqual(data['predictions']['model']['id'],self.model['id'])
            self.assertEqual(len(data['predictions']['application']['rows']),3)
            self.assertEqual(data['predictions']['application']['log_id'],name)
            self.assertNotIn('phosphate',data)
            route='/api/datasets/'+data['id']
            output=json.load(self.call(route+'/prediction'));self.assertFalse(output['stale'])
            self.assertEqual(output['trained_model']['id'],self.model['id'])
            rows=list(csv.DictReader(io.StringIO(self.call(route+'/export/predictions').read().decode('utf-8-sig'))))
            self.assertEqual(len(rows),3);self.assertEqual({r['log_id'] for r in rows},{name})
            body={'model_id':self.model['id'],'expected_revision':output['revision'],'expected_processing_revision':output['processing_revision'],'threshold_pct':10}
            self.assertEqual(json.load(self.call(route+'/prediction',body))['application']['options']['threshold_pct'],10)
            with self.assertRaises(HTTPError):self.call(route+'/prediction',body)
        self.assertEqual((server.DATA_DIR/'.models/active.json').read_bytes(),model_before)

    def test_exports_never_include_the_training_workbook_or_reference_rows(self):
        data=json.load(self.call('/api/upload?filename=NEW_UP.csv',GAMMA));route='/api/datasets/'+data['id']
        folder=server.dataset_path(data['id']);(folder/'phosphate_legacy.xlsx').write_bytes(b'TRAINING_WORKBOOK_SENTINEL')
        with ZipFile(io.BytesIO(self.call(route+'/export/zip').read())) as archive:
            names=archive.namelist()
            self.assertIn('phosphate_estimates.csv',names);self.assertIn('prediction_model.json',names)
            self.assertFalse(any('calibration' in name or 'evaluation' in name or 'phosphate_legacy' in name for name in names))
            for name in names:self.assertNotIn(b'TRAINING_WORKBOOK_SENTINEL',archive.read(name))
            exported=json.loads(archive.read('prediction_model.json'))
            self.assertNotIn('points',exported);self.assertNotIn('records',exported)
        for path in ('/api/phosphate-example',route+'/export/evaluation',route+'/export/sourceprofile'):
            with self.assertRaises(HTTPError):self.call(path)
        self.assertNotIn('points',json.load(self.call(route+'/export/model'))['model'])

    def upload(self):
        data=json.load(self.call('/api/upload?filename=R_UP.csv',GAMMA));return data,'/api/datasets/'+data['id']

    def test_removed_routes(self):
        _,route=self.upload()
        for path in (route+'/units',route+'/laboratory',route+'/phosphate','/units.js','/laboratory.js','/calibration-tracks.js'):
            with self.subTest(path=path),self.assertRaises(HTTPError) as caught:self.call(path)
            self.assertIn(caught.exception.code,(400,404))
        with self.assertRaises(HTTPError) as caught:self.call(route+'/interpret',b'{"settings":{}}')
        self.assertIn(caught.exception.code,(400,404))

    def test_bundle_contents(self):
        _,route=self.upload()
        with ZipFile(io.BytesIO(self.call(route+'/export/zip').read())) as archive:names=archive.namelist()
        for name in ('corrected_measurements.csv','phosphate_estimates.csv','prediction_model.json'):self.assertIn(name,names)
        for name in ('candidate_phosphate_intervals.csv','geological_units.csv','laboratory_assays.csv','INTERPRETATION.txt'):self.assertNotIn(name,names)

    def test_legacy_dataset_bundle(self):
        data,route=self.upload()
        path=server.dataset_path(data['id'])/'dataset.json';saved=json.loads(path.read_text())
        saved['interpretation']={'intervals':[],'settings':{}};saved['geological_units']={'units':[]}
        path.write_text(json.dumps(saved))
        for kind in ('zip','json'):self.assertEqual(self.call(route+'/export/'+kind).status,200)

    def test_bundle_without_model(self):
        old=server.active_model;server.active_model=lambda:None
        try:
            _,route=self.upload()
            with ZipFile(io.BytesIO(self.call(route+'/export/zip').read())) as archive:self.assertNotIn('phosphate_estimates.csv',archive.namelist())
        finally:server.active_model=old


if __name__=='__main__':unittest.main()
