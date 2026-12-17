import copy
import csv
import io
from pathlib import Path
import unittest

from Diagraphie.drillx import laboratory as lab, lithology, phosphate as ph
from Diagraphie.drillx.parser import DataError
from Diagraphie.tests.test_phosphate import seeded, config


def points():
    rows=[]
    for label,k,u,th in [('Clay',2,10,12),('Carbonate',.3,3,2)]:
        for i in range(20):
            rows.append(dict(lithology=label,gamma_K_pct=k+i*.001,U_ppm=u+i*.01,gamma_Th_ppm=th+i*.01,
                             split='train' if i<16 else 'test'))
    return rows


class LithologyTests(unittest.TestCase):
    def test_supervised_predictions_are_separate_from_reference_labels(self):
        rows=points();model=lithology.fit(rows)
        self.assertEqual(model['status'],'fitted')
        row=dict(rows[0],lithology='Incorrect reference',P2O5_pct=100,depth_m=999)
        self.assertEqual(lithology.predict(model,row),('Clay','predicted'))
        self.assertEqual(rows[0]['lithology'],'Clay')

    def test_test_labels_and_values_do_not_train_centroids_or_scaling(self):
        rows=points();model=lithology.fit(rows)
        changed=copy.deepcopy(rows)
        for row in changed:
            if row['split']=='test':row.update(lithology='Unseen',gamma_K_pct=90,U_ppm=900,gamma_Th_ppm=800)
        other=lithology.fit(changed)
        for key in ('centroids','ranges','scales','classes'):self.assertEqual(model[key],other[key])
        self.assertEqual(other['test_metrics']['unseen_classes'],['Unseen'])
        self.assertEqual(other['test_metrics']['accuracy'],0)
        self.assertEqual(other['test_metrics']['coverage'],0)

    def test_missing_outside_and_ambiguous_features_are_not_classified(self):
        rows=points();model=lithology.fit(rows)
        self.assertEqual(lithology.predict(model,{**rows[0],'gamma_K_pct':None})[1],'missing_K_U_Th')
        self.assertEqual(lithology.predict(model,{**rows[0],'U_ppm':1000})[1],'outside_training_range')
        for row in rows:row.update(gamma_K_pct=1,U_ppm=2,gamma_Th_ppm=3)
        self.assertEqual(lithology.predict(lithology.fit(rows),rows[0]),(None,'ambiguous'))

    def test_insufficient_labels_do_not_prevent_phosphate_regression(self):
        model=ph.fit(seeded(),config())
        self.assertEqual(model['lithology_model']['status'],'unavailable')
        self.assertTrue(all(r['predicted_lithology'] is None for r in model['points']))
        self.assertAlmostEqual(model['slope'],2)

    def test_french_gamma_aliases_and_physical_validation(self):
        data='Forage;ID échantillon;De (m);À (m);U (ppm);K (% masse);Th (ppm);P₂O₅ (% masse);Lithologie simulée;Origine\nF1;A;0;0,05;3,79;1,97;11,66;0,63;Argile;Simulée\n'
        rows,_=lab.import_records(data.encode(),'data.csv')
        self.assertEqual(rows[0]['gamma_K_pct'],1.97);self.assertEqual(rows[0]['gamma_Th_ppm'],11.66)
        with self.assertRaises(DataError):lab.normalize_record({**rows[0],'gamma_K_pct':101})

    def test_full_workbook_example_profiles_and_threshold_exports(self):
        path=Path(__file__).resolve().parents[1]/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv'
        records,source=ph.import_calibration(path.read_bytes(),path.name)
        self.assertEqual(len(records),400)
        self.assertEqual(records[0]['gamma_K_pct'],1.97)
        self.assertEqual(records[0]['gamma_Th_ppm'],11.66)
        self.assertEqual(len({r['lithology'] for r in records}),6)
        data=seeded(records);before=copy.deepcopy(data)
        ph.commit(data,'fit',settings=config());model=ph.current(data)['model']
        self.assertEqual(model['lithology_model']['training_count'],318)
        self.assertEqual(model['lithology_model']['test_metrics']['n'],80)
        self.assertAlmostEqual(model['test_metrics']['mae'],1.62819793695)
        self.assertTrue(any(r['predicted_lithology'] for r in model['points']))
        for key in ('raw','processed','history','spectra'):self.assertEqual(data[key],before[key])
        exported=list(csv.DictReader(io.StringIO(ph.profile_csv(data,5,'F1').decode('utf-8-sig'))))
        self.assertEqual(len(exported),400)
        self.assertEqual(exported[0]['lithology'],'Recouvrement argileux')
        self.assertEqual({r['origin'] for r in exported},{'synthetic'})
        self.assertTrue(any(r['potentially_phosphatic']=='True' for r in exported))
        self.assertFalse(any(r['potentially_phosphatic']=='True' for r in csv.DictReader(io.StringIO(ph.profile_csv(data,100).decode('utf-8-sig')))))
        with self.assertRaises(DataError):ph.profile_csv(data,-1)
        with self.assertRaises(DataError):ph.profile_csv(data,5,'S5')

    def test_profile_excludes_extrapolation_and_impossible_p2o5(self):
        data=seeded();ph.commit(data,'fit',settings=config());model=ph.current(data)['model']
        for row in model['points']:
            if row['U_ppm']>model['training_U_range'][1]:
                self.assertIsNone(row['profile_P2O5_pct'])
                self.assertEqual(row['profile_status'],'outside_training_range')
        data['phosphate']['calibration']['version']+=1
        with self.assertRaises(DataError):ph.profile_csv(data)


if __name__=='__main__':unittest.main()
