"""Sections 2-4: evidence for every planned tree, then RQ1a/RQ1b observations, override status and controls.
Usage: measure_sample3.py [kinds...]   kinds among agent, comparison (default: agent)."""
from common3 import *
import time
import collect3, trees3, intro3, measure3 as M3

def override_status(o):
    if not o:return '?'
    if o['overridden'] or o['annotated']=='true':return 'yes'
    return 'no' if o['clean']=='true' else '?'

def type_access(tree,t):
    acc=M3.vis(t['flags']);cur=t
    while cur.get('parent'):
        cur=tree.type.get((cur['parent'],cur['path']))
        if not cur:break
        a=M3.vis(cur['flags'])
        if a=='private':acc='private'
        elif a=='package' and acc!='private':acc='package'
    if t['kind'] in ('INTERFACE',) and acc=='package' and not t.get('parent'):pass
    return acc

def locate(tree,m):
    """Map an introduced method into a later tree: same signature, else unique same-name body match."""
    same=[v for v in tree.decl[m['name']] if f"{v['owner']}#{v['name']}({v['params']})"==m['signature']]
    if len(same)==1:return 'present',same[0],'signature'
    if len(same)>1:return 'ambiguous',None,'duplicate signature'
    named=tree.decl[m['name']]
    if not named:return 'absent (no declaration with this name)',None,''
    hits=[v for v in named if intro3.methods_of({'M':[v]})[0]['body_hash']==m['body_hash']]
    if len(hits)==1:return 'present',hits[0],'unique body match'
    return 'ambiguous',None,'signature changed; no unique body match'

def main(kinds):
    frozen_check()
    methods=[];plans=[]
    for k in kinds:methods+=load(f'methods_{k}');plans+=load(f'plan_{k}')
    controls=load('controls') if (OUT/'controls.csv').exists() else []
    prs={p['pr_id']:p for p in load('agent_prs')}
    if 'comparison' in kinds:prs.update({p['pr_id']:p for p in load('comparison_screen3') if p['eligible']=='True'})
    M={m['method_id']:m for m in methods}
    need=defaultdict(set);repo_of={}
    for s in plans:
        if s['sha']:need[s['sha']].add((M[s['method_id']]['name'],M[s['method_id']]['owner']));repo_of[s['sha']]=s['repo']
    for c in controls:
        for sha in (c['base'],c['end']):need[sha].add((c['name'],c['owner']));repo_of[sha]=c['repo']
    trees_log=[]
    for i,sha in enumerate(sorted(need,key=lambda x:(repo_of[x],x))):
        name=repo_of[sha];R=collect3.Repo.get(name,next(p['repo_id'] for p in prs.values() if p['repo']==name))
        t=time.time()
        try:
            d=trees3.evidence(R['r'],sha,need[sha]);status='ok'
        except Exception as e:
            d=None;status='failed: '+str(e)[:200]
        trees_log.append(dict(repo=name,sha=sha,status=status,owners=len(need[sha]),seconds=round(time.time()-t,1),
                              files=d['D'][0]['files'] if d else '',syntax=d['D'][0]['syntax'] if d else '',jars=d['build']['jars'] if d else '',
                              release=d['build']['release'] if d else '',bind_errors=sum(int(x['errors'] or 0) for x in d['runs']) if d else '',
                              failed_modules=sum(x['status']!='ok' for x in d['runs']) if d else ''))
        save('trees3',trees_log)
        print(i+1,'/',len(need),name,sha[:9],status[:60],trees_log[-1]['seconds'],flush=True)
    # ------------------------------------------------------------------ observations
    cache={}
    def tree_of(sha):
        if sha not in cache:
            f=trees3.TREES/f'e-{trees3.VERSION}-{sha}.json'
            t=M3.Tree(json.loads(f.read_text())) if f.exists() else None
            if t:t.sha=sha
            if len(cache)>40:cache.clear()
            cache[sha]=t
        return cache[sha]
    lineages={}
    def lineage(name):
        if name not in lineages:
            R=collect3.Repo.get(name,next(p['repo_id'] for p in prs.values() if p['repo']==name))
            def mo(rev,f,cls,r=R['r']):
                return {(x['name'],x['body_hash']) for x in intro3.methods_of(trees3.inventory(r,rev)) if x['path']==f and x['owner']==cls and x['nloc']>=2}
            lineages[name]=M3.Lineage(R['r'],tree_of,mo)
        return lineages[name]
    by_method=defaultdict(dict)
    for s in plans:by_method[s['method_id']][int(s['day'])]=s['sha']
    obs_rows=[];site_rows=[];results=[]
    def measure_one(key,focal,days,repo,base,ident=None):
        """days: {day: sha}. Returns per-day observation dicts."""
        out={}
        for day,sha in sorted(days.items()):
            row=dict(key=key,day=day,sha=sha,status='unobservable (no snapshot revision)')
            out[day]=(row,None)
            if not sha:continue
            tree=tree_of(sha)
            if tree is None:row['status']='unobservable (tree analysis failed)';continue
            status,decl,how=locate(tree,focal) if ident is None else ident(day,tree)
            row.update(status=status,mapping=how)
            if decl is None:continue
            o,sites=M3.observe('p3',None,tree,lineage(repo),base,focal,decl['path'],int(decl['line']))
            if o is None:row['status']='ambiguous';continue
            ov=tree.override.get((decl['path'],decl['line'],focal['name']))
            row.update(path=decl['path'],line=decl['line'],visibility=M3.vis(decl['flags']),type_access=type_access(tree,o['type']),denotable=o['type'].get('denotable',''),
                       override=override_status(ov),overridden=ov['overridden'] if ov else '',closure=ov['closure'] if ov else '',
                       L=json.dumps(sorted(o['L_id'])),U=json.dumps(sorted(o['U_id'])) if o['U_id'] is not None else '',
                       L_new=json.dumps(sorted(o['Lu'])),U_new=json.dumps(sorted(o['Uu'])) if o['Uu'] is not None else '',
                       n_L=len(o['L_id'])+len(o['Lu']),n_U=len(o['U_id'])+len(o['Uu']) if o['U_id'] is not None else '',complete=o['U_id'] is not None,unmapped=o['unmapped'],
                       uncertainty=json.dumps(dict(o['uncertainty'])),exclusions=json.dumps(dict(o['exclusions'])),acceptances=json.dumps(dict(o['acceptances'])),
                       body_changed=intro3.methods_of({'M':[decl]})[0]['body_hash']!=focal.get('body_hash') if focal.get('body_hash') else '',
                       source=link(repo,sha,decl['path'],decl['line']))
            out[day]=(row,o)
            for sr in sites:site_rows.append(dict(key=key,day=day,sha=sha,**sr,source=link(repo,sha,sr['caller_path'],sr['line'])))
        o0=out.get(0,(None,None))[1];binary=[]
        for day,(row,o) in out.items():
            if day==0:
                low=high=0 if o is not None else None
            else:
                low,high=M3.endpoint(o0,o,present=o is not None) if o is not None and o0 is not None else (None,None)
            exact,anygain=M3.summarize(low,high)
            row.update(min_gained=low,max_gained=high,exact_gained=exact,any_gain=anygain)
            if day:binary.append(anygain)
            obs_rows.append(row)
        return out,binary
    for mid,m in M.items():
        p=prs[m['pr_id']]
        focal=dict(owner=m['owner'],signature=m['signature'],name=m['name'],body_hash=m['body_hash'])
        out,binary=measure_one(mid,focal,by_method[mid],m['repo'],m['post'])
        r0,o0=out[0];r180,o180=out[180]
        ov0=r0.get('override','?');ov180=r180.get('override','?')
        new_super=''
        if ov180=='yes' and r180.get('overridden'):
            closure0=set((r0.get('closure') or '').split(','))
            new_super=json.dumps(sorted(set(r180['overridden'].split(','))-closure0))
        promoted=True if ov0=='no' and ov180=='yes' else False if ov0=='yes' or (ov0=='no' and ov180=='no') else None
        vis=r0.get('visibility','');acc=r0.get('type_access','');den=r0.get('denotable','')
        cross=None if not vis else (vis!='private' and acc!='private' and den=='true')
        direct=None if cross is None else (cross and ov0=='no') if ov0!='?' else (False if not cross else None)
        results.append(dict(method_id=mid,origin=m['origin'],repo=m['repo'],repo_rank=p.get('repo_rank',''),original_pilot=m['repo'] in trees3.ORIGINAL,pr=m['number'],pr_id=m['pr_id'],
            signature=m['signature'],visibility=vis,type_access=acc,denotable=den,static='static' in m['flags'],nloc=m['nloc'],complexity=m['complexity'],nesting=m['nesting'],parameters=m['arity'],
            cross_class_opportunity=cross,override_day0=ov0,direct_call_opportunity=direct,
            day0_status=r0['status'],day0_L=r0.get('n_L',''),day0_U=r0.get('n_U',''),day0_exact=r0.get('n_L') if r0.get('complete') and r0.get('n_L')==r0.get('n_U') else '',
            day0_any_external=True if r0.get('n_L') else False if r0.get('n_U')==0 else None,
            day180_status=r180['status'],min_gained=r180.get('min_gained'),max_gained=r180.get('max_gained'),exact_gained=r180.get('exact_gained'),any_gain_180=r180.get('any_gain'),
            ever_gain=True if any(x is True for x in binary) else False if binary and all(x is False for x in binary) else None,
            override_day180=ov180,promoted_to_override=promoted,promoted_new_supertypes=new_super,body_changed_180=r180.get('body_changed',''),
            source=r0.get('source','')))
    save('rq1_methods',results)
    # ------------------------------------------------------------------ controls
    ctl_rows=[]
    for c in controls:
        focal=dict(owner=c['owner'],signature=c['signature'],name=c['name'])
        def ident(day,tree,c=c):
            path,line=(c['decl_path_base'],c['decl_line_base']) if day==0 else (c['decl_path_end'],c['decl_line_end'])
            hit=[v for v in tree.decl[c['name']] if v['path']==path and v['line']==line]
            return ('present',hit[0],'inventory position') if len(hit)==1 else ('ambiguous',None,'')
        out,_=measure_one(c['control_id'],focal,{0:c['base'],180:c['end']},c['repo'],c['base'],ident)
        r0,o0=out[0];r1,o1=out[180]
        def files(js):return {x.split('|')[0] for x in json.loads(js)} if js else (set() if js=='[]' else None)
        L0,U0=files(r0.get('L')),files(r0.get('U'))
        Lm,Um=files(r1.get('L')),files(r1.get('U'))
        Lu=(files(r1.get('L_new')) or set())-(Lm or set());Uu=files(r1.get('U_new'));Uu=None if Uu is None else Uu-(Um or set())
        fmin,fmax=M3.gain_bounds(L0,U0,Lm or set(),Lu,Um,Uu) if L0 is not None else (None,None)
        detected=bool(r1.get('min_gained'))
        exp=c['expected_exact_files']
        ctl_rows.append(dict(control_id=c['control_id'],repo=c['repo'],window_pr=c['window_pr'],signature=c['signature'],expected_min_files=c['expected_min_files'],
            expected_exact_files=exp,exact_defined=c['exact_defined'],extractor_min_classes=r1.get('min_gained'),extractor_max_classes=r1.get('max_gained'),
            extractor_exact_classes=r1.get('exact_gained'),extractor_min_files=fmin,extractor_max_files=fmax,detected=detected,
            bounds_contain_expected=(fmin is not None and fmax is not None and fmin<=int(c['expected_min_files']) and (exp=='' or fmin<=int(exp)<=fmax)),
            exact_correct=(exp!='' and fmin is not None and fmin==fmax==int(exp)),
            day0_status=r0['status'],day180_status=r1['status'],residual_day0=r0.get('uncertainty',''),residual_day180=r1.get('uncertainty',''),
            trigger_source=c['trigger_source'],decl_source=c['decl_source']))
    save('controls_result',ctl_rows)
    save('rq1_observations',obs_rows);save('rq1_sites',site_rows)
    print('methods',len(results),'controls',len(ctl_rows),'detected',sum(r['detected'] for r in ctl_rows))

if __name__=='__main__':main(sys.argv[1:] or ['agent'])
