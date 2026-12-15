"""Section 4: fixed-budget 20-repository queue from the frozen AIDev v5 tables (seed 42, same screen as pilot 1)."""
from common3 import *
from datetime import datetime, timezone
sys.path.insert(0,str(P1))
from inputs import parquet, REV, metadata  # reads the pilot-1 range cache
import platform, pyarrow

REPO_CAP=20
PR_CAP=5

def main():
    frozen_check()
    cols={'repository':['id','full_name','is_forked','language'],'pull_request':['id','repo_id','number','merged_at','agent']}
    reps=parquet('repository').read(columns=cols['repository'],use_threads=False).to_pylist()
    prs=parquet('pull_request').read(columns=cols['pull_request'],use_threads=False).to_pylist()
    by={r['id']:r for r in reps};cand=defaultdict(list);counts=Counter()
    for p in prs:
        counts['pop_PRs']+=1;r=by.get(p['repo_id'])
        if not r:continue
        if r['language']!='Java':continue
        counts['Java_PRs']+=1
        if r['is_forked']!=False:continue
        counts['Java_nonfork_PRs']+=1
        if not p['merged_at'] or utc(p['merged_at'])>=utc(CUTOFF):continue
        counts['pre_cutoff_PRs']+=1;cand[r['id']].append(p)
    ordered=sorted(cand,key=order)
    original=set(ordered[:5])
    selection=[];queue=[]
    for i,rid in enumerate(ordered):
        stage='attempt' if i<REPO_CAP else 'repository_cap'
        selection.append(dict(rank=i+1,repo_id=rid,repo=by[rid]['full_name'],stage='repository',reason=stage,original_pilot=rid in original,eligible_agent_prs=len(cand[rid])))
        if i>=REPO_CAP:continue
        for j,p in enumerate(sorted(cand[rid],key=lambda p:order(p['id']))):
            reason='attempt' if j<PR_CAP else 'agent_PR_cap'
            selection.append(dict(rank=i+1,repo_id=rid,repo=by[rid]['full_name'],stage='agent_PR',pr_id=p['id'],number=p['number'],reason=reason,original_pilot=rid in original,in_pilot1_queue=rid in original and j<3))
            if j<PR_CAP:queue.append(dict(repo_rank=i+1,repo=by[rid]['full_name'],original_pilot=rid in original,**p))
    counts.update(candidate_repositories=len(ordered),attempted_repositories=min(REPO_CAP,len(ordered)),queued_agent_PRs=len(queue))
    save('selection3',selection);save('queue3',queue)
    manifest=dict(dataset_revision=REV,seed=42,cutoff=CUTOFF,history_end=HISTORY_END,days=DAYS,repository_cap=REPO_CAP,agent_pr_cap=PR_CAP,
                  comparison=dict(window_days=180,max_candidates=30,stop_after_eligible=2),large_pr_threshold=20,
                  created_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),columns=cols,
                  versions=dict(python=platform.python_version(),pyarrow=pyarrow.__version__,git=subprocess.check_output(['git','--version'],text=True).strip(),
                                javac=subprocess.run([str(JAVA/'javac'),'-version'],capture_output=True,text=True).stdout.strip() or subprocess.run([str(JAVA/'javac'),'-version'],capture_output=True,text=True).stderr.strip()),
                  counts=counts)
    (OUT/'manifest3.json').write_text(json.dumps(manifest,indent=2))
    print(counts)
    for s in selection:
        if s['stage']=='repository' and s['reason']=='attempt':print(s['rank'],s['repo'],s['eligible_agent_prs'],'original' if s['original_pilot'] else 'new')

if __name__=='__main__':main()
