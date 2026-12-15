"""Pilot-3 evidence (Evidence3 + transitive classpath) for the 22 frozen cohort trees. Usage: cohort_trees.py [tag] [direct]"""
from common3 import *
import trees3,time

def main(tag='e',mode='transitive'):
    frozen_check()
    methods={m['method_id']:m for m in p1('methods')};prs={p['pr_id']:p for p in p1('pull_requests')}
    tips=json.loads((P1/'data'/'frozen_tips.json').read_text())
    owners=defaultdict(set);repo_of={}
    for s in p1('snapshots'):
        m=methods[s['method_id']];owners[s['sha']].add((m['name'],m['owner']));repo_of[s['sha']]=prs[m['pr_id']]['repo']
    for sha in sorted(owners,key=lambda x:(repo_of[x]!='BentoBoxWorld/BentoBox',repo_of[x],x)):
        name=repo_of[sha];r=trees3.repo_path(name,tips[name]['branch']);t=time.time()
        d=trees3.evidence(r,sha,owners[sha],transitive=(mode=='transitive'),tag=tag)
        deps=Counter(x['status'].split(':')[0] for x in d['build']['dependencies'])
        print(name,sha[:9],'jars',d['build']['jars'],dict(deps),'B',len(d['B']),'O',len(d['O']),'errors',sum(int(x['errors'] or 0) for x in d['runs']),'s',round(time.time()-t,1),flush=True)

if __name__=='__main__':main(*sys.argv[1:3])
