"""Start the three local services; Ctrl+C stops them. Python 3.12+."""
from pathlib import Path
import os, shutil, subprocess, sys, time, webbrowser, argparse, urllib.request
ROOT=Path(__file__).resolve().parent
def layout():
    # Legacy engines expect their original local data paths. One canonical source.
    for rel,target in [('modules/planning/retrospective/data','data'),('modules/planning/prospective/data','data'),('modules/drilling/data','data/drilling'),('modules/diagraphie/Diagraphie/source','data/diagraphie')]:
        p=ROOT/rel
        if not p.exists():
            try:p.symlink_to(ROOT/target,target_is_directory=True)
            except OSError:shutil.copytree(ROOT/target,p)
    (ROOT/'database').mkdir(exist_ok=True)
    (ROOT/'results').mkdir(exist_ok=True)
    saved_model=ROOT/'database/diagraphie/.models/active.json'
    bundled_model=ROOT/'data/diagraphie/trained_model.json'
    if not saved_model.exists() and bundled_model.is_file():
        saved_model.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(bundled_model,saved_model)
def main():
    p=argparse.ArgumentParser();p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    layout()
    jobs=[]
    def launch(args,cwd,env=None):
        jobs.append(subprocess.Popen([sys.executable,*args],cwd=cwd,env=env))
    try:
        drill=ROOT/'modules/drilling'
        env={**os.environ,'PYTHONPATH':str(drill/'src')}
        launch(['-m','drillx.presentation.api',str(ROOT/'data/drilling/drilling.xlsx'),'--timezone','Africa/Casablanca','--database',str(ROOT/'database/monitoring.sqlite'),'--port','8766'],drill,env)
        launch(['server.py','--port','8767','--data-dir',str(ROOT/'database/diagraphie'),
                '--workspace-origin','http://127.0.0.1:8765',
                '--workspace-origin','http://localhost:8765'],ROOT/'modules/diagraphie/Diagraphie')
        launch(['-m','uvicorn','backend.app:app','--host','127.0.0.1','--port','8765'],ROOT)
        for url in ['http://127.0.0.1:8766/api/status','http://127.0.0.1:8767/api/health','http://127.0.0.1:8765/api/health']:
            for _ in range(120):
                if any(j.poll() is not None for j in jobs):raise RuntimeError('A service exited. Check the terminal output.')
                try:
                    urllib.request.urlopen(url,timeout=1).close();break
                except OSError:time.sleep(.5)
            else:raise RuntimeError('Service startup timed out: '+url)
        print('\nDrillX workspace → http://127.0.0.1:8765\nCtrl+C stops all services.',flush=True)
        if not a.no_browser:webbrowser.open('http://127.0.0.1:8765')
        while all(j.poll() is None for j in jobs):time.sleep(1)
    except KeyboardInterrupt:pass
    finally:
        for j in jobs:
            if j.poll() is None:j.terminate()
        for j in jobs:
            try:j.wait(timeout=10)
            except subprocess.TimeoutExpired:j.kill()
if __name__=='__main__':main()
