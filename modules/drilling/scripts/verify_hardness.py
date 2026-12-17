"""Offline comparison only; reference columns never enter the replay adapter."""
import argparse,json
from pathlib import Path
from statistics import mean
from openpyxl import load_workbook
from drillx.bootstrap import build_analytics_application,load_parameters
from drillx.infrastructure.ingestion.excel import ExcelDataSource

def main():
    p=argparse.ArgumentParser(); p.add_argument('workbook'); p.add_argument('--config',default='config'); p.add_argument('--timezone',required=True); args=p.parse_args()
    config=Path(args.config); app=build_analytics_application(config)
    machine=json.loads((config/'machine.json').read_text())['machine_id']
    wb=load_workbook(args.workbook,read_only=True,data_only=True)
    try:
        rows=iter(wb['Mesures (simulées)'].values); headers=next(rows); refs={}
        for row in rows:
            d=dict(zip(headers,row))
            if d['Sondage'] is not None: refs[(d['Sondage'],d['De (m)'],d['À (m)'])]=(d['Énergie spécifique (MJ/m³)'],d['Dureté estimée UCS (MPa)'],d['Classe de dureté'])
    finally: wb.close()
    errors=[]; classes=0; unavailable=0
    for m in ExcelDataSource(args.workbook,load_parameters(config/'parameters.json'),machine_id=machine,source_timezone=args.timezone,delay=0).read():
        c,_=app.execute(m); r=c.results['hardness']; ref=refs[(m.borehole_id,m.depth_from,m.depth_to)]
        if r.ucs_mpa is None: unavailable+=1; continue
        errors.append((abs(r.mse_mpa-ref[0]),abs(r.ucs_mpa-ref[1]))); classes+=r.hardness_class==ref[2]
    print(json.dumps(dict(reference_rows=len(refs),available=len(errors),unavailable=unavailable,mse_mae=mean(e[0] for e in errors),mse_max=max(e[0] for e in errors),ucs_mae=mean(e[1] for e in errors),ucs_max=max(e[1] for e in errors),class_matches=classes),indent=2))
if __name__=='__main__': main()
