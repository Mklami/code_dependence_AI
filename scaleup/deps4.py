"""Compile-classpath resolver (copied unchanged from pilot 3 deps3.py except cache paths). Reads build files as text and published POMs as XML.
No build tool, plugin, script, annotation processor or test runs. Jars are only read by javac as class files.

Rules (recorded per coordinate in `rule`):
  literal           version written in the dependency declaration
  catalog           Gradle version catalog (libs.versions.toml), incl. bundles and convention-plugin lookups
  gradle-variable   $var / ${var} resolved from Kotlin/Groovy `val`/`def`/extra/ext assignments or gradle.properties
  pom-property      ${prop} resolved from in-repository POM properties (incl. in-repo parent chain)
  pom-managed       version from dependencyManagement of the in-repository POM chain or its remote parents
  bom               version from an imported BOM (Maven <scope>import</scope> or Gradle platform())
  transitive        compile-scope dependency of a resolved artifact, read from its published POM (nearest wins)
"""
from su import *
import xml.etree.ElementTree as ET
try:import tomllib
except ImportError:from pip._vendor import tomli as tomllib

M2=CACHE/'m2';M2.mkdir(exist_ok=True)
P2M2=CACHE/'_no_prior_m2'
CENTRAL='https://repo.maven.apache.org/maven2/'
GOOGLE='https://maven.google.com/'
FX='mac-aarch64'
NS={'m':'http://maven.apache.org/POM/4.0.0'}
MAX_ARTIFACTS=400
MAX_DEPTH=4

def curl(url,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_name(dest.name+f'.{os.getpid()}.part')
    r=subprocess.run(['curl','-fsSL','--max-time','120','--retry','1',url,'-o',str(tmp)],capture_output=True)
    if r.returncode:tmp.unlink(missing_ok=True);return False
    tmp.replace(dest);return True

def text(el,tag):
    x=el.find('m:'+tag,NS) if el is not None else None
    return (x.text or '').strip() if x is not None and x.text else ''

def strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag,str) and el.tag.startswith('{'):el.tag='{'+NS['m']+'}'+el.tag.split('}',1)[1]
    return root

def parse_xml(raw):
    raw=re.sub(rb'<\?xml[^>]*\?>',b'',raw,count=1)
    root=ET.fromstring(raw)
    if not root.tag.startswith('{'):
        for el in root.iter():
            if isinstance(el.tag,str) and not el.tag.startswith('{'):el.tag='{'+NS['m']+'}'+el.tag
    return strip_ns(root)

def interp(v,props,depth=0):
    if not v or '${' not in v or depth>10:return v
    return interp(re.sub(r'\$\{([^}]+)\}',lambda m:props.get(m[1],m[0]),v),props,depth+1)

class Pom:
    def __init__(self,root,source):
        self.root=root;self.source=source
        self.parent=tuple(text(root.find('m:parent',NS),k) for k in ('groupId','artifactId','version')) if root.find('m:parent',NS) is not None else None
        self.relpath=text(root.find('m:parent',NS),'relativePath') if self.parent else ''
        self.g=text(root,'groupId') or (self.parent[0] if self.parent else '')
        self.a=text(root,'artifactId');self.v=text(root,'version') or (self.parent[2] if self.parent else '')
        self.props={el.tag.split('}')[-1]:(el.text or '').strip() for el in root.findall('m:properties/*',NS)}
        self.packaging=text(root,'packaging') or 'jar'
    def deps(self,path):
        out=[]
        for d in self.root.findall(path,NS):
            out.append(dict(g=text(d,'groupId'),a=text(d,'artifactId'),v=text(d,'version'),scope=text(d,'scope'),optional=text(d,'optional')=='true',type=text(d,'type'),classifier=text(d,'classifier')))
        return out

class Resolver:
    def __init__(self,repos):
        self.repos=list(dict.fromkeys([CENTRAL]+[r.rstrip('/')+'/' for r in repos]))
        self.poms={};self.stats=Counter()
    def _find(self,g,a,v,ext,classifier=''):
        """Locate g:a:v artifact file in the pilot-2 cache, the pilot-3 cache, or a declared repository."""
        base=v
        name=f'{a}-{v}'+(f'-{classifier}' if classifier else '')+'.'+ext
        for cache in (P2M2,M2):
            f=cache/g/a/v/name
            if f.exists():return f,'cache'
        if g=='org.openjfx' and ext=='jar':
            old=P2/'.cache'/name
            if old.exists():return old,'cache'
        miss=M2/g/a/v/(name+'.missing')
        if miss.exists() or os.environ.get('SCALEUP_OFFLINE'):return None,'missing'
        for repo in self.repos:
            url=repo+g.replace('.','/')+f'/{a}/{v}/'
            fname=name
            if v.endswith('-SNAPSHOT'):
                meta=M2/g/a/v/(f'maven-metadata-{digest(repo)[:8]}.xml')
                if not meta.exists() and not curl(url+'maven-metadata.xml',meta):continue
                try:
                    root=parse_xml(meta.read_bytes())
                    vals=[text(sv,'value') for sv in root.findall('.//m:snapshotVersion',NS) if text(sv,'extension')==ext and text(sv,'classifier')==classifier]
                    if not vals:
                        ts=text(root.find('.//m:snapshot',NS),'timestamp');bn=text(root.find('.//m:snapshot',NS),'buildNumber')
                        vals=[v.replace('SNAPSHOT',f'{ts}-{bn}')] if ts else []
                except ET.ParseError:vals=[]
                if not vals:continue
                fname=f'{a}-{vals[0]}'+(f'-{classifier}' if classifier else '')+'.'+ext
            dest=M2/g/a/v/name
            sha=M2/g/a/v/(name+'.sha1')
            if not curl(url+fname+'.sha1',sha):
                continue
            if not curl(url+fname,dest):continue
            want=sha.read_text().split()[0].strip().lower() if sha.read_text().strip() else ''
            if want and hashlib.sha1(dest.read_bytes()).hexdigest()!=want:
                dest.unlink();self.stats['checksum mismatch']+=1;continue
            log('artifacts',f'{g}:{a}:{v}:{ext}{":"+classifier if classifier else ""} {repo} {hashlib.sha256(dest.read_bytes()).hexdigest()}')
            return dest,'fetched'
        miss.parent.mkdir(parents=True,exist_ok=True);miss.write_text('not found in '+' '.join(self.repos))
        return None,'missing'
    def jar(self,g,a,v,classifier=''):
        if g=='org.openjfx' and not classifier:classifier=FX
        return self._find(g,a,v,'jar',classifier)
    def pom(self,g,a,v):
        k=(g,a,v)
        if k not in self.poms:
            f,_=self._find(g,a,v,'pom')
            try:self.poms[k]=Pom(parse_xml(f.read_bytes()),'remote') if f else None
            except ET.ParseError:self.poms[k]=None
        return self.poms[k]
    def effective(self,pom,chain_props=None,seen=None):
        """Properties and dependencyManagement of a remote POM including its remote parent chain and imported BOMs."""
        seen=seen or set()
        props={};managed={}
        if pom.parent and pom.parent not in seen:
            seen.add(pom.parent)
            par=self.pom(*pom.parent)
            if par:
                pp,pm=self.effective(par,seen=seen);props.update(pp);managed.update(pm)
        props.update(pom.props);props.update({'project.groupId':pom.g,'project.artifactId':pom.a,'project.version':pom.v,'pom.version':pom.v,'version':pom.v})
        if chain_props:props.update(chain_props)
        for d in pom.deps('m:dependencyManagement/m:dependencies/m:dependency'):
            g,a,v=(interp(d[x],props) for x in ('g','a','v'))
            if d['scope']=='import' and d['type']=='pom':
                key=(g,a,v)
                if key not in seen and '${' not in v:
                    seen.add(key);bom=self.pom(g,a,v)
                    if bom:
                        _,bm=self.effective(bom,seen=seen)
                        for kk,vv in bm.items():managed.setdefault(kk,(vv[0],'bom'))
            elif v and '${' not in v:managed[g,a]=(v,'pom-managed')
        return props,managed
    def closure(self,direct,root_managed):
        """BFS over compile-scope POM dependencies, nearest wins, root dependencyManagement overrides."""
        chosen={};queue=[(g,a,v,rule,0) for (g,a,v,rule) in direct]
        while queue and len(chosen)<MAX_ARTIFACTS:
            g,a,v,rule,depth=queue.pop(0)
            if (g,a) in chosen or not v or '${' in v or '$' in v:continue
            if (g,a) in root_managed and rule=='transitive':v=root_managed[g,a][0]
            chosen[g,a]=(v,rule,depth)
            if depth>=MAX_DEPTH:continue
            pom=self.pom(g,a,v)
            if not pom:continue
            props,managed=self.effective(pom)
            for d in pom.deps('m:dependencies/m:dependency'):
                if d['optional'] or d['scope'] not in ('','compile') or d['type'] not in ('','jar') or d['classifier']:continue
                dg,da=interp(d['g'],props),interp(d['a'],props)
                dv=interp(d['v'],props) or managed.get((dg,da),('',''))[0]
                if (dg,da) in root_managed:dv=root_managed[dg,da][0]
                queue.append((dg,da,dv,'transitive',depth+1))
        return chosen

# ---------------------------------------------------------------------------- build files

def release_of(files):
    pats=[r'JavaLanguageVersion\.of\(\s*(\d+)',r'languageVersion\s*=\s*JavaLanguageVersion\.of\((\d+)',r'JavaVersion\.VERSION_(?:1_)?(\d+)',
          r'(?:source|target)Compatibility\s*=\s*["\']?(?:1\.)?(\d+)',r'<maven\.compiler\.(?:release|source|target)>(?:1\.)?(\d+)<',r'<release>(\d+)</release>',
          r'<java\.version>(?:1\.)?(\d+)<',r'jvmTarget\s*=\s*["\']?(?:1\.)?(\d+)',r'jdk\s*=\s*["\'](\d+)',r'<source>(?:1\.)?(\d+)</source>']
    found=[int(m) for body in files.values() for p in pats for m in re.findall(p,body)]
    for name,body in files.items():
        if name.endswith('libs.versions.toml'):
            found+=[int(m) for m in re.findall(r'^\s*(?:jdk|java|jvm|javaVersion|java-version)\s*=\s*(?:\{\s*(?:strictly|require|prefer)\s*=\s*)?["\'](\d+)',body,re.M)]
    found=[x for x in found if 8<=x<=26]
    return str(max(found)) if found else '21'

def gradle_vars(files):
    var={}
    for name,body in files.items():
        if name.endswith('gradle.properties'):
            for k,v in re.findall(r'^\s*([\w.\-]+)\s*[=:]\s*(\S+)\s*$',body,re.M):var.setdefault(k,v)
    for name,body in files.items():
        if not name.endswith(('.gradle','.gradle.kts')):continue
        for k,v in re.findall(r'(?:val|var|def)\s+(\w+)\s*(?::\s*String)?\s*=\s*["\']([\w.+\-]+)["\']',body):var.setdefault(k,v)
        for k,v in re.findall(r'(?:val\s+)?(\w+)\s+by\s+extra\(\s*["\']([\w.+\-]+)["\']\s*\)',body):var.setdefault(k,v)
        for k,v in re.findall(r'extra\[\s*["\'](\w+)["\']\s*\]\s*=\s*["\']([\w.+\-]+)["\']',body):var.setdefault(k,v)
        for k,v in re.findall(r'(?:ext\.|set\(\s*["\'])(\w+)["\']?\s*[=,]\s*["\']([\w.+\-]+)["\']',body):var.setdefault(k,v)
        for block in re.findall(r'ext\s*\{([^{}]*)\}',body):
            for k,v in re.findall(r'(\w+)\s*=\s*["\']([\w.+\-]+)["\']',block):var.setdefault(k,v)
    return var

def gradle_coords(files,var):
    """Direct non-test coordinates from Gradle scripts and the version catalog."""
    coords={};boms=[]
    cat={}
    for name,body in files.items():
        if name.endswith('libs.versions.toml'):
            try:cat=tomllib.loads(body)
            except Exception:cat={}
    vs=cat.get('versions',{})
    def catver(v):
        if isinstance(v,dict):
            if 'ref' in v:r=vs.get(v['ref'],'');return r.get('strictly',r.get('require','')) if isinstance(r,dict) else r
            return v.get('strictly',v.get('require',''))
        return v
    lines=[]
    for name,body in files.items():
        if name.endswith(('.gradle','.gradle.kts')):
            for l in body.splitlines():
                l=l.strip()
                if l.startswith(('//','*','/*')) or re.match(r'(test\w*|androidTest\w*|annotationProcessor|kapt|ksp|detekt\w*|lint\w*)\b',l):continue
                lines.append(l)
    body='\n'.join(lines)
    norm=lambda x:re.sub(r'[-_.]','.',x)
    refs={norm(x) for x in re.findall(r'libs\.(?!bundles\.|plugins\.|versions\.)([\w.]+)',body)}|{norm(x) for x in re.findall(r'findLibrary\(\s*"([^"]+)"',body)}
    brefs={norm(x) for x in re.findall(r'libs\.bundles\.([\w.]+)',body)}|{norm(x) for x in re.findall(r'findBundle\(\s*"([^"]+)"',body)}
    bundles=cat.get('bundles',{})
    for k,v in cat.get('libraries',{}).items():
        if not (norm(k) in refs or any(norm(b) in brefs and k in items for b,items in bundles.items())):continue
        if isinstance(v,str):
            parts=v.split(':')
            if len(parts)==3:coords[parts[0],parts[1]]=(parts[2],'catalog')
            continue
        ga=v.get('module','').split(':');g,a=ga if len(ga)==2 else (v.get('group'),v.get('name'))
        ver=catver(v.get('version',''))
        if g and a:coords[g,a]=(ver if isinstance(ver,str) else '','catalog')
        platform_ref=re.search(r'platform\(\s*libs\.'+re.escape(k.replace('-','.'))+r'\b',body)
        if platform_ref and isinstance(ver,str):boms.append((g,a,ver))
    def sub(v):
        rule='literal'
        def rep(m):
            nonlocal rule;rule='gradle-variable';return var.get(m[1] or m[2],m[0])
        out=re.sub(r'\$\{(?:project\.property\(\s*"|property\(\s*"|findProperty\(\s*")?(\w+)"?\)?\}|\$(\w+)',rep,v)
        out=re.sub(r'\$\{rootProject\.extra\["(\w+)"\]\}',lambda m:var.get(m[1],m[0]),out)
        return out,rule
    for g,a,v in re.findall(r'["\']([\w.\-]+):([\w.\-]+):([^"\':@]+)(?::[\w\-]+)?(?:@\w+)?["\']',body):
        vv,rule=sub(v)
        if re.search(r'platform\(\s*["\']'+re.escape(f'{g}:{a}:'),body):boms.append((g,a,vv));continue
        coords.setdefault((g,a),(vv,rule))
    for g,a in re.findall(r'["\']([\w.\-]+):([\w.\-]+)["\']\s*\)',body):
        if '.' in g and (g,a) not in coords:coords[g,a]=('','literal')
    for g,a,v in re.findall(r'group:\s*["\']([\w.\-]+)["\']\s*,\s*name:\s*["\']([\w.\-]+)["\']\s*,\s*version:\s*["\']([^"\']+)["\']',body):
        vv,rule=sub(v);coords.setdefault((g,a),(vv,rule))
    for artifact in ('base','graphics','controls','fxml','swing','web'):
        v=vs.get('javafx')
        if isinstance(v,dict):v=v.get('strictly')
        if v:coords.setdefault(('org.openjfx','javafx-'+artifact),(v,'catalog'))
    m=re.search(r'javafx\s*\{[^}]*version\s*=\s*["\']([\w.]+)["\'][^}]*modules\s*=?\s*(?:listOf\()?([^)\n}]*)',body,re.S)
    if m:
        for mod in re.findall(r'javafx\.(\w+)',m[2]):coords.setdefault(('org.openjfx','javafx-'+mod),(m[1],'literal'))
    repos=re.findall(r'maven\s*\(\s*["\']([^"\']+)["\']',body)+re.findall(r'maven\s*\{[^}]*?url\s*(?:=\s*uri\()?\s*\(?\s*["\']([^"\']+)["\']',body,re.S)
    if 'google()' in body:repos.append(GOOGLE)
    return coords,boms,[r for r in repos if r.startswith('https://')]

def maven_project(r,sha,tracked,paths):
    """In-repository POM chain for the modules holding the given source paths."""
    cache={}
    def load(f):
        if f not in cache:
            try:cache[f]=Pom(parse_xml(subprocess.check_output(['git','--git-dir',str(r),'show',f'{sha}:{f}'])),f)
            except Exception:cache[f]=None
        return cache[f]
    poms=[f for f in tracked if f=='pom.xml' or f.endswith('/pom.xml')]
    modules={}
    for f in poms:
        p=load(f)
        if p:modules[p.a]=f
    relevant=set()
    for path in paths:
        d=path.split('/src/')[0] if '/src/' in path else ''
        while True:
            f=(d+'/pom.xml') if d else 'pom.xml'
            if f in tracked:relevant.add(f);break
            if not d:break
            d=d.rsplit('/',1)[0] if '/' in d else ''
    return load,relevant,set(modules)

def resolve_tree(r,sha,paths,transitive=True):
    """Return (release, jars, rows) for a tree. rows: one per coordinate with rule and status."""
    tracked=git(r,'ls-tree','-r','--name-only',sha).splitlines()
    buildnames=[f for f in tracked if f.endswith(('.gradle','.gradle.kts','gradle.properties','libs.versions.toml')) or f=='pom.xml' or f.endswith('/pom.xml')]
    buildnames=[f for f in buildnames if not any(x in f.split('/') for x in ('test','tests','examples','example','samples'))][:400]
    files={}
    for f in buildnames:
        try:files[f]=subprocess.check_output(['git','--git-dir',str(r),'show',f'{sha}:{f}']).decode(errors='replace')
        except subprocess.CalledProcessError:pass
    release=release_of(files)
    direct=[];managed={};repos=[];inrepo=set();rows=[]
    if any(f.endswith(('.gradle','.gradle.kts')) for f in files):
        var=gradle_vars(files);coords,boms,repos=gradle_coords(files,var)
        res=Resolver(repos)
        for g,a,v in boms:
            if '$' in v or not v:continue
            bom=res.pom(g,a,v)
            if bom:
                _,bm=res.effective(bom)
                for k,vv in bm.items():managed.setdefault(k,(vv[0],'bom'))
        for (g,a),(v,rule) in coords.items():
            if not v and (g,a) in managed:v,rule=managed[g,a]
            direct.append((g,a,v,rule))
    elif 'pom.xml' in files:
        load,relevant,inrepo=maven_project(r,sha,set(tracked),paths)
        repos=[u for body in files.values() for u in re.findall(r'<repository>.*?<url>\s*(https://[^<\s]+)\s*</url>',body,re.S)]
        res=Resolver(repos)
        seen=set()
        for f in sorted(relevant):
            chain=[];cur=f;guard=0
            while cur and guard<10:
                p=load(cur)
                if not p:break
                chain.append(p);guard+=1
                if not p.parent:break
                rel=p.relpath or '../pom.xml'
                nxt=os.path.normpath(os.path.join(os.path.dirname(cur),rel if rel.endswith('.xml') else rel+'/pom.xml'))
                if nxt.startswith('..') or nxt not in files:
                    remote=res.pom(*p.parent) if all(p.parent) else None
                    chain.append(('remote',remote));break
                cur=nxt
            props={};mng={}
            for p in reversed(chain):
                if isinstance(p,tuple):
                    if p[1]:
                        pp,pm=res.effective(p[1]);props.update(pp);mng.update(pm)
                    continue
                props.update(p.props);props.update({'project.groupId':p.g,'project.version':p.v,'project.artifactId':p.a,'pom.version':p.v,'version':p.v,'revision':props.get('revision',p.v)})
                for d in p.deps('m:dependencyManagement/m:dependencies/m:dependency'):
                    g,a,v=(interp(d[x],props) for x in ('g','a','v'))
                    if d['scope']=='import' and d['type']=='pom':
                        bom=res.pom(g,a,v) if '${' not in v else None
                        if bom:
                            _,bm=res.effective(bom)
                            for k,vv in bm.items():mng.setdefault(k,(vv[0],'bom'))
                    elif v and '${' not in v:mng[g,a]=(v,'pom-managed')
            managed.update(mng)
            mine=chain[0] if chain and not isinstance(chain[0],tuple) else None
            if not mine:continue
            for d in mine.deps('m:dependencies/m:dependency'):
                if d['scope'] in ('test','system') or d['type'] not in ('','jar'):continue
                g,a=interp(d['g'],props),interp(d['a'],props)
                if a in inrepo:continue
                raw=d['v'];v=interp(raw,props)
                rule='literal' if raw and '${' not in raw else 'pom-property' if raw else ''
                if not v and (g,a) in mng:v,rule=mng[g,a]
                if (g,a) not in seen:seen.add((g,a));direct.append((g,a,v,rule))
    else:
        return release,[],[]
    res=res if 'res' in locals() else Resolver([])
    if transitive:chosen=res.closure(direct,managed)
    else:chosen={(g,a):(v,rule,0) for g,a,v,rule in direct}
    jars=[]
    for (g,a),(v,rule,depth) in sorted(chosen.items()):
        if not v or '$' in v or not re.fullmatch(r'[\w.+\-]+',v):
            rows.append(dict(group=g,artifact=a,version=v,rule=rule or 'unresolved version',depth=depth,status='unavailable: unresolved version',sha256=''));continue
        f,how=res.jar(g,a,v)
        if f:jars.append(str(f))
        rows.append(dict(group=g,artifact=a,version=v,rule=rule,depth=depth,status=how if f else 'unavailable: not found in declared repositories',sha256=hashlib.sha256(f.read_bytes()).hexdigest() if f else ''))
    for (g,a,v,rule) in direct:
        if (g,a) not in chosen:rows.append(dict(group=g,artifact=a,version=v,rule=rule or 'unresolved version',depth=0,status='unavailable: unresolved version',sha256=''))
    return release,jars,rows
