"""Stage 1: reconcile the frozen AIDev v5 Java frame and fix the deterministic repository order (before outcomes).

Frame (pilot-1 eligibility, unchanged): AIDev v5 `pull_request` rows whose repository is Java, not a fork, merged
before the cutoff. Repository order: sha256('42:<repo_id>') ascending (the pilot order). Batch plan: batch 1 =
ranks 21-30 (previously unprocessed; operational check); batch 2 = ranks 1-20 (pilot repositories, processed once
and flagged; their clones also serve the validation reruns); then ranks 31-554 in batches of 10."""
from su import *
import platform
import pyarrow
from inputs import metadata


def main():
    frozen_check()
    cols={'repository':['id','full_name','is_forked','language'],'pull_request':['id','repo_id','number','merged_at','agent','state','created_at','html_url']}
    reps=parquet('repository').read(columns=cols['repository'],use_threads=False).to_pylist()
    prs=parquet('pull_request').read(columns=cols['pull_request'],use_threads=False).to_pylist()
    by={r['id']:r for r in reps}
    assert len(by)==len(reps) and len({p['id'] for p in prs})==len(prs)
    counts=Counter();cand=defaultdict(list);rejected=Counter()
    for p in prs:
        counts['pop_PRs']+=1;r=by.get(p['repo_id'])
        if not r:rejected['repository not in repository table']+=1;continue
        if r['language']!='Java':rejected['repository language not Java']+=1;continue
        counts['Java_PRs']+=1
        if r['is_forked']!=False:rejected['forked repository']+=1;continue
        counts['Java_nonfork_PRs']+=1
        if not p['merged_at']:rejected['not merged']+=1;continue
        if utc(p['merged_at'])>=utc(CUTOFF):rejected['merged on/after cutoff']+=1;continue
        counts['pre_cutoff_PRs']+=1;cand[r['id']].append(p)
    ordered=sorted(cand,key=order)
    counts['candidate_repositories']=len(ordered)
    exp=CONFIG['frame']
    reconciled=dict(repositories=len(ordered)==exp['expected_candidate_repositories'],prs=counts['pre_cutoff_PRs']==exp['expected_candidate_prs'])
    pilot1=set(ordered[:5]);pilot3=set(ordered[:20])
    plan=[*ordered[20:30],*ordered[:20],*ordered[30:]]
    repo_rows=[];pr_rows=[]
    for pos,rid in enumerate(plan):
        rank=ordered.index(rid)+1
        batch=1 if 21<=rank<=30 else 2 if rank<=20 else 3+(rank-31)//CONFIG['frame']['batch_size']
        repo_rows.append(dict(position=pos+1,rank=rank,batch=batch,repo_id=rid,repo=by[rid]['full_name'],agent_prs=len(cand[rid]),
                              pilot1_repository=rid in pilot1,pilot3_repository=rid in pilot3))
        for p in sorted(cand[rid],key=lambda p:order(p['id'])):
            pr_rows.append(dict(rank=rank,batch=batch,repo_id=rid,repo=by[rid]['full_name'],pr_id=p['id'],number=p['number'],agent=p['agent'],
                                merged_at=p['merged_at'],html_url=p['html_url'],pilot3_repository=rid in pilot3))
    save('frame_repositories',repo_rows);save('frame_prs',pr_rows)
    meta=metadata()
    manifest=dict(protocol_version=CONFIG['protocol_version'],dataset_revision=REV,seed=CONFIG['seed'],cutoff=CUTOFF,history_end=CONFIG['history_end'],days=DAYS,
                  created_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),baseline_commit=git(ROOT/'.git','rev-parse','HEAD'),
                  files={k:{x:meta[k+'.parquet'][x] for x in ('oid','size')} for k in ('repository','pull_request','all_pull_request')},
                  columns=cols,counts=dict(counts),rejections=dict(rejected),reconciled_with_pilot1=reconciled,
                  versions=dict(python=platform.python_version(),pyarrow=pyarrow.__version__,git=subprocess.check_output(['git','--version'],text=True).strip(),
                                javac=(subprocess.run([str(JAVA/'javac'),'-version'],capture_output=True,text=True).stdout.strip() or subprocess.run([str(JAVA/'javac'),'-version'],capture_output=True,text=True).stderr.strip()),
                                gh=subprocess.run(['gh','--version'],capture_output=True,text=True).stdout.splitlines()[0],os=platform.platform()),
                  config_sha256=hashlib.sha256((HERE/'config_v1.json').read_bytes()).hexdigest())
    jdump(OUT/'manifest_scaleup.json',manifest)
    print(json.dumps(dict(counts=manifest['counts'],reconciled=reconciled),indent=1))


if __name__=='__main__':main()
