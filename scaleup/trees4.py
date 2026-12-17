"""Repository access, per-tree production-scope maps and per-tree evidence (protocol v1).

Repositories are blobless, single-branch bare clones (no checkout, hooks disabled). Blobs are fetched by object
ID in batches for the files an analysis needs. No build tool, project script or annotation processor runs:
javac parses and attributes sources with -proc:none -implicit:none, reading dependency jars as class files.

Evidence for a tree and a set of focal (name, owner) pairs:
  1. scope map of every Java file (scope.py), with a generated-code header check of production candidates;
  2. candidate files = production/uncertain files whose text contains a focal name as a whole word;
  3. parse-only census of the candidates (types T, declarations M with metrics and triviality, call sites S,
     method references R) and module-scoped binding (B, override O, resolved triviality Z) with the whole
     non-test source tree (production, uncertain, generated, vendored) on the source path.
"""
from su import *
import base64
import tempfile
import scope
import deps4

EVCLS=CACHE/'cls'
REPOS=CACHE/'repos';TREES=CACHE/'trees';SCOPES=CACHE/'scope';DEPS=CACHE/'deps'
for _d in (EVCLS,REPOS,TREES,SCOPES,DEPS):_d.mkdir(exist_ok=True)
VERSION='e4-1';SCOPE_VERSION='s4-1'
HEAD={'T':'path line owner outer parent flags kind denotable supers',
      'M':'path line endline owner name params arity varargs flags decisions nesting body trivial ret',
      'S':'path offset line owner outer name arity','R':'path line owner name',
      'B':'path offset line name signature receiver declaring source decl_line clean_args diagnostic focal',
      'O':'path line owner name overridden closure clean annotated','Z':'path line owner name trivial','D':'files parsed syntax errors'}
SOURCE_CLASSES={'production','uncertain','generated','vendored'}
COUNTED={'production'}


def compile_evidence():
    src=HERE/'Evidence4.java';cls=EVCLS/'Evidence4.class'
    if not cls.exists() or cls.stat().st_mtime<src.stat().st_mtime:
        subprocess.run([str(JAVA/'javac'),'-d',str(EVCLS),str(src)],check=True)


def evidence_digest():
    return digest((HERE/'Evidence4.java').read_text(),VERSION)[:10]


# ----------------------------------------------------------------------------- repositories

def repo_dir(name):
    return REPOS/(name.replace('/','__')+'.git')


def repo_path(name,branch):
    path=repo_dir(name)
    if path.exists():return path
    tmp=path.with_suffix('.cloning')
    if tmp.exists():shutil.rmtree(tmp)
    subprocess.run(['git','clone','-q','--bare','--filter=blob:none','--single-branch','--branch',branch,
                    'https://github.com/'+name+'.git',str(tmp)],check=True,capture_output=True,timeout=7200)
    subprocess.run(['git','--git-dir',str(tmp),'config','core.hooksPath','/dev/null'],check=True)
    tmp.rename(path)
    return path


def remove_repo(name):
    p=repo_dir(name)
    if p.exists():shutil.rmtree(p,ignore_errors=True)


_ls={}
def ls_tree(r,sha):
    k=(str(r),sha)
    if k not in _ls:
        raw=subprocess.check_output(['git','--git-dir',str(r),'ls-tree','-rz',sha])
        out={}
        for line in raw.split(b'\0'):
            if not line:continue
            meta,path=line.split(b'\t',1)
            if meta.startswith((b'100644 blob ',b'100755 blob ')):out[path.decode(errors='replace')]=meta.split()[2].decode()
        if len(_ls)>6:_ls.clear()
        _ls[k]=out
    return _ls[k]


_missing={}
def missing_in(r,sha):
    k=(str(r),sha)
    if k not in _missing:
        out=subprocess.run(['git','--git-dir',str(r),'rev-list','--objects','--no-walk','--missing=print',sha],capture_output=True,text=True).stdout
        if len(_missing)>8:_missing.clear()
        _missing[k]={l[1:].split()[0] for l in out.splitlines() if l.startswith('?')}
    return _missing[k]


def ensure_blobs(r,sha,oids):
    miss=missing_in(r,sha);want=sorted(set(oids)&miss)
    for i in range(0,len(want),2000):
        for attempt in range(3):
            p=subprocess.run(['git','--git-dir',str(r),'-c','fetch.negotiationAlgorithm=noop','fetch','-q','origin','--no-tags','--no-write-fetch-head',
                              '--recurse-submodules=no','--filter=blob:none','--stdin'],input='\n'.join(want[i:i+2000]).encode(),capture_output=True)
            if not p.returncode:break
            time.sleep(10*(attempt+1))
        else:raise RuntimeError('blob fetch failed: '+p.stderr.decode(errors='replace')[-300:])
    miss.difference_update(want)
    return len(want)


def read_blobs(r,sha,pairs):
    """pairs: {path: oid} of tree sha -> {path: bytes}"""
    if not pairs:return {}
    ensure_blobs(r,sha,pairs.values())
    paths=list(pairs)
    out=subprocess.check_output(['git','--git-dir',str(r),'cat-file','--batch'],input=('\n'.join(pairs[p] for p in paths)+'\n').encode())
    pos=0;res={}
    for p in paths:
        nl=out.index(b'\n',pos);head=out[pos:nl].split()
        size=int(head[2]);res[p]=out[nl+1:nl+1+size];pos=nl+1+size+1
    return res


# ----------------------------------------------------------------------------- scope maps

SCOPE_SEEN=set()


def scope_map(r,sha):
    """{path: dict(cls, rule, evidence, module, root, set)} for every Java file of the tree (cached)."""
    f=SCOPES/f'{SCOPE_VERSION}-{sha}.json.gz'
    SCOPE_SEEN.add(sha)
    if f.exists():return gzload(f)
    tree=ls_tree(r,sha)
    read_many=lambda ps:read_blobs(r,sha,{p:tree[p] for p in ps if p in tree})
    out,_=scope.classify_tree(list(tree),read_many)
    cand={p:tree[p] for p,v in out.items() if v['cls'] in ('production','uncertain')}
    bodies=read_blobs(r,sha,cand)
    for p,body in bodies.items():
        if scope.is_generated(body):out[p].update(cls='generated',rule='generated-code header',evidence='header')
    gzdump(f,out)
    return out


# ----------------------------------------------------------------------------- javac runs

def run(args,timeout=2400):
    compile_evidence()
    raw=subprocess.run([str(JAVA/'java'),CONFIG['resources']['java_heap'],'-cp',str(EVCLS),'Evidence4',*map(str,args)],capture_output=True,timeout=timeout)
    if raw.returncode:raise RuntimeError(raw.stderr.decode(errors='replace')[-2000:])
    out=defaultdict(list)
    for l in raw.stdout.splitlines():
        k,*v=[base64.b64decode(x).decode() for x in l.split(b'\t')]
        out[k].append(dict(zip(HEAD[k].split(),v)))
    return out


def write_files(root,contents):
    for p,body in contents.items():
        dest=root/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(body)


def parse_files(r,sha,paths,names=(),bodies='wanted'):
    """Parse-only run over the given files of a tree (types, declarations with metrics and triviality, sites)."""
    tree=ls_tree(r,sha);paths=[p for p in paths if p in tree]
    if not paths:return dict(T=[],M=[],S=[],R=[],D=[dict(files='0',parsed='0',syntax='0',errors='0')])
    contents=read_blobs(r,sha,{p:tree[p] for p in paths})
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        root=Path(tmp)/'src';root.mkdir();write_files(root,contents)
        (Path(tmp)/'files').write_text('\n'.join(paths));(Path(tmp)/'names').write_text('\n'.join(sorted(set(names))));(Path(tmp)/'owners').write_text('')
        (Path(tmp)/'empty').mkdir()
        out=run(['parse',root,Path(tmp)/'files',Path(tmp)/'names',Path(tmp)/'owners',Path(tmp)/'empty','',CONFIG.get('parse_release','26'),bodies])
    return dict(T=out['T'],M=out['M'],S=out['S'],R=out['R'],D=out['D'])


_deps={}
def dependencies(r,sha,paths):
    """resolve_tree, cached by the digest of the build files it reads (identical builds resolve identically)."""
    tree=ls_tree(r,sha)
    builds=sorted((p,o) for p,o in tree.items() if p.endswith(('.gradle','.gradle.kts','gradle.properties','libs.versions.toml')) or p=='pom.xml' or p.endswith('/pom.xml'))
    mods=sorted({p.split('/src/')[0] if '/src/' in p else '.' for p in paths})
    key=digest(builds,mods)[:24];f=DEPS/f'{key}.json'
    if f.exists():return tuple(json.loads(f.read_text()))
    read_blobs(r,sha,dict(builds[:400]))           # one batch fetch; resolve_tree then reads them locally
    res=deps4.resolve_tree(r,sha,paths,transitive=True)
    jdump(f,list(res))
    return res


def evidence(r,sha,owners):
    """Candidate-file census and module-scoped binding for wanted (name, owner) pairs; cached per tree."""
    names=sorted({n for n,_ in owners})
    f=TREES/f'{VERSION}-{sha}.json.gz'
    if f.exists():
        d=gzload(f)
        if set(map(tuple,d['owners']))>=set(map(tuple,owners)):return d
    t0=time.time()
    sm=scope_map(r,sha);tree=ls_tree(r,sha)
    src={p:tree[p] for p,v in sm.items() if v['cls'] in SOURCE_CLASSES and p in tree}
    contents=read_blobs(r,sha,src)
    pat=re.compile(rb'(?<![\w$])(?:'+b'|'.join(re.escape(n.encode()) for n in names)+rb')(?![\w$])')
    cands=sorted(p for p,b in contents.items() if sm[p]['cls'] in ('production','uncertain') and pat.search(b))
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        tmp=Path(tmp);root=tmp/'src';root.mkdir();write_files(root,contents)
        (tmp/'cands').write_text('\n'.join(cands));(tmp/'names').write_text('\n'.join(names))
        (tmp/'owners').write_text('\n'.join(f'{n}\t{o}' for n,o in sorted(map(tuple,owners))));(tmp/'empty').mkdir()
        out=run(['parse',root,tmp/'cands',tmp/'names',tmp/'owners',tmp/'empty','','26','wanted'])
        bindpaths=sorted({v['path'] for v in out['S']}|{v['path'] for v in out['M'] if v['name'] in names})
        release,jars,deprows=dependencies(r,sha,bindpaths)
        roots=sorted({sm[p]['root'] for p in src if sm[p].get('root') not in (None,)})
        modules=defaultdict(list)
        for p in bindpaths:modules[p.split('/src/')[0] if '/src/' in p else '.'].append(p)
        out['B']=[];out['O']=[];out['Z']=[];runs=[]
        for mod,subset in sorted(modules.items()):
            (tmp/'subset').write_text('\n'.join(sorted(subset)))
            own=[x for x in roots if mod=='.' or x==mod or x.startswith(mod+'/')]
            sp=os.pathsep.join(str(root/x) if x else str(root) for x in own+[x for x in roots if x not in own])
            status='ok';data=None
            for rel in dict.fromkeys((release,'26')):
                try:
                    data=run(['bind',root,tmp/'subset',tmp/'names',tmp/'owners',os.pathsep.join(jars) or str(tmp/'empty'),sp,rel,'wanted'])
                    if data['D'][0]['syntax']!='0' and rel!='26':status=f'release {rel} rejected syntax';data=None;continue
                    break
                except (RuntimeError,subprocess.TimeoutExpired) as e:
                    data=None;status=f'failed (release {rel}): '+str(e)[:300]
            if data:
                out['B']+=data['B'];out['O']+=data['O'];out['Z']+=data['Z']
                runs.append(dict(module=mod,release=rel,status='ok' if rel==release else 'ok after '+status,**data['D'][0]))
            else:runs.append(dict(module=mod,release=release,status=status,files=len(subset),parsed=0,syntax='',errors=''))
    scope_counts=Counter(v['cls'] for v in sm.values())
    d=dict(version=VERSION,sha=sha,owners=sorted(map(list,owners)),T=out['T'],M=[m for m in out['M'] if m['name'] in names],S=out['S'],R=out['R'],
           B=out['B'],O=out['O'],Z=out['Z'],D=out['D'],candidates=len(cands),source_files=len(src),scope=dict(scope_counts),
           build=dict(release=release,jars=len(jars),dependencies=deprows,source_roots=roots),runs=runs,seconds=round(time.time()-t0,1))
    gzdump(f,d)
    return d


_types={}
def types_for(r,sha,paths):
    """Type declarations (T rows) of specific files, for caller lineage; parse-only, cached in memory."""
    k=(str(r),sha);have=_types.setdefault(k,{})
    need=[p for p in set(paths) if p not in have]
    if need:
        d=parse_files(r,sha,need,(),'none')
        for p in need:have[p]=[]
        for t in d['T']:have.setdefault(t['path'],[]).append(t)
    if len(_types)>40:
        for kk in list(_types)[:20]:_types.pop(kk,None)
    return [t for p in paths for t in have.get(p,[])]
