"""Section 2: positive controls (existing methods outside every cohort) found by an independent diff-based search.

Windows: for each verified agent PR in the 20-repository sample, base = landed tree, end = its day-180 tree.
A candidate is an *existing* static method m of repository type Q such that, between base and end, an added
production line calls `Q.m(` from a file that did not mention `m(` at base (or did not exist), where
  * Q is the simple name of exactly one denotable repository type, which declares exactly one method named m
    (no overloads) at base and at end, with an unchanged signature;
  * the calling file resolves Q to that type: an explicit single-type import, or the same package with no
    other import of a type named Q.
The expectation is derived from text and parse-only inventories only (never from the extractor):
  expected_min   files newly calling Q.m(   (at least one by construction)
  expected_exact defined only when every file mentioning `m(` at base and at end does so through the resolved
                 qualified form; then = |qualified(end) - qualified(base)| at file level.
Selection: deterministic hash order (seed 42), preferring defined-exact cases, at most 2 per repository, up to 15.
Moves: files renamed between base and end (git diff -M50%) are compared under their base path, so a relocated
caller is not counted as new; so are files whose fully qualified top-level class (package + file name) exists
at base under another path (run 1 compared raw paths and is kept as *_run1.csv).
"""
from common3 import *
import io
import collect3, trees3, stage_intro

PER_REPO=2;TOTAL=15;WINDOWS_PER_REPO=2

def contents(r,sha):
    trees3.prefetch(r,sha)
    inv=ex.inventory(r,sha)
    out=subprocess.check_output(['git','--git-dir',str(r),'cat-file','--batch'],input=b'\n'.join(inv.values())+b'\n')
    buf=io.BytesIO(out);files={}
    for path in inv:
        size=int(buf.readline().split()[2]);files[path]=buf.read(size).decode(errors='replace');buf.read(1)
    return files

def added_lines(r,base,end):
    diff=git(r,'diff','--no-ext-diff','--no-renames','--unified=0',base,end,'--','*.java')
    path='';n=0
    for l in diff.splitlines():
        if l.startswith('+++ '):path=l[6:] if l.startswith('+++ b/') else ''
        elif l.startswith('@@ '):
            m=re.match(r'@@ -\d+(?:,\d+)? \+(\d+)',l);n=int(m[1]) if m else 0
        elif l.startswith('+') and path:
            yield path,n,l[1:];n+=1

def package_of(text):
    m=re.search(r'^\s*package\s+([\w.]+)\s*;',text,re.M);return m[1] if m else ''

def resolves(text,fqn,simple,decl_pkg):
    imports=re.findall(r'^\s*import\s+(?!static)([\w.]+)\s*;',text,re.M)
    if fqn in imports:return True
    if any(i.endswith('.'+simple) for i in imports):return False
    return package_of(text)==decl_pkg

def callers(files,decl_path,fqn,simple,name,decl_pkg):
    q=re.compile(r'\b'+re.escape(simple)+r'\s*\.\s*'+re.escape(name)+r'\s*\(');t=re.compile(r'\b'+re.escape(name)+r'\s*\(')
    qual=set();text=set()
    for p,body in files.items():
        if p==decl_path:continue
        if t.search(body):text.add(p)
        if q.search(body) and resolves(body,fqn,simple,decl_pkg):qual.add(p)
    return qual,text

def main():
    frozen_check()
    prs=[p for p in load('agent_prs') if not p['reason']]
    windows=defaultdict(list)
    for p in prs:
        if len(windows[p['repo']])<WINDOWS_PER_REPO:windows[p['repo']].append(p)
    cands={}
    for repo,ws in windows.items():
        for p in ws:
            R=collect3.Repo.get(p['repo'],p['repo_id']);r=R['r']
            end=stage_intro.plan(R,p['post'],p['merged_at'])[180]
            if not end:continue
            base_inv=trees3.inventory(r,p['post']);end_inv=trees3.inventory(r,end)
            if base_inv['D'][0]['syntax']!='0' or end_inv['D'][0]['syntax']!='0':continue
            def index(inv):
                types=defaultdict(list)
                for t in inv['T']:
                    if t['denotable']=='true':types[t['owner'].split('.')[-1].split('$')[-1]].append(t)
                meth=defaultdict(list)
                for m in inv['M']:meth[m['owner'],m['name']].append(m)
                return types,meth
            bt,bm=index(base_inv);et,em=index(end_inv)
            bfiles=None;efiles=None
            renames={}
            for l in git(r,'diff','--name-status','-M50%',p['post'],end,'--','*.java').splitlines():
                f=l.split('\t')
                if f[0].startswith('R'):renames[f[2]]=f[1]
            back=lambda paths:{renames.get(x,x) for x in paths}
            for path,line,text in added_lines(r,p['post'],end):
                if not ex.production(path):continue
                for simple,name in set(re.findall(r'\b([A-Z][A-Za-z0-9_]*)\s*\.\s*([a-z][A-Za-z0-9_]*)\s*\(',text)):
                    if len(bt.get(simple,[]))!=1 or len(et.get(simple,[]))!=1:continue
                    t=bt[simple][0];owner=t['owner']
                    ms=bm.get((owner,name),[]);me=em.get((owner,name),[])
                    if len(ms)!=1 or len(me)!=1 or 'static' not in ms[0]['flags'] or ms[0]['params']!=me[0]['params']:continue
                    if ms[0]['path']==path:continue
                    key=(repo,p['number'],owner,name)
                    if key in cands:continue
                    if bfiles is None:
                        bfiles=contents(r,p['post']);efiles=contents(r,end)
                        fq=lambda path,body:package_of(body)+'.'+path.rsplit('/',1)[-1][:-5]
                        base_fqn={fq(x,b):x for x,b in bfiles.items()}
                        for x,b in efiles.items():
                            if x not in bfiles and x not in renames and fq(x,b) in base_fqn:renames[x]=base_fqn[fq(x,b)]
                    fqn=owner.replace('$','.');pkg=owner.rsplit('.',1)[0] if '.' in t['owner'].split('$')[0] else ''
                    pkg=t['owner'].split('$')[0].rsplit('.',1)[0] if '.' in t['owner'].split('$')[0] else ''
                    if not resolves(efiles.get(path,''),fqn,simple,pkg):continue
                    origin=renames.get(path,path)
                    if origin in bfiles and re.search(r'\b'+re.escape(name)+r'\s*\(',bfiles[origin]):continue
                    q0,t0=callers(bfiles,ms[0]['path'],fqn,simple,name,pkg);q1,t1=callers(efiles,me[0]['path'],fqn,simple,name,pkg)
                    q1,t1=back(q1),back(t1)
                    gained=q1-t0
                    if not gained:continue
                    exact_defined=q0==t0 and q1==t1
                    cands[key]=dict(control_id='ctl-'+digest(repo,p['post'],owner,name)[:12],repo=repo,repo_id=p['repo_id'],window_pr=p['number'],window_pr_id=p['pr_id'],
                        base=p['post'],end=end,owner=owner,name=name,signature=f"{owner}#{name}({ms[0]['params']})",decl_path_base=ms[0]['path'],decl_line_base=ms[0]['line'],
                        decl_path_end=me[0]['path'],decl_line_end=me[0]['line'],trigger_path=path,trigger_line=line,
                        expected_min_files=len(gained),expected_exact_files=len(q1-q0) if exact_defined else '',exact_defined=exact_defined,
                        callers_base=json.dumps(sorted(q0)),callers_end=json.dumps(sorted(q1)),text_base=len(t0),text_end=len(t1),
                        trigger_source=link(R['name'],end,path,line),decl_source=link(R['name'],p['post'],ms[0]['path'],ms[0]['line']),
                        order=hashlib.sha256(f'42:{repo}:{owner}#{name}'.encode()).hexdigest())
            print(repo,p['number'],'candidates so far',len(cands),flush=True)
    allc=sorted(cands.values(),key=lambda c:(not c['exact_defined'],c['order']))
    chosen=[];per=Counter()
    for c in allc:
        if per[c['repo']]>=PER_REPO or len(chosen)>=TOTAL:continue
        if any(x['repo']==c['repo'] and x['owner']==c['owner'] and x['name']==c['name'] for x in chosen):continue
        per[c['repo']]+=1;chosen.append(dict(c,selected=True))
    for c in allc:c.setdefault('selected',False)
    save('control_candidates',allc);save('controls',chosen)
    print('candidates',len(allc),'selected',len(chosen),Counter(c['repo'] for c in chosen))

if __name__=='__main__':main()
