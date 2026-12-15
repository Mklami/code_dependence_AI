"""Repository access and per-tree evidence for pilot 3.

Original five repositories: shared clones of the frozen pilot-1 mirrors (objects read through git alternates;
new objects such as PR heads are written to pilot 3 only). New repositories: blobless single-branch clones;
production Java blobs of each analysed tree are fetched in batches by object ID. No checkout, hook, build or
project script runs.
"""
from common3 import *
import base64
import gzip
import tempfile
import time
import deps3

VERSION='e3-3'   # evidence (bind) version
INV_VERSION='e3-2'  # parse-only inventory version
EVIDENCE=CACHE/'Evidence3.class'
REPOS=CACHE/'repos';REPOS.mkdir(exist_ok=True)
TREES=CACHE/'trees';TREES.mkdir(exist_ok=True)
ORIGINAL={'PBH-BTN/PeerBanHelper','DataDog/java-dogstatsd-client','apache/pulsar','mzmine/mzmine','BentoBoxWorld/BentoBox'}
HEAD={'T':'path line owner outer parent flags kind denotable supers','M':'path line endline owner name params arity varargs flags decisions nesting body',
      'S':'path offset line owner outer name arity','R':'path line owner name',
      'B':'path offset line name signature receiver declaring source decl_line clean_args diagnostic focal',
      'O':'path line owner name overridden closure clean annotated','D':'files parsed syntax errors'}

def compile_evidence():
    src=HERE/'Evidence3.java'
    if not EVIDENCE.exists() or EVIDENCE.stat().st_mtime<src.stat().st_mtime:
        subprocess.run([str(JAVA/'javac'),'-d',str(CACHE),str(src)],check=True)

def repo_path(name,branch):
    path=REPOS/(name.replace('/','__')+'.git')
    if path.exists():return path
    tmp=path.with_suffix('.cloning')
    if tmp.exists():subprocess.run(['rm','-rf',str(tmp)],check=True)
    if name in ORIGINAL:
        subprocess.run(['git','clone','-q','--bare','--shared',str(P1/'.cache'/(name.replace('/','__')+'.git')),str(tmp)],check=True)
        subprocess.run(['git','--git-dir',str(tmp),'remote','set-url','origin','https://github.com/'+name+'.git'],check=True)
    else:
        subprocess.run(['git','clone','-q','--bare','--filter=blob:none','--single-branch','--branch',branch,'https://github.com/'+name+'.git',str(tmp)],check=True)
    subprocess.run(['git','--git-dir',str(tmp),'config','core.hooksPath','/dev/null'],check=True)
    tmp.rename(path)
    return path

def partial(r):
    return subprocess.run(['git','--git-dir',str(r),'config','remote.origin.promisor'],capture_output=True,text=True).stdout.strip()=='true'

def prefetch(r,sha,paths=None):
    """Fetch missing production Java blobs of one tree in batches (partial clones only)."""
    if not partial(r):return 0
    inv=ex.inventory(r,sha)
    if paths is not None:inv={k:v for k,v in inv.items() if k in paths}
    missing=set(l[1:] for l in subprocess.run(['git','--git-dir',str(r),'rev-list','--objects','--no-walk','--missing=print',sha],capture_output=True,text=True).stdout.splitlines() if l.startswith('?'))
    want=sorted({v.decode() for v in inv.values()}&missing)
    for i in range(0,len(want),2000):
        subprocess.run(['git','--git-dir',str(r),'-c','fetch.negotiationAlgorithm=noop','fetch','-q','origin','--no-tags','--no-write-fetch-head',
                        '--recurse-submodules=no','--filter=blob:none','--stdin'],input='\n'.join(want[i:i+2000]).encode(),check=True)
    return len(want)

def run(args,timeout=1800):
    raw=subprocess.run([str(JAVA/'java'),'-Xmx6g','-cp',str(CACHE),'Evidence3',*map(str,args)],capture_output=True,timeout=timeout)
    if raw.returncode:raise RuntimeError(raw.stderr.decode(errors='replace')[-2000:])
    out=defaultdict(list)
    for l in raw.stdout.splitlines():
        k,*v=[base64.b64decode(x).decode() for x in l.split(b'\t')]
        out[k].append(dict(zip(HEAD[k].split(),v)))
    return out

def materialize(r,sha,root):
    prefetch(r,sha)
    return ex.materialize(r,ex.inventory(r,sha),root)

def inventory(r,sha):
    """Full parse-only method inventory with bodies (cached, gzip)."""
    f=TREES/f'inv-{INV_VERSION}-{sha}.json.gz'
    if f.exists():
        with gzip.open(f,'rt') as h:return json.load(h)
    compile_evidence()
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        root=Path(tmp);listing=materialize(r,sha,root)
        (root/'names').write_text('');(root/'owners').write_text('')
        out=run(['parse',root,listing,root/'names',root/'owners',root/'empty','','26','all'])
    res=dict(T=out['T'],M=out['M'],D=out['D'])
    with gzip.open(f.with_suffix('.tmp'),'wt',compresslevel=3) as h:json.dump(res,h)
    f.with_suffix('.tmp').replace(f)
    return res

def source_roots(T):
    roots=set()
    for t in T:
        if t['parent'] or not t['denotable']=='true':continue
        pkg=t['owner'].rsplit('.',1)[0] if '.' in t['owner'] else ''
        d=t['path'].rsplit('/',1)[0] if '/' in t['path'] else ''
        suffix=pkg.replace('.','/')
        if suffix and d.endswith(suffix):roots.add(d[:-len(suffix)].rstrip('/') or '.')
        elif not suffix:roots.add(d or '.')
    return sorted(roots)

def evidence(r,sha,owners,transitive=True,tag='e'):
    """Census + module-scoped binding for wanted (name, owner) pairs. Cached; recomputed if names grow."""
    names=sorted({n for n,_ in owners})
    f=TREES/f'{tag}-{VERSION}-{sha}.json'
    if f.exists():
        d=json.loads(f.read_text())
        if set(map(tuple,d['owners']))>=set(owners):return d
    compile_evidence()
    t0=time.time()
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        root=Path(tmp);listing=materialize(r,sha,root);files=listing.read_text().splitlines()
        (root/'names').write_text('\n'.join(names));(root/'owners').write_text('\n'.join(f'{n}\t{o}' for n,o in sorted(owners)))
        out=run(['parse',root,listing,root/'names',root/'owners',root/'empty','','26','wanted'])
        assert int(out['D'][0]['parsed'])==len(files),(sha,'parse count')
        paths={v['path'] for v in out['S']}|{v['path'] for v in out['M'] if v['name'] in names}
        release,jars,deprows=deps3.resolve_tree(r,sha,sorted(paths),transitive=transitive)
        roots=source_roots(out['T'])
        modules=defaultdict(list)
        for p in paths:modules[p.split('/src/')[0] if '/src/' in p else '.'].append(p)
        out['B']=[];out['O']=[];runs=[]
        for mod,subset in sorted(modules.items()):
            (root/'subset').write_text('\n'.join(sorted(subset)))
            own=[x for x in roots if mod=='.' or x==mod or x.startswith(mod+'/')]
            sp=os.pathsep.join(str(root/x) for x in own+[x for x in roots if x not in own])
            status='ok'
            # The parse-only pass (default language level) had no syntax errors; if the detected release
            # rejects the syntax, rebind at the newest level (only JDK API availability differs).
            for rel in dict.fromkeys((release,'26')):
                try:
                    data=run(['bind',root,root/'subset',root/'names',root/'owners',os.pathsep.join(jars) or str(root/'empty'),sp,rel,'wanted'])
                    if data['D'][0]['syntax']!='0' and rel!='26':status=f'release {rel} rejected syntax';continue
                    break
                except (RuntimeError,subprocess.TimeoutExpired) as e:
                    data=None;status=f'failed (release {rel}): '+str(e)[:300]
            if data:
                out['B']+=data['B'];out['O']+=data['O'];runs.append(dict(module=mod,release=rel,status='ok' if rel==release else 'ok after '+status,**data['D'][0]))
            else:runs.append(dict(module=mod,release=release,status=status,files=len(subset),parsed=0,syntax='',errors=''))
    d=dict(version=VERSION,sha=sha,owners=sorted(map(list,owners)),T=out['T'],M=[m for m in out['M'] if m['name'] in names],S=out['S'],R=out['R'],B=out['B'],O=out['O'],D=out['D'],
           build=dict(release=release,jars=len(jars),dependencies=deprows,source_roots=roots,transitive=transitive),runs=runs,seconds=round(time.time()-t0,1))
    jdump(f,d)
    return d
