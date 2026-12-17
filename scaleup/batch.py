"""Resumable batch runner over the frozen repository order (protocol v1, section 5).

Usage: batch.py --batches 1 [--workers 2]          one or more batch numbers / ranges, e.g. 1  2  3-12  all
Each repository runs as its own process (run_repo.py); finished repositories (DONE.json) are skipped. Before each
start the runner checks free disk space; if it is below resources.min_free_gib it stops starting new work and
records the remaining queue. State: data/run_state.json; per-repository logs: .cache/logs/.
"""
from su import *
import argparse
import trees4

LOGS=CACHE/'logs';LOGS.mkdir(exist_ok=True)
STATE=None
M2=CACHE/'m2'


def parse_batches(spec,maxb):
    out=set()
    for part in spec.split(','):
        if part=='all':out.update(range(1,maxb+1))
        elif '-' in part:a,b=part.split('-');out.update(range(int(a),int(b)+1))
        else:out.add(int(part))
    return out


def evict_m2(cap):
    size=du(M2)
    if size<=cap:return 0
    jars=sorted((p.stat().st_mtime,p) for p in M2.rglob('*.jar') if time.time()-p.stat().st_mtime>float(os.environ.get('SCALEUP_M2_MIN_AGE_S',3600)))
    freed=0
    for _,p in jars:
        if size-freed<=cap*0.8:break
        s=p.stat().st_size;p.unlink(missing_ok=True);freed+=s
    log('storage',f'evicted {freed>>20} MiB of jars (m2 was {size>>20} MiB)')
    return freed


def busy(name):
    """A run_repo process for this repository is alive (e.g. left running by a replaced runner)."""
    out=subprocess.run(['ps','ax','-o','command='],capture_output=True,text=True).stdout.splitlines()
    return any(len(l.split())>=3 and l.split()[1].endswith('/run_repo.py') and l.split()[2]==name for l in out)


def live_workers():
    """All run_repo processes on the host (including ones left by a replaced runner)."""
    out=subprocess.run(['ps','ax','-o','command='],capture_output=True,text=True).stdout.splitlines()
    return sum(1 for l in out if len(l.split())>=3 and l.split()[1].endswith('/run_repo.py') and 'Python' in l.split()[0])


def done(name):
    deferred=json.loads((OUT/'deferred.json').read_text()) if (OUT/'deferred.json').exists() else {}
    return name in deferred or (OUT/'repos'/name.replace('/','__')/'DONE.json').exists()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--batches',default='1');ap.add_argument('--workers',type=int,default=CONFIG['resources']['workers'])
    a=ap.parse_args()
    global STATE
    STATE=OUT/f"run_state_{a.batches.replace(',','_')}.json"
    frozen_check()
    frame=load('frame_repositories')
    sel=parse_batches(a.batches,max(int(r['batch']) for r in frame))
    queue=[r for r in sorted(frame,key=lambda r:int(r['position'])) if int(r['batch']) in sel and not done(r['repo'])]
    running={};failed=defaultdict(int);finished=[];stopped=None;t0=time.time()
    def state():
        jdump(STATE,dict(updated_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),batches=a.batches,workers=a.workers,
                         remaining=[r['repo'] for r in queue],running=list(running),finished_this_run=finished,failures=dict(failed),stopped=stopped,
                         free_gib=round(free_gib(),2),cache_bytes=du(CACHE),elapsed_s=round(time.time()-t0),
                         resume_command=f'cd {HERE} && {PY} batch.py --batches {a.batches} --workers {a.workers}'))
    while queue or running:
        for name,(proc,row,fh,ts) in list(running.items()):
            if proc.poll() is None:continue
            fh.close();running.pop(name)
            if proc.returncode==0 and done(name):finished.append(name);log('batch',f'done {name} {round(time.time()-ts)}s')
            else:
                failed[name]+=1;log('batch',f'failed {name} rc={proc.returncode}')
                trees4.remove_repo(name)
                if failed[name]<2:queue.append(row)
            state()
        if queue and len(running)<a.workers and live_workers()<a.workers and stopped is None:
            if free_gib()<CONFIG['resources']['min_free_gib']:
                evict_m2(int(CONFIG['resources']['m2_cap_gib']*2**30*0.5))
                if free_gib()<CONFIG['resources']['min_free_gib'] and not running:
                    stopped=f'free disk {free_gib():.2f} GiB below {CONFIG["resources"]["min_free_gib"]} GiB';state();break
            else:
                evict_m2(int(float(os.environ.get('SCALEUP_M2_CAP_GIB',CONFIG['resources']['m2_cap_gib']))*2**30))
                row=queue.pop(0);name=row['repo']
                if done(name):continue
                if busy(name):queue.append(row);time.sleep(2);continue
                fh=open(LOGS/(name.replace('/','__')+'.log'),'a')
                running[name]=(subprocess.Popen([PY,str(HERE/'run_repo.py'),name],stdout=fh,stderr=subprocess.STDOUT,cwd=HERE),row,fh,time.time())
                log('batch',f'start {name} rank={row["rank"]}');state()
                continue
        time.sleep(5)
    state()
    print(json.dumps(json.loads(STATE.read_text()),indent=1))


if __name__=='__main__':main()
