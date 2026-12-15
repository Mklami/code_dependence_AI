"""Paired before/after tables for the fixed 83-method cohort: pilot 1, follow-up stage A, final."""
from common import *
from collections import defaultdict

def table(path):
    with open(path) as f:return list(csv.DictReader(f))

def main():
    old={g['method_id']:g for g in read('growth')}
    s0={s['method_id']:s for s in read('snapshots') if s['day']=='0'}
    a={c['method_id']:c for c in table(OUT/'stage_a'/'coverage_by_method.csv')}
    z={c['method_id']:c for c in table(OUT/'coverage_by_method.csv')}
    assert set(old)==set(a)==set(z) and len(z)==83
    rows=[];paired=[]
    for mid,c in z.items():
        g=old[mid]
        pilot1=g['n_gained'] if g['comparable']=='True' else ''
        paired.append(dict(method_id=mid,origin=c['origin'],pr=c['pr'],signature=c['signature'],visibility=c['visibility'],
            baseline_positive=int(s0[mid]['observed_external'])>0,pilot1_exact=pilot1,stage_a_exact=a[mid]['new_exact'],
            final_exact=c['new_exact'],final_min=c['min_gained'],final_max=c['max_gained'],final_binary=c['binary'],final_ever=c['ever_gain'],
            transition=('known' if pilot1!='' else 'unknown')+'->'+('known' if c['new_exact']!='' else 'unknown'),
            agrees=(pilot1=='' or c['new_exact']=='' or int(pilot1)==int(c['new_exact']))))
    assert all(p['agrees'] for p in paired),'a previously verified count changed'
    def group(key):
        out=defaultdict(list)
        for p in paired:out[key(p)].append(p)
        return out
    for dim,key in [('all',lambda p:'all'),('origin',lambda p:p['origin']),('baseline caller witnessed',lambda p:str(p['baseline_positive'])),
                    ('origin x baseline',lambda p:p['origin']+' / '+str(p['baseline_positive'])),('visibility',lambda p:p['visibility']),('pr',lambda p:p['pr'])]:
        for label,ps in sorted(group(key).items()):
            rows.append(dict(dimension=dim,value=label,methods=len(ps),pilot1_exact=sum(p['pilot1_exact']!='' for p in ps),
                stage_a_exact=sum(p['stage_a_exact']!='' for p in ps),final_exact=sum(p['final_exact']!='' for p in ps),
                final_binary_known=sum(p['final_binary']!='' for p in ps),final_gain_positive=sum(p['final_binary']=='True' for p in ps)))
    save('paired_methods',paired);save('paired_summary',rows)
    # Opportunity for cross-class use. @Override within six lines above the declaration is a textual
    # proxy for "implements an inherited declaration"; callers typed as the supertype bind elsewhere.
    snaps={(s['method_id'],s['day']):s for s in read('snapshots')};prs={p['pr_id']:p for p in read('pull_requests')}
    def override(m,day):
        s=snaps[m['method_id'],day];p=prs[m['pr_id']]
        lines=git(repo(p),'show',s['sha']+':'+s['path']).splitlines();st=int(s['start'])
        return any('@Override' in l for l in lines[max(0,st-6):st])
    opp=[]
    for m in read('methods'):
        c=z[m['method_id']];o0=override(m,'0');o180=override(m,'180')
        anon=any(part[:1].isdigit() for part in m['owner'].split('$')[1:])
        opp.append(dict(method_id=m['method_id'],origin=m['origin'],pr=c['pr'],signature=m['signature'],visibility=c['visibility'],type_access=c['type_access'],
            anonymous_or_local=anon,override_day0=o0,override_day180=o180,
            cross_class_opportunity=c['visibility']!='private' and c['type_access']!='private' and not anon,
            direct_call_opportunity=c['visibility']!='private' and c['type_access']!='private' and not anon and not o0))
    save('opportunity',opp)
    from collections import Counter
    print(Counter((r['origin'],r['cross_class_opportunity'],r['direct_call_opportunity'],r['override_day0'],r['override_day180']) for r in opp))
    for r in rows:print(r)

if __name__=='__main__':main()
