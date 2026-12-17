"""Progress summary of the expanded run (reads DONE.json files only)."""
from su import *

def main():
    frame=load('frame_repositories');done=[];unavail=[]
    for d in sorted((OUT/'repos').glob('*/DONE.json')):
        i=json.loads(d.read_text());(done if i.get('status')=='done' else unavail).append(i)
    prs={r['repo']:int(r['agent_prs']) for r in frame}
    tot=lambda k:sum(int(i.get(k) or 0) for i in done)
    print(json.dumps(dict(repositories_finished=len(done)+len(unavail),of=len(frame),unavailable=len(unavail),
        agent_prs_covered=sum(prs[i['repo']] for i in done+unavail),of_prs=sum(prs.values()),verified=tot('verified'),
        agent_methods=tot('agent_methods'),comparison_methods=tot('comparison_methods'),comparison_screened=tot('comparison_screened'),
        trees=tot('trees'),failed_trees=tot('failed_trees'),compute_s=tot('seconds'),free_gib=round(free_gib(),2),cache_gib=round(du(CACHE)/2**30,2)),indent=1))

if __name__=='__main__':main()
