"""Independently check exported identities, source pointers, edges and endpoint denominators."""
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from extract import CACHE, DATA, DAYS, JAVA, ROOT, git, rows, digest, production, changes
from screen import write, utc, order


def link(p,sha,path,line=1):
    return f"https://github.com/{p['repo']}/blob/{sha}/{quote(path)}#L{line}"


def mirror(p):
    return CACHE/(p['repo'].replace('/','__')+'.git')


@lru_cache(maxsize=50)
def source(repository,sha,path):
    return subprocess.check_output(['git','--git-dir',str(repository),'show',sha+':'+path]).decode('utf-8','replace').splitlines()


def run():
    prs=rows('pull_requests');methods=rows('methods');stages=rows('extraction_stages')
    refs=rows('refactoring_candidates');ss=rows('snapshots');edges=rows('call_edges');gs=rows('growth');pairs=rows('comparison_candidates')
    P={p['pr_id']:p for p in prs};M={m['method_id']:m for m in methods}
    S={(s['method_id'],int(s['day'])):s for s in ss};E=defaultdict(list)
    for e in edges:E[e['method_id'],int(e['day'])].append(e)
    result=[]
    def check(label,tests):
        checks=list(tests);fails=checks.count(False)
        result.append(dict(check=label,checked=len(checks),failures=fails,status='failed' if fails else 'passed' if checks else 'no applicable rows'))
    check('unique repository-local and global PR keys',[len(P)==len(prs)==len({(p['repo_id'],p['number']) for p in prs})==len({p['github_pull_id'] for p in prs})])
    check('all candidate pair IDs join and remain within repository',[a['agent_pr_id'] in P and a['candidate_pr_id'] in P and P[a['agent_pr_id']]['repo_id']==P[a['candidate_pr_id']]['repo_id'] for a in pairs])
    check('comparison time window and cap',[abs(utc(P[a['agent_pr_id']]['merged_at'])-utc(P[a['candidate_pr_id']]['merged_at']))<=timedelta(days=30) and int(a['rank'])<=2 for a in pairs])
    check('one final PR disposition',[len(stages)==len(P) and {s['pr_id'] for s in stages}==set(P)])
    check('integration ancestry and nonshallow history',[subprocess.call(['git','--git-dir',str(mirror(p)),'merge-base','--is-ancestor',p['pre'],p['post']])==0 and git(mirror(p),'rev-parse','--is-shallow-repository')=='false' for p in prs if not p['reason']])
    check('immutable introduction IDs and valid PR keys',[len(M)==len(methods)]+[m['pr_id'] in P and digest(m['repo_id'],m['post'],m['path'],m['signature'])==m['method_id'] for m in methods])
    check('cohort equals PR stage counts',[int(s['methods'])==sum(m['pr_id']==s['pr_id'] for m in methods) for s in stages])
    check('exact five unique status rows per method',[len(S)==len(ss) and set(S)=={(k,d) for k in M for d in DAYS}])
    check('exact growth denominator',[len(gs)==len(M) and {g['method_id'] for g in gs}==set(M)])
    check('call edge foreign keys and self-recursion exclusion',[(e['method_id'],int(e['day'])) in S and e['target']==S[e['method_id'],int(e['day'])]['signature'] and e['caller']!=e['target'] for e in edges])
    aggregate=[];calendar=[];nullable=[]
    histories={}
    for key,s in S.items():
        m=M[key[0]];p=P[m['pr_id']];day=key[1];repo=mirror(p)
        if p['repo'] not in histories:
            histories[p['repo']]=[(l.split()[1],int(l.split()[0])) for l in git(repo,'log','--first-parent','--format=%ct %H',p['tip']).splitlines()]
        hist=histories[p['repo']];target=int((utc(p['merged_at'])+timedelta(days=day)).timestamp())
        candidates=hist[:next(i for i,(sha,t) in enumerate(hist) if sha==p['post'])+1]
        expected=p['post'] if day==0 else next((sha for sha,t in candidates if t<=target),'') if max(t for _,t in hist)>=target else ''
        calendar.append(int(s['target_epoch'])==target and s['sha']==expected)
        nullable.append((s.get('external_complete',s['reliable'])=='True')==bool(s['external_count']))
        if s['status']!='present':
            nullable.append(s['observed_external']==s['external_count']=='');continue
        inv=[e for e in E[key] if e['kind']=='invoke'];owner=s['signature'].split('#')[0]
        ext={e['owner'] for e in inv if e['owner']!=owner}
        aggregate.append(ext==set(json.loads(s['external_set'])) and len(ext)==int(s['observed_external']) and len({e['owner'] for e in inv})==int(s['observed_classes']) and len({e['package'] for e in inv})==int(s['observed_packages']) and len({e['caller'] for e in inv if not e['caller'].endswith('#<initializer>')})==int(s['observed_callers']) and sum(e['kind']=='reference' for e in E[key])==int(s['references']))
    check('calendar and first-parent snapshot recomputation',calendar)
    check('aggregate counts agree with resolved edge sets',aggregate)
    check('partial and absent observations retain nulls',nullable)
    check('growth arithmetic and missingness',[int(g['n_gained'])-int(g['n_lost'])==int(g['net']) if g['comparable']=='True' else all(g[k]=='' for k in ('n_gained','n_lost','net','any_new')) for g in gs])
    check('screened cohort agrees with final origin evidence',[m['origin']==P[m['pr_id']]['origin'] and not P[m['pr_id']]['reason'] for m in methods])
    check('endpoint counts agree with reported comparable status',[S[g['method_id'],0].get('external_complete')=='True' and S[g['method_id'],180].get('external_complete')=='True' for g in gs if g['comparable']=='True'])
    check('external completeness upper bounds',[set(json.loads(s['external_set']))==set(json.loads(s['possible_external_classes'])) and s['census_errors']=='0' and s['files']==s['census_files'] for s in ss if s.get('certificate') and s['reliable']!='True'])
    write('validation_results',result)
    if any(r['failures'] for r in result):raise AssertionError(result)
    audit=[]
    def add(p,mid,kind,sha,path,line,expected,observed,status):
        audit.append(dict(pr_id=p['pr_id'],method_id=mid,origin=p['origin'],check=kind,source_url=link(p,sha,path,line),expected=expected,observed=observed,review_status=status))
    # Deterministic strata. Audit source locations independently of the compiler scan.
    selected=[]
    for origin in ['agent_attributed','no_detected_agent']:
        pool=sorted((m for m in methods if m['origin']==origin),key=lambda m:order(m['method_id']))
        for predicate in [lambda m:True,lambda m:S[m['method_id'],0]['observed_external']=='0',lambda m:S[m['method_id'],0]['external_set']!=S[m['method_id'],180]['external_set'],lambda m:bool(E[m['method_id'],0])]:
            hit=next((m for m in pool if predicate(m)),None)
            if hit and hit not in selected:selected.append(hit)
    for m in selected:
        mid=m['method_id'];p=P[m['pr_id']];repo=mirror(p)
        baseline=source(repo,p['post'],m['path'])
        region='\n'.join(baseline[int(m['start'])-1:int(m['end'])])
        found=bool(re.search(r'\b'+re.escape(m['name'])+r'\s*\(',region))
        add(p,mid,'declaration range',p['post'],m['path'],m['start'],m['signature'],'name and opening parenthesis within AST range' if found else 'source mismatch','automated corroboration' if found else 'needs review')
        for day in [0,180]:
            snap=S[mid,day]
            if snap['status']!='present':continue
            call=next((e for e in E[mid,day] if e['kind']=='invoke' and e['owner']!=snap['signature'].split('#')[0]),None)
            if call:
                lines=source(repo,snap['sha'],call['path']);line=int(call['line'])
                visible=call['name'] in '\n'.join(lines[line-1:line+6])
                add(p,mid,'caller source location',snap['sha'],call['path'],line,call['caller']+' -> '+call['target'],'member name near invocation start' if visible else 'member name not found in seven-line window','automated corroboration' if visible else 'needs review')
            elif snap['observed_external']=='0':
                add(p,mid,'apparent zero external callers',snap['sha'],snap['path'],snap['start'],'complete zero requires complete resolution',f"0 observed; {snap['plausible_unresolved']} unresolved same-name sites; {snap['compiler_errors']} compiler errors",'human review pending')
    for reason in sorted({r['reason'] for r in refs}):
        r=min((v for v in refs if v['reason']==reason),key=lambda v:order(v['signature']));p=P[r['pr_id']]
        name=r['signature'].split('#')[-1].split('(')[0]
        lines=source(mirror(p),p['post'],r['path'])
        line=next((i for i,l in enumerate(lines,1) if name+'(' in l),1)
        add(p,'','excluded declaration',p['post'],r['path'],line,r['reason'],r['signature']+'; prior '+r['prior'],'human review pending')
    for w in rows('source_witnesses'):
        if w['method_id'] not in M:continue
        m=M[w['method_id']];p=P[m['pr_id']]
        add(p,m['method_id'],'typed receiver and source witness',w['sha'],w['path'],w['line'],m['signature'],w['evidence'],w['review'])
    examples=[]
    for m in methods:
        if (m['pr_id'],m['name']) not in {('3230674746','isDelayedDeliveryMaxDelayInMillisSet'),('4117515491','createMarkerSet'),('4040356672','getLatestTagName')}:continue
        p=P[m['pr_id']]
        for day in DAYS:
            s=S[m['method_id'],day]
            examples.append(dict(method_id=m['method_id'],pr_id=m['pr_id'],origin=m['origin'],signature=s['signature'],day=day,sha=s['sha'],source_url=link(p,s['sha'],s['path'],s['start']),body_changed=s['body_changed'],nloc=s['nloc'],complexity=s['complexity'],observed_external=s['observed_external'],external_count=s['external_count'],certificate=s.get('certificate','')))
        if m['name']=='createMarkerSet':
            s=S[m['method_id'],180]
            path='src/main/java/world/bentobox/bentobox/managers/MapManager.java'
            lines=source(mirror(p),s['sha'],path)
            pos=next(i for i,l in enumerate(lines,1) if 'hook.createMarkerSet(id, label)' in l)
            add(p,m['method_id'],'apparent additional caller class',s['sha'],path,pos,'inspect the compile-time receiver of this new same-name site','MapManager calls MapHook#createMarkerSet(String,String); it supplies no edge to the focal BlueMapHook override','assistant source inspection; human review pending')
    write('method_histories',examples,['method_id','pr_id','origin','signature','day','sha','source_url','body_changed','nloc','complexity','observed_external','external_count','certificate'])
    write('audit_sample',audit,['pr_id','method_id','origin','check','source_url','expected','observed','review_status'])
    manifest=json.loads((DATA/'manifest.json').read_text());stats=[]
    def stat(stage,unit,count,group='all'):
        stats.append(dict(stage=stage,unit=unit,group=group,count=count))
    for k,v in manifest['counts'].items():stat(k,'repositories' if 'repositories' in k else 'PR records',v)
    stat('attempted repositories','repositories',len({p['repo_id'] for p in prs}))
    stat('candidate window before cap','pair links',sum(len(rows(f.stem)) for f in DATA.glob('window_*.csv')))
    stat('attempted comparisons','pair links',len(pairs))
    for origin in sorted({p['origin'] for p in prs}):
        pool=[p for p in prs if p['origin']==origin];ids={p['pr_id'] for p in pool};ms=[m for m in methods if m['pr_id'] in ids]
        for label,amount,unit in [('attempted PRs',len(pool),'PRs'),('verified range',sum(not p['reason'] for p in pool),'PRs'),('production diff',sum(int(s['production_files_changed'] or 0)>0 for s in stages if s['pr_id'] in ids),'PRs'),('PRs yielding methods',len({m['pr_id'] for m in ms}),'PRs'),('repositories yielding methods',len({m['repo_id'] for m in ms}),'repositories'),('introductions',len(ms),'methods'),('comparable day 180',sum(g['comparable']=='True' and M[g['method_id']]['origin']==origin for g in gs),'methods')]:
            stat(label,unit,amount,origin)
        for reason,n in Counter(s['reason'] for s in stages if s['pr_id'] in ids).items():stat(reason,'PR dispositions',n,origin)
    stat('inaccessible attempted projects','repositories',len({r['repo'] for r in rows('queue')})-len({p['repo'] for p in prs}))
    rep_rows=[r for r in rows('selection') if r['stage']=='dataset_repository']
    stat('duplicate repository IDs','repositories',len(rep_rows)-len({r['repo_id'] for r in rep_rows}))
    stat('duplicate repository names ignoring case','repositories',len(rep_rows)-len({r['repo'].lower() for r in rep_rows}))
    for reason,n in Counter(r['reason'] for r in rep_rows).items():stat(reason,'dataset repository dispositions',n)
    selection=[r for r in rows('selection') if r['stage'] in ('dataset_repository','dataset_PR')]
    for stage in stages:
        p=P[stage['pr_id']]
        selection.append(dict(repo_id=p['repo_id'],repo=p['repo'],pr_id=p['pr_id'],number=p['number'],stage='final_PR',origin=p['origin'],reason=stage['reason'],agent=p['agent'],signals=p['signals'],full_index_hit=p['full_index_hit']))
    write('selection',selection)
    write('selection_statistics',stats)
    manifest.update(frozen_tips=json.loads((DATA/'frozen_tips.json').read_text()),budgets=dict(repositories=5,agent_prs_per_repo=3,comparison_candidates_per_agent=2),window_days=30,tag='v5',join_id_note='Sampled PR IDs match GitHub issue IDs; github_pull_id is a separate namespace.')
    for name,cmd in [('git',['git','--version']),('gh',['gh','--version']),('javac',[str(JAVA/'javac'),'-version']),('curl',['curl','--version'])]:
        manifest['versions'][name]=subprocess.check_output(cmd,text=True).splitlines()[0]
    manifest['compiler_settings']=['-proc:none','-implicit:none','isolated empty project classpath','UTF-8']
    manifest['metrics']={'nloc':'non-comment token-bearing body lines including braces','complexity':'Scan.scan decision-count variant','nesting':'Scan.scan maximum control nesting','parameters':'MethodTree.getParameters().size()', 'cognitive_complexity':None,'duplication':None,'outgoing_coupling':None,'optional_missing_reason':'no validated extractor for these metrics'}
    manifest['snapshot_rule']='Last first-parent revision by chain order at or before target UTC, bounded below by post; require history covering target.'
    manifest['ordering']='ascending SHA256(UTF-8 42:<decimal ID>); nearest comparison merges by absolute seconds, ties by number'
    (DATA/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(f'{len(result)} integrity families, {len(audit)} audit entries, {len(M)} empirical methods')


if __name__=='__main__':run()
