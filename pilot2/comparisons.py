"""Integration-only screening; outcome tables are never used for choosing a candidate."""
from common import *
from collect import AI,BOT,utc,CUTOFF,index_hits,integration
import os
from datetime import timedelta

def api(endpoint):
    name='gh-'+hashlib.sha256(endpoint.encode()).hexdigest()+'.json'
    frozen=OLD/'.cache'/name
    if frozen.exists():return json.loads(frozen.read_text())
    path=CACHE/name
    if not path.exists():
        data=json.loads(subprocess.check_output(['gh','api','--method','GET',endpoint]))
        path.with_suffix('.tmp').write_text(json.dumps(data));path.with_suffix('.tmp').replace(path)
    return json.loads(path.read_text())

def baseline_methods(r,pre,post):
    files=set(git(r,'diff','--name-only','--no-renames',pre,post).splitlines())
    if not any(ex.production(f) for f in files):return []
    def scan(sha):
        version=ex.digest((OLD/'Scan.java').read_text(),ex.TOKEN.pattern,sorted(ex.EXCLUDED),str(ex.JAVA),'scan-1')[:14]
        ex.CACHE=OLD/'.cache' if (OLD/'.cache'/f'scan-{version}-{sha}.json.gz').exists() else CACHE
        return ex.scan(r,sha)
    old,cur=scan(pre),scan(post)
    if old['coverage']['parse_errors'] or cur['coverage']['parse_errors']:raise ValueError('incomplete parse')
    before={m['signature']:m for m in old['methods']};after={m['signature']:m for m in cur['methods']}
    gone=[m for k,m in before.items() if k not in after]
    changed=[m for k,m in before.items() if m['path'] in files and (k not in after or m['body_hash']!=after[k]['body_hash'])]
    reviews={(r['post'],r['signature']) for r in read('review_decisions')}
    ms=[]
    for m in cur['methods']:
        k=m['signature']
        if m['path'] not in files or k in before or (post,k) in reviews or sum(t['signature']==k for t in cur['methods'])!=1:continue
        if ex.refactor(m,old['methods'],gone,changed):continue
        external={c['owner'] for c in cur['calls'] if c['target']==k and c['kind']=='invoke' and c['owner']!=m['owner']}
        ms.append((m,len(external)))
    return ms

def profile(m,n):
    mods=m['modifiers']
    vis=next((x for x in ('public','protected','private') if x in mods),'package')
    role='utility' if 'static' in mods else 'instance'
    return (vis,role,n)

def main():
    subprocess.run([str(ex.JAVA/'javac'),'-d',str(CACHE),str(OLD/'Scan.java')],check=True)
    prs=read('pull_requests');methods=read('methods');log=[]
    baseline={s['method_id']:int(s['observed_external']) for s in read('snapshots') if s['day']=='0'}
    for p in prs:
        a=[m for m in methods if m['pr_id']==p['pr_id'] and m['origin']=='agent_attributed']
        if not a:continue
        pool=sorted(read('window_'+p['pr_id']),key=lambda x:(int(x['seconds']),int(x['number'])))[:20]
        hits=index_hits([int(x['candidate_pr_id']) for x in pool]);success=0
        for x in pool:
            num=x['number'];issue=x['candidate_pr_id'];base='repos/'+p['repo']
            row=dict(anchor=p['number'],repo=p['repo'],rank=x['rank'],number=num,issue_id=issue,full_index_hit=int(issue) in hits,eligible=False,methods=0,overlap_pairs=0,reason='')
            log.append(row)
            try:
                if int(issue) in hits:raise ValueError('AIDev index')
                pr=api(f'{base}/pulls/{num}');issue_meta=api(f'{base}/issues/{num}')
                if issue_meta['id']!=int(issue) or pr['base']['repo']['id']!=int(p['repo_id']):raise ValueError('crosswalk')
                if not pr['merged'] or pr['base']['ref']!=p['branch'] or utc(pr['merged_at'])>=utc(CUTOFF) or abs(utc(pr['merged_at'])-utc(p['merged_at']))>timedelta(days=30):raise ValueError('window/branch')
                cs=[]
                for page in range(1,5):
                    batch=api(f'{base}/pulls/{num}/commits?per_page=100&page={page}');cs+=batch
                    if len(batch)<100:break
                if len(cs)!=pr['commits']:raise ValueError('incomplete commit list')
                names=[c['commit']['author']['name'] for c in cs];users=[pr['user']]+[c.get('author') or {} for c in cs]
                msg='\n'.join([pr['title'],pr['body'] or '',pr['head']['ref'],pr['user']['login'],*names,*[c['commit']['message'] for c in cs]])
                if AI.search(msg) or any(x.get('type')=='Bot' or BOT.search(x.get('login','')) for x in users) or any(BOT.search(v) for v in names):raise ValueError('automation/AI metadata')
                r=repo(p);post=pr['merge_commit_sha']
                if post not in git(r,'rev-list','--first-parent',p['tip']).splitlines():raise ValueError('off frozen first parent')
                if len(git(r,'show','-s','--format=%P',post).split())==1 and subprocess.run(['git','--git-dir',str(r),'cat-file','-e',cs[-1]['sha']+'^{commit}'],stderr=subprocess.DEVNULL).returncode:
                    local=CACHE/(p['repo'].replace('/','__')+'.git')
                    if not local.exists():subprocess.run(['git','clone','--bare','--shared',str(r),str(local)],check=True)
                    subprocess.run(['git','--git-dir',str(local),'fetch','--no-tags','https://github.com/'+p['repo']+'.git',f'refs/pull/{num}/head:refs/study/{num}'],check=True);r=local
                pre,strategy,evidence=integration(r,post,[c['sha'] for c in cs],num)
                row.update(pre=pre,post=post,strategy=strategy,branch=pr['base']['ref'],merged_at=pr['merged_at'],github_pull_id=pr['id'])
                measured=baseline_methods(r,pre,post)
                if not measured:raise ValueError('no eligible introduction')
                overlap=[(m['signature'],c['signature']) for m in a for c,n in measured if profile(m,baseline[m['method_id']])==profile(c,n)]
                row.update(eligible=True,methods=len(measured),overlap_pairs=len(overlap),overlap=json.dumps(overlap),reason='eligible')
                success+=1
            except (ValueError,subprocess.SubprocessError) as e:row['reason']=str(e)
            save('comparison_screen',log)
            if success==2:break

if __name__=='__main__':main()
