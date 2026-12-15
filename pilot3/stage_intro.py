"""Introductions and snapshot plans for verified PRs. Usage: stage_intro.py agent|comparison"""
from common3 import *
from datetime import timedelta
import intro3, collect3

def plan(R,post,merged_at):
    """Pilot-1 rule: last frozen first-parent revision at or before merge + d days; history must extend past target."""
    out={}
    merged=utc(merged_at)
    for day in DAYS:
        target=int((merged+timedelta(days=day)).timestamp())
        out[day]=post if day==0 else ex.snapshot_sha(R['history'],post,target)
    return out

def run(kind):
    frozen_check()
    prs=load('agent_prs') if kind=='agent' else [p for p in load('comparison_screen3') if p['eligible']=='True']
    done={r['pr_id']:r for r in load(f'stages_{kind}')} if (OUT/f'stages_{kind}.csv').exists() else {}
    methods=[r for r in load(f'methods_{kind}')] if (OUT/f'methods_{kind}.csv').exists() else []
    aside=[r for r in load(f'refactoring_{kind}')] if (OUT/f'refactoring_{kind}.csv').exists() else []
    snaps=[r for r in load(f'plan_{kind}')] if (OUT/f'plan_{kind}.csv').exists() else []
    stages=list(done.values())
    for p in prs:
        if p['pr_id'] in done:continue
        done[p['pr_id']]=p  # a comparison PR eligible for two anchors is extracted once
        st=dict(pr_id=p['pr_id'],repo=p['repo'],number=p['number'],reason='' if kind=='comparison' else (p.get('reason','') or ''),production_files_changed='',methods=0,large_pr=False)
        if not st['reason']:
            R=collect3.Repo.get(p['repo'],p['repo_id'])
            try:
                reason,nfiles,intro,set_aside=intro3.introduce(R['r'],p['repo_id'],p['pre'],p['post'])
            except Exception as e:
                reason,nfiles,intro,set_aside='extraction failed: '+str(e)[:150],'',[],[]
            st.update(reason=reason,production_files_changed=nfiles,methods=len(intro),large_pr=len(intro)>20)
            for a in set_aside:aside.append(dict(pr_id=p['pr_id'],**a))
            if intro:
                days=plan(R,p['post'],p['merged_at'])
                for m in intro:
                    methods.append(dict(pr_id=p['pr_id'],repo=p['repo'],repo_id=p['repo_id'],number=p['number'],origin='agent_attributed' if kind=='agent' else 'no_detected_agent',
                                        post=p['post'],merged_at=p['merged_at'],**m))
                    for day,sha in days.items():snaps.append(dict(method_id=m['method_id'],pr_id=p['pr_id'],repo=p['repo'],day=day,sha=sha or ''))
        stages.append(st)
        save(f'stages_{kind}',stages);save(f'methods_{kind}',methods);save(f'refactoring_{kind}',aside,['pr_id','path','signature','reason','prior']);save(f'plan_{kind}',snaps)
        print(p['repo'],p['number'],st['reason'],st['methods'],flush=True)

if __name__=='__main__':run(sys.argv[1])
