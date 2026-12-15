"""Report tables for pilot 3."""
from common3 import *
import trees3

def B(x):return {'True':True,'False':False}.get(x,None)

def cohort_tables():
    out=[]
    s0={s['method_id']:int(s['observed_external'])>0 for s in p1('snapshots') if s['day']=='0'}
    ref=p2('coverage_by_method')
    def row(label,ms,exact_key,gain_key):
        known=[m for m in ms if m[exact_key] not in ('','None')]
        pos=[m for m in ms if s0[m['method_id']]];zero=[m for m in ms if not s0[m['method_id']]]
        return dict(configuration=label,exact=len(known),of=len(ms),caller_positive_exact=sum(m[exact_key] not in ('','None') for m in pos),caller_positive=len(pos),
                    zero_witnessed_exact=sum(m[exact_key] not in ('','None') for m in zero),agent_exact=sum(m[exact_key] not in ('','None') for m in ms if m['origin']=='agent_attributed'),
                    comparison_exact=sum(m[exact_key] not in ('','None') for m in ms if m['origin']!='agent_attributed'),gain_positive=sum(1 for m in ms if m[gain_key]=='True'),
                    unknown=json.dumps([m['signature'].split('.')[-1] for m in ms if m[exact_key] in ('','None')]))
    out.append(row('pilot 2 final (with 5 AUDITED patterns + 2 manual witnesses)',ref,'new_exact','binary'))
    for lab,desc in [('p2auto_p2trees','pilot-2 rules without AUDITED/witnesses; pilot-2 evidence'),('p3_p2trees','pilot-3 general rules; pilot-2 evidence'),('p3_p3trees_direct','pilot-3 general rules; pilot-3 evidence, direct dependencies only'),('p3_p3trees','pilot-3 general rules; pilot-3 evidence (Evidence3, transitive classpath)')]:
        if (OUT/f'cohort83_{lab}.csv').exists():out.append(row(desc,load(f'cohort83_{lab}'),'exact','binary'))
    save('t1_cohort_coverage',out)
    if (OUT/'cohort83_p3_p3trees_sites.csv').exists():
        S=load('cohort83_p3_p3trees_sites')
        save('t1_rule_counts',[dict(action=a,reason=r,sites=n) for (a,r),n in Counter((s['action'],s['reason']) for s in S).most_common()])
        C=load('cohort83_p3_p3trees')
        save('t1_cohort_override',[dict(signature=c['signature'],origin=c['origin'],override_day0=c['override_day0'],override_day180=c['override_day180'],promoted=c['promoted_to_override'],new_supertypes=c['promoted_new_supertypes']) for c in C if c['override_day0']!='no' or c['override_day180']!='no'])
    return out

def deps_table():
    rows=[]
    for f in sorted(trees3.TREES.glob(f'e-{trees3.VERSION}-*.json')):
        d=json.loads(f.read_text())
        rc=Counter(x['rule'] for x in d['build']['dependencies']);sc=Counter(x['status'].split(':')[0] for x in d['build']['dependencies'])
        rows.append(dict(sha=d['sha'],release=d['build']['release'],jars=d['build']['jars'],coordinates=len(d['build']['dependencies']),
                         **{'rule_'+k:v for k,v in rc.items()},available=sc['cache']+sc['fetched'],unavailable=sc['unavailable'],
                         bind_errors=sum(int(x['errors'] or 0) for x in d['runs']),failed_modules=sum(x['status']!='ok' for x in d['runs']),seconds=d.get('seconds','')))
    save('t_dependencies',rows)

def rate(ms,key,yes=True):
    known=[m for m in ms if B(m[key]) is not None]
    return f"{sum(B(m[key])==yes for m in known)}/{len(known)}"

def rq1_tables():
    M=load('rq1_methods');stages={}
    for k in ('agent','comparison'):
        if (OUT/f'stages_{k}.csv').exists():stages.update({s['pr_id']:s for s in load(f'stages_{k}')})
    large={pid for pid,s in stages.items() if s.get('large_pr')=='True'}
    rows=[]
    def summarize(label,ms):
        rows.append(dict(stratum=label,methods=len(ms),day0_observed=sum(m['day0_status']=='present' for m in ms),
            rq1a_day0_known=sum(B(m['day0_any_external']) is not None for m in ms),rq1a_any_external_caller=rate(ms,'day0_any_external'),
            rq1a_exact_counts=sum(m['day0_exact'] not in ('','None') for m in ms),
            rq1a_mean_L0=round(sum(int(m['day0_L'] or 0) for m in ms)/len(ms),2) if ms else '',
            rq1b_day180_exact=sum(m['exact_gained'] not in ('','None') for m in ms),rq1b_gain_at_180=rate(ms,'any_gain_180'),rq1b_gain_any_followup=rate(ms,'ever_gain'),
            rq1b_min_gained_ge1=sum(m['min_gained'] not in ('','None','0') for m in ms),promoted_to_override=rate(ms,'promoted_to_override')))
    for origin in ('agent_attributed','no_detected_agent'):
        base=[m for m in M if m['origin']==origin]
        if not base:continue
        for label,sel in [('all',base),('without large PRs (>20 methods)',[m for m in base if m['pr_id'] not in large]),
                          ('cross-class opportunity',[m for m in base if m['cross_class_opportunity']=='True']),
                          ('cross-class opportunity, without large PRs',[m for m in base if m['cross_class_opportunity']=='True' and m['pr_id'] not in large]),
                          ('direct-call opportunity (no override at merge)',[m for m in base if m['direct_call_opportunity']=='True']),
                          ('override at merge',[m for m in base if m['override_day0']=='yes']),
                          ('private',[m for m in base if m['visibility']=='private']),
                          ('public/protected/package-private',[m for m in base if m['visibility'] in ('public','protected','package')]),
                          ('declaring type public',[m for m in base if m['type_access']=='public']),
                          ('declaring type package/private',[m for m in base if m['type_access'] in ('package','private')]),
                          ('original 5 repositories',[m for m in base if m['original_pilot']=='True']),
                          ('15 new repositories',[m for m in base if m['original_pilot']=='False'])]:
            summarize(f'{origin}: {label}',sel)
    save('t3_rq1',rows)
    per_pr=Counter((m['origin'],m['repo'],m['pr']) for m in M)
    save('t4_pr_concentration',[dict(origin=o,repo=r,pr=p,methods=n,large=n>20) for (o,r,p),n in per_pr.most_common()])
    return rows

def main():
    frozen_check()
    for r in cohort_tables():print(r)
    deps_table()
    if (OUT/'rq1_methods.csv').exists():
        for r in rq1_tables():print(r)

if __name__=='__main__':main()
