from common import *
import base64
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
try:import tomllib
except ImportError:from pip._vendor import tomli as tomllib

CONTROL='resetHealth'
ANCHOR='4040356672'
HEADERS={'T':'path line owner outer parent flags kind','M':'path line owner name arity varargs flags','S':'path offset line owner outer name arity','B':'path offset line name signature receiver declaring source clean_args diagnostic focal','D':'files parsed syntax errors'}
VERSION=2  # 2: focal receiver-hierarchy relation, Groovy/convention dependency model, fetched direct jars
CONTROL_OWNER='world.bentobox.bentobox.util.Util'
CENTRAL='https://repo.maven.apache.org/maven2/'
M2=CACHE/'m2'
FX_CLASSIFIER='mac-aarch64'

def fetch(g,a,v):
    """Fetch one declared compile artifact from Maven Central and verify its published SHA-1.
    Jars are only read by javac as class files (-proc:none); nothing in them runs."""
    name=f'{a}-{v}-{FX_CLASSIFIER}.jar' if g=='org.openjfx' else f'{a}-{v}.jar'
    legacy=CACHE/name
    if g=='org.openjfx' and legacy.exists():return legacy,'fetched'
    dest=M2/g/a/v/name;miss=dest.with_suffix('.missing')
    if dest.exists():return dest,'fetched'
    if miss.exists() or os.environ.get('PILOT2_OFFLINE'):return None,miss.read_text() if miss.exists() else 'offline'
    dest.parent.mkdir(parents=True,exist_ok=True)
    uri=CENTRAL+g.replace('.','/')+f'/{a}/{v}/{name}'
    sha=subprocess.run(['curl','-fsSL','--retry','2',uri+'.sha1'],capture_output=True,text=True)
    if sha.returncode:
        miss.write_text('not on Maven Central');return None,'not on Maven Central'
    tmp=dest.with_suffix('.tmp')
    subprocess.run(['curl','-fsSL','--retry','2',uri,'-o',str(tmp)],check=True)
    if hashlib.sha1(tmp.read_bytes()).hexdigest()!=sha.stdout.split()[0].strip():
        tmp.unlink();miss.write_text('checksum mismatch');return None,'checksum mismatch'
    tmp.replace(dest)
    with (CACHE/'artifacts.log').open('a') as f:f.write(f'{g}:{a}:{v} {hashlib.sha256(dest.read_bytes()).hexdigest()}\n')
    return dest,'fetched'

def norm(x):return re.sub(r'[-_.]','.',x)

def invoke(mode,root,listing,names,cp,roots,release,owners=''):
    raw=subprocess.check_output([str(ex.JAVA/'java'),'-Xmx3g','-cp',str(CACHE),'Evidence',mode,str(root),str(listing),str(names),cp,roots,release,str(owners)],timeout=600)
    out=defaultdict(list)
    for l in raw.splitlines():
        k,*v=[base64.b64decode(x).decode() for x in l.split(b'\t')]
        out[k].append(dict(zip(HEADERS[k].split(),v)))
    return out

def model(r,sha,name,paths):
    tracked=set(git(r,'ls-tree','-r','--name-only',sha).splitlines())
    coords={};release='21';jars=[];deps=[]
    if 'gradle/libs.versions.toml' in tracked:
        cat=tomllib.loads(git(r,'show',sha+':gradle/libs.versions.toml'))
        vs=cat.get('versions',{});jdk=vs.get('jdk',release)
        release=str(jdk.get('strictly',release) if isinstance(jdk,dict) else jdk)
        # Limit to catalog entries referenced by non-test dependency lines in build scripts
        # and precompiled convention plugins (Kotlin and Groovy DSL).
        scripts=[x for x in tracked if x.endswith(('.gradle.kts','.gradle'))]
        lines=[l.strip() for x in scripts for l in git(r,'show',sha+':'+x).splitlines()]
        lines=[l for l in lines if not l.startswith(('//','*','/*')) and not re.match(r'(test\w*|androidTest\w*|annotationProcessor|kapt)\b',l)]
        body='\n'.join(lines)
        refs={norm(x) for x in re.findall(r'libs\.(?!bundles\.|plugins\.|versions\.)([\w.]+)',body)}|{norm(x) for x in re.findall(r'findLibrary\(\"([^\"]+)\"\)',body)}
        brefs={norm(x) for x in re.findall(r'libs\.bundles\.([\w.]+)',body)}|{norm(x) for x in re.findall(r'findBundle\(\"([^\"]+)\"\)',body)}
        bundles=cat.get('bundles',{})
        for k,v in cat.get('libraries',{}).items():
            if not (norm(k) in refs or any(norm(b) in brefs and k in items for b,items in bundles.items())):continue
            if isinstance(v,str):
                if v.count(':')==2:g,a,ver=v.split(':')
                else:continue
            else:
                ga=v.get('module','').split(':');g,a=ga if len(ga)==2 else (v.get('group'),v.get('name'))
                ver=v.get('version','')
                if isinstance(ver,dict):ver=vs.get(ver.get('ref',''),ver.get('strictly',''))
            if g and a and isinstance(ver,str):coords[g,a]=ver
        for g,a,v in re.findall(r'["\']([\w.-]+):([\w.-]+):([\w.+-]+)["\']',body):coords[g,a]=v
        for g,a,v in re.findall(r'group:\s*["\']([\w.-]+)["\']\s*,\s*name:\s*["\']([\w.-]+)["\']\s*,\s*version:\s*["\']([\w.+-]+)["\']',body):coords[g,a]=v
        for artifact in ('base','graphics','controls','fxml','swing','web'):
            v=vs.get('javafx')
            if isinstance(v,dict):v=v.get('strictly')
            if v:coords['org.openjfx','javafx-'+artifact]=v
    elif 'pom.xml' in tracked:
        pom=ET.fromstring(git(r,'show',sha+':pom.xml'));ns={'m':'http://maven.apache.org/POM/4.0.0'}
        props={el.tag.split('}')[-1]:el.text for el in pom.findall('m:properties/*',ns)}
        release=props.get('maven.compiler.target','17')
        relevant={p.split('src/')[0]+'pom.xml' for p in paths}
        managed={}
        for dep in pom.findall('m:dependencyManagement/m:dependencies/m:dependency',ns):
            key=tuple(dep.findtext('m:'+x,'',ns) for x in ('groupId','artifactId'));managed[key]=dep.findtext('m:version','',ns)
        for f in sorted(relevant & tracked):
            tree=ET.fromstring(git(r,'show',sha+':'+f))
            for dep in tree.findall('m:dependencies/m:dependency',ns):
                if dep.findtext('m:scope','',ns)=='test':continue
                key=tuple(dep.findtext('m:'+x,'',ns) for x in ('groupId','artifactId'))
                v=dep.findtext('m:version',managed.get(key,''),ns)
                coords[key]=re.sub(r'\$\{([^}]+)\}',lambda m:props.get(m[1],m[0]) or '',v)
    for (g,a),ver in sorted(coords.items()):
        found=[]
        if re.fullmatch(r'[\w.+-]+',ver):
            pattern=f'{a}-{ver}.jar'
            found=list((Path.home()/'.m2/repository'/g.replace('.','/')/a/ver).glob(pattern))
            found+=list((Path.home()/'.gradle/caches/modules-2/files-2.1'/g/a/ver).glob('*/'+pattern))
        status='cached' if found and g!='org.openjfx' else ''
        chosen=sorted(found)[0] if status else None
        if not chosen and re.fullmatch(r'[\w.+-]+',ver) and not g.startswith('$'):chosen,status=fetch(g,a,ver)
        if chosen:jars.append(str(chosen))
        deps.append(dict(group=g,artifact=a,version=ver,status=status if chosen else 'unavailable: '+(status or 'unresolved version'),sha256=hashlib.sha256(chosen.read_bytes()).hexdigest() if chosen else ''))
    return str(release),jars,deps

def main():
    subprocess.run([str(ex.JAVA/'javac'),'-d',str(CACHE),str(HERE/'Evidence.java')],check=True)
    methods={m['method_id']:m for m in read('methods')};prs={p['pr_id']:p for p in read('pull_requests')}
    groups=defaultdict(list)
    for s in read('snapshots'):groups[s['sha']].append(s)
    for sha,ss in groups.items():
        target=CACHE/('tree-'+sha+'.json')
        if target.exists() and json.loads(target.read_text()).get('version')==VERSION:continue
        p=prs[methods[ss[0]['method_id']]['pr_id']];r=repo(p)
        names={methods[s['method_id']]['name'] for s in ss}
        owners={(methods[s['method_id']]['name'],methods[s['method_id']]['owner']) for s in ss}
        if any(methods[s['method_id']]['pr_id']==ANCHOR for s in ss):names.add(CONTROL);owners.add((CONTROL,CONTROL_OWNER))
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            root=Path(tmp);listing=ex.materialize(r,ex.inventory(r,sha),root);files=listing.read_text().splitlines()
            wanted=root/'wanted';wanted.write_text('\n'.join(sorted(names)))
            owned=root/'owners';owned.write_text('\n'.join(n+'\t'+o for n,o in sorted(owners)))
            result=invoke('parse',root,listing,wanted,str(root/'empty'),'', '26')
            assert len(files)==int(ss[0]['files'])==int(result['D'][0]['parsed']) and result['D'][0]['syntax']=='0'
            paths={v['path'] for k in ['S','M'] for v in result[k]}
            release,jars,deps=model(r,sha,p['repo'],paths)
            modules=defaultdict(list)
            for f in paths:modules[f.split('/src/')[0] if '/src/' in f else '.'].append(f)
            roots=sorted({str(root/f.split('/java/')[0]/'java') for f in files if '/java/' in f})
            result['version']=VERSION;result['build']=dict(release=release,dependencies=deps,source_roots=[str(Path(x).relative_to(root)) for x in roots],modules=sorted(modules))
            result['B']=[];result['runs']=[]
            for mod,subset in sorted(modules.items()):
                listing=root/'subset';listing.write_text('\n'.join(sorted(subset)))
                own=[x for x in roots if mod=='.' or str(Path(x).relative_to(root)).startswith(mod+'/')]
                sources=own+[x for x in roots if x not in own]
                data=invoke('bind',root,listing,wanted,os.pathsep.join(jars) or str(root/'empty'),os.pathsep.join(sources),release,owned)
                result['B']+=data['B'];result['runs'].append(dict(module=mod,**data['D'][0]))
            target.with_suffix('.tmp').write_text(json.dumps(result));target.with_suffix('.tmp').replace(target)
            print(p['repo'],sha[:9],len(paths),release,len(jars),flush=True)

if __name__=='__main__':main()
