"""New production methods introduced by a verified PR, from parse-only inventories of the pre and post trees.
Pilot-1 rules: changed production files only; signature absent before; concrete methods with bodies (no
constructors or abstract declarations); pilot-1 refactoring/extraction screen; unique signature; complete parse."""
from common3 import *
import bisect
import trees3

def methods_of(inv):
    out=[]
    for m in inv['M']:
        body=m['body'];toks=[];lines=set();nl=[i for i,c in enumerate(body) if c=='\n']
        for match in ex.TOKEN.finditer(body):
            tok=match.group()
            if tok.startswith(('//','/*')):continue
            toks.append(tok);s=bisect.bisect_left(nl,match.start());lines.update(range(s,s+tok.count('\n')+1))
        out.append(dict(path=m['path'],line=m['line'],endline=m['endline'],owner=m['owner'],name=m['name'],params=m['params'],
                        parameters=m['arity'],arity=m['arity'],varargs=m['varargs'],flags=m['flags'],complexity=m['decisions'],nesting=m['nesting'],
                        signature=f"{m['owner']}#{m['name']}({m['params']})",tokens=toks,body_hash=ex.digest(toks),nloc=len(lines)))
    return out

def introduce(r,repo_id,pre,post):
    """Return (stage_reason, production_files_changed, methods, set_aside)."""
    diff=git(r,'diff','--name-only','--no-renames',pre,post).splitlines()
    paths={p for p in diff if ex.production(p)}
    if not paths:return 'no production Java diff',0,[],[]
    old_inv,new_inv=trees3.inventory(r,pre),trees3.inventory(r,post)
    if old_inv['D'][0]['syntax']!='0' or new_inv['D'][0]['syntax']!='0':return 'incomplete parse of pre or post tree',len(paths),[],[]
    old=methods_of(old_inv);new=methods_of(new_inv)
    types={(t['owner'],t['path']):t for t in new_inv['T']}
    old_sig={m['signature']:m for m in old};new_count=Counter(m['signature'] for m in new)
    new_sig={m['signature']:m for m in new}
    removed=[m for m in old if m['signature'] not in new_sig]
    changed=[m for m in old if m['path'] in paths and (m['signature'] not in new_sig or m['body_hash']!=new_sig[m['signature']]['body_hash'])]
    intro=[];aside=[]
    for m in new:
        if m['path'] not in paths:continue
        s=m['signature']
        if s in old_sig:continue
        review=ex.refactor(m,old,removed,changed)
        if new_count[s]!=1:review=('duplicate signature in parse-only inventory','')
        if review:aside.append(dict(path=m['path'],signature=s,reason=review[0],prior=review[1]));continue
        t=types.get((m['owner'],m['path']),{})
        m=dict({k:v for k,v in m.items() if k!='tokens'},method_id=digest(repo_id,post,m['path'],s),denotable=t.get('denotable','true'),
               type_flags=t.get('flags',''),type_parent=t.get('parent',''),outer=t.get('outer',''))
        intro.append(m)
    return ('included' if intro else 'no qualifying new implementation'),len(paths),intro,aside
