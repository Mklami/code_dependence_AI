"""Cache read-only GitHub metadata, PR index membership and frozen branch history."""
import argparse
import csv
import json
import os
import re
import subprocess
from datetime import timedelta
from urllib.parse import urlencode
from inputs import CACHE, DATA, hashlib, parquet
from screen import utc, CUTOFF, write
import pyarrow.compute as pc


def github(path):
    cache=CACHE/('gh-'+hashlib.sha256(path.encode()).hexdigest()+'.json')
    if not cache.exists():
        raw=subprocess.check_output(['gh','api','--method','GET',path])
        obj=json.loads(raw)
        cache.with_suffix('.tmp').write_text(json.dumps(obj))
        cache.with_suffix('.tmp').replace(cache)
    return json.loads(cache.read_text())


def pages(path):
    page=1
    while True:
        obj=github(path+('&' if '?' in path else '?')+f'per_page=100&page={page}')
        if isinstance(obj,dict):
            if obj['incomplete_results'] or obj['total_count']>1000: raise ValueError('incomplete search')
            obj=obj['items']
        yield from obj
        if len(obj)<100:break
        page+=1


def index_hits(ids):
    import pyarrow as pa
    pool=pa.array(ids)
    hits=set()
    p=parquet('all_pull_request')
    for batch in p.iter_batches(columns=['id'],use_threads=False):
        col=batch.column(0)
        hits.update(pc.filter(col,pc.is_in(col,value_set=pool)).to_pylist())
    return hits


def git(repo,*args):
    return subprocess.check_output(['git','--git-dir',str(repo),*args],text=True).strip()


def mirror(name,branch):
    path=CACHE/(name.replace('/','__')+'.git')
    if not path.exists():
        subprocess.run(['git','clone','--bare','--single-branch','--branch',branch,'https://github.com/'+name+'.git',str(path)],check=True)
    return path


def patch(repo,sha):
    diff=subprocess.check_output(['git','--git-dir',str(repo),'diff',sha+'^',sha])
    return subprocess.check_output(['git','patch-id','--stable'],input=diff).split()[:1]


def integration(repo,post,commits,number):
    parents=git(repo,'show','-s','--format=%P',post).split()
    if len(parents)==2 and parents[1]==commits[-1]:return parents[0],'merge','second parent equals PR head'
    if len(parents)!=1:raise ValueError('unverified merge parents')
    # Ordered patch identity verifies the whole sequence, including the one-commit case.
    integrated=list(reversed(git(repo,'rev-list','--first-parent',f'--max-count={len(commits)}',post).split()))
    try:
        equal=len(commits)==len(integrated) and all(a==b or (patch(repo,a) and patch(repo,a)==patch(repo,b)) for a,b in zip(commits,integrated))
    except subprocess.CalledProcessError:
        equal=False
    if equal:return git(repo,'rev-parse',integrated[0]+'^'),'rebase_or_single_equivalent','ordered PR commit identities or stable patch IDs'
    # Compare combined branch delta to actual first-parent delta.
    base=git(repo,'merge-base',parents[0],commits[-1])
    change=subprocess.check_output(['git','--git-dir',str(repo),'diff',base,commits[-1]])
    sig=subprocess.check_output(['git','patch-id','--stable'],input=change).split()[:1]
    if sig and sig==patch(repo,post):return parents[0],'squash_equivalent','aggregate PR patch equals landed single commit'
    raise ValueError('unverifiable range')


AI=re.compile(r'\bcopilot\b|\bclaude\b|\bcodex\b|\bdevin\b|\bcursor\b|\bchatgpt\b|\bgpt[- ]?[345]\b|\baider\b|\bgemini\b|\banthropic\b|\bswe.agent\b|ai.generated|generated (?:by|with) (?:an? )?ai',re.I)
BOT=re.compile(r'\[bot\]|dependabot|renovate|github-actions|^bot[-_]|[-_]bot$',re.I)


def collect(a):
    name=a['repo']; prefix='repos/'+name
    meta=github(prefix); branch=meta['default_branch']
    assert meta['id']==int(a['repo_id']) and not meta['fork']
    path=mirror(name,branch)
    frozen=DATA/'frozen_tips.json'
    tips=json.loads(frozen.read_text()) if frozen.exists() else {}
    tip=tips.get(name,{}).get('sha') or git(path,'rev-parse',branch)
    tips[name]={'branch':branch,'sha':tip}
    frozen.with_suffix('.tmp').write_text(json.dumps(tips,indent=2));frozen.with_suffix('.tmp').replace(frozen)
    history=git(path,'rev-list','--first-parent',tip).split()
    anchor=utc(a['merged_at'])
    q=f"repo:{name} is:pr is:merged base:{branch} merged:{(anchor-timedelta(days=30)).date()}..{min(anchor+timedelta(days=30),utc(CUTOFF)).date()}"
    candidates=[]
    issue_ids={}
    for item in pages('search/issues?'+urlencode({'q':q})):
        issue_ids[item['number']]=item['id']
        t=utc(item['pull_request']['merged_at'])
        if t<utc(CUTOFF) and abs(t-anchor)<=timedelta(days=30) and item['number']!=int(a['number']):
            candidates.append((abs(t-anchor),item['number']))
    if int(a['number']) not in issue_ids:
        issue_ids[int(a['number'])]=github(f"{prefix}/issues/{a['number']}")['id']
    ranked=sorted(candidates)
    shortlist=ranked[:2]
    write('window_'+str(a['id']),[dict(agent_pr_id=a['id'],candidate_pr_id=issue_ids[n],number=n,seconds=int(delta.total_seconds()),rank=i,reason='attempt' if i<=2 else 'comparison_cap') for i,(delta,n) in enumerate(ranked,1)],['agent_pr_id','candidate_pr_id','number','seconds','rank','reason'])
    prs=[]; links=[]; audit=[]
    details=[github(f'{prefix}/pulls/{n}') for n in [int(a['number'])]+[n for _,n in shortlist]]
    hits=index_hits([issue_ids[p['number']] for p in details[1:]]) if shortlist else set()
    for idx,p in enumerate(details):
        n=p['number']; agent=idx==0
        cs=list(pages(f'{prefix}/pulls/{n}/commits'))
        if len(cs)!=p['commits']:raise ValueError('incomplete PR commits')
        messages=[c['commit']['message'] for c in cs]
        authors=[c['commit']['author']['name'] for c in cs]
        identities=[c.get('author') or {} for c in cs]
        evidence='\n'.join([p['user']['login'],p['head']['ref'],p['title'],p['body'] or '',*messages,*authors])
        signals=sorted(set(m.group() for m in AI.finditer(evidence)))
        bot=p['user']['type']=='Bot' or any(x.get('type')=='Bot' for x in identities) or any(BOT.search(v) for v in [p['user']['login'],*authors])
        reason=''
        if p['base']['ref']!=branch or not p['merged'] or utc(p['merged_at'])>=utc(CUTOFF):reason='branch_or_merge'
        if agent and (int(a['id'])!=issue_ids.get(n) or utc(a['merged_at'])!=utc(p['merged_at'])):reason='dataset_identity_mismatch'
        if not agent and (issue_ids[n] in hits or signals or bot):reason='index_or_automation_or_AI_evidence'
        row=dict(repo=name,repo_id=meta['id'],pr_id=issue_ids[n],github_pull_id=p['id'],number=n,url=p['html_url'],merged_at=p['merged_at'],branch=p['base']['ref'],default_branch=branch,tip=tip,
                 origin='agent_attributed' if agent else 'uncertain' if reason else 'no_detected_agent',agent=a['agent'] if agent else '',
                 author=p['user']['login'],author_type=p['user']['type'],head=p['head']['ref'],signals=json.dumps(signals),commit_authors=json.dumps(sorted(set(authors))),
                 trailers=json.dumps([l for msg in messages for l in msg.splitlines() if re.match(r'^(Co-authored-by|Generated-by|Signed-off-by):',l,re.I)]),
                 multiple_authors=len(set(authors))>1,full_index_hit=issue_ids[n] in hits if not agent else '',bot=bot,additions=p['additions'],deletions=p['deletions'],files=p['changed_files'],
                 purpose='unknown',title=p['title'],post=p['merge_commit_sha'],pre='',strategy='',integration_evidence='',reason=reason)
        row['mixed_evidence']=bool(agent and (any(x.get('type')=='User' for x in identities) or any('co-authored-by:' in msg.lower() for msg in messages)))
        families={family for family in ('claude','codex','copilot','devin','cursor','aider','gemini','chatgpt') if any(family==sig.lower() for sig in signals)}
        row['conflicting_agent_evidence']=bool(agent and any(family not in a['agent'].lower() for family in families))
        if row['conflicting_agent_evidence']:row.update(origin='uncertain',reason='conflicting agent families');reason=row['reason']
        if not reason:
            try:
                if row['post'] not in history:raise ValueError('post absent from frozen first-parent chain')
                # Fetch PR objects without checking out or executing project code.
                if len(git(path,'show','-s','--format=%P',row['post']).split())==1:
                    head=cs[-1]['sha']
                    if subprocess.run(['git','--git-dir',str(path),'cat-file','-e',head+'^{commit}'],stderr=subprocess.DEVNULL).returncode:
                        subprocess.run(['git','--git-dir',str(path),'fetch','--no-tags','origin',f'refs/pull/{n}/head'],check=True)
                    git(path,'update-ref',f'refs/study/pulls/{n}',head)
                row['pre'],row['strategy'],row['integration_evidence']=integration(path,row['post'],[c['sha'] for c in cs],n)
            except (ValueError,subprocess.CalledProcessError) as e:row['reason']=str(e)
        prs.append(row)
        if not agent:links.append(dict(agent_pr_id=a['id'],candidate_pr_id=issue_ids[n],number=n,rank=idx,reason=row['reason'] or 'screened_in',window_candidates=len(candidates),same_branch=prs[0]['branch']==row['branch'],anchor_verified=not prs[0]['reason'],eligible_pair=not row['reason'] and not prs[0]['reason'] and prs[0]['branch']==row['branch']))
    return prs,links


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--limit',type=int,default=1)
    args=parser.parse_args()
    prs={};links=[]
    for a in list(csv.DictReader((DATA/'queue.csv').open()))[:args.limit]:
        batch,pairs=collect(a)
        for p in batch:
            if p['pr_id'] not in prs or p['agent']:prs[p['pr_id']]=p
        links+=pairs
        write('pull_requests',prs.values());write('comparison_candidates',links,['agent_pr_id','candidate_pr_id','number','rank','reason','window_candidates','same_branch','anchor_verified','eligible_pair'])
        print([(p['number'],p['origin'],p['reason']) for p in batch],flush=True)
