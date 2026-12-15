"""Diff-first source checks, frozen cohort sensitivity, and paired denominators."""
from common import *
from measure import tree,identify,source,vis
from collections import defaultdict
from difflib import SequenceMatcher
import re

def table(name):
    with (OUT/(name+'.csv')).open() as f:return list(csv.DictReader(f))

def added_lines(r,base,post):
    diff=git(r,'diff','--no-ext-diff','--find-renames','--unified=0',base,post,'--','*.java')
    path='';lineno=0
    for l in diff.splitlines():
        if l.startswith('+++ '):path=l[6:] if l.startswith('+++ b/') else ''
        elif l.startswith('@@ '):
            match=re.match(r'@@ -\d+(?:,\d+)? \+(\d+)',l)
            if match:lineno=int(match[1])
        elif l.startswith('+') and path:
            yield path,lineno,l[1:]
            lineno+=1
        elif l.startswith(' '):lineno+=1

def lexical_kind(text,name):
    s=text.strip();n=re.escape(name)
    if s.startswith(('//','*','/*')):return 'comment/javadoc'
    if (re.search(r'(^|[\s(])(?:@\w+\s+)*(?:(?:public|protected|private|static|final|abstract|default|synchronized)\s+)*(?:<[^>]+>\s+)?[\w.<>\[\],? ]+\s+'+n+r'\s*\(',s)
        and not re.search(r'[.=]\s*'+n+r'\s*\(',s) and not re.search(r'\breturn\b|\bnew\b',s.split(name)[0])):return 'method declaration'
    if re.search(r'"[^"]*'+n+r'\s*\([^"]*"',s):return 'string literal'
    return 'unexplained: inspect'

def run():
    M={m['method_id']:m for m in read('methods')};prs={p['pr_id']:p for p in read('pull_requests')}
    S={(s['method_id'],int(s['day'])):s for s in read('snapshots')}
    C={c['method_id']:c for c in table('coverage_by_method')};obs=table('caller_bounds')
    O={(s['method_id'],int(s['day'])):s for s in obs}
    E=table('site_evidence');site=defaultdict(list)
    for e in E:
        site[e['sha'],e['caller_path'],int(e['source'].split('#L')[-1])].append(e)
    diff_log=[];review=[]
    for pid in {m['pr_id'] for m in M.values()}:
        focal=[m for m in M.values() if m['pr_id']==pid];p=prs[pid];r=repo(p)
        names={m['name'] for m in focal}
        if p['number']=='2834':names.add('resetHealth')
        pattern=re.compile(r'\b('+'|'.join(map(re.escape,sorted(names)))+r')\s*\(')
        for day in [30,60,90,180]:
            end=S[focal[0]['method_id'],day]['sha']
            for path,line,text in added_lines(r,p['post'],end):
                if not ex.production(path):continue
                for name in sorted(set(pattern.findall(text))):
                    candidates=[e for e in site[end,path,line] if (M.get(e['method_id'],{'name':'resetHealth'})['name']==name) and e['day']==str(day) and e['method_id'] in {m['method_id'] for m in focal}|{'control-resetHealth'}]
                    kind='invocation starts on line'
                    if not candidates:
                        # Continuation of a chained call whose invocation starts on an earlier line.
                        mine={m['method_id'] for m in focal}|{'control-resetHealth'}
                        for back in range(1,11):
                            candidates=[e for e in site[end,path,line-back] if e['day']==str(day) and e['method_id'] in mine and M.get(e['method_id'],{'name':'resetHealth'})['name']==name]
                            if candidates:kind=f'multi-line call starting {back} line(s) earlier';break
                    if not candidates:kind=lexical_kind(text,name)
                    for e in candidates or [{}]:
                        diff_log.append(dict(anchor=p['number'],day=day,name=name,path=path,line=line,lexical_kind=kind,method_id=e.get('method_id'),site_decision=e.get('action','lexical hit only'),reason=e.get('reason',''),caller_class_id=e.get('class_id',''),binding=e.get('module_binding'),source=link(p,end,path,line)))
    save('diff_search',diff_log)
    p=next(p for p in prs.values() if p['number']=='2834');r=repo(p);base=p['post']
    z=next(s for s in table('control_bounds') if s['day']=='180');end=z['sha']
    new='src/main/java/world/bentobox/bentobox/managers/island/NewIsland.java'
    util='src/main/java/world/bentobox/bentobox/util/Util.java'
    old_lines=source(r,base,new);new_lines=source(r,end,new)
    assert not any('resetHealth' in l for l in old_lines)
    lineno=next(i for i,l in enumerate(new_lines,1) if 'Util.resetHealth(user.getPlayer())' in l)
    assert 'import world.bentobox.bentobox.util.Util;' in [l.strip() for l in new_lines]
    for sha in [base,end]:
        assert sum('void resetHealth(Player player)' in l for l in source(r,sha,util))==1
    cls='world.bentobox.bentobox.managers.island.NewIsland'
    ident,_=identify(r,base,end,new,cls)
    assert ident==new+'|'+cls
    accepted=[e for e in site[end,new,lineno] if e['method_id']=='control-resetHealth' and e['action']=='accept']
    assert accepted and any(x['method_id']=='control-resetHealth' and x['path']==new and x['day']==180 for x in diff_log)
    def case(label,expected,observed,before,after,decision):
        review.append(dict(case=label,expected=expected,extractor=observed,baseline_source=before,followup_source=after,agreement=decision,review='assistant source inspection; independent human review pending'))
    case('existing method positive control','NewIsland retained its identity; newly calls imported Util.resetHealth(Player) once',f"accepted; cohort-external bounds [{z['min_gained']},{z['max_gained']}]",link(p,base,new,next(i for i,l in enumerate(old_lines,1) if 'class NewIsland' in l)),link(p,end,new,lineno),'yes' if int(z['min_gained'])>=1 else 'no')
    for owner in ['AdminDeleteCommand']:
        hits=[e for e in E if e['method_id']=='control-resetHealth' and e['caller'].endswith('.'+owner) and e['day'] in ('0','180')]
        assert {e['day'] for e in hits}=={'0','180'}
        for e in hits:
            assert 'Util.resetHealth(' in source(r,e['sha'],e['caller_path'])[int(e['source'].split('#L')[-1])-1]
        case('existing method stable control','AdminDeleteCommand calls the same static method at both endpoints',','.join(e['action'] for e in hits),next(e['source'] for e in hits if e['day']=='0'),next(e['source'] for e in hits if e['day']=='180'),'yes' if all(e['action']=='accept' for e in hits) else 'no')
    # Look independently for changed files that reused a type across packages.
    p=next(p for p in prs.values() if p['number']=='3250');r=repo(p);m=next(m for m in M.values() if m['pr_id']==p['pr_id']);end=S[m['method_id'],180]['sha']
    moves=[l.split('\t') for l in git(r,'diff','--name-status','-M80%',p['post'],end).splitlines() if l.startswith('R') and l.endswith('/OnlineReactionMatch.java')]
    _,before,after=moves[0];typ=next(v for v in tree(end)['T'] if v['path']==after and not v['parent'])
    actual,rule=identify(r,p['post'],end,after,typ['owner'])
    case('existing class package move','OnlineReactionMatch retains its logical class across its observed package move',rule,link(p,p['post'],before),link(p,end,after),'yes' if actual and actual.startswith(before+'|') else 'unverified')
    m=next(m for m in M.values() if m['name']=='createMarkerSet');p=prs[m['pr_id']]
    for cls,expect in [('MapManager','MapHook declares the interface/base receiver operation; it does not call the BlueMapHook override directly'),('DynmapHook','four actual arguments cannot invoke the fixed two-argument focal declaration')]:
        e=next(e for e in E if e['method_id']==m['method_id'] and e['day']=='180' and e['caller'].endswith('.'+cls))
        case('different declaration '+cls,expect,e['action']+' / '+e['reason'],O[m['method_id'],0]['source'],e['source'],'yes' if e['action']=='exclude' else 'unverified')
    # True unresolved sites and overloads get separate review entries.
    # Every residual possible-only site at day 180 stays open for review.
    for e in sorted((e for e in E if e['day']=='180' and e['action']=='possible' and e['method_id'] in M),key=lambda e:(e['method_id'],e['caller_path'],int(e['offset']))):
        case('unresolved same-name site: '+M[e['method_id']]['signature'].split('.')[-1],'needs receiver, library or lineage evidence',e['reason']+(' / class id: '+(e['class_id'] or 'unmapped')),O[e['method_id'],0]['source'],e['source'],'pending')
    # Sites newly excluded by the receiver-hierarchy rule: one source-checked example per focal method.
    seen=set()
    for e in E:
        if e['day']=='180' and e['reason'].startswith('resolved receiver/enclosing') and e['method_id'] in M and e['method_id'] not in seen and len(seen)<6:
            seen.add(e['method_id']);mm=M[e['method_id']];pp=prs[mm['pr_id']]
            text=source(repo(pp),e['sha'],e['caller_path'])[int(e['source'].split('#L')[-1])-1].strip()
            # Independent of the bind pass: text search of the pinned tree for any subtype of the focal type.
            simple=mm['owner'].split('.')[-1].split('$')[-1]
            subs=subprocess.run(['git','--git-dir',str(repo(pp)),'grep','-l','-E',f'(extends|implements)[^{{;]*[ ,]{simple}[ <{{,]',e['sha'],'--','*.java'],capture_output=True,text=True).stdout.split()
            recv=(e['receiver'] or '').split('.')[-1].split('$')[-1]
            independent=not subs and recv and recv!=simple
            case('hierarchy exclusion: '+mm['signature'].split('.')[-1],f"no type in the pinned tree extends/implements {simple} (text search: {len(subs)} hits) and the receiver type {recv or '(enclosing class)'} differs; site text: {text[:90]}",e['action']+' / '+e['reason'],O[e['method_id'],0]['source'],e['source'],('yes' if e['action']=='exclude' else 'no') if independent else 'pending')
    m=next(m for m in M.values() if m['name']=='ungroupSelected')
    # Compare the diagnostic editGroup and edit cases in the same UI feature.
    same=next((e for e in E if e['method_id']==next(q for q in M if M[q]['name']=='edit') and e['reason']=='incompatible fixed arity' and e['day']=='180'),None)
    if same:
        case('different overload/arity','the added argument list cannot select the focal one-argument method',same['reason'],O[same['method_id'],0]['source'],same['source'],'yes')
    save('validation_cases',review)
    # Seeded sample (42) of sites the receiver-hierarchy rule moved out of U, with an independent text check.
    import random
    stage_a={(e['method_id'],e['day'],e['caller_path'],e['offset']):e['action'] for e in table('stage_a/site_evidence')}
    moved=[e for e in E if e['method_id'] in M and e['reason'].startswith('resolved receiver/enclosing') and stage_a.get((e['method_id'],e['day'],e['caller_path'],e['offset']))=='possible']
    sample=[];subcache={}
    for e in random.Random(42).sample(moved,min(30,len(moved))):
        mm=M[e['method_id']];pp=prs[mm['pr_id']];simple=mm['owner'].split('.')[-1].split('$')[-1]
        if (e['sha'],simple) not in subcache:
            subcache[e['sha'],simple]=len(subprocess.run(['git','--git-dir',str(repo(pp)),'grep','-l','-E',f'(extends|implements)[^{{;]*[ ,]{simple}[ <{{,]',e['sha'],'--','*.java'],capture_output=True,text=True).stdout.split())
        text=source(repo(pp),e['sha'],e['caller_path'])[int(e['source'].split('#L')[-1])-1].strip()
        recv=e['receiver'].split('.')[-1].split('$')[-1]
        sample.append(dict(method_id=e['method_id'],focal=mm['signature'],day=e['day'],caller=e['caller'],receiver=e['receiver'],site_text=text[:160],
            subtypes_of_focal_in_tree=subcache[e['sha'],simple],independent_check='consistent' if recv and recv!=simple and not subcache[e['sha'],simple] else 'inspect',
            source=e['source'],review='assistant source inspection; independent human review pending'))
    save('hierarchy_sample',sample)
    # Introduction sensitivity uses only the landed diff, never the outcomes.
    sensitivity=[]
    for pid in sorted({m['pr_id'] for m in M.values()}):
        p=prs[pid];r=repo(p);old=ex.scan(r,p['pre'])['methods'];post=ex.scan(r,p['post'])['methods']
        keys={v['signature'] for v in post};removed=[v for v in old if v['signature'] not in keys]
        for m in (m for m in M.values() if m['pr_id']==pid):
            matches=[v for v in removed if v['name']==m['name'] and v['parameters']==m['parameters']]
            flags='no specific flag in this screen';prior=''
            if p['number']=='3250' and '/groupabletreeview/' in m['path']:flags='list-to-tree subsystem rewrite; inspect semantic predecessor'
            if matches:
                flags='same-name/arity removed predecessor; possible relocated or rewritten responsibility'
                prior=json.dumps([link(p,p['pre'],v['path'],v['start']) for v in matches])
            sensitivity.append(dict(method_id=m['method_id'],pr=p['number'],flag=flags,predecessors=prior,source=link(p,p['post'],m['path'],m['start']),retained=True))
    save('introduction_sensitivity',sensitivity)
    dims=[]
    for field in ('origin','repo','pr','visibility','baseline_presence'):
        group=defaultdict(list)
        for c in C.values():group[c[field] if field!='baseline_presence' else str(int(c['baseline_observed'])>0)].append(c)
        for label,cs in sorted(group.items()):
            dims.append(dict(dimension=field,value=label,methods=len(cs),old_exact=sum(v['old_exact']=='True' for v in cs),new_exact=sum(v['new_exact']!='' for v in cs),binary_known=sum(v['binary']!='' for v in cs)))
    save('coverage_strata',dims)
    deps=[];build=[]
    for sha in sorted({s['sha'] for s in obs}):
        d=tree(sha)
        for item in d['build']['dependencies']:deps.append(dict(sha=sha,**item))
        for row in d['runs']:build.append(dict(sha=sha,release=d['build']['release'],roots=json.dumps(d['build']['source_roots']),**row))
    save('dependencies',deps);save('module_runs',build)
    assert len(C)==83 and len(O)==415 and len({s['sha'] for s in obs})==22
    for s in obs:
        assert set(json.loads(s['L']))<=set(json.loads(s['U']))
        assert int(s['min_gained'])<=int(s['max_gained'])
    verify()
    print('validation cases',len(review),'diff hits',len(diff_log),'endpoints',len(C))
if __name__=='__main__':run()
