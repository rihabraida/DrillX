"""Adapter to the original team workflows, running in isolated process."""
import sys, json, os
from pathlib import Path
def main():
    mode, root, output, raw=sys.argv[1:]
    root=Path(root); output=Path(output); p=json.loads(raw)
    engine=root/'modules/planning'/('retrospective' if mode=='historical' else 'prospective')
    os.chdir(engine);sys.path.insert(0,str(engine))
    if mode=='historical':
        from optimization import workflow
        if p.get('parallel') and sys.platform!='win32' and p['dataset']=='silver':
            from optimization.parallel import optimize_parallel
            # Only the search strategy is selected; workflow still validates and exports.
            def optimize(model,width=1,seconds=None):
                result=optimize_parallel(model,width, min(4,os.cpu_count() or 1))
                result.update(timed_out=False,search_limit_seconds=None)
                return result
            workflow.optimize=optimize
        workflow.run(p['dataset'],output/'optimization',None if p['dataset']=='silver' else 25.,True)
    else:
        args=['optimization.run','--mode','simulate' if mode=='simulation' else 'plan','--dataset',p['dataset'],'--model','Hybrid','--root',str(root),'--out',str(output),'--methods',p['method'],'--batch-size',str(p['batch'])]
        if mode=='simulation':
            args+=['--initial',str(p['initial']),'--rounds',str(p['rounds']),'--fold',str(p['fold']),'--seed',str(p['seed']),'--update',p['update'],'--target-reduction',str(p['target'])]
        else:
            args+=['--side',str(p['side']),'--spacing',str(p['spacing']),'--min-spacing',str(p['min_spacing']),'--relative-gain',str(p['relative_gain'])]
            if p.get('inside_hull'):args+=['--inside-hull']
            if p.get('data_version'):
                folder=root/'database'/'assays'/p['dataset']/p['data_version']
                args+=['--composites',str(folder/'composites.csv'),'--collars',str(folder/'collars.csv')]
        sys.argv=args
        from optimization.run import main
        main()
        if mode=='simulation':
            from optimization.workflow import voxels
            voxels(p['dataset'],output,output/'voxels'/p['method'],p['method'])
    (output/'completed.json').write_text(json.dumps({'completed':True}))
if __name__=='__main__':main()
