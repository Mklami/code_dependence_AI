import csv
import json
from datetime import datetime, timezone
import platform
from collections import Counter
from inputs import CACHE, DATA, REV, hashlib, metadata, parquet
import pyarrow

CUTOFF = '2026-04-01T00:00:00+00:00'
DAYS = [0, 30, 60, 90, 180]


def utc(x):
    d = datetime.fromisoformat(str(x).replace('Z','+00:00'))
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def order(i):
    return hashlib.sha256(f'42:{i}'.encode()).hexdigest()


def write(name, rows, fields=None):
    rows = list(rows)
    fields = fields or list(dict.fromkeys(k for r in rows for k in r))
    path = DATA/(name+'.csv')
    if not fields and path.exists():
        with path.open() as f:fields=next(csv.reader(f),[])
    with path.with_suffix('.tmp').open('w', newline='') as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)
    path.with_suffix('.tmp').replace(path)


def main():
    columns = {'repository':['id','full_name','is_forked','language'],
               'pull_request':['id','repo_id','number','merged_at','agent'],
               'all_pull_request':['id']}
    tables = {n:parquet(n) for n in columns}
    reps, prs = [tables[n].read(columns=columns[n], use_threads=False).to_pylist() for n in ['repository','pull_request']]
    by_id = {r['id']:r for r in reps}
    assert len(by_id)==len(reps) and len({p['id'] for p in prs})==len(prs)
    assert len({(p['repo_id'],p['number']) for p in prs})==len(prs)
    counts = Counter()
    counts['all_PR_index_rows']=tables['all_pull_request'].metadata.num_rows
    candidates = {}
    for p in prs:
        counts['pop_PRs']+=1
        r=by_id.get(p['repo_id'])
        if not r: continue
        counts['joined_PRs']+=1
        if r['language']!='Java': continue
        counts['Java_PRs']+=1
        if r['is_forked'] != False: continue
        counts['Java_nonfork_PRs']+=1
        if not p['merged_at'] or utc(p['merged_at'])>=utc(CUTOFF): continue
        counts['merged_timestamp_before_cutoff_PRs']+=1
        candidates.setdefault(r['id'],[]).append(p)
    ordered=sorted(candidates,key=order)
    selection=[]
    for r in reps:
        rid=r['id']
        reason=('non_Java' if r['language']!='Java' else 'fork_or_unknown' if r['is_forked']!=False else
                'no_pre_cutoff_merge' if rid not in candidates else 'attempt' if rid in ordered[:5] else 'repository_cap')
        selection.append(dict(repo_id=rid,repo=r['full_name'],stage='dataset_repository',reason=reason))
    queue=[]
    for rid in ordered[:5]:
        for i,p in enumerate(sorted(candidates[rid],key=lambda p:order(p['id']))):
            row=dict(repo=by_id[rid]['full_name'],**p)
            selection.append(dict(repo_id=rid,repo=row['repo'],pr_id=p['id'],number=p['number'],stage='dataset_PR',reason='attempt' if i<3 else 'agent_PR_cap'))
            if i<3: queue.append(row)
    counts.update(pop_repositories=len(reps),Java_repositories=sum(r['language']=='Java' for r in reps),
                  Java_nonfork_repositories=sum(r['language']=='Java' and r['is_forked']==False for r in reps),
                  pre_cutoff_candidate_repositories=len(ordered),attempt_budget_PRs=len(queue))
    write('selection',selection)
    write('queue',queue)
    manifest=dict(dataset_revision=REV, seed=42, cutoff=CUTOFF, history_end='2026-09-30T23:59:59+00:00',
                  retrieval_utc=datetime.fromtimestamp((CACHE/'revision.json').stat().st_mtime,timezone.utc).isoformat(),
                  days=DAYS,columns=columns,schemas={n:str(p.schema_arrow) for n,p in tables.items()},
                  files={n:metadata()[n+'.parquet'] for n in tables},join='pull_request.repo_id -> repository.id (many to one)',
                  versions=dict(python=platform.python_version(),pyarrow=pyarrow.__version__),counts=counts)
    (DATA/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(counts,queue,flush=True)


if __name__=='__main__': main()
