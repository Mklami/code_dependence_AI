"""Supplementary proof of exact external-class sets under incomplete attribution."""
import base64
import json
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from extract import CACHE, DATA, ROOT, JAVA, rows, write, inventory, materialize, digest, align_callers, changes


def census(repo,sha,names):
    key=digest((ROOT/'Census.java').read_text(),(ROOT/'extract.py').read_text(),sha,sorted(names))
    output=CACHE/('census-'+key+'.json')
    if output.exists():return json.loads(output.read_text())
    sites=defaultdict(list)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        root=Path(tmp);listing=materialize(repo,inventory(repo,sha),root)
        wanted=root/'names';wanted.write_text('\n'.join(sorted(names)))
        raw=subprocess.check_output([str(JAVA/'java'),'-Xmx2g','-cp',str(CACHE),'Census',str(root),str(listing),str(wanted)])
        for line in raw.splitlines():
            kind,*vals=[base64.b64decode(x).decode() for x in line.split(b'\t')]
            if kind=='site':
                name,owner,path,offset=vals;sites[name].append([owner,path,offset])
            else:count,errors=map(int,vals)
    d=dict(files=count,errors=errors,sites=sites)
    output.with_suffix('.tmp').write_text(json.dumps(d));output.with_suffix('.tmp').replace(output)
    return d


def certificate(upper,independent_witnesses,observed):
    return upper==independent_witnesses==observed and all(not c.startswith('?') for c in upper)


def main():
    subprocess.run([str(JAVA/'javac'),'-cp',str(CACHE),'-d',str(CACHE),str(ROOT/'Census.java')],check=True)
    methods={m['method_id']:m for m in rows('methods')};prs={p['pr_id']:p for p in rows('pull_requests')}
    ss=rows('snapshots');gs=rows('growth');edges=rows('call_edges')
    witnesses=rows('source_witnesses');W=defaultdict(set)
    for w in witnesses:
        if w['method_id'] not in methods:continue
        key=w['method_id'],w['day']
        assert any(e['method_id']==key[0] and e['day']==key[1] and e['sha']==w['sha'] and e['path']==w['path'] and e['line']==w['line'] and e['owner']==w['owner'] and e['kind']=='invoke' for e in edges)
        W[key].add(w['owner'])
    groups=defaultdict(list)
    for s in ss:
        s.update(external_complete=s['reliable'],certificate='complete compilation' if s['reliable']=='True' else '',possible_external_classes='',census_files='',census_errors='')
        if s['status']=='present':groups[s['sha']].append(s)
    for sha,group in groups.items():
        p=prs[methods[group[0]['method_id']]['pr_id']];repo=CACHE/(p['repo'].replace('/','__')+'.git')
        def name(s):return s['signature'].split('#')[-1].split('(')[0]
        result=census(repo,sha,{name(s) for s in group})
        for s in group:
            owner=s['signature'].split('#')[0]
            possible={row[0] for row in result['sites'].get(name(s),[]) if row[0]!=owner}
            s.update(census_files=result['files'],census_errors=result['errors'],possible_external_classes=json.dumps(sorted(possible)))
            if result['errors'] or result['files']!=int(s['files']) or result['sites'].get('?'):continue
            observed=set(json.loads(s['external_set']))
            if certificate(possible,W[s['method_id'],s['day']],observed):
                s.update(external_complete='True',external_count=len(observed),certificate='zero external candidate sites' if not possible else 'all candidate classes have source-checked resolved edges')
    S={(s['method_id'],s['day']):s for s in ss}
    for g in gs:
        mid=g['method_id'];b=S[mid,'0'];seen=[]
        if b['external_complete']!='True':continue
        p=prs[methods[mid]['pr_id']];repo=CACHE/(p['repo'].replace('/','__')+'.git');base=set(json.loads(b['external_set']))
        prior=[e for e in edges if e['method_id']==mid and e['day']=='0']
        for d in ['30','60','90','180']:
            s=S[mid,d]
            if s['external_complete']!='True':continue
            later=set(json.loads(s['external_set']))
            aligned=align_callers(repo,b['sha'],s['sha'],base,later,prior,[e for e in edges if e['method_id']==mid and e['day']==d])
            if aligned is None:continue
            seen.append(bool(aligned-base))
            if d=='180':g.update(comparable=True,reason='',**changes(base,aligned))
        g['ever_any_new']=True if any(seen) else False if len(seen)==4 else None
    write('snapshots',ss);write('growth',gs)
    print('Certified endpoint rows:',sum(str(g['comparable'])=='True' for g in gs),'/',len(gs))


if __name__=='__main__':main()
