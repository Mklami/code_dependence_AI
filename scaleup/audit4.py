"""Fresh seeded review sample from the expansion (protocol v1, section 5) and replacement of pilot-3 zero-gain slots.

1. review_sheet_v1.csv (blinded): pinned links and a neutral question, no automated counts or rule labels;
   review_key_v1.csv: the automated labels per audit_id (kept apart so the reviewer can answer blind).
   Strata (both origins where applicable): confirmed gain, confirmed zero with cross-class opportunity,
   unknown outcome, trivial exclusion, scope decision (non-production or uncertain focal file), set-aside decision.
   Up to PER_STRATUM rows per stratum and origin, seeded hash order (seed 42), at most 2 rows per PR.
   A stratified audit cannot estimate population accuracy or prevalence.
2. human_audit_sample_v1_replacements.csv: the six pilot-3 zero-gain rows that left the production sample
   (A26, A30, A36, A40, A47, A53) replaced with the pilot-3 sampling procedure (round robin over PRs in seed-42 hash
   order, max 4 per PR, alternating override/non-override) drawn from the v1 rerun of the pilot-3 sample,
   excluding methods already on the sheet. The original sheet is preserved unchanged in pilot3/.
"""
from su import *
import analyze4 as A4

PER_STRATUM=6;PER_PR=2


def h(x):return seeded(x)


def blinded_row(aid,stratum,m,q):
    rep=m['repo']
    return dict(audit_id=aid,stratum_hidden='see key',repo=rep,pr=m['pr'],pr_url=f"https://github.com/{rep}/pull/{m['pr']}",subject=m['signature'],
                declaration_at_merge=m.get('source_day0',''),declaration_day180=m.get('source_day180',''),day180_commit=m.get('sha_day180',''),
                question=q,human_verdict='',human_callers_at_merge='',human_callers_day180='',human_notes='',review_status='pending_human_review')


def main(source='repos'):
    frozen_check()
    dest=OUT/'analysis'/source.replace('/','_')
    rows=load('method_outcomes',d=dest)
    snaps={}
    for d in sorted((OUT/source).glob('*/')):
        for s in load('snapshots',d=d):
            if s['day'] in ('0','180'):snaps[(s['method_id'],s['day'])]=s
    for r in rows:
        s0=snaps.get((r['method_id'],'0'),{});s1=snaps.get((r['method_id'],'180'),{})
        r.update(source_day0=s0.get('source',''),source_day180=s1.get('source',''),sha_day180=s1.get('sha',''))
    Q={'gain':'List every other production class that directly calls this exact declaration at merge and at day 180 (ordinary invocations only; same-class calls and method references do not count).',
       'zero':'List every other production class that directly calls this exact declaration at merge and at day 180 (ordinary invocations only; same-class calls and method references do not count).',
       'unknown':'List every other production class that directly calls this exact declaration at merge and at day 180 (ordinary invocations only; same-class calls and method references do not count).',
       'trivial':'Is this new method trivial under the protocol definition (empty body; single return of a literal or compile-time constant; plain getter/setter of a field declared in this class), or does it contain any further logic or call?',
       'scope':'Is the file declaring this method production code of the project (not tests, fixtures, examples, demos, benchmarks, generated or vendored code)?'}
    strata=[('confirmed gain','gain',lambda r:r['main_analysis']=='True' and r['gain_180']=='True'),
            ('confirmed zero, cross-class opportunity','zero',lambda r:r['main_analysis']=='True' and r['gain_180']=='False' and r['cross_class_opportunity']=='True'),
            ('unknown outcome','unknown',lambda r:r['main_analysis']=='True' and r['gain_180'] in ('','None')),
            ('trivial exclusion','trivial',lambda r:r['scope']=='production' and r['trivial']=='True'),
            ('scope uncertain focal file','scope',lambda r:r['scope']=='uncertain')]
    sheet=[];key=[]
    for name,qk,f in strata:
        for origin in ('agent_attributed','no_detected_agent'):
            pool=sorted([r for r in rows if r['origin']==origin and f(r)],key=lambda r:h(r['method_id']))
            per=Counter();n=0
            for r in pool:
                if n>=PER_STRATUM:break
                if per[r['pr_id']]>=PER_PR:continue
                per[r['pr_id']]+=1;n+=1
                aid=f'S{len(sheet)+1:03d}'
                sheet.append(blinded_row(aid,name,r,Q[qk]))
                key.append(dict(audit_id=aid,stratum=name,origin=origin,method_id=r['method_id'],pool_size=len(pool),day0_L=r.get('day0_L'),day0_U=r.get('day0_U'),
                                gained_min=r.get('gained_min'),gained_max=r.get('gained_max'),lost_min=r.get('lost_min'),lost_max=r.get('lost_max'),
                                trivial_final=r['trivial_final'],scope=r['scope'],day180_status=r['day180_status']))
    # set-aside (introduction) decisions
    aside=[]
    for d in sorted((OUT/source).glob('*/')):
        for a in load('set_aside',d=d):a['repo']=json.loads((d/'DONE.json').read_text())['repo'] if (d/'DONE.json').exists() else '';aside.append(a)
    for origin in ('agent_attributed','no_detected_agent'):
        pool=sorted([a for a in aside if a['origin']==origin and a['reason']!='existing declaration edited or moved'],key=lambda a:h(a['pr_id']+a['signature']))
        per=Counter();n=0
        for a in pool:
            if n>=PER_STRATUM:break
            if per[a['pr_id']]>=PER_PR:continue
            per[a['pr_id']]+=1;n+=1;aid=f'S{len(sheet)+1:03d}'
            sheet.append(dict(audit_id=aid,stratum_hidden='see key',repo=a['repo'],pr=a['number'],pr_url=f"https://github.com/{a['repo']}/pull/{a['number']}",subject=a['signature'],
                              declaration_at_merge='',declaration_day180='',day180_commit='',question='Is this declaration genuinely new in this PR, or a moved, renamed, extracted or edited version of an existing declaration? If existing, name it.',
                              human_verdict='',human_callers_at_merge='',human_callers_day180='',human_notes='',review_status='pending_human_review'))
            key.append(dict(audit_id=aid,stratum='set-aside introduction decision',origin=origin,method_id='',pool_size=len(pool),set_aside_reason=a['reason'],prior=a['prior']))
    save('review_sheet_v1',sheet,d=OUT);save('review_key_v1',key,d=OUT)
    print('review rows',len(sheet),Counter(k['stratum'] for k in key))


def replacements():
    """Replace the six pilot-3 zero-gain review slots that left the production sample."""
    frozen_check()
    old=list(csv.DictReader(open(P3/'data'/'human_audit_sample.csv')))
    on_sheet={(r['repo'],r['pr'],r['subject']) for r in old}
    leaving=[r for r in old if r['stratum'].startswith('zero gain') and r['repo']=='spotbugs/spotbugs']
    p3=load('outcomes_pilot3',d=OUT/'validation')
    pool=[m for m in p3 if m['origin']=='agent_attributed' and m['scope']=='production' and m.get('v1_introduced')=='True' and not m['trivial'].startswith('trivial')
          and m.get('gained_exact')=='0' and m.get('visibility') not in ('','private') and m.get('type_access')!='private' and m.get('denotable')=='true'
          and (m['repo'],str(m['number']),m['signature']) not in on_sheet]
    by=defaultdict(list)
    for m in pool:by[m['pr_id']].append(m)
    queue={}
    for pr,ms in by.items():
        a=sorted([m for m in ms if m.get('override_day0')!='yes'],key=lambda m:seeded(m['method_id']))
        b=sorted([m for m in ms if m.get('override_day0')=='yes'],key=lambda m:seeded(m['method_id']))
        queue[pr]=[x for pair in zip(a+[None]*len(b),b+[None]*len(a)) for x in pair if x is not None][:len(ms)]
    used=Counter((r['repo'],r['pr']) for r in old if r['stratum'].startswith('zero gain'))
    prnum={m['pr_id']:(m['repo'],str(m['number'])) for m in pool}
    picked=[];order=sorted(queue,key=seeded)
    while len(picked)<len(leaving) and any(queue.values()):
        progressed=False
        for pr in order:
            if len(picked)>=len(leaving):break
            if queue[pr] and used[prnum[pr]]<4:
                picked.append(queue[pr].pop(0));used[prnum[pr]]+=1;progressed=True
        if not progressed:break
    rows=[]
    for slot,m in zip(leaving,picked+[None]*(len(leaving)-len(picked))):
        if m is None:rows.append(dict(replaces=slot['audit_id'],status='shortfall: no eligible zero-gain agent method left under the per-PR cap'));continue
        rows.append(dict(replaces=slot['audit_id'],audit_id=slot['audit_id']+'r',stratum='zero gain, agent, cross-class opportunity (v1 replacement)',repo=m['repo'],pr=m['number'],
                         subject=m['signature'],day0_declaration='',github_search='https://github.com/search?q='+quote('repo:'+m['repo']+' language:Java "'+m['name']+'"')+'&type=code',
                         question='Is the zero-gain result correct: no other production class that did not already call this declaration at merge calls it directly at day 180?',
                         human_verdict='',human_notes='',review_status='pending_human_review'))
    save('human_audit_sample_v1_replacements',rows,d=OUT)
    print('replacements',len([r for r in rows if r.get('audit_id')]),'shortfall',sum('shortfall' in r.get('status','') for r in rows))


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='replacements':replacements()
    else:main(*sys.argv[1:2])
