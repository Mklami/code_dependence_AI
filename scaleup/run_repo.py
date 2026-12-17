"""Process one frame repository end to end (protocol v1, sections 3-5). Usage: run_repo.py <repo full name> [--keep]

Outputs (data/repos/<owner>__<name>/): repository.json, agent_prs.csv, comparison_screen.csv, comparison_links.csv,
stages.csv, set_aside.csv, methods.csv, snapshots.csv, sites.csv.gz, trees.csv, DONE.json. Re-running skips a
finished repository; every GitHub response, scope map, dependency resolution and tree analysis is cached.
"""
from su import *
import argparse
import traceback
import pyarrow as pa
import pyarrow.compute as pc
import trees4
import intro4
import measure4 as M4
sys.path.insert(0,str(P1))
import extract as ex

REPO_OUT=OUT/'repos';REPO_OUT.mkdir(exist_ok=True)
FROZEN=OUT/'frozen_tips.json'
WINDOW=timedelta(days=CONFIG['comparison']['window_days']);STOP=CONFIG['comparison']['max_eligible_per_anchor']


# ----------------------------------------------------------------------------- AIDev index (all_pull_request ids)
_index=None
def index_ids():
    global _index
    if _index is None:
        f=CACHE/'aidev_all_pull_request_ids.npy'
        import numpy as np
        if not f.exists():
            ids=[]
            for batch in parquet('all_pull_request').iter_batches(columns=['id'],use_threads=False):ids.append(batch.column(0).to_numpy())
            np.save(f,np.unique(np.concatenate(ids)))
        _index=np.load(f)
    return _index


def in_index(i):
    import numpy as np
    a=index_ids();k=np.searchsorted(a,int(i))
    return bool(k<len(a) and a[k]==int(i))


# ----------------------------------------------------------------------------- repository state

def frozen_tip(name,branch,r):
    tips=json.loads(FROZEN.read_text()) if FROZEN.exists() else {}
    if name not in tips:
        old={}
        for f in (P1/'data'/'frozen_tips.json',P3/'data'/'frozen_tips3.json'):
            if f.exists():
                for k,v in json.loads(f.read_text()).items():old.setdefault(k,v)
        if name in old and git(r,'cat-file','-t',old[name]['sha'],check=False)=='commit':
            tips[name]=dict(old[name],frozen_utc=old[name].get('frozen_utc','2026-12-14T14:08:37Z'),source='pilot')
        else:
            tips[name]=dict(branch=branch,sha=git(r,'rev-parse',branch),frozen_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),source='scale-up')
        jdump(FROZEN,tips)
    return tips[name]


def snapshot_sha(history,post,target,frozen_epoch):
    """Last first-parent commit at or before target, at or after the landed commit. The frozen tip postdates
    the target, so repeated trees (no commits) are valid; None if the freeze does not cover the target."""
    if frozen_epoch<target:return None
    for sha,t in history:
        if t<=target:return sha
        if sha==post:break
    return None


class Repo:
    def __init__(self,row):
        self.row=row;self.name=row['repo']
        self.meta=gh('repos/'+self.name)
        if int(self.meta['id'])!=int(row['repo_id']):raise ValueError('repository id mismatch')
        if self.meta['fork']:raise ValueError('repository is a fork')
        self.branch=self.meta['default_branch']
        self.r=trees4.repo_path(self.name,self.branch)
        tip=frozen_tip(self.name,self.branch,self.r);self.tip=tip['sha'];self.branch=tip['branch']
        self.frozen_epoch=int(utc(tip['frozen_utc']).timestamp())
        self.history=[(s,int(t)) for t,s in (l.split() for l in git(self.r,'log','--first-parent','--format=%ct %H',self.tip).splitlines())]
        self.first_parent={s for s,_ in self.history}
        self.times=dict(self.history)


def evidence_of(p,cs):
    messages=[c['commit']['message'] for c in cs];authors=[c['commit']['author']['name'] for c in cs]
    identities=[c.get('author') or {} for c in cs]
    text='\n'.join([p['user']['login'],p['head']['ref'],p['title'],p['body'] or '',*messages,*authors])
    signals=sorted(set(m.group() for m in AI.finditer(text)))
    bot=p['user']['type']=='Bot' or any(x.get('type')=='Bot' for x in identities) or any(BOT.search(v) for v in [p['user']['login'],*authors])
    trailers=[l for msg in messages for l in msg.splitlines() if re.match(r'^(Co-authored-by|Generated-by|Signed-off-by):',l,re.I)]
    mixed=any(x.get('type')=='User' for x in identities) or any('co-authored-by:' in m.lower() for m in messages)
    return dict(signals=json.dumps(signals),bot=bot,commit_authors=json.dumps(sorted(set(authors))),trailers=json.dumps(trailers),mixed_evidence=mixed)


def verify(R,number,kind,anchor_merge=None):
    """Read-only verification of one PR. Returns a row with reason '' when integrated into the frozen branch."""
    row=dict(number=number,reason='')
    try:
        p=gh(f"repos/{R.name}/pulls/{number}")
        cs=gh_pages(f"repos/{R.name}/pulls/{number}/commits",limit=3)
    except NotFound as e:
        row['reason']='metadata unavailable: '+str(e)[:120];return row,None
    row.update(github_pull_id=p['id'],url=p['html_url'],merged_at=p['merged_at'],branch=p['base']['ref'],post=p['merge_commit_sha'],author=p['user']['login'],
               author_type=p['user']['type'],head=p['head']['ref'],additions=p.get('additions'),deletions=p.get('deletions'),files=p.get('changed_files'),
               commits=p.get('commits'),title=(p['title'] or '')[:200],**evidence_of(p,cs))
    if kind=='comparison' and (json.loads(row['signals']) or row['bot']):row['reason']='automation/AI metadata';return row,p
    if len(cs)!=p['commits']:row['reason']='incomplete PR commit list';return row,p
    if not p['merged_at']:row['reason']='not merged';return row,p
    if p['base']['ref']!=R.branch:row['reason']='not merged into the frozen target branch';return row,p
    if utc(p['merged_at'])>=utc(CUTOFF):row['reason']='merged on/after cutoff';return row,p
    post=p['merge_commit_sha']
    if post not in R.first_parent:row['reason']='landed commit absent from frozen first-parent chain';return row,p
    target=utc(p['merged_at'])+timedelta(days=180)
    if R.frozen_epoch<target.timestamp():row['reason']='frozen history does not cover day 180';return row,p
    try:
        if len(git(R.r,'show','-s','--format=%P',post).split())==1:
            head=cs[-1]['sha']
            if subprocess.run(['git','--git-dir',str(R.r),'cat-file','-e',head+'^{commit}'],stderr=subprocess.DEVNULL).returncode:
                subprocess.run(['git','--git-dir',str(R.r),'fetch','-q','--no-tags','--filter=blob:none','origin',f'refs/pull/{number}/head:refs/study/pulls/{number}'],check=True,capture_output=True,timeout=1800)
        row['pre'],row['strategy'],row['integration_evidence']=integration(R.r,post,[c['sha'] for c in cs],number)
    except (ValueError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:
        row['reason']='integration unverified: '+str(e)[:150]
    return row,p


def extract(R,row,origin):
    """Introduction step for a verified PR; returns (stage row, methods, set-aside rows)."""
    st=dict(pr_id=row['pr_id'],number=row['number'],origin=origin,reason=row['reason'],production_files_changed='',nonproduction_files_changed='',
            methods_production=0,methods_nontrivial=0,methods_trivial=0,methods_unresolved_triviality=0,methods_scope_uncertain=0,set_aside=0,nonfocal_new_methods='',large_pr=False)
    if row['reason']:return st,[],[]
    m0=utc(row['merged_at']).timestamp();m1=m0+180*86400
    st['followup_commits']=sum(1 for _,t in R.history if m0<t<=m1)
    try:res=intro4.introduce(R.r,R.row['repo_id'],row['pre'],row['post'])
    except Exception as e:
        st['reason']='extraction failed: '+str(e)[:200];return st,[],[]
    ms=res['methods'];prod=[m for m in ms if m['scope']=='production']
    st.update(reason=res['reason'],production_files_changed=res['production_files_changed'],nonproduction_files_changed=res['nonproduction_files_changed'],
              methods_production=len(prod),methods_nontrivial=sum(not m['trivial'].startswith('trivial') for m in prod),
              methods_trivial=sum(m['trivial'].startswith('trivial') for m in prod),methods_unresolved_triviality=sum(m['trivial'].startswith('unresolved') for m in prod),
              methods_scope_uncertain=len(ms)-len(prod),set_aside=len(res['set_aside']),nonfocal_new_methods=json.dumps(dict(res['nonfocal'])),large_pr=len(prod)>CONFIG['large_pr_threshold'])
    methods=[dict(m,pr_id=row['pr_id'],number=row['number'],origin=origin,post=row['post'],pre=row['pre'],merged_at=row['merged_at'],repo=R.name,repo_id=R.row['repo_id']) for m in ms]
    aside=[dict(a,pr_id=row['pr_id'],number=row['number'],origin=origin) for a in res['set_aside']]
    return st,methods,aside


# ----------------------------------------------------------------------------- comparison screen

def search_window(R,anchor_time,anchor_number):
    """All merged PRs into the frozen branch within +/-30 days of the anchor (before cutoff), ordered by
    absolute merge-time distance, then number. Windows over 1000 results are split."""
    lo=anchor_time-WINDOW;hi=min(anchor_time+WINDOW,utc(CUTOFF)-timedelta(seconds=1))
    found={}
    def run(a,b):
        q=f"repo:{R.name} is:pr is:merged base:{R.branch} merged:{a.strftime('%Y-%m-%dT%H:%M:%SZ')}..{b.strftime('%Y-%m-%dT%H:%M:%SZ')}"
        first=gh('search/issues?'+urlencode({'q':q,'per_page':100,'page':1}))
        if first['total_count']>1000 and (b-a)>timedelta(hours=2):
            mid=a+(b-a)/2;run(a,mid);run(mid+timedelta(seconds=1),b);return
        if first.get('incomplete_results'):raise RuntimeError('incomplete search results')
        items=list(first['items']);page=1
        while len(items)<min(first['total_count'],1000):
            page+=1;batch=gh('search/issues?'+urlencode({'q':q,'per_page':100,'page':page}))['items']
            if not batch:break
            items+=batch
        for it in items:
            t=utc(it['pull_request']['merged_at'])
            if it['number']!=anchor_number and t<utc(CUTOFF) and abs(t-anchor_time)<=WINDOW:found[it['number']]=(abs(t-anchor_time).total_seconds(),it['id'],it['pull_request']['merged_at'])
    run(lo,hi)
    return sorted(found.items(),key=lambda kv:(kv[1][0],kv[0]))


from urllib.parse import urlencode


def comparisons(R,anchors,screened,links,stages,methods,aside,prs_by_number):
    """Screen comparisons for every anchor (agent PR yielding >=1 production method). A candidate is screened at
    most once per repository (reused links are recorded)."""
    for a in anchors:
        at=utc(a['merged_at'])
        try:pool=search_window(R,at,int(a['number']))
        except Exception as e:
            links.append(dict(anchor_pr_id=a['pr_id'],anchor=a['number'],status='search failed: '+str(e)[:150]));continue
        main=[];inclusive=[];n=0
        for rank,(number,(secs,issue_id,merged_at)) in enumerate(pool,1):
            if len(main)>=STOP:break
            n+=1
            if number not in screened:
                row=dict(pr_id=issue_id,number=number,merged_at=merged_at,aidev_index_hit=in_index(issue_id),first_anchor=a['number'])
                if row['aidev_index_hit']:
                    row['reason']='AIDev index (agent PR)';st=None
                else:
                    v,_=verify(R,number,'comparison');row.update(v);row['pr_id']=issue_id
                    st,ms,asd=extract(R,row,'no_detected_agent');row['reason']=st['reason']
                    stages.append(st);methods.extend(ms);aside.extend(asd)
                row['status']=('eligible' if st and st['methods_nontrivial']>0 else 'trivial-only' if st and st['methods_production']>0 else 'ineligible')
                screened[number]=row
            row=screened[number]
            if row['status']=='eligible':main.append(number)
            if row['status'] in ('eligible','trivial-only') and len(inclusive)<STOP:inclusive.append(number)
            links.append(dict(anchor_pr_id=a['pr_id'],anchor=a['number'],candidate=number,candidate_pr_id=row['pr_id'],rank=rank,seconds=int(secs),
                              candidate_status=row['status'],candidate_reason=row['reason'],selected_main=number in main,selected_inclusive=number in inclusive,
                              reused=row['first_anchor']!=a['number']))
        links.append(dict(anchor_pr_id=a['pr_id'],anchor=a['number'],status='two eligible' if len(main)>=STOP else 'pool exhausted',pool=len(pool),processed=n,
                          eligible=len(main),inclusive=len(inclusive)))


# ----------------------------------------------------------------------------- measurement

def measure(R,methods,log_trees):
    """Snapshots, evidence, per-snapshot observation rows and site rows for all methods of the repository."""
    plans={}
    for m in methods:
        merged=utc(m['merged_at']);plan={}
        for day in DAYS:
            target=int((merged+timedelta(days=day)).timestamp())
            plan[day]=(m['post'] if day==0 else snapshot_sha(R.history,m['post'],target,R.frozen_epoch),target)
        plans[m['method_id']]=plan
    need=defaultdict(set)
    for m in methods:
        for day,(sha,_) in plans[m['method_id']].items():
            if sha:need[sha].add((m['name'],m['owner']))
    trees={};failed={}
    for sha in sorted(need,key=lambda s:R.times.get(s,0)):
        t=time.time()
        try:
            d=trees4.evidence(R.r,sha,sorted(need[sha]));trees[sha]=True;status='ok'
        except Exception as e:
            failed[sha]=str(e)[:300];status='failed: '+str(e)[:200];d=None
        log_trees.append(dict(sha=sha,commit_time=datetime.fromtimestamp(R.times.get(sha,0),timezone.utc).isoformat() if sha in R.times else '',status=status,owners=len(need[sha]),
                              seconds=round(time.time()-t,1),candidates=d['candidates'] if d else '',source_files=d['source_files'] if d else '',
                              syntax=d['D'][0]['syntax'] if d else '',jars=d['build']['jars'] if d else '',release=d['build']['release'] if d else '',
                              bind_errors=sum(int(x['errors'] or 0) for x in d['runs'] if x.get('errors') not in (None,'')) if d else '',
                              failed_modules=sum(not str(x['status']).startswith('ok') for x in d['runs']) if d else '',scope=json.dumps(d['scope']) if d else ''))
    cache={}
    def tree_of(sha):
        if sha not in cache:
            f=trees4.TREES/f'{trees4.VERSION}-{sha}.json.gz'
            cache[sha]=M4.Tree(gzload(f),trees4.scope_map(R.r,sha)) if sha in trees and f.exists() else None
            if len(cache)>24:
                for k in list(cache)[:12]:cache.pop(k)
        return cache[sha]
    lineage=M4.Lineage(R.r,tree_of)
    snaps=[];sites=[]
    for m in methods:
        mid=m['method_id'];ref=dict(signature=m['signature'],name=m['name'],owner=m['owner'],body_hash=m['body_hash'])
        obs={};seen_absent=False;mine=[]
        for day in DAYS:
            sha,target=plans[mid][day]
            row=dict(method_id=mid,day=day,target_date=datetime.fromtimestamp(target,timezone.utc).isoformat(),sha=sha or '',
                     commit_time=datetime.fromtimestamp(R.times[sha],timezone.utc).isoformat() if sha in R.times else '')
            mine.append(row)
            if not sha:row['status']='missing history';continue
            tree=tree_of(sha)
            if tree is None:row['status']='tree analysis failed';row['detail']=failed.get(sha,'');continue
            status,decl,how=M4.locate(tree,ref)
            if status=='absent':
                sm=tree.sm;p0=m['path']
                if p0 in sm and sm[p0]['cls'] not in ('production','uncertain'):status='left production scope';how=f"{p0} now {sm[p0]['cls']} ({sm[p0]['rule']})"
                elif tree.D['syntax']!='0':status='parse failure';how='candidate files have syntax errors'
            if status=='present' and seen_absent:status='reintroduced'
            if status in ('absent','left production scope'):seen_absent=True
            row.update(status=status,mapping=how)
            if decl is None:continue
            o,srows=M4.observe(tree,lineage,m['post'],ref,decl)
            if o is None:row['status']='ambiguous identity';row['mapping']+='; declaring type not in census';continue
            cur=intro4.methods_of([decl])[0]
            ov=tree.override.get((decl['path'],decl['line'],decl['name']));ovs=M4.override_status(ov)
            triv=tree.trivial.get((decl['path'],decl['line'],decl['name']),'')
            row.update(path=decl['path'],line=decl['line'],signature_t=cur['signature'],scope_t=tree.scope_of(decl['path']),visibility=M4.vis(decl['flags']),
                       type_access=M4.type_access(tree,o['type']),denotable=o['type'].get('denotable',''),static='static' in decl['flags'],override=ovs,
                       overridden=ov['overridden'] if ov else '',closure=ov['closure'] if ov else '',role=M4.role(decl,o['type'],ovs),
                       nloc=cur['nloc'],complexity=cur['complexity'],nesting=cur['nesting'],parameters=cur['parameters'],body_hash=cur['body_hash'],
                       body_changed=cur['body_hash']!=m['body_hash'],trivial_parse=decl.get('trivial',''),trivial_resolved=triv,
                       L=json.dumps(sorted(o['L_id'])),U=json.dumps(sorted(o['U_id'])) if o['U_id'] is not None else '',
                       L_unmapped=json.dumps(sorted(o['Lu'])),U_unmapped=json.dumps(sorted(o['Uu'])) if o['Uu'] is not None else '',
                       n_L=len(o['L_id'])+len(o['Lu']),n_U=(len(o['U_id'])+len(o['Uu'])) if o['U_id'] is not None else '',complete=o['U_id'] is not None,
                       unmapped=o['unmapped'],uncertainty=json.dumps(dict(o['uncertainty'])),exclusions=json.dumps(dict(o['exclusions'])),
                       acceptances=json.dumps(dict(o['acceptances'])),source=link(R.name,sha,decl['path'],decl['line']))
            ref=dict(signature=cur['signature'],name=decl['name'],owner=decl['owner'],body_hash=cur['body_hash'])   # chain identity
            obs[day]=o
            for s in srows:sites.append(dict(method_id=mid,day=day,sha=sha,**s,source=link(R.name,sha,s['caller_path'],s['line'])))
        snaps.extend(mine)
        o0=obs.get(0)
        for row in mine:
            d=row['day'];o=obs.get(d)
            if d==0:
                if o0 is not None:
                    L0,U0=M4.day0_sets(o0)
                    row.update(gained_min=0,gained_max=0,lost_min=0,lost_max=0,net_min=0,net_max=0,day0_exact=len(L0) if U0 is not None and len(L0)==len(U0) else '')
                continue
            if o is None or o0 is None:continue
            g,l,n=M4.endpoint(o0,o)
            row.update(gained_min=g[0],gained_max=g[1],lost_min=l[0],lost_max=l[1],net_min=n[0],net_max=n[1],
                       gained_exact=M4.exact(*g),lost_exact=M4.exact(*l),net_exact=M4.exact(*n),gain=M4.binary(*g))
    return snaps,sites


# ----------------------------------------------------------------------------- driver

def export_scope(d,shas):
    """Per-file production-scope decisions across every analysed revision of the repository (derived record)."""
    agg={}
    for sha in shas:
        f=trees4.SCOPES/f'{trees4.SCOPE_VERSION}-{sha}.json.gz'
        if not f.exists():continue
        for path,v in gzload(f).items():
            k=(path,v['cls'],v['rule'],v['evidence'])
            if k not in agg:agg[k]=dict(path=path,cls=v['cls'],rule=v['rule'],evidence=v['evidence'],module=v.get('module',''),root=v.get('root') if v.get('root') is not None else '<none>',source_set=v.get('set',''),revisions=0,first_revision=sha)
            agg[k]['revisions']+=1
    with gzip.open(d/'file_scope.csv.gz','wt',newline='') as f:
        rows=sorted(agg.values(),key=lambda r:(r['path'],r['cls']))
        w=csv.DictWriter(f,['path','cls','rule','evidence','module','root','source_set','revisions','first_revision']);w.writeheader();w.writerows(rows)


def outdir(name):
    return REPO_OUT/name.replace('/','__')


def process(frow,prs,keep=False):
    name=frow['repo'];d=outdir(name);d.mkdir(parents=True,exist_ok=True)
    if (d/'DONE.json').exists():return json.loads((d/'DONE.json').read_text())
    t0=time.time();info=dict(repo=name,repo_id=frow['repo_id'],rank=frow['rank'],batch=frow['batch'],started_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    try:R=Repo(frow)
    except Exception as e:
        info.update(status='repository unavailable: '+str(e)[:200],seconds=round(time.time()-t0))
        rows=[dict(pr_id=p['pr_id'],number=p['number'],origin='agent_attributed',reason='repository unavailable: '+str(e)[:150]) for p in prs]
        save('agent_prs',rows,d=d);jdump(d/'DONE.json',info);return info
    info.update(current_name=R.meta['full_name'],branch=R.branch,tip=R.tip,frozen_epoch=R.frozen_epoch)
    agent_rows=[];stages=[];methods=[];aside=[]
    for p in prs:
        row,_=verify(R,int(p['number']),'agent')
        row.update(pr_id=p['pr_id'],aidev_agent=p['agent'],aidev_merged_at=p['merged_at'],aidev_url=p['html_url'])
        if not row['reason'] and row.get('url') and row['url'].rstrip('/')!=p['html_url'].rstrip('/') and not row['url'].lower().endswith(f"/pull/{p['number']}"):
            row['reason']='dataset identity mismatch (html_url)'
        agent_rows.append(row)
        st,ms,asd=extract(R,row,'agent_attributed');stages.append(st);methods.extend(ms);aside.extend(asd)
        save('agent_prs',agent_rows,d=d)
    anchors=[dict(r,merged_at=r['merged_at']) for r,st in zip(agent_rows,[s for s in stages]) if st['methods_production']>0]
    screened={};links=[]
    comparisons(R,anchors,screened,links,stages,methods,aside,{})
    save('comparison_screen',list(screened.values()),d=d);save('comparison_links',links,d=d)
    # comparison PRs whose methods are measured: selected by any anchor (main or inclusive)
    chosen={l['candidate'] for l in links if l.get('selected_main') or l.get('selected_inclusive')}
    keepers=[m for m in methods if m['origin']=='agent_attributed' or m['number'] in chosen]
    kept={m['method_id'] for m in keepers}
    tree_log=[]
    snaps,sites=measure(R,keepers,tree_log)
    for m in methods:m['measured']=m['method_id'] in kept
    save('stages',stages,d=d);save('set_aside',aside,d=d);save('methods',methods,d=d);save('snapshots',snaps,d=d);save('trees',tree_log,d=d)
    with gzip.open(d/'sites.csv.gz','wt',newline='') as f:
        if sites:
            w=csv.DictWriter(f,list(sites[0]));w.writeheader();w.writerows(sites)
    info.update(status='done',agent_prs=len(prs),verified=sum(not r['reason'] for r in agent_rows),agent_methods=sum(m['origin']=='agent_attributed' for m in methods),
                comparison_screened=len(screened),comparison_methods=sum(m['origin']=='no_detected_agent' and m['measured'] for m in methods),
                trees=len(tree_log),failed_trees=sum(t['status']!='ok' for t in tree_log),seconds=round(time.time()-t0),
                clone_bytes=du(R.r),finished_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    export_scope(d,sorted(trees4.SCOPE_SEEN))
    jdump(d/'DONE.json',info)
    if not keep:
        for sha in trees4.SCOPE_SEEN:(trees4.SCOPES/f'{trees4.SCOPE_VERSION}-{sha}.json.gz').unlink(missing_ok=True)
        trees4.remove_repo(name)
        for sha in {t['sha'] for t in tree_log}:(trees4.TREES/f'{trees4.VERSION}-{sha}.json.gz').unlink(missing_ok=True)
    return info


def main():
    ap=argparse.ArgumentParser();ap.add_argument('repo');ap.add_argument('--keep',action='store_true');a=ap.parse_args()
    frow=next(r for r in load('frame_repositories') if r['repo']==a.repo)
    prs=[p for p in load('frame_prs') if p['repo']==a.repo]
    try:
        info=process(frow,prs,a.keep)
    except Exception:
        log('errors',a.repo+'\n'+traceback.format_exc());raise
    print(json.dumps(info))


if __name__=='__main__':main()
