"""Section 5: human audit sample: 25 original rows plus a 30-row zero-gain agent stratum. Every row is pending human review."""
from common3 import *
import urllib.parse

def h(x):return hashlib.sha256(f'42:{x}'.encode()).hexdigest()

ZERO_N=30
REASON_RANK={'resolved receiver/enclosing type hierarchy excludes focal declaring type':0,'possible':1,'incompatible fixed arity':2,'same declaring class':4}

def zero_gain(rows,meth,sites,O,add):
    """30 zero-gain agent methods with cross-class opportunity, balanced across PRs.
    PRs are visited in seed-42 hash order, one method per PR per round (round robin), so no PR
    contributes more than ceil-share; within a PR non-override and override methods alternate,
    each in hash order. Every row carries verification pointers."""
    pool=[m for m in meth if m['origin']=='agent_attributed' and m['cross_class_opportunity']=='True' and m['exact_gained']=='0']
    by={}
    for m in pool:by.setdefault(m['pr_id'],[]).append(m)
    queue={}
    for pr,ms in by.items():
        a=sorted([m for m in ms if m['override_day0']!='yes'],key=lambda m:h(m['method_id']))
        b=sorted([m for m in ms if m['override_day0']=='yes'],key=lambda m:h(m['method_id']))
        queue[pr]=[x for pair in zip(a+[None]*len(b),b+[None]*len(a)) for x in pair if x is not None][:len(ms)]
    order=sorted(queue,key=h);picked=[]
    while len(picked)<ZERO_N and any(queue.values()):
        for pr in order:
            if queue[pr] and len(picked)<ZERO_N:picked.append(queue[pr].pop(0))
    S={}
    for s in sites:
        if s['day']=='180':S.setdefault(s['key'],[]).append(s)
    for m in picked:
        o1=O.get((m['method_id'],'180'),{});name=m['signature'].split('#')[1].split('(')[0]
        ss=S.get(m['method_id'],[])
        counts=Counter((s['action'] if s['action']!='exclude' else 'exclude: '+s['reason']) for s in ss)
        rank=lambda s:(REASON_RANK.get(s['reason'] if s['action']=='exclude' else s['action'],3),h(s['caller']+s['source']))
        seen=set();ptr=[]
        for s in sorted(ss,key=rank):
            if s['caller'] in seen:continue
            seen.add(s['caller']);ptr.append(f"{s['action']} | {s['reason']} | {s['caller']} | {s['source']}")
            if len(ptr)==6:break
        q=urllib.parse.quote(f'repo:{m["repo"]} language:Java "{name}"')
        sha=o1.get('sha','')
        add('zero gain, agent, cross-class opportunity (round-robin by PR, max 4/PR)',m,
            'Is the zero-gain result correct: no class outside the declaring class that did not already call this declaration at merge calls it directly at day 180? '
            'Check the same-name site pointers (hierarchy exclusions first), then search the day-180 tree for other call sites. '
            'Method references (Type::m), reflection and calls from other repositories are out of scope by definition.')
        rows[-1].update(github_search=f'https://github.com/search?q={q}&type=code',day180_tree=f'https://github.com/{m["repo"]}/tree/{sha}',
            git_grep_day180=f"git grep -nw -e {name} {sha} -- '*.java'",same_name_sites_day180=json.dumps(dict(sorted(counts.items()))),
            site_pointers_day180=json.dumps(ptr),pr_share=f"{len(by[m['pr_id']])} eligible in PR")

def main():
    frozen_check()
    meth=load('rq1_methods');sites=load('rq1_sites');obs=load('rq1_observations')
    ctl=load('controls_result') if (OUT/'controls_result.csv').exists() else []
    aside=[]
    for k in ('agent','comparison'):
        if (OUT/f'refactoring_{k}.csv').exists():aside+=[dict(r,kind=k) for r in load(f'refactoring_{k}')]
    stages={s['pr_id']:s for k in ('agent','comparison') if (OUT/f'stages_{k}.csv').exists() for s in load(f'stages_{k}')}
    O={(o['key'],o['day']):o for o in obs}
    rows=[]
    def add(stratum,m,question,extra=''):
        o0=O.get((m['method_id'],'0'),{});o1=O.get((m['method_id'],'180'),{})
        gained=[s for s in sites if s['key']==m['method_id'] and s['day']=='180' and s['action']!='exclude']
        rows.append(dict(audit_id=f'A{len(rows)+1:02d}',stratum=stratum,repo=m['repo'],pr=m['pr'],origin=m['origin'],subject=m['signature'],
            day0_declaration=o0.get('source',''),day180_declaration=o1.get('source',''),
            caller_sites_day180=json.dumps([s['source'] for s in gained][:8]),
            extractor_day0=f"L0={m['day0_L']} U0={m['day0_U']}",extractor_day180=f"min={m['min_gained']} max={m['max_gained']} exact={m['exact_gained']} any={m['any_gain_180']} ever={m['ever_gain']}",
            override=f"day0={m['override_day0']} day180={m['override_day180']} promoted={m['promoted_to_override']} {m['promoted_new_supertypes']}",
            rule_reasons=f"accept={o1.get('acceptances','')} uncertain={o1.get('uncertainty','')} exclude={o1.get('exclusions','')}",
            question=question+extra,human_verdict='',human_notes='',review_status='pending_human_review'))
    pos=sorted([m for m in meth if m['min_gained'] not in ('','0','None')],key=lambda m:h(m['method_id']))[:10]
    for m in pos:add('positive caller growth (min_gained>=1)',m,'Does each listed day-180 caller class call this exact declaration directly, and was it absent as a caller at merge?')
    pro=sorted([m for m in meth if m['promoted_to_override']=='True'],key=lambda m:h(m['method_id']))[:5]
    for m in pro:add('promoted_to_override',m,'At merge, did the method override nothing; by day 180, does it override a newly introduced or newly adopted supertype method?')
    unk=sorted([m for m in meth if m['exact_gained'] in ('','None')],key=lambda m:h(m['method_id']))[:5]
    for m in unk:add('unknown day-180 outcome',m,'Can the residual possible call sites be settled from source (direct call to this declaration or not)?')
    large=sorted([m for m in meth if stages.get(m['pr_id'],{}).get('large_pr')=='True'],key=lambda m:h(m['method_id']))[:3]
    for m in large:add('large PR (>20 methods)',m,'Is this a genuinely new implementation rather than a relocated or rewritten predecessor?')
    border=sorted(aside,key=lambda a:h(a['pr_id']+a['signature']))[:5-len(large)]
    for a in border:
        rows.append(dict(audit_id=f'A{len(rows)+1:02d}',stratum='borderline refactoring case (set aside)',repo='',pr=stages.get(a['pr_id'],{}).get('number',''),origin=a['kind'],subject=a['signature'],
            day0_declaration='',day180_declaration='',caller_sites_day180='',extractor_day0='',extractor_day180='',override='',
            rule_reasons=f"set aside: {a['reason']}; prior: {a['prior']}",question='Should this declaration have been counted as a new introduction?',
            human_verdict='',human_notes='',review_status='pending_human_review'))
    missed=[c for c in ctl if c['detected']!='True'];hit=[c for c in ctl if c['detected']=='True']
    pick=sorted(missed,key=lambda c:h(c['control_id']))[:5]+sorted(hit,key=lambda c:h(c['control_id']))[:max(0,5-len(missed))]
    for c in pick[:5]:
        rows.append(dict(audit_id=f'A{len(rows)+1:02d}',stratum='positive control'+(' (missed)' if c['detected']!='True' else ''),repo=c['repo'],pr=c['window_pr'],origin='validation_control',subject=c['signature'],
            day0_declaration=c['decl_source'],day180_declaration='',caller_sites_day180=json.dumps([c['trigger_source']]),
            extractor_day0='',extractor_day180=f"classes min={c['extractor_min_classes']} max={c['extractor_max_classes']}; files min={c['extractor_min_files']} max={c['extractor_max_files']}",
            override='',rule_reasons=f"residual day0={c['residual_day0']} day180={c['residual_day180']}",
            question=f"Independent expectation: >= {c['expected_min_files']} new calling file(s)"+(f", exactly {c['expected_exact_files']}" if c['expected_exact_files'] else '')+'. Is the expectation correct, and is the extractor result correct?',
            human_verdict='',human_notes='',review_status='pending_human_review'))
    zero_gain(rows,meth,sites,O,add)
    tail=['human_verdict','human_notes','review_status']
    fields=[k for k in dict.fromkeys(k for r in rows for k in r) if k not in tail]+tail
    save('human_audit_sample',rows,fields)
    print(len(rows),Counter(r['stratum'] for r in rows))

if __name__=='__main__':main()
