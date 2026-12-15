"""Section 1: fully automated extraction on the frozen 83-method cohort.

Usage: cohort83.py <variant> <tree-dir> <label>
  variant  p2auto | p3
  tree-dir directory holding tree-<sha>.json analyses (pilot-2 v2 trees, or pilot-3 trees)
"""
from common3 import *
import measure3 as M3
from functools import lru_cache

def main(variant,treedir,label,prefix='tree-'):
    frozen_check()
    treedir=Path(treedir)
    methods={m['method_id']:m for m in p1('methods')};prs={p['pr_id']:p for p in p1('pull_requests')}
    snaps=p1('snapshots');s0={s['method_id']:s for s in snaps if s['day']=='0'}
    @lru_cache(maxsize=32)
    def tree_of(sha):
        t=M3.Tree(json.loads((treedir/f'{prefix}{sha}.json').read_text()));t.sha=sha;return t
    @lru_cache(maxsize=16)
    def pilot1_bindings(repo,sha):
        return {(v['path'],str(v['offset']),v['name']):v['target'] for v in ex.scan(Path(repo),sha)['calls'] if v['kind']=='invoke'}
    @lru_cache(maxsize=64)
    def methods_of_scan(repo,sha):
        return ex.scan(Path(repo),sha)['methods']
    lineages={}
    obs={};rows=[];sites=[]
    for s in snaps:
        m=methods[s['method_id']];p=prs[m['pr_id']];repo=P1/'.cache'/(p['repo'].replace('/','__')+'.git')
        if p['repo'] not in lineages:
            lineages[p['repo']]=M3.Lineage(repo,tree_of,lambda rev,f,cls,repo=repo:{(x['name'],x['body_hash']) for x in methods_of_scan(str(repo),rev) if x['path']==f and x['owner']==cls and len(x['tokens'])>=12})
        focal=dict(owner=m['owner'],signature=s['signature'] or m['signature'],name=m['name'])
        tree=tree_of(s['sha'])
        prior=(lambda key,b=pilot1_bindings(str(repo),s['sha']):b.get(key,'')) if variant=='p2auto' else (lambda key:'')
        o,site_rows=M3.observe(variant,repo,tree,lineages[p['repo']],p['post'],focal,s['path'],s['start'],prior)
        assert o is not None,(m['signature'],s['day'])
        ov=tree.override.get((s['path'],s['start'],m['name'])) if hasattr(tree,'override') else None
        o['override']=('yes' if ov['overridden'] or ov['annotated']=='true' else 'no' if ov['clean']=='true' else '?') if ov else '?'
        o['overridden']=ov['overridden'] if ov else '';o['closure']=ov['closure'] if ov else ''
        obs[s['method_id'],int(s['day'])]=o
        for r in site_rows:sites.append(dict(method_id=s['method_id'],day=s['day'],sha=s['sha'],**r,source=link(p['repo'],s['sha'],r['caller_path'],r['line'])))
    for mid,m in methods.items():
        o0=obs[mid,0];binary=[]
        for day in DAYS:
            o=obs[mid,day];low,high=(0,0) if day==0 else M3.endpoint(o0,o)
            exact,anygain=M3.summarize(low,high)
            if day:binary.append(anygain)
            if day==180:
                rows.append(dict(method_id=mid,origin=m['origin'],pr=prs[m['pr_id']]['number'],signature=m['signature'],
                    baseline_positive=int(s0[mid]['observed_external'])>0,visibility=M3.vis(o0['decl']['flags']),
                    L0=len(o0['L_id']),U0=len(o0['U_id']) if o0['U_id'] is not None else '',
                    min_gained=low,max_gained=high,exact=exact,binary=anygain,
                    ever_gain=True if any(x is True for x in binary) else False if all(x is False for x in binary) else None,
                    residual_day0=json.dumps(dict(o0['uncertainty'])),residual_day180=json.dumps(dict(o['uncertainty'])),
                    accept_rules=json.dumps(dict(o0['acceptances']+o['acceptances'])),exclude_rules=json.dumps(dict(o0['exclusions']+o['exclusions'])),
                    override_day0=o0['override'],override_day180=o['override'],
                    promoted_to_override=True if o0['override']=='no' and o['override']=='yes' else False if o0['override']=='yes' or (o0['override']=='no' and o['override']=='no') else None,
                    promoted_new_supertypes=json.dumps(sorted(set(o['overridden'].split(','))-set(o0['closure'].split(',')))) if o['overridden'] else ''))
    save(f'cohort83_{label}',rows);save(f'cohort83_{label}_sites',sites)
    c=Counter((r['baseline_positive'],r['exact'] is not None) for r in rows)
    print(label,'exact',sum(r['exact'] is not None for r in rows),'/83','caller-positive exact',c[True,True],'/19','zero-witnessed exact',c[False,True],'/64',
          'gain>0',sum(1 for r in rows if r['binary']),'sites',Counter(s['action'] for s in sites))

if __name__=='__main__':main(*sys.argv[1:5])
