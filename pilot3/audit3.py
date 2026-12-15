"""Section 5: compact human audit sample (25-30 rows). Every row is pending human review."""
from common3 import *

def h(x):return hashlib.sha256(f'42:{x}'.encode()).hexdigest()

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
    if len(rows)<25:
        fill=sorted([m for m in meth if m['cross_class_opportunity']=='True' and m['exact_gained']=='0' and all(m['method_id']!=r.get('_mid') for r in rows)],key=lambda m:h('fill'+m['method_id']))
        for m in fill[:25-len(rows)]:add('supplementary: zero gain with cross-class opportunity',m,'Is the zero-gain result correct (no new external calling class by day 180)?')
    save('human_audit_sample',rows)
    print(len(rows),Counter(r['stratum'] for r in rows))

if __name__=='__main__':main()
