"""Stage 4 (protocol v1, section 6): assemble repository outputs, recompute caller bounds from the stored identity
sets, run integrity checks, and build descriptive RQ1-RQ3 tables, the RQ2 contrast (if supported) and sensitivities.

Usage: analyze4.py [--source repos|validation/pilot3|validation/cohort]   (default repos = the expanded frame)
Outputs (data/analysis/<source>/): methods_all.csv, snapshots_all.csv, method_outcomes.csv, caller_identities.csv.gz,
selection_flow.csv, exclusions.csv, t_rq1a.csv, t_rq1b.csv, t_rq1b_distribution.csv, t_survival.csv, t_rq3_trajectories.csv,
t_rq2_overlap.csv, t_rq2_model.json, t_sensitivity.csv, t_concentration.csv, checks.json
"""
from su import *
import argparse
import numpy as np
import measure4 as M4

CC_BINS=[(1,1,'1'),(2,3,'2-3'),(4,9,'4-9'),(10,10**6,'>=10')]   # fixed before analysis (McCabe-style bands)


def cc_band(x):
    try:x=int(x)
    except (TypeError,ValueError):return 'unknown'
    return next(b for lo,hi,b in CC_BINS if lo<=x<=hi)


def repo_dirs(source):
    base=OUT/source
    for d in sorted(base.glob('*/')):
        if (d/'DONE.json').exists():yield d,json.loads((d/'DONE.json').read_text())


def gather(source):
    tabs=defaultdict(list);infos=[]
    for d,info in repo_dirs(source):
        infos.append(info)
        for name in ('agent_prs','comparison_screen','comparison_links','stages','set_aside','methods','snapshots','trees'):
            for r in load(name,d=d):r.setdefault('repo',info['repo']);tabs[name].append(r)
        if (d/'sites.csv.gz').exists():
            with gzip.open(d/'sites.csv.gz','rt') as f:
                for r in csv.DictReader(f):r['repo']=info['repo'];tabs['sites'].append(r)
        if (d/'file_scope.csv.gz').exists():
            with gzip.open(d/'file_scope.csv.gz','rt') as f:
                for r in csv.DictReader(f):r['repo']=info['repo'];tabs['file_scope'].append(r)
    return infos,tabs


def sets(row):
    if not row.get('L') and row.get('L')!='[]':return None
    L=set(json.loads(row['L']));U=set(json.loads(row['U'])) if row.get('U') else None
    Lu=set(json.loads(row['L_unmapped'])) if row.get('L_unmapped') else set()
    Uu=set(json.loads(row['U_unmapped'])) if row.get('U_unmapped') else (set() if U is not None else None)
    return dict(L_id=L,U_id=U,Lu=Lu,Uu=Uu if U is not None else None)


PRESENT=('present','reintroduced')


def outcome(m,rows):
    """Method-level outcome from its five snapshot rows (bounds recomputed from stored sets)."""
    by={int(r['day']):r for r in rows}
    r0=by.get(0,{});o0=sets(r0) if r0.get('status') in PRESENT else None
    out=dict(day0_status=r0.get('status','missing row'))
    if o0 is not None:
        L0,U0=M4.day0_sets(o0)
        out.update(day0_L=len(o0['L_id']),day0_U=len(U0) if U0 is not None else '',day0_exact=len(L0) if U0 is not None and len(L0)==len(U0) else '',
                   day0_any_external=True if L0 else False if U0 is not None and not U0 else None)
    per={}
    for day in DAYS[1:]:
        r=by.get(day,{});st=r.get('status','missing row')
        if o0 is None or st not in PRESENT or sets(r) is None:per[day]=dict(status=st,g=(None,None),l=(None,None),n=(None,None));continue
        g,l,n=M4.endpoint(o0,sets(r))
        per[day]=dict(status=st,g=g,l=l,n=n)
    e=per[180]
    out.update(day180_status=e['status'],gained_min=e['g'][0],gained_max=e['g'][1],gained_exact=M4.exact(*e['g']) if e['g'][0] is not None else None,
               gain_180=M4.binary(*e['g']) if e['g'][0] is not None else None,lost_min=e['l'][0],lost_max=e['l'][1],lost_exact=M4.exact(*e['l']) if e['l'][0] is not None else None,
               net_min=e['n'][0],net_max=e['n'][1],net_exact=M4.exact(*e['n']) if e['n'][0] is not None else None)
    bins=[M4.binary(*per[d]['g']) if per[d]['g'][0] is not None else None for d in DAYS[1:]]
    out['any_followup_gain']=True if any(b is True for b in bins) else False if all(b is False for b in bins) else None
    first=next((d for d,b in zip(DAYS[1:],bins) if b is True),None)
    out['first_gain_day']=first if first is not None else ''
    # survival / loss to follow-up
    sts=[by.get(d,{}).get('status','missing row') for d in DAYS]
    out['followup_complete']=all(s in PRESENT for s in sts)
    out['lost_to_followup']=next((s for s in sts if s not in PRESENT),'')
    # complexity trajectory (RQ3): merge, prior sampled point, first observed gain, day 180
    cc={d:by.get(d,{}).get('complexity','') for d in DAYS}
    out.update(cc_day0=cc[0],cc_day180=cc[180],nloc_day0=r0.get('nloc',''),nloc_day180=by.get(180,{}).get('nloc',''))
    if first is not None:
        prior=max([d for d in DAYS if d<first and cc[d]!=''],default=0)
        out.update(cc_prior=cc[prior],prior_day=prior,cc_first_gain=cc[first],
                   earlier_uncertain=any(b is None for d,b in zip(DAYS[1:],bins) if d<first))
        def cat(a,b):
            if a=='' or b=='':return 'unobserved'
            return 'decreased' if int(b)<int(a) else 'equal' if int(b)==int(a) else 'increased'
        out.update(trajectory_at_first_gain=cat(cc[0],cc[first]),trajectory_day180=cat(cc[0],cc[180]),interval_change=cat(cc[prior],cc[first]))
    # override promotion
    ov0=r0.get('override','?');ov180=by.get(180,{}).get('override','?')
    out.update(override_day0=ov0,override_day180=ov180,promoted_to_override=True if ov0=='no' and ov180=='yes' else False if ov0=='yes' or (ov0=='no' and ov180=='no') else None,
               promoted_new_supertypes=json.dumps(sorted(set(by.get(180,{}).get('overridden','').split(','))-set(r0.get('closure','').split(','))-{''})) if ov180=='yes' else '')
    out.update(visibility=r0.get('visibility',''),type_access=r0.get('type_access',''),denotable=r0.get('denotable',''),role=r0.get('role',''),
               trivial_resolved=r0.get('trivial_resolved',''))
    return out,per


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source',default='repos');a=ap.parse_args()
    dest=OUT/'analysis'/a.source.replace('/','_');dest.mkdir(parents=True,exist_ok=True)
    infos,T=gather(a.source)
    frame={r['repo']:r for r in load('frame_repositories')}
    checks={}
    # ------------------------------------------------------------------ comparison selections
    main_sel=set();incl_sel=set()
    for l in T['comparison_links']:
        if l.get('candidate'):
            if l.get('selected_main')=='True':main_sel.add((l['repo'],l['candidate']))
            if l.get('selected_inclusive')=='True':incl_sel.add((l['repo'],l['candidate']))
    # ------------------------------------------------------------------ method outcomes
    snaps=defaultdict(list)
    for s in T['snapshots']:snaps[s['method_id']].append(s)
    rows=[];perday=[]
    keys=Counter(m['method_id'] for m in T['methods'])
    checks['duplicate_method_ids']=sum(v>1 for v in keys.values())
    checks['duplicate_method_day_rows']=sum(v>1 for v in Counter((s['method_id'],s['day']) for s in T['snapshots']).values())
    bad_rows=[]
    for m in T['methods']:
        measured=m.get('measured','True')=='True'
        if not measured:continue
        rs=snaps.get(m['method_id'],[])
        if len(rs)!=len(DAYS):bad_rows.append(m['method_id'])
        o,per=outcome(m,rs)
        triv=o['trivial_resolved'] or m['trivial']
        origin=m['origin']
        sel_main=origin=='agent_attributed' or (m['repo'],m['number']) in main_sel or a.source!='repos'
        sel_incl=origin=='agent_attributed' or (m['repo'],m['number']) in incl_sel or a.source!='repos'
        fr=frame.get(m['repo'],{})
        r=dict(method_id=m['method_id'],origin=origin,repo=m['repo'],repo_rank=fr.get('rank',''),pilot_repository=fr.get('pilot3_repository','')=='True',
               pr_id=m['pr_id'],pr=m['number'],signature=m['signature'],path=m['path'],scope=m.get('scope','production'),trivial_parse=m['trivial'],trivial_final=triv,
               trivial=triv.startswith('trivial'),triviality_unresolved=triv.startswith('unresolved'),duplicate_of_retained=m.get('duplicate_of_retained',''),
               v1_introduced=m.get('v1_introduced','True'),static='static' in m.get('flags',''),nloc=m['nloc'],complexity=m['complexity'],nesting=m['nesting'],parameters=m['parameters'],
               cc_band=cc_band(m['complexity']),selected_main=sel_main,selected_inclusive=sel_incl,**o)
        r['cross_class_opportunity']=None if not r['visibility'] else (r['visibility']!='private' and r['type_access']!='private' and r['denotable']=='true')
        r['direct_call_opportunity']=None if r['cross_class_opportunity'] is None else (r['cross_class_opportunity'] and r['override_day0']=='no') if r['override_day0']!='?' else (False if not r['cross_class_opportunity'] else None)
        r['main_analysis']=bool(r['scope']=='production' and not r['trivial'] and sel_main and r['v1_introduced']!='False')
        r['inclusive_analysis']=bool(r['scope']=='production' and sel_incl and r['v1_introduced']!='False')
        rows.append(r)
        for d,v in per.items():
            perday.append(dict(method_id=m['method_id'],day=d,status=v['status'],gained_min=v['g'][0],gained_max=v['g'][1],lost_min=v['l'][0],lost_max=v['l'][1],net_min=v['n'][0],net_max=v['n'][1]))
    checks['methods_without_five_rows']=len(bad_rows)
    checks['invalid_bounds']=sum(1 for r in perday for lo,hi in ((r['gained_min'],r['gained_max']),(r['lost_min'],r['lost_max']),(r['net_min'],r['net_max'])) if lo is not None and hi is not None and lo>hi)
    stored=sum(1 for s in T['snapshots'] if s.get('gained_min') not in (None,'') and s.get('gained_max') not in (None,''))
    checks['snapshot_rows']=len(T['snapshots']);checks['stored_bound_rows']=stored
    save('method_outcomes',rows,d=dest);save('bounds_by_day',perday,d=dest)
    # ------------------------------------------------------------------ selection flow
    flow=[]
    agents=T['agent_prs']
    flow.append(dict(stage='frame agent PRs in processed repositories',origin='agent_attributed',n=len(agents)))
    for reason,n in Counter((r.get('reason') or 'verified') for r in agents).most_common():flow.append(dict(stage='verification',origin='agent_attributed',reason=reason,n=n))
    st=[s for s in T['stages']]
    for origin in ('agent_attributed','no_detected_agent'):
        S=[s for s in st if s['origin']==origin and not (s.get('reason') or '').startswith(('not ','merged','landed','frozen','integration','incomplete PR','metadata','automation','AIDev'))]
        for reason,n in Counter(s['reason'] for s in S).most_common():flow.append(dict(stage='introduction',origin=origin,reason=reason,n=n))
        flow.append(dict(stage='PRs yielding >=1 production method',origin=origin,n=sum(int(s['methods_production'] or 0)>0 for s in S)))
        flow.append(dict(stage='PRs yielding >=1 nontrivial production method',origin=origin,n=sum(int(s['methods_nontrivial'] or 0)>0 for s in S)))
        flow.append(dict(stage='PRs yielding only trivial production methods',origin=origin,n=sum(int(s['methods_production'] or 0)>0 and int(s['methods_nontrivial'] or 0)==0 for s in S)))
    cs=T['comparison_screen']
    for reason,n in Counter(c.get('status','')+': '+(c.get('reason') or '') for c in cs).most_common():flow.append(dict(stage='comparison candidates screened',origin='no_detected_agent',reason=reason,n=n))
    anchors=[l for l in T['comparison_links'] if l.get('status')]
    for status,n in Counter(l['status'] for l in anchors).most_common():flow.append(dict(stage='anchor comparison outcome',origin='agent_attributed',reason=status,n=n))
    flow.append(dict(stage='anchors with >=1 eligible comparison',origin='agent_attributed',n=sum(int(l.get('eligible') or 0)>=1 for l in anchors)))
    flow.append(dict(stage='anchors with 2 eligible comparisons',origin='agent_attributed',n=sum(int(l.get('eligible') or 0)>=2 for l in anchors)))
    flow.append(dict(stage='comparison links reused across anchors',origin='no_detected_agent',n=sum(l.get('reused')=='True' and (l.get('selected_main')=='True') for l in T['comparison_links'])))
    save('selection_flow',flow,d=dest)
    # ------------------------------------------------------------------ exclusions
    ex=Counter()
    for m in T['methods']:
        if m.get('measured','True')!='True':continue
        triv=m['trivial']
        ex[(m['origin'],m['repo'],'scope '+m.get('scope','production'))]+=1
        if m.get('scope','production')=='production' and triv.startswith('trivial'):ex[(m['origin'],m['repo'],'trivial: '+triv.split(':',1)[1])]+=1
        if triv.startswith('unresolved'):ex[(m['origin'],m['repo'],'triviality unresolved (retained)')]+=1
    for s in T['set_aside']:ex[(s['origin'],s['repo'],'set aside: '+s['reason'])]+=1
    for s in st:
        for k,v in json.loads(s.get('nonfocal_new_methods') or '{}').items():ex[(s['origin'],s['repo'],'new method in non-production file: '+k)]+=v
    save('exclusions',[dict(origin=o,repo=r,reason=k,n=n) for (o,r,k),n in sorted(ex.items())],d=dest)
    # ------------------------------------------------------------------ RQ1 tables
    def summarize(sub,label,group):
        n=len(sub);ex0=[r for r in sub if r['day0_exact']!='']
        e180=[r for r in sub if r['gained_exact'] is not None]
        unk=[r for r in sub if r['gain_180'] is None]
        conf=sum(r['gain_180'] is True for r in sub);known_zero=sum(r['gain_180'] is False for r in sub)
        return dict(table=label,group=group,methods=n,day0_present=sum(r['day0_status'] in PRESENT for r in sub),day0_exact=len(ex0),
                    day0_any_external=sum(r['day0_any_external'] is True for r in sub),day0_any_unknown=sum(r['day0_any_external'] is None for r in sub),
                    day180_present=sum(r['day180_status'] in PRESENT for r in sub),gain_exact_known=len(e180),confirmed_gain=conf,confirmed_zero=known_zero,
                    gain_unknown=len(unk),gain_fraction_known=round(conf/(conf+known_zero),4) if conf+known_zero else '',
                    gain_fraction_unknown_as_zero=round(conf/n,4) if n else '',gain_fraction_unknown_as_positive=round((conf+len(unk))/n,4) if n else '',
                    mean_exact_gain=round(sum(r['gained_exact'] for r in e180)/len(e180),4) if e180 else '',
                    any_followup_gain=sum(r['any_followup_gain'] is True for r in sub),any_followup_unknown=sum(r['any_followup_gain'] is None for r in sub),
                    lost_confirmed=sum(1 for r in sub if (r['lost_min'] or 0)>0),net_exact_known=sum(r['net_exact'] is not None for r in sub),
                    promoted_to_override=sum(r['promoted_to_override'] is True for r in sub))
    main=[r for r in rows if r['main_analysis']]
    t1=[]
    strata=[('all',lambda r:True),('cross-class opportunity',lambda r:r['cross_class_opportunity'] is True),('direct-call opportunity (non-override)',lambda r:r['direct_call_opportunity'] is True),
            ('override at merge',lambda r:r['override_day0']=='yes')]
    for origin in ('agent_attributed','no_detected_agent'):
        O=[r for r in main if r['origin']==origin]
        for name,f in strata:t1.append(summarize([r for r in O if f(r)],'main',f'{origin} | {name}'))
        for v in sorted({r['visibility'] for r in O}):t1.append(summarize([r for r in O if r['visibility']==v],'main',f'{origin} | visibility={v}'))
        for v in sorted({r['type_access'] for r in O}):t1.append(summarize([r for r in O if r['type_access']==v],'main',f'{origin} | type access={v}'))
        for b in [x[2] for x in CC_BINS]:t1.append(summarize([r for r in O if r['cc_band']==b],'main',f'{origin} | baseline CC {b}'))
        for v in (True,False,None):t1.append(summarize([r for r in O if r['day0_any_external'] is v],'main',f'{origin} | baseline external caller={v}'))
    save('t_rq1',t1,d=dest)
    dist=Counter((r['origin'],min(r['gained_exact'],3) if r['gained_exact'] is not None else 'unknown') for r in main)
    save('t_rq1b_distribution',[dict(origin=o,exact_gained=('3+' if k==3 else k),methods=n) for (o,k),n in sorted(dist.items(),key=str)],d=dest)
    surv=Counter((r['origin'],r['day180_status'],r['lost_to_followup']) for r in main)
    save('t_survival',[dict(origin=o,day180_status=s,first_non_present=f,methods=n) for (o,s,f),n in sorted(surv.items())],d=dest)
    by_repo=[]
    for repo in sorted({r['repo'] for r in main}):
        for origin in ('agent_attributed','no_detected_agent'):
            sub=[r for r in main if r['repo']==repo and r['origin']==origin]
            if sub:by_repo.append(summarize(sub,'main',f'{origin} | {repo}'))
    save('t_rq1_by_repository',by_repo,d=dest)
    # ------------------------------------------------------------------ RQ3 trajectories
    traj=[r for r in rows if r.get('first_gain_day')!='' and r['scope']=='production']
    save('t_rq3_trajectories',[dict(method_id=r['method_id'],origin=r['origin'],repo=r['repo'],pr=r['pr'],signature=r['signature'],main_analysis=r['main_analysis'],
                                     first_gain_day=r['first_gain_day'],prior_day=r.get('prior_day'),cc_day0=r['cc_day0'],cc_prior=r.get('cc_prior'),cc_first_gain=r.get('cc_first_gain'),
                                     cc_day180=r['cc_day180'],trajectory_at_first_gain=r.get('trajectory_at_first_gain'),trajectory_day180=r.get('trajectory_day180'),
                                     interval_change=r.get('interval_change'),earlier_uncertain=r.get('earlier_uncertain')) for r in traj],d=dest)
    # ------------------------------------------------------------------ RQ2 overlap and model
    ov=[]
    for origin in ('agent_attributed','no_detected_agent'):
        O=[r for r in main if r['origin']==origin]
        def q(xs):
            xs=sorted(float(x) for x in xs if x not in ('',None))
            return '' if not xs else f"{xs[len(xs)//4]:.0f}/{xs[len(xs)//2]:.0f}/{xs[(3*len(xs))//4]:.0f}"
        ov.append(dict(origin=origin,methods=len(O),repositories=len({r['repo'] for r in O}),prs=len({r['pr_id'] for r in O}),
                       public=sum(r['visibility']=='public' for r in O),cross_class=sum(r['cross_class_opportunity'] is True for r in O),
                       override_at_merge=sum(r['override_day0']=='yes' for r in O),static=sum(r['static'] for r in O),
                       baseline_external_caller=sum(r['day0_any_external'] is True for r in O),cc_q1_median_q3=q(r['complexity'] for r in O),
                       nloc_q1_median_q3=q(r['nloc'] for r in O),day0_L_q1_median_q3=q(r['day0_L'] for r in O if 'day0_L' in r)))
    save('t_rq2_overlap',ov,d=dest)
    jdump(dest/'t_rq2_model.json',rq2_model(main))
    # ------------------------------------------------------------------ sensitivity and concentration
    sens=[]
    def add(label,sub):
        for origin in ('agent_attributed','no_detected_agent'):sens.append(summarize([r for r in sub if r['origin']==origin],label,origin))
    add('main',main)
    add('including trivial methods (inclusive selection)',[r for r in rows if r['inclusive_analysis']])
    add('cross-class opportunity only',[r for r in main if r['cross_class_opportunity'] is True])
    add('excluding pilot repositories',[r for r in main if not r['pilot_repository']])
    add('excluding PRs with >20 methods',[r for r in main if Counter(x['pr_id'] for x in main)[r['pr_id']]<=CONFIG['large_pr_threshold']])
    add('excluding mzmine/mzmine #3250',[r for r in main if not (r['repo']=='mzmine/mzmine' and str(r['pr'])=='3250')])
    top=Counter(r['repo'] for r in main).most_common(1)
    if top:add(f'excluding largest repository ({top[0][0]})',[r for r in main if r['repo']!=top[0][0]])
    topp=Counter(r['pr_id'] for r in main).most_common(1)
    if topp:add(f'excluding largest PR ({topp[0][0]})',[r for r in main if r['pr_id']!=topp[0][0]])
    add('scope-uncertain focal methods added',[r for r in rows if (r['main_analysis'] or (r['scope']=='uncertain' and not r['trivial'] and r['selected_main']))])
    save('t_sensitivity',sens,d=dest)
    conc=[dict(level='pr',key=k,methods=n,share=round(n/len(main),4)) for k,n in Counter(r['pr_id'] for r in main).most_common(15)]
    conc+=[dict(level='repository',key=k,methods=n,share=round(n/len(main),4)) for k,n in Counter(r['repo'] for r in main).most_common(15)]
    save('t_concentration',conc,d=dest)
    # ------------------------------------------------------------------ caller identities
    with gzip.open(dest/'caller_identities.csv.gz','wt',newline='') as f:
        w=csv.writer(f);w.writerow(['method_id','day','caller_class','caller_path','caller_scope','status','identity','identity_rule','sites'])
        agg=Counter((s['method_id'],s['day'],s['caller'],s['caller_path'],s['caller_scope'],s['action'],s['class_id'],s['identity_rule']) for s in T['sites'] if s['action']!='exclude')
        for k,n in sorted(agg.items()):w.writerow([*k,n])
    # ------------------------------------------------------------------ reconciliation
    checks['methods_measured']=len(rows);checks['main_analysis']=len(main)
    checks['t_rq1_all_rows_reconcile']=all(t['methods']==sum(1 for r in main if r['origin']==t['group'].split(' | ')[0]) for t in t1 if t['group'].endswith('| all'))
    checks['distribution_reconciles']=sum(dist.values())==len(main)
    checks['survival_reconciles']=sum(surv.values())==len(main)
    checks['repositories']=len(infos);checks['repositories_done']=sum(i.get('status','done')=='done' for i in infos);checks['repositories_unavailable']=sum(str(i.get('status','')).startswith('repository unavailable') for i in infos)
    jdump(dest/'checks.json',checks)
    print(json.dumps(checks,indent=1))


def rq2_model(main):
    """Logistic contrast of baseline CC x origin for confirmed day-180 gain, repository-clustered bootstrap.
    Fitted only if each origin has >=10 confirmed gains and >=10 confirmed zeros from >=5 repositories."""
    known=[r for r in main if r['gain_180'] is not None and r['cross_class_opportunity'] is True]
    by=Counter((r['origin'],r['gain_180']) for r in known)
    reps={o:len({r['repo'] for r in known if r['origin']==o}) for o in ('agent_attributed','no_detected_agent')}
    res=dict(eligible_rows=len(known),events=dict((f'{o}|{g}',n) for (o,g),n in by.items()),repositories=reps,
             rule='fit if each origin has >=10 confirmed gains, >=10 confirmed zeros and >=5 repositories')
    if any(by[(o,True)]<10 or by[(o,False)]<10 or reps[o]<5 for o in ('agent_attributed','no_detected_agent')):
        res['fitted']=False;res['reason']='insufficient events or independent repositories; descriptive estimates only'
        return res
    X=np.array([[1,float(np.log1p(int(r['complexity']))),r['origin']=='agent_attributed',float(np.log1p(int(r['complexity'])))*(r['origin']=='agent_attributed')] for r in known],float)
    y=np.array([r['gain_180'] is True for r in known],float);g=np.array([r['repo'] for r in known])
    def fit(X,y):
        b=np.zeros(X.shape[1])
        for _ in range(50):
            p=1/(1+np.exp(-X@b));W=p*(1-p)+1e-9;H=X.T@(X*W[:,None])+1e-6*np.eye(X.shape[1]);b=b+np.linalg.solve(H,X.T@(y-p))
        return b
    b=fit(X,y);rng=np.random.default_rng(CONFIG['seed']);repos=np.unique(g);boot=[]
    for _ in range(1000):
        pick=rng.choice(repos,len(repos),replace=True);idx=np.concatenate([np.where(g==k)[0] for k in pick])
        try:boot.append(fit(X[idx],y[idx]))
        except np.linalg.LinAlgError:continue
    boot=np.array(boot);lo,hi=np.percentile(boot,[2.5,97.5],axis=0)
    names=['intercept','log1p_cc','agent','log1p_cc_x_agent']
    res.update(fitted=True,coefficients={n:dict(estimate=float(b[i]),ci95=[float(lo[i]),float(hi[i])]) for i,n in enumerate(names)},bootstrap=len(boot))
    return res


if __name__=='__main__':main()
