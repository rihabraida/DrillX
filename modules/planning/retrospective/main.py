"""Situation 1: keep as few existing boreholes as possible with the team model."""
import argparse,json,sys,subprocess
from pathlib import Path
from threadpoolctl import threadpool_limits
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['optimize','voxels','benchmark-estimation','benchmark-optimization'])
    p.add_argument('--dataset',default='silver',choices=['silver','phosphate'])
    p.add_argument('--seconds',type=float,help='Time for exact refinement only; 0 means unlimited. Default: silver unlimited, phosphate 25s.')
    p.add_argument('--no-voxels',action='store_true')
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--repeats',type=int,default=3)
    a=p.parse_args();ds=a.dataset;out=ROOT/'results'/ds/'optimization'
    if a.seconds is not None and a.seconds<0:p.error('Seconds must be nonnegative')
    if a.command=='optimize':
        from optimization.workflow import run
        budget=(None if ds=='silver' else 25.) if a.seconds is None else (a.seconds or None)
        run(ds,out,budget,not a.no_voxels)
    elif a.command=='voxels':
        from optimization.workflow import make_voxels
        from geological_model.blocks import load_data
        with threadpool_limits(limits=1):
            d,c=load_data(ds)
            make_voxels(ds,d,c,json.loads((out/'selection.json').read_text()),out.parent/'voxels')
    elif a.command=='benchmark-estimation':
        if ds!='silver':p.error('The expanded model-selection study is on silver. Phosphate is exploratory; see Situation 2.')
        b=ROOT/'benchmarks/estimation_study';o=ROOT/'benchmarks/estimation_silver'
        subprocess.run([sys.executable,'-m','estimation.benchmark','--data',str(ROOT/'data/silver'),'--out',str(o),'--workers',str(a.workers)],cwd=b,check=True)
        subprocess.run([sys.executable,'model_report.py','--directory',str(o),'--dataset','silver'],cwd=b,check=True)
    else:
        o=ROOT/'benchmarks'/('optimization_'+ds)
        subprocess.run([sys.executable,'-m','benchmarks.'+('silver_search' if ds=='silver' else 'phosphate_search'),'--data',str(ROOT/'data'/ds),'--out',str(o),'--repeats',str(a.repeats)],cwd=ROOT,check=True)
if __name__=='__main__':main()
