"""Situation 2: sequentially acquire additional boreholes using team Hybrid GP."""
import argparse,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['simulate','benchmark','voxels','historical-comparison'])
    p.add_argument('--dataset',default='silver',choices=['silver','phosphate'])
    p.add_argument('--initial',type=int);p.add_argument('--rounds',type=int)
    p.add_argument('--seeds',nargs='+',type=int,default=list(range(42,52)),help='Initial-set seeds for historical-comparison')
    p.add_argument('--batch-size',type=int,default=1)
    p.add_argument('--fold',type=int,default=1);p.add_argument('--seed',type=int,default=42)
    p.add_argument('--target-reduction',type=float,default=.8)
    p.add_argument('--methods',nargs='+',choices=['ivr','mi'],default=['ivr','mi'])
    p.add_argument('--update',choices=['fixed','refit'],default='fixed')
    p.add_argument('--max-additions',type=int)
    p.add_argument('--no-voxels',action='store_true')
    a=p.parse_args();ds=a.dataset
    if a.command=='historical-comparison':
        if ds!='silver':p.error('The archived global certificate is for silver only.')
        subprocess.run([sys.executable,'-m','benchmarks.historical_comparison','--initial',str(a.initial if a.initial is not None else 5),'--seeds',*map(str,a.seeds)],cwd=ROOT,check=True)
        return
    folder=ROOT/'results'/ds/'simulation'
    methods=a.methods
    if a.command=='benchmark':
        folder=ROOT/'benchmarks'/ds;methods=['random','farthest','maxvar','ivr','mi','beam']
    if a.command!='voxels':
        cmd=[sys.executable,'-m','optimization.run','--mode','simulate','--dataset',ds,'--model','Hybrid','--root',str(ROOT),'--initial',str(a.initial if a.initial is not None else (5 if ds=='silver' else 15)),'--rounds',str(a.rounds if a.rounds is not None else (11 if ds=='silver' else 5)),'--batch-size',str(a.batch_size),'--fold',str(a.fold),'--seed',str(a.seed),'--target-reduction',str(a.target_reduction),'--update',a.update,'--methods',*methods,'--out',str(folder)]
        if a.max_additions is not None:cmd+=['--max-additions',str(a.max_additions)]
        subprocess.run(cmd,cwd=ROOT,check=True)
        from benchmarks.report import report
        report(folder)
    if a.command!='benchmark' and not a.no_voxels:
        from optimization.workflow import voxels
        for m in methods:
            voxels(ds,folder,ROOT/'results'/ds/'voxels'/m,m)
if __name__=='__main__':main()
