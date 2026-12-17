import copy
import csv
import io
from pathlib import Path
import unittest

from Diagraphie.drillx import phosphate as ph
from Diagraphie.drillx.parser import DataError,parse_csv,parse_tfd
from Diagraphie.drillx.processing import apply
from Diagraphie.tests.test_phosphate import config,request


ROOT=Path(__file__).resolve().parents[1]


def fitted(log='S5',depths=None):
    path=ROOT/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv'
    records,source=ph.import_calibration(path.read_bytes(),path.name)
    depths=depths if depths is not None else [100+i*.05 for i in range(20)]
    lines=['depth_m,K_pct,U_ppm,Th_ppm,GR_API']
    for i,depth in enumerate(depths):
        row=records[i%len(records)]
        lines.append(f"{depth},{row['gamma_K_pct']},{row['gamma_U_ppm']},{row['gamma_Th_ppm']},100")
    data=parse_csv('\n'.join(lines).encode(),log+'_UP.csv');apply(data)
    ph.commit(data,'import',records=records,source=source)
    ph.update(data,request(data,'fit',settings=config()))
    ph.update(data,request(data,'review',reviewer='Automated test reviewer',confirm_pairing=True,note='Isolated synthetic test fixture'))
    return data


class TargetPredictionTests(unittest.TestCase):
    def test_models_transfer_by_features_not_workbook_depth_or_log_id(self):
        for name in ('S5','S10'):
            data=fitted(name);before=copy.deepcopy(data)
            result=ph.update(data,request(data,'apply',confirm_application=True,threshold_pct=0))
            target=result['application']
            self.assertEqual(target['log_id'],name)
            self.assertEqual(result['model']['source_log_ids'],['F1'])
            self.assertTrue(all(r['depth_m']>=100 for r in target['rows']))
            self.assertTrue(all(r['predicted_lithology'] for r in target['rows']))
            self.assertTrue(all(r['estimated_P2O5_pct'] is not None for r in target['rows']))
            for output,original in zip(target['rows'],data['processed']):
                for key in ('sample','depth_m','K_pct','U_ppm','Th_ppm'):self.assertEqual(output[key],original[key])
            self.assertEqual(target['schema_version'],2)
            self.assertEqual(target['origin'],'synthetic')
            for key in ('raw','processed','history','spectra'):self.assertEqual(data[key],before[key])

    def test_lithology_and_phosphate_have_distinct_domain_guards(self):
        data=fitted();model=ph.current(data)['model']
        data['processed'][0]['K_pct']=99
        data['processed'][1]['U_ppm']=200
        data['processed'][2]['Th_ppm']=None
        target=ph.apply_model(data,model,{'confirm_application':True,'exclude_flagged':False,'allow_extrapolation':True})
        self.assertIsNone(target['rows'][0]['predicted_lithology'])
        self.assertIsNotNone(target['rows'][0]['estimated_P2O5_pct'])
        self.assertEqual(target['rows'][1]['status'],'extrapolation')
        self.assertEqual(target['rows'][1]['lithology_status'],'outside_training_range')
        self.assertIsNone(target['rows'][2]['predicted_lithology'])
        self.assertIsNotNone(target['rows'][2]['estimated_P2O5_pct'])

    def test_quality_exclusion_applies_to_both_predictions_not_measured_curves(self):
        data=fitted();model=ph.current(data)['model'];data['processed'][0]['qc_flags']=['High chi2']
        excluded=ph.apply_model(data,model,{'confirm_application':True})['rows'][0]
        self.assertEqual(excluded['lithology_status'],'quality_excluded')
        self.assertIsNone(excluded['predicted_lithology']);self.assertIsNone(excluded['estimated_P2O5_pct'])
        self.assertEqual(excluded['K_pct'],data['processed'][0]['K_pct'])
        included=ph.apply_model(data,model,{'confirm_application':True,'exclude_flagged':False})['rows'][0]
        self.assertIsNotNone(included['predicted_lithology']);self.assertIsNotNone(included['estimated_P2O5_pct'])

    def test_sampling_gaps_are_not_bridged_and_support_is_clipped(self):
        data=fitted(depths=[0,.05,.1,1,1.05]);target=ph.apply_model(data,ph.current(data)['model'],{'confirm_application':True,'threshold_pct':0})
        intervals=target['intervals'];self.assertEqual(len(intervals),2)
        self.assertEqual(intervals[0]['top_m'],0);self.assertEqual(intervals[-1]['bottom_m'],1.05)
        self.assertLess(intervals[0]['bottom_m'],intervals[1]['top_m'])
        self.assertEqual(sum(r['readings'] for r in intervals),5)
        self.assertEqual(ph.candidate_intervals(target,100),[])

    def test_target_export_preserves_calibration_target_and_selected_threshold(self):
        data=fitted();ph.update(data,request(data,'apply',confirm_application=True,threshold_pct=0))
        rows=list(csv.DictReader(io.StringIO(ph.prediction_csv(data).decode('utf-8-sig'))))
        self.assertEqual(len(rows),20)
        self.assertEqual({r['log_id'] for r in rows},{'S5'})
        self.assertEqual({r['calibration_logs'] for r in rows},{'F1'})
        self.assertEqual({r['origin'] for r in rows},{'synthetic'})
        self.assertTrue(all(r['potentially_phosphatic']=='True' for r in rows))
        high=list(csv.DictReader(io.StringIO(ph.prediction_csv(data,'100').decode('utf-8-sig'))))
        self.assertTrue(all(r['potentially_phosphatic']=='False' and r['threshold_pct']=='100.0' for r in high))
        for invalid in (-1,101,float('nan'),True):
            with self.assertRaises(DataError):ph.prediction_csv(data,invalid)

    def test_small_sampling_jitter_keeps_a_contiguous_interval(self):
        data=fitted(depths=[0,.050001,.1,.150002,.2])
        target=ph.apply_model(data,ph.current(data)['model'],{'confirm_application':True,'threshold_pct':0})
        self.assertEqual(len(target['intervals']),1)
        self.assertEqual(target['intervals'][0]['readings'],5)
        self.assertEqual(target['intervals'][0]['top_m'],0)
        self.assertEqual(target['intervals'][0]['bottom_m'],.2)

    def test_processed_depth_change_and_legacy_application_require_reapplication(self):
        data=fitted();ph.update(data,request(data,'apply',confirm_application=True))
        data['phosphate']['application'].pop('schema_version')
        self.assertTrue(ph.view(data)['application_stale'])
        with self.assertRaises(DataError):ph.prediction_csv(data)
        ph.update(data,request(data,'apply',confirm_application=True))
        apply(data,{'depth_shift':.5})
        self.assertFalse(ph.model_stale(data));self.assertTrue(ph.view(data)['application_stale'])
        with self.assertRaises(DataError):ph.prediction_csv(data)

    def test_real_s5_input_keeps_all_readings_and_nonpredicted_statuses(self):
        data=parse_tfd((ROOT/'source/S5_UP.tfd').read_bytes(),'S5_UP.tfd');apply(data)
        reference=fitted();data['phosphate']=copy.deepcopy(reference['phosphate'])
        before=copy.deepcopy(data['raw'])
        target=ph.apply_model(data,ph.current(data)['model'],{'confirm_application':True})
        self.assertEqual(len(target['rows']),460)
        self.assertEqual(sum(target['lithology_counts'].values()),460)
        self.assertGreater(target['lithology_counts'].get('outside_training_range',0),0)
        self.assertGreater(target['counts'].get('outside_training_range',0),0)
        self.assertEqual(data['raw'],before)


if __name__=='__main__':unittest.main()
