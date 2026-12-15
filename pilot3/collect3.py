"""Agent-PR collection for the 20-repository queue: GitHub metadata (read-only GETs, cached), frozen branch tips,
pilot-1 provenance evidence and integration verification (merge / ordered patch identity / aggregate squash)."""
from common3 import *
import time
import trees3

def gh(path):
    name='gh-'+hashlib.sha256(path.encode()).hexdigest()+'.json'
    for d in (P1/'.cache',P2/'.cache',CACHE):
        if (d/name).exists():return json.loads((d/name).read_text())
    for attempt in range(6):
        r=subprocess.run(['gh','api','--method','GET',path],capture_output=True,text=True)
        if r.returncode==0:break
        if 'rate limit' in r.stderr.lower() or 'secondary' in r.stderr.lower():time.sleep(30*(attempt+1));continue
        if 'Not Found' in r.stderr or 'HTTP 404' in r.stderr or 'HTTP 422' in r.stderr:raise LookupError(r.stderr.strip()[:200])
        time.sleep(5)
    else:raise RuntimeError(r.stderr[:300])
    obj=json.loads(r.stdout);jdump(CACHE/name,obj);return obj

def pages(path,limit=20):
    out=[]
    for page in range(1,limit+1):
        batch=gh(path+('&' if '?' in path else '?')+f'per_page=100&page={page}')
        out+=batch
        if len(batch)<100:break
    return out

TIPS=OUT/'frozen_tips3.json'

def frozen_tip(name,branch,r):
    tips=json.loads(TIPS.read_text()) if TIPS.exists() else {}
    if name not in tips:
        old=json.loads((P1/'data'/'frozen_tips.json').read_text())
        tips[name]=old[name] if name in old else {'branch':branch,'sha':git(r,'rev-parse',branch),'frozen_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
        jdump(TIPS,tips)
    return tips[name]

def evidence_of(p,cs):
    messages=[c['commit']['message'] for c in cs];authors=[c['commit']['author']['name'] for c in cs]
    identities=[c.get('author') or {} for c in cs]
    text='\n'.join([p['user']['login'],p['head']['ref'],p['title'],p['body'] or '',*messages,*authors])
    signals=sorted(set(m.group() for m in AI.finditer(text)))
    bot=p['user']['type']=='Bot' or any(x.get('type')=='Bot' for x in identities) or any(BOT.search(v) for v in [p['user']['login'],*authors])
    trailers=[l for msg in messages for l in msg.splitlines() if re.match(r'^(Co-authored-by|Generated-by|Signed-off-by):',l,re.I)]
    mixed=any(x.get('type')=='User' for x in identities) or any('co-authored-by:' in m.lower() for m in messages)
    return dict(signals=json.dumps(signals),bot=bot,commit_authors=json.dumps(sorted(set(authors))),trailers=json.dumps(trailers),mixed_evidence=mixed,multiple_authors=len(set(authors))>1)

def verify(name,r,history,p,cs):
    """Return (pre, strategy, evidence) or raise ValueError."""
    post=p['merge_commit_sha']
    if post not in history:raise ValueError('post absent from frozen first-parent chain')
    if len(git(r,'show','-s','--format=%P',post).split())==1:
        head=cs[-1]['sha']
        if subprocess.run(['git','--git-dir',str(r),'cat-file','-e',head+'^{commit}'],stderr=subprocess.DEVNULL).returncode:
            subprocess.run(['git','--git-dir',str(r),'fetch','-q','--no-tags','origin',f'refs/pull/{p["number"]}/head:refs/study/pulls/{p["number"]}'],check=True,capture_output=True)
    return integration(r,post,[c['sha'] for c in cs],p['number'])

class Repo:
    cache={}
    @classmethod
    def get(cls,name,repo_id):
        if name in cls.cache:return cls.cache[name]
        meta=gh('repos/'+name)
        if meta['id']!=int(repo_id):raise ValueError('repository id mismatch')
        if meta['fork']:raise ValueError('fork')
        branch=meta['default_branch']
        r=trees3.repo_path(name,branch)
        tip=frozen_tip(name,branch,r)
        hist=[(s,int(t)) for t,s in (l.split() for l in git(r,'log','--first-parent','--format=%ct %H',tip['sha']).splitlines())]
        cls.cache[name]=obj=dict(name=meta['full_name'],queued_name=name,meta=meta,branch=tip['branch'],tip=tip['sha'],r=r,history=hist,first_parent={s for s,_ in hist})
        return obj

def collect_agent(a):
    row=dict(repo=a['repo'],repo_id=a['repo_id'],repo_rank=a['repo_rank'],original_pilot=a['original_pilot'],pr_id=a['id'],number=a['number'],agent=a['agent'],
             origin='agent_attributed',merged_at=a['merged_at'],reason='')
    try:
        R=Repo.get(a['repo'],a['repo_id'])
    except Exception as e:
        row['reason']='repository: '+str(e)[:200];return row
    row.update(branch_default=R['branch'],tip=R['tip'],current_name=R['name'])
    try:
        p=gh(f"repos/{a['repo']}/pulls/{a['number']}");issue=gh(f"repos/{a['repo']}/issues/{a['number']}")
    except Exception as e:
        row['reason']='metadata: '+str(e)[:200];return row
    cs=pages(f"repos/{a['repo']}/pulls/{a['number']}/commits")
    row.update(url=p['html_url'],github_pull_id=p['id'],issue_id=issue['id'],branch=p['base']['ref'],post=p['merge_commit_sha'],author=p['user']['login'],author_type=p['user']['type'],
               head=p['head']['ref'],additions=p['additions'],deletions=p['deletions'],files=p['changed_files'],commits=p['commits'],title=p['title'],**evidence_of(p,cs))
    if int(a['id'])!=issue['id']:row['reason']='dataset identity mismatch (issue id)'
    elif len(cs)!=p['commits']:row['reason']='incomplete PR commit list'
    elif not p['merged'] or p['base']['ref']!=R['branch']:row['reason']='not merged into default branch'
    elif utc(p['merged_at'])>=utc(CUTOFF):row['reason']='merged after cutoff'
    else:
        try:row['pre'],row['strategy'],row['integration_evidence']=verify(a['repo'],R['r'],R['first_parent'],p,cs)
        except (ValueError,subprocess.CalledProcessError) as e:row['reason']=str(e)[:200]
    return row

def main():
    frozen_check()
    queue=load('queue3');rows=[]
    for a in queue:
        t=time.time();row=collect_agent(a);rows.append(row)
        save('agent_prs',rows)
        print(a['repo_rank'],a['repo'],a['number'],row.get('strategy',''),row['reason'][:80],round(time.time()-t,1),flush=True)

if __name__=='__main__':main()
