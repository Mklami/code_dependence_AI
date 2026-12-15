"""Section 4 (RQ2): widened same-repository comparison screen, decoupled from RQ1.

For every agent PR that yielded methods: same repository, same verified default branch, merged before the
cutoff and within +/-180 days of the anchor merge. GitHub search is run with an expanding radius (7, 30, 90,
180 days) until at least 30 in-window candidates exist, so the 30 nearest by absolute merge-time distance
(ties: PR number) are complete. Candidates are processed in that order, stopping at 2 eligible PRs with at
least one new production method. Screening uses integration-time information only."""
from common3 import *
from datetime import timedelta
from urllib.parse import urlencode
import collect3, intro3, time

RADII=[7,30,90,180];MAX_CAND=30;STOP=2

def search(repo,branch,anchor_time,anchor_number):
    found={}
    for radius in RADII:
        lo=(anchor_time-timedelta(days=radius)).date();hi=min(anchor_time+timedelta(days=radius),utc(CUTOFF)).date()
        q=f"repo:{repo} is:pr is:merged base:{branch} merged:{lo}..{hi}"
        page=1
        while True:
            res=collect3.gh('search/issues?'+urlencode({'q':q,'per_page':100,'page':page}))
            if res.get('incomplete_results'):raise RuntimeError('incomplete search')
            for it in res['items']:
                t=utc(it['pull_request']['merged_at'])
                if it['number']!=anchor_number and t<utc(CUTOFF) and abs(t-anchor_time)<=timedelta(days=radius):
                    found[it['number']]=(abs(t-anchor_time).total_seconds(),it['id'],it['pull_request']['merged_at'])
            if len(res['items'])<100 or page*100>=min(res['total_count'],1000):break
            page+=1;time.sleep(2)
        if res['total_count']>1000:raise RuntimeError(f'search over 1000 results at radius {radius}')
        if sum(1 for v in found.values() if v[0]<=radius*86400)>=MAX_CAND:break
        time.sleep(2)
    ranked=sorted(found.items(),key=lambda kv:(kv[1][0],kv[0]))
    return ranked,radius

def screen_candidate(a,R,number,issue_id,hits):
    row=dict(anchor=a['number'],anchor_pr_id=a['pr_id'],repo=a['repo'],repo_id=a['repo_id'],number=number,pr_id=issue_id,full_index_hit=issue_id in hits,eligible=False,methods=0,reason='')
    if issue_id in hits:row['reason']='AIDev index';return row,[]
    p=collect3.gh(f"repos/{a['repo']}/pulls/{number}")
    cs=collect3.pages(f"repos/{a['repo']}/pulls/{number}/commits")
    row.update(github_pull_id=p['id'],url=p['html_url'],merged_at=p['merged_at'],branch=p['base']['ref'],post=p['merge_commit_sha'],author=p['user']['login'],
               additions=p['additions'],deletions=p['deletions'],files=p['changed_files'],title=p['title'],**collect3.evidence_of(p,cs))
    if len(cs)!=p['commits']:row['reason']='incomplete PR commit list';return row,[]
    if not p['merged'] or p['base']['ref']!=R['branch']:row['reason']='not merged into default branch';return row,[]
    if utc(p['merged_at'])>=utc(CUTOFF):row['reason']='merged after cutoff';return row,[]
    if json.loads(row['signals']) or row['bot']:row['reason']='automation/AI metadata';return row,[]
    try:row['pre'],row['strategy'],row['integration_evidence']=collect3.verify(a['repo'],R['r'],R['first_parent'],p,cs)
    except (ValueError,subprocess.CalledProcessError) as e:row['reason']=str(e)[:150];return row,[]
    try:reason,nfiles,intro,aside=intro3.introduce(R['r'],a['repo_id'],row['pre'],row['post'])
    except Exception as e:row['reason']='extraction failed: '+str(e)[:150];return row,[]
    row.update(production_files_changed=nfiles,methods=len(intro))
    if not intro:row['reason']=reason;return row,[]
    row.update(eligible=True,reason='eligible');return row,intro

def main():
    frozen_check()
    stages=load('stages_agent');prs={p['pr_id']:p for p in load('agent_prs')}
    anchors=[prs[s['pr_id']] for s in stages if int(s['methods'] or 0)>0]
    log_rows=load('comparison_screen3') if (OUT/'comparison_screen3.csv').exists() else []
    done={r['anchor_pr_id'] for r in log_rows}
    summary=load('comparison_anchors3') if (OUT/'comparison_anchors3.csv').exists() else []
    for a in anchors:
        if a['pr_id'] in done:continue
        R=collect3.Repo.get(a['repo'],a['repo_id'])
        try:ranked,radius=search(a['repo'],R['branch'],utc(a['merged_at']),int(a['number']))
        except Exception as e:
            summary.append(dict(anchor=a['number'],anchor_pr_id=a['pr_id'],repo=a['repo'],window_candidates='',radius='',processed=0,eligible=0,reason='search failed: '+str(e)[:150]));save('comparison_anchors3',summary);continue
        pool=ranked[:MAX_CAND];hits=index_hits([v[1] for _,v in pool]) if pool else set()
        ok=0;processed=0
        for rank,(number,(secs,issue_id,_)) in enumerate(pool,1):
            row,intro=screen_candidate(a,R,number,issue_id,hits);processed+=1
            row.update(rank=rank,seconds=int(secs));log_rows.append(row)
            save('comparison_screen3',log_rows)
            print(a['repo'],a['number'],'cand',number,row['reason'][:60],row['methods'],flush=True)
            if row['eligible']:ok+=1
            if ok>=STOP:break
        summary.append(dict(anchor=a['number'],anchor_pr_id=a['pr_id'],repo=a['repo'],window_candidates=len(ranked),radius=radius,processed=processed,eligible=ok,
                            reason='two eligible' if ok>=STOP else 'budget exhausted' if processed>=MAX_CAND else 'window exhausted'))
        save('comparison_anchors3',summary)

if __name__=='__main__':main()
