"""Stage 2 (protocol v1, section 5): rerun the original cohort, the pilot-3 sample and the positive controls with the
revised pipeline, build old->new crosswalks, and compare with the source-reviewed audit (caller_audit_results.csv).

Usage: validate4.py run <set> [repo ...]     set: cohort | pilot3 | controls
       validate4.py report                    crosswalks, paired coverage, audit comparison
Outputs: data/validation/<set>/{stages,methods,set_aside,snapshots,trees}.csv, sites.csv.gz; data/validation/*.csv
"""
from su import *
import trees4, intro4, measure4 as M4
import run_repo as RR

VAL=OUT/'validation';VAL.mkdir(exist_ok=True)


def frame_row(name):
    return next(r for r in load('frame_repositories') if r['repo']==name)


def pr_sets(kind):
    """PRs to rerun: (repo, origin, pr row with pre/post/merged_at) and the old method list."""
    if kind=='cohort':
        prs=[dict(p,origin=p['origin']) for p in csv.DictReader(open(P1/'data'/'pull_requests.csv')) if p['pre'] and not p['reason']]
        old=list(csv.DictReader(open(P1/'data'/'methods.csv')))
        aside=list(csv.DictReader(open(P1/'data'/'refactoring_candidates.csv')))
    else:
        prs=[dict(p,origin='agent_attributed') for p in csv.DictReader(open(P3/'data'/'agent_prs.csv')) if p['pre'] and not p['reason']]
        seen=set()
        for p in csv.DictReader(open(P3/'data'/'comparison_screen3.csv')):
            if p['eligible']=='True' and p['pr_id'] not in seen:seen.add(p['pr_id']);prs.append(dict(p,origin='no_detected_agent'))
        old=list(csv.DictReader(open(P3/'data'/'methods_agent.csv')))+list(csv.DictReader(open(P3/'data'/'methods_comparison.csv')))
        aside=list(csv.DictReader(open(P3/'data'/'refactoring_agent.csv')))+list(csv.DictReader(open(P3/'data'/'refactoring_comparison.csv')))
    return prs,old,aside


def norm(sig):
    """Owner#name(simple parameter type names): pilot 1 wrote qualified parameter types, pilot 3 and v1 source text."""
    head,_,params=sig.partition('(')
    params=params[:-1] if params.endswith(')') else params
    prev=None
    while prev!=params:prev=params;params=re.sub(r'<[^<>]*>','',params)
    ps=[x.strip().split('.')[-1] for x in params.split(',') if x.strip()]
    ps=['?' if re.fullmatch(r'[A-Z][A-Z0-9]?|Object',x) else x for x in ps]   # type variables erase to Object in pilot 1
    return head+'('+','.join(ps)+')'


def old_entry(R,p,m):
    """Re-extract a pilot method from the landed tree when v1 no longer introduces it (for paired measurement)."""
    sig=m['signature'];path=m['path']
    d=trees4.parse_files(R.r,p['post'],[path],(),'all')
    hit=[x for x in intro4.methods_of(d['M']) if norm(x['signature'])==norm(sig)]
    if len(hit)!=1:return None
    x=hit[0]
    return dict({k:v for k,v in x.items() if k!='tokens'},method_id=m['method_id'],pr_id=p['pr_id'],number=p['number'],origin=p['origin'],post=p['post'],pre=p['pre'],
                merged_at=p['merged_at'],repo=R.name,repo_id=R.row['repo_id'],scope=trees4.scope_map(R.r,p['post']).get(path,{}).get('cls','absent'),
                v1_introduced=False)


def run_set(kind,only=()):
    frozen_check()
    out=VAL/kind;out.mkdir(exist_ok=True)
    if kind=='controls':return run_controls(out,only)
    prs,old,_=pr_sets(kind)
    by_repo=defaultdict(list)
    for p in prs:by_repo[p['repo']].append(p)
    oldm=defaultdict(list)
    for m in old:oldm[m['pr_id']].append(m)
    for name in sorted(by_repo):
        if only and name not in only:continue
        d=out/name.replace('/','__')
        if (d/'DONE.json').exists():continue
        d.mkdir(exist_ok=True);t0=time.time()
        R=RR.Repo(frame_row(name))
        stages=[];methods=[];aside=[]
        for p in by_repo[name]:
            row=dict(pr_id=p['pr_id'],number=p['number'],pre=p['pre'],post=p['post'],merged_at=p['merged_at'],reason='')
            st,ms,asd=RR.extract(R,row,p['origin'])
            for m in ms:m['v1_introduced']=True
            new_keys={norm(m['signature']) for m in ms}
            for m in oldm[p['pr_id']]:
                if norm(m['signature']) not in new_keys:
                    e=old_entry(R,dict(p,origin=p['origin']),m)
                    if e:ms.append(e)
            stages.append(st);methods+=ms;aside+=asd
        tree_log=[]
        snaps,sites=RR.measure(R,methods,tree_log)
        save('stages',stages,d=d);save('methods',methods,d=d);save('set_aside',aside,d=d);save('snapshots',snaps,d=d);save('trees',tree_log,d=d)
        with gzip.open(d/'sites.csv.gz','wt',newline='') as f:
            if sites:w=csv.DictWriter(f,list(sites[0]));w.writeheader();w.writerows(sites)
        jdump(d/'DONE.json',dict(repo=name,methods=len(methods),trees=len(tree_log),failed=sum(t['status']!='ok' for t in tree_log),seconds=round(time.time()-t0)))
        print(kind,name,len(methods),'methods',len(tree_log),'trees',round(time.time()-t0),'s',flush=True)


def run_controls(out,only):
    ctl=list(csv.DictReader(open(P3/'data'/'controls.csv')))
    rows=[];sites_out=[]
    for c in ctl:
        if only and c['repo'] not in only:continue
        R=RR.Repo(frame_row(c['repo']))
        cache={}
        def tree_of(sha):
            if sha not in cache:cache[sha]=M4.Tree(gzload(trees4.TREES/f'{trees4.VERSION}-{sha}.json.gz'),trees4.scope_map(R.r,sha))
            return cache[sha]
        lin=M4.Lineage(R.r,tree_of);obs={}
        for day,sha,path,line in ((0,c['base'],c['decl_path_base'],c['decl_line_base']),(180,c['end'],c['decl_path_end'],c['decl_line_end'])):
            trees4.evidence(R.r,sha,[(c['name'],c['owner'])])
            tree=tree_of(sha)
            hit=[v for v in tree.decl[c['name']] if v['path']==path and v['line']==line]
            if len(hit)!=1:obs[day]=None;continue
            focal=dict(owner=c['owner'],signature=c['signature'],name=c['name'])
            o,srows=M4.observe(tree,lin,c['base'],focal,hit[0]);obs[day]=o
            for s in srows:sites_out.append(dict(control_id=c['control_id'],day=day,sha=sha,**s,source=link(c['repo'],sha,s['caller_path'],s['line'])))
        o0,o1=obs[0],obs[180]
        row=dict(control_id=c['control_id'],repo=c['repo'],window_pr=c['window_pr'],signature=c['signature'],expected_min_files=c['expected_min_files'],
                 expected_exact_files=c['expected_exact_files'],decl_scope=trees4.scope_map(R.r,c['base']).get(c['decl_path_base'],{}).get('cls',''))
        if o0 and o1:
            g,l,n=M4.endpoint(o0,o1)
            files=lambda s:{x.split('|')[0] for x in s}
            L0,U0=M4.day0_sets(o0)
            fg=M4.gain_bounds(files(L0),None if U0 is None else files(U0),files(o1['L_id']),files(o1['Lu'])-files(o1['L_id']),
                              None if o1['U_id'] is None else files(o1['U_id']),None if o1['Uu'] is None else files(o1['Uu'])-files(o1['U_id']))
            row.update(class_gained_min=g[0],class_gained_max=g[1],class_lost_min=l[0],class_lost_max=l[1],file_gained_min=fg[0],file_gained_max=fg[1],
                       detected=bool(g[0]),residual_day0=json.dumps(dict(o0['uncertainty'])),residual_day180=json.dumps(dict(o1['uncertainty'])),
                       day0_L=len(o0['L_id'])+len(o0['Lu']),day0_U=(len(o0['U_id'])+len(o0['Uu'])) if o0['U_id'] is not None else '')
        else:row.update(detected=False,status='declaration not located')
        rows.append(row);print(c['control_id'],c['repo'],row.get('class_gained_min'),row.get('class_gained_max'),row.get('file_gained_min'),row.get('file_gained_max'),flush=True)
    save('controls_result',rows,d=out)
    with gzip.open(out/'sites.csv.gz','wt',newline='') as f:
        if sites_out:w=csv.DictWriter(f,list(sites_out[0]));w.writeheader();w.writerows(sites_out)


def collect(kind,name):
    rows=[]
    for d in sorted((VAL/kind).glob('*/')):
        if (d/(name+'.csv')).exists():rows+=load(name,d=d)
    return rows


if __name__=='__main__':
    if sys.argv[1]=='run':run_set(sys.argv[2],tuple(sys.argv[3:]))


# ============================================================================= report
import analyze4 as A4


def outcomes_of(kind):
    rows=[]
    for d in sorted((VAL/kind).glob('*/')):
        if not (d/'DONE.json').exists():continue
        ms=load('methods',d=d);sn=defaultdict(list)
        for s in load('snapshots',d=d):sn[s['method_id']].append(s)
        for m in ms:
            o,_=A4.outcome(m,sn.get(m['method_id'],[]))
            rows.append(dict(m,**o))
    return rows


def crosswalk(kind):
    prs,old,old_aside=pr_sets(kind)
    new=outcomes_of(kind);N={(m['pr_id'],norm(m['signature'])):m for m in new}
    aside=collect(kind,'set_aside');A={(a['pr_id'],norm(a['signature'])):a for a in aside}
    stages={s['pr_id']:s for s in collect(kind,'stages')}
    out=[]
    for m in old:
        n=N.get((m['pr_id'],norm(m['signature'])))
        if n and n.get('v1_introduced')=='True':
            dec='introduced (production)' if n['scope']=='production' else f"introduced (scope {n['scope']})"
            if n['scope']=='production' and n['trivial'].startswith('trivial'):dec='introduced; trivial ('+n['trivial'].split(':',1)[1]+')'
        elif (m['pr_id'],norm(m['signature'])) in A:dec='set aside: '+A[m['pr_id'],norm(m['signature'])]['reason']
        elif n:dec=f"not introduced; declaration in {n['scope']} file"
        else:dec='not introduced; not located ('+(stages.get(m['pr_id'],{}).get('reason') or 'PR not rerun')+')'
        out.append(dict(set=kind,method_id=m['method_id'],pr_id=m['pr_id'],signature=m['signature'],old_decision='included',v1_decision=dec,
                        trivial=(n or {}).get('trivial',''),scope=(n or {}).get('scope','')))
    oldids={(m['pr_id'],norm(m['signature'])) for m in old};oa={(a['pr_id'],norm(a['signature'])):a['reason'] for a in old_aside}
    for n in new:
        if (n['pr_id'],norm(n['signature'])) in oldids or n.get('v1_introduced')!='True':continue
        prev=oa.get((n['pr_id'],norm(n['signature'])))
        out.append(dict(set=kind,method_id=n['method_id'],pr_id=n['pr_id'],signature=n['signature'],
                        old_decision=('set aside: '+prev) if prev else 'not detected (outside pilot rules or PR not yielding)',
                        v1_decision=('introduced (production)' if n['scope']=='production' else f"introduced (scope {n['scope']})")+('; trivial ('+n['trivial'].split(':',1)[1]+')' if n['trivial'].startswith('trivial') else ''),
                        trivial=n['trivial'],scope=n['scope']))
    return out,new


def audit_compare(p3,controls):
    rows=list(csv.DictReader(open(INPUTS/'caller_audit_results.csv')))
    idx=defaultdict(list)
    for m in p3:idx[(m['repo'],str(m['number']),m['signature'])].append(m)
    C={c['repo']+'|'+c['window_pr']+'|'+c['signature']:c for c in controls}
    out=[]
    for a in rows:
        key=(a['repo'],a['pr'],a['subject']);ms=idx.get(key,[])
        r=dict(audit_id=a['audit_id'],source_verdict=a['source_verdict'],scope_action=a['scope_action'],unit=a['unit'],repo=a['repo'],pr=a['pr'],subject=a['subject'],
               audit_merge=a['merge_count'],audit_followup=a['followup_count'],audit_gained=a['gained'],audit_lost=a['lost'])
        if a['scope_action']=='Validation control':
            c=C.get(f"{a['repo']}|{a['pr']}|{a['subject']}")
            if not c:r.update(comparison='unknown',detail='control not rerun');out.append(r);continue
            lo,hi=c.get('file_gained_min'),c.get('file_gained_max');g=int(a['gained'])
            r.update(v1_scope=c.get('decl_scope'),v1_gained_min=lo,v1_gained_max=hi,v1_detected=c.get('detected'))
            lo=None if lo in ('',None) else int(lo);hi=None if hi in ('',None) else int(hi)
            r['comparison']=('exact match' if lo==hi==g else 'compatible interval' if lo is not None and hi is not None and lo<=g<=hi else
                             'unknown' if lo is None or hi is None else 'contradiction')
            r['positive_detection']=bool(lo and lo>=1)
            out.append(r);continue
        if len(ms)!=1:r.update(comparison='unknown',detail=f'{len(ms)} matching rerun rows');out.append(r);continue
        m=ms[0]
        r.update(v1_introduced=m.get('v1_introduced'),v1_scope=m['scope'],v1_trivial=m['trivial'],v1_day0_L=m.get('day0_L',''),v1_day0_U=m.get('day0_U',''),
                 v1_day180_status=m.get('day180_status'),v1_gained=f"[{m.get('gained_min')},{m.get('gained_max')}]",v1_lost=f"[{m.get('lost_min')},{m.get('lost_max')}]",
                 v1_promoted=m.get('promoted_to_override'),v1_override=f"{m.get('override_day0')}->{m.get('override_day180')}")
        sa=a['scope_action']
        if sa=='Exclude test fixture':
            r['comparison']='exact match' if m['scope'] not in ('production','uncertain') else 'contradiction'
            r['detail']=f"v1 scope {m['scope']}"
        elif sa=='Check trivial-method policy' or a['source_verdict']=='New declaration supported':
            r['comparison']='exact match' if m.get('v1_introduced')=='True' and m['scope']=='production' else 'contradiction'
            r['detail']=f"v1 introduced={m.get('v1_introduced')}; triviality={m['trivial']}"
        elif a['source_verdict']=='Override supported':
            r['comparison']='exact match' if m.get('promoted_to_override') is True else 'unknown' if m.get('promoted_to_override') is None else 'contradiction'
        elif a['source_verdict']=='Declaration absent':
            r['comparison']='exact match' if m.get('day180_status') not in A4.PRESENT else 'contradiction'
            r['detail']=f"v1 day-180 status {m.get('day180_status')}"
        else:
            vals=[]
            def chk(audit,lo,hi):
                if audit in ('',None):return None
                v=int(audit)
                if lo is None or hi is None or lo=='' or hi=='':return 'unknown'
                lo,hi=int(lo),int(hi)
                return 'exact' if lo==hi==v else 'within' if lo<=v<=hi else 'outside'
            if m.get('day0_status') in A4.PRESENT:vals.append(chk(a['merge_count'],m.get('day0_L'),m.get('day0_U') if m.get('day0_U')!='' else None))
            else:vals.append('unknown')
            vals.append(chk(a['gained'],m.get('gained_min'),m.get('gained_max')))
            vals.append(chk(a['lost'],m.get('lost_min'),m.get('lost_max')))
            vals=[v for v in vals if v]
            r['comparison']=('contradiction' if 'outside' in vals else 'unknown' if 'unknown' in vals else 'exact match' if all(v=='exact' for v in vals) else 'compatible interval')
            r['positive_detection']=bool(m.get('gained_min') and int(m['gained_min'])>=1) if a['gained'] not in ('','0') else ''
            r['detail']=json.dumps(vals)
        out.append(r)
    return out


def report():
    frozen_check()
    allx=[];res={}
    for kind in ('cohort','pilot3'):
        if not (VAL/kind).exists():continue
        x,new=crosswalk(kind);allx+=x;res[kind]=new
        save(f'outcomes_{kind}',new,d=VAL)
    save('crosswalk',allx,d=VAL)
    # paired coverage: cohort (83; 19 caller-positive at merge) and pilot-3 sample
    pc=[]
    if 'cohort' in res:
        s0={s['method_id']:s for s in csv.DictReader(open(P1/'data'/'snapshots.csv')) if s['day']=='0'}
        p3=list(csv.DictReader(open(P3/'data'/'cohort83_p3_p3trees.csv')));P3C={r['method_id']:r for r in p3}
        byk={(m['pr_id'],norm(m['signature'])):m for m in res['cohort']}
        old1={m['method_id']:m for m in csv.DictReader(open(P1/'data'/'methods.csv'))}
        N={k:byk.get((old1[k]['pr_id'],norm(old1[k]['signature']))) for k in old1}
        N={k:v for k,v in N.items() if v is not None}
        for grp,ids in (('all 83',list(P3C)),('19 caller-positive at merge',[k for k in P3C if int(s0[k]['observed_external'])>0])):
            pc.append(dict(set='cohort',group=grp,methods=len(ids),pilot3_exact=sum(P3C[k]['exact']!='' for k in ids),pilot3_gain=sum(P3C[k]['binary']=='True' for k in ids),
                           v1_located=sum(k in N for k in ids),v1_exact=sum(k in N and N[k]['gained_exact'] is not None for k in ids),
                           v1_gain=sum(k in N and N[k]['gain_180'] is True for k in ids),v1_day0_exact=sum(k in N and N[k].get('day0_exact')!='' for k in ids),
                           v1_scope_production=sum(k in N and N[k]['scope']=='production' for k in ids),v1_nontrivial=sum(k in N and not N[k]['trivial'].startswith('trivial') for k in ids)))
    if 'pilot3' in res:
        old=list(csv.DictReader(open(P3/'data'/'rq1_methods.csv')));O={r['method_id']:r for r in old}
        byk={(m['pr_id'],norm(m['signature'])):m for m in res['pilot3']}
        N={k:byk.get((r['pr_id'],norm(r['signature']))) for k,r in O.items()}
        N={k:v for k,v in N.items() if v is not None}
        for origin in ('agent_attributed','no_detected_agent'):
            ids=[k for k,r in O.items() if r['origin']==origin]
            pc.append(dict(set='pilot3',group=origin,methods=len(ids),pilot3_exact=sum(O[k]['exact_gained'] not in ('','None') for k in ids),pilot3_gain=sum(O[k]['any_gain_180']=='True' for k in ids),
                           v1_located=sum(k in N for k in ids),v1_exact=sum(k in N and N[k]['gained_exact'] is not None for k in ids),v1_gain=sum(k in N and N[k]['gain_180'] is True for k in ids),
                           v1_day0_exact=sum(k in N and N[k].get('day0_exact')!='' for k in ids),v1_scope_production=sum(k in N and N[k]['scope']=='production' for k in ids),
                           v1_nontrivial=sum(k in N and not N[k]['trivial'].startswith('trivial') for k in ids)))
        # pilot-3 gains: do the same methods still show a confirmed gain?
        gains=[k for k,r in O.items() if r['any_gain_180']=='True']
        pc.append(dict(set='pilot3',group='pilot-3 confirmed gains',methods=len(gains),pilot3_gain=len(gains),v1_located=sum(k in N for k in gains),
                       v1_gain=sum(k in N and N[k]['gain_180'] is True for k in gains),v1_exact=sum(k in N and N[k]['gained_exact'] is not None for k in gains)))
    save('paired_coverage',pc,d=VAL)
    ctl=load('controls_result',d=VAL/'controls') if (VAL/'controls'/'controls_result.csv').exists() else []
    if 'pilot3' in res:save('audit_comparison',audit_compare(res['pilot3'],ctl),d=VAL)
    print(json.dumps(pc,indent=1))


if __name__=='__main__' and sys.argv[1]=='report':report()
