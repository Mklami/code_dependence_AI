"""Introductions of new production methods by a verified PR (protocol v1, section 3).

Inputs are the integrated (post) tree and its pre-integration tree. Only Java files changed by the PR are parsed
(pre and post versions); every refactoring check of pilot 1 compares a new declaration with declarations of
changed files, so the restriction loses nothing except the identical-body check against unchanged files, which
v1 no longer treats as relocation evidence (see identical_body_rule in config_v1.json).

Per new declaration (concrete method with a body, signature absent from the pre versions of changed files):
  scope        production | uncertain (from scope.py at the post revision); other classes are not focal
  set aside    edited existing declaration; identical body of a removed or edited declaration; pilot-1 checks
               (rewritten declaration in related type, signature change, edited move/rename, partial extraction,
               extraction); duplicate signature; duplicate type declaration in another source root
  trivial      syntax-tree rule (Evidence4.trivial): trivial:<reason> | nontrivial | unresolved:<reason>
  flags        duplicate_of_retained (identical body of a retained unchanged declaration in a changed file)
"""
from su import *
import bisect
import trees4
sys.path.insert(0,str(P1))
import extract as ex   # pilot-1 tokenizer and refactoring screen (read-only)


def methods_of(rows):
    out=[]
    for m in rows:
        body=m.get('body','');toks=[];lines=set();nl=[i for i,c in enumerate(body) if c=='\n']
        for match in ex.TOKEN.finditer(body):
            tok=match.group()
            if tok.startswith(('//','/*')):continue
            toks.append(tok);s=bisect.bisect_left(nl,match.start());lines.update(range(s,s+tok.count('\n')+1))
        out.append(dict(path=m['path'],line=m['line'],endline=m['endline'],owner=m['owner'],name=m['name'],params=m['params'],
                        parameters=m['arity'],arity=m['arity'],varargs=m['varargs'],flags=m['flags'],complexity=m['decisions'],nesting=m['nesting'],
                        trivial=m.get('trivial',''),ret=m.get('ret',''),signature=f"{m['owner']}#{m['name']}({m['params']})",
                        tokens=toks,body_hash=ex.digest(toks),nloc=len(lines)))
    return out


MIN_SIMILARITY_TOKENS=12   # v1 (D6): similarity/containment evidence needs >=12 body tokens (pilot-1 extraction minimum)


def refactor_v1(m,removed,changed):
    """Pilot-1 refactoring screen (extract.refactor) without its identical-body check, with one change: the
    token-similarity ('edited move or rename') and containment ('extraction') checks apply only when the new
    body has at least MIN_SIMILARITY_TOKENS tokens inside its braces. Name-based checks are unchanged."""
    from difflib import SequenceMatcher
    inner=m['tokens'][1:-1];long_enough=len(inner)>=MIN_SIMILARITY_TOKENS
    for p in removed:
        if p['name']==m['name'] and p['parameters']==m['parameters'] and SequenceMatcher(None,Path(p['path']).stem,Path(m['path']).stem).ratio()>=.70:
            return 'possible rewritten declaration in related type',p['signature']
        if p['owner']==m['owner'] and p['name']==m['name']:return 'possible signature change',p['signature']
        if long_enough and abs(len(p['tokens'])-len(m['tokens']))<0.4*max(len(p['tokens']),len(m['tokens'])) and SequenceMatcher(None,p['tokens'],m['tokens'],autojunk=False).ratio()>=.75:
            return 'possible edited move or rename',p['signature']
    if long_enough:
        for p in changed:
            if len(p['tokens'])>=len(inner)*.7:
                blocks=SequenceMatcher(None,inner,p['tokens'],autojunk=False).get_matching_blocks()
                if max(b.size for b in blocks)>=12 and sum(b.size for b in blocks)>=.8*len(inner):
                    return 'possible partial extraction from edited method',p['signature']
            if any(p['tokens'][i:i+len(inner)]==inner for i,v in enumerate(p['tokens']) if v==inner[0]):
                return 'possible extraction',p['signature']
    return None


def package_relative(sm,path):
    root=sm.get(path,{}).get('root')
    if root is None:return None
    return path[len(root)+1:] if root else path


def introduce(r,repo_id,pre,post):
    """Return dict(reason, production_files_changed, nonproduction_files_changed, methods, set_aside, nonfocal)."""
    status=[l.split('\t') for l in git(r,'diff','--name-status','--no-renames',pre,post).splitlines() if l]
    changed=[x[-1] for x in status if x[-1].endswith('.java')]
    res=dict(reason='',production_files_changed=0,nonproduction_files_changed=0,methods=[],set_aside=[],nonfocal=Counter())
    if not changed:res['reason']='no Java diff';return res
    sm_post=trees4.scope_map(r,post);sm_pre=trees4.scope_map(r,pre)
    def cls(p):
        v=sm_post.get(p) or sm_pre.get(p)
        return v['cls'] if v else 'absent'
    prod=[p for p in changed if cls(p) in ('production','uncertain')]
    res['production_files_changed']=len(prod);res['nonproduction_files_changed']=len(changed)-len(prod)
    nonprod=[p for p in changed if cls(p) not in ('production','uncertain') and p in sm_post]
    if nonprod:
        np_new=trees4.parse_files(r,post,nonprod,(),'none');np_old=trees4.parse_files(r,pre,[p for p in nonprod if p in sm_pre],(),'none')
        old_sigs={(m['owner'],m['name'],m['params']) for m in np_old['M']}
        for m in np_new['M']:
            if (m['owner'],m['name'],m['params']) not in old_sigs:res['nonfocal'][sm_post[m['path']]['cls']]+=1
    if not prod:res['reason']='no production Java diff';return res
    new_inv=trees4.parse_files(r,post,[p for p in prod if p in sm_post],(),'all')
    old_inv=trees4.parse_files(r,pre,[p for p in prod if p in sm_pre],(),'all')
    if old_inv['D'][0]['syntax']!='0' or new_inv['D'][0]['syntax']!='0':
        res['reason']='incomplete parse of changed production files';return res
    old=methods_of(old_inv['M']);new=methods_of(new_inv['M'])
    types={(t['owner'],t['path']):t for t in new_inv['T']}
    old_sig={m['signature']:m for m in old};new_sig={m['signature']:m for m in new};new_count=Counter(m['signature'] for m in new)
    removed=[m for m in old if m['signature'] not in new_sig]
    edited=[m for m in old if m['signature'] in new_sig and (m['body_hash']!=new_sig[m['signature']]['body_hash'] or m['path']!=new_sig[m['signature']]['path'])]
    changed_old=removed+edited
    retained={m['body_hash'] for m in old if m['signature'] in new_sig and m not in edited}
    relpaths=Counter(package_relative(sm_post,p) for p,v in sm_post.items() if v['cls'] in ('production','uncertain'))
    for m in new:
        s=m['signature']
        if s in old_sig:
            if s in {e['signature'] for e in edited}:
                res['set_aside'].append(dict(path=m['path'],signature=s,reason='existing declaration edited or moved',prior=s,trivial=m['trivial']))
            continue
        review=None
        exact=[p for p in changed_old if p['body_hash']==m['body_hash']]
        if exact:review=('identical body of a removed or edited declaration',exact[0]['signature'])
        else:review=refactor_v1(m,removed,changed_old)
        if new_count[s]!=1:review=('duplicate signature in changed files','')
        rel=package_relative(sm_post,m['path'])
        if rel is not None and relpaths[rel]>1:review=('duplicate type declaration in another source root','')
        if review:
            res['set_aside'].append(dict(path=m['path'],signature=s,reason=review[0],prior=review[1],trivial=m['trivial']));continue
        t=types.get((m['owner'],m['path']),{})
        sc=sm_post[m['path']]
        res['methods'].append(dict({k:v for k,v in m.items() if k!='tokens'},method_id=digest(str(repo_id),post,m['path'],s),
            denotable=t.get('denotable','true'),type_flags=t.get('flags',''),type_kind=t.get('kind',''),type_parent=t.get('parent',''),outer=t.get('outer',''),
            scope=sc['cls'],scope_rule=sc['rule'],scope_evidence=sc['evidence'],duplicate_of_retained=m['body_hash'] in retained,
            ntokens=len(m['tokens'])))
    focal=[m for m in res['methods'] if m['scope']=='production']
    res['reason']='included' if focal else ('only scope-uncertain methods' if res['methods'] else 'no qualifying new implementation')
    return res
