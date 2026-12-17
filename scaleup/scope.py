"""Production-scope classification of every Java file at a pinned revision (protocol v1, section 2).

Evidence, in order of precedence (each decision records rule and evidence):
 1. build metadata: module roots are directories holding pom.xml / build.gradle(.kts) / build.xml / BUILD(.bazel);
    configured roots come from Maven <sourceDirectory>/<testSourceDirectory>/build-helper add-(test-)source and
    Gradle sourceSets { <name> { java { srcDir(s) ... } } } (Groovy or Kotlin DSL, text only; nothing is executed);
 2. repository layout: <module>/src/<set>/<java|kotlin|groovy|scala>/...; resource sets are not compiled sources;
 3. source evidence: package declaration (root = path minus package directory), generated-code header,
    share of files importing test frameworks within an unconventional root.
Classes: production, uncertain, test, test_resource, fixture, example, benchmark, generated, vendored,
build_output, build_logic, resource, non_type. Only 'production' counts at either end of a call; 'uncertain'
callers enter upper bounds only; focal declarations in uncertain files are reported separately.
"""
import re
from collections import Counter, defaultdict
from su import CONFIG

S=CONFIG['scope']
BUILD_FILES={'pom.xml','build.gradle','build.gradle.kts','build.xml','BUILD','BUILD.bazel'}
TEST_SETS=set(S['test_source_sets'])
MODULE_TOKENS={tok:cat for cat,toks in S['excluded_module_tokens'].items() for tok in toks}
UNCERTAIN_TOKENS=set(S['uncertain_module_tokens'])
SEGMENTS={seg.lower():cat for cat,segs in S['excluded_segments'].items() for seg in segs}
GENERATED=re.compile(S['generated_header'].encode())
TEST_IMPORT=re.compile(r'^\s*import\s+(?:static\s+)?(?:'+'|'.join(re.escape(x) for x in S['test_imports'])+r')\b',re.M)
PACKAGE=re.compile(r'^\s*package\s+([\w.]+)\s*;',re.M)
LAYOUT=re.compile(r'^(?:(?P<mod>.*)/)?src/(?P<set>[^/]+)/(?P<lang>java|kotlin|groovy|scala|resources|res|assets|jmh|java\d+)/(?P<rest>.+)$')


def tokens(segment):
    """camelCase / separator tokens of a directory name, lower-cased, plus the joined name."""
    parts=re.findall(r'[A-Z]+(?=[A-Z][a-z]|\d|\b|_|-|\.)|[A-Z]?[a-z]+|[A-Z]+|\d+',segment)
    out={p.lower() for p in parts}
    out.add(re.sub(r'[^a-z0-9]','',segment.lower()))
    return out


def set_class(name):
    n=re.sub(r'[^a-z0-9]','',name.lower())
    if n in TEST_SETS or any(t in TEST_SETS for t in tokens(name)) or n.endswith('test') or n.endswith('tests'):return 'test'
    return 'main' if n=='main' else 'custom'


# ----------------------------------------------------------------------------- configured roots

def _blocks(text,start):
    """Return the substring inside the braces that open at or after start."""
    i=text.find('{',start)
    if i<0:return '',start
    depth=0
    for j in range(i,len(text)):
        c=text[j]
        if c=='{':depth+=1
        elif c=='}':
            depth-=1
            if not depth:return text[i+1:j],j+1
    return text[i+1:],len(text)


QUOTED=re.compile(r'''["']([^"'$]+)["']''')


def gradle_roots(text):
    """{relative_root: set_name} from sourceSets blocks; best effort, text only."""
    text=re.sub(r'//[^\n]*|/\*.*?\*/','',text,flags=re.S)
    roots={}
    for m in re.finditer(r'\bsourceSets\b',text):
        body,_=_blocks(text,m.end())
        if not body:continue
        for sm in re.finditer(r'(?:^|[\s;{])(?:named\(\s*["\'](\w+)["\']\s*\)|getByName\(\s*["\'](\w+)["\']\s*\)|create\(\s*["\'](\w+)["\']\s*\)|register\(\s*["\'](\w+)["\']\s*\)|(\w+))\s*\{',body):
            name=next(g for g in sm.groups() if g)
            if name in ('java','kotlin','resources','groovy','scala','compileClasspath','runtimeClasspath'):continue
            inner,_=_blocks(body,sm.end()-1)
            for jm in re.finditer(r'\b(java|kotlin|groovy)\b\s*\{([^{}]*)\}|\b(java|kotlin|groovy)\.(?:srcDirs?|setSrcDirs)\s*[=(]?\s*([^\n]*)',inner):
                seg=jm.group(2) if jm.group(2) is not None else jm.group(4)
                if not re.search(r'srcDirs?|setSrcDirs|\.srcDir',seg) and jm.group(2) is not None:continue
                for q in QUOTED.findall(seg):roots[q.strip('/').removeprefix('./')]=name
        for dm in re.finditer(r'sourceSets\.(\w+)\.java\.(?:srcDirs?|setSrcDirs)\s*[=(]?\s*([^\n]*)',text):
            for q in QUOTED.findall(dm.group(2)):roots[q.strip('/').removeprefix('./')]=dm.group(1)
    return roots


def maven_roots(text):
    roots={}
    for tag,name in (('sourceDirectory','main'),('testSourceDirectory','test')):
        for v in re.findall(rf'<{tag}>\s*([^<$]+?)\s*</{tag}>',text):roots[v.strip('/').removeprefix('./')]=name
    for ex in re.findall(r'<execution>(.*?)</execution>',text,re.S):
        goal=re.search(r'<goal>\s*(add-test-source|add-source)\s*</goal>',ex)
        if goal:
            for v in re.findall(r'<source>\s*([^<$]+?)\s*</source>',ex):roots[v.strip('/').removeprefix('./')]='test' if goal[1]=='add-test-source' else 'main'
    return roots


# ----------------------------------------------------------------------------- per-tree classification

def classify_tree(paths,read_many):
    """paths: every blob path in the tree. read_many(list of paths) -> {path: bytes} (used for build files and
    for java files whose source root needs source evidence). Returns {java_path: dict(cls, rule, evidence, module, root, set)} and
    a summary Counter."""
    modules=sorted({p.rsplit('/',1)[0] if '/' in p else '' for p in paths if p.rsplit('/',1)[-1] in BUILD_FILES},key=len,reverse=True)
    configured={}
    builds=[p for p in paths if p.rsplit('/',1)[-1] in ('pom.xml','build.gradle','build.gradle.kts')]
    btext=read_many(builds) if builds else {}
    for p in builds:
        base=p.rsplit('/',1)[-1]
        mod=p.rsplit('/',1)[0] if '/' in p else ''
        if p not in btext:continue
        text=btext[p].decode(errors='replace')
        roots=maven_roots(text) if base=='pom.xml' else gradle_roots(text)
        for rel,name in roots.items():
            if rel.startswith('/') or '..' in rel:continue
            configured[(mod+'/'+rel).strip('/') if mod else rel]=(name,base)
    croots=sorted(configured,key=len,reverse=True)
    out={};pending=[]
    for p in paths:
        if not p.endswith('.java'):continue
        out[p]=_classify(p,modules,configured,croots)
        if out[p] is None:pending.append(p)
    # source evidence for files without layout or configured roots: package-derived root
    groups=defaultdict(list)
    ptext=read_many(pending) if pending else {}
    for p in pending:
        text=ptext.get(p,b'')
        m=PACKAGE.search(text.decode(errors='replace')) if text else None
        pkgdir=m[1].replace('.','/') if m else ''
        d=p.rsplit('/',1)[0] if '/' in p else ''
        if pkgdir and (d==pkgdir or d.endswith('/'+pkgdir)):root=d[:-len(pkgdir)].rstrip('/');rule='package-derived root'
        elif not pkgdir:root=d;rule='default package; root = directory'
        else:root=None;rule='package does not match directory'
        groups[root].append((p,text,rule))
    for root,items in groups.items():
        share=sum(bool(TEST_IMPORT.search(t.decode(errors='replace'))) for _,t,_ in items)/len(items)
        for p,text,rule in items:
            mod=next((m for m in modules if m=='' or p.startswith(m+'/')),'')
            d=p.rsplit('/',1)[0] if '/' in p else ''
            upper=[x for x in ((d if root is None else root).split('/')) if x]
            res=_by_parts(p,mod,root,'',upper,rule)
            if res['cls']=='production':
                if root is None:res.update(cls='uncertain',rule=rule)
                elif share>=S['test_import_share_uncertain'] and len(items)>=1:
                    res.update(cls='uncertain',rule='unconventional root; test-framework imports in '+f'{share:.0%} of its files')
            out[p]=res
    summary=Counter((v['cls'],v['rule'].split(':')[0]) for v in out.values())
    return out,summary


def _classify(p,modules,configured,croots):
    mod=next((m for m in modules if m=='' or p.startswith(m+'/')),'')
    for root in croots:
        if p.startswith(root+'/'):
            name,src=configured[root]
            return _by_parts(p,mod,root,name,root.split('/'),f'configured root ({src}: {name})')
    m=LAYOUT.match(p)
    if m:
        root=((m['mod']+'/') if m['mod'] else '')+'src/'+m['set']+'/'+m['lang']
        res=_by_parts(p,mod,root,m['set'],root.split('/')[:-2],'standard layout src/'+m['set']+'/'+m['lang'])
        if m['lang'] in S['resource_set_dirs'] and res['cls'] in ('production','uncertain'):
            res.update(cls='resource',rule='Java file in a resource directory (not compiled)')
        elif m['lang'] in S['resource_set_dirs'] and res['cls']=='test':res.update(cls='test_resource')
        return res
    return None


def _by_parts(p,mod,root,setname,upper,rule):
    base=p.rsplit('/',1)[-1]
    res=dict(cls='production',rule=rule,evidence='',module=mod,root=root or '',set=setname)
    if base in ('module-info.java','package-info.java'):return dict(res,cls='non_type',rule='module/package descriptor')
    upper=[x for x in upper if x]
    for seg in upper:
        cat=SEGMENTS.get(seg.lower()) or SEGMENTS.get(seg)
        if cat:return dict(res,cls=cat,rule='directory segment above source root',evidence=seg)
    for seg in upper:
        toks=tokens(seg)
        hit=sorted(t for t in toks if t in MODULE_TOKENS)
        if hit:return dict(res,cls=MODULE_TOKENS[hit[0]],rule='module/directory name token',evidence=f'{seg}:{hit[0]}')
    if setname:
        sc=set_class(setname)
        if sc=='test':return dict(res,cls='test',rule=rule+'; test source set',evidence=setname)
    below=(p.split('/')[:-1] if root=='' else p[len(root)+1:].split('/')[:-1] if root and p.startswith(root+'/') else [])
    for seg in below:
        cat=SEGMENTS.get(seg.lower())
        if cat in ('generated','vendored'):return dict(res,cls=cat,rule='package segment',evidence=seg)
        if cat in ('test','fixture','example','benchmark'):return dict(res,cls='uncertain',rule='package segment in production root',evidence=seg)
    for seg in upper:
        toks=tokens(seg)
        if toks&UNCERTAIN_TOKENS:return dict(res,cls='uncertain',rule='ambiguous module/directory name token',evidence=f'{seg}:{sorted(toks&UNCERTAIN_TOKENS)[0]}')
    if re.search(r'(Test|Tests|IT|TestCase)\.java$',base):return dict(res,cls='uncertain',rule='test-like file name outside a test source set',evidence=base)
    return res


def is_generated(body):
    return bool(GENERATED.search(body[:2500]))
