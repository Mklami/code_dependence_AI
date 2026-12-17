"""Regression tests for the scale-up pipeline (protocol v1). Run: python test_scaleup.py"""
import itertools
import tempfile
import unittest
from su import *
import scope, trees4, intro4, measure4 as M4
import run_repo as RR


def gitrepo(tmp,commits):
    """Create a git repository with successive commits {path: text}; returns (git_dir, [sha...])."""
    work=Path(tmp)/'w';work.mkdir()
    env=dict(os.environ,GIT_AUTHOR_NAME='t',GIT_AUTHOR_EMAIL='t@example.invalid',GIT_COMMITTER_NAME='t',GIT_COMMITTER_EMAIL='t@example.invalid')
    subprocess.run(['git','init','-q',str(work)],check=True)
    shas=[]
    for i,files in enumerate(commits):
        for p,text in files.items():
            f=work/p
            if text is None:f.unlink();continue
            f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text)
        subprocess.run(['git','-C',str(work),'add','-A'],check=True,env=env)
        subprocess.run(['git','-C',str(work),'commit','-q','-m',f'c{i}','--date',f'2025-01-{i+1:02d}T00:00:00Z'],check=True,env=dict(env,GIT_COMMITTER_DATE=f'2025-01-{i+1:02d}T00:00:00Z'))
        shas.append(subprocess.check_output(['git','-C',str(work),'rev-parse','HEAD'],text=True).strip())
    return work/'.git',shas


class Scope(unittest.TestCase):
    def test_paths(self):
        paths=['spotbugsTestCases/build.gradle','spotbugsTestCases/src/java/ghIssues/Issue3886.java','spotbugs/build.gradle',
               'spotbugs/src/main/java/edu/umd/cs/findbugs/MethodAnnotation.java','core/src/test/java/a/ATest.java','core/src/main/resources/t/T.java',
               'examples/x/src/main/java/E.java','core/src/main/java/a/test/H.java','lib/build.gradle','lib/src/gui/x/G.java','pulsar-testclient/src/main/java/p/C.java',
               'tools/mock-server/src/main/java/M.java','src/main/java/attestation/A.java','module-info.java']
        files={'spotbugsTestCases/build.gradle':b"sourceSets { main { java { srcDirs = ['src/java'] } } }",'lib/build.gradle':b"sourceSets { main { java { srcDir 'src/gui' } } }"}
        out,_=scope.classify_tree(paths,lambda ps:{p:files.get(p,b'') for p in ps})
        c=lambda p:out[p]['cls']
        self.assertEqual(c('spotbugsTestCases/src/java/ghIssues/Issue3886.java'),'test')
        self.assertEqual(c('spotbugs/src/main/java/edu/umd/cs/findbugs/MethodAnnotation.java'),'production')   # audit A22
        self.assertEqual(c('core/src/test/java/a/ATest.java'),'test')
        self.assertEqual(c('core/src/main/resources/t/T.java'),'resource')
        self.assertEqual(c('examples/x/src/main/java/E.java'),'example')
        self.assertEqual(c('core/src/main/java/a/test/H.java'),'uncertain')
        self.assertEqual(c('lib/src/gui/x/G.java'),'production')        # configured unconventional root
        self.assertEqual(c('pulsar-testclient/src/main/java/p/C.java'),'production')
        self.assertEqual(c('tools/mock-server/src/main/java/M.java'),'uncertain')
        self.assertEqual(c('src/main/java/attestation/A.java'),'production')
        self.assertEqual(c('module-info.java'),'non_type')


TRIVIAL_SRC='''package p;
public class T extends Base {
  static final int LIMIT = 7;
  private String name; private int n;
  public void empty() { }
  public void emptyComment() { /* nothing */ }
  public int lit() { return 3; }
  public Object nul() { return null; }
  public int neg() { return (-1); }
  public int con() { return LIMIT; }
  public int ext() { return Integer.MAX_VALUE; }
  public String get() { return name; }
  public String getThis() { return this.name; }
  public void set(String v) { this.name = v; }
  public void set2(int v) { n = v; }
  public T fluent(String v) { this.name = v; return this; }
  public String call() { return name.trim(); }
  public long cast() { return (long) n; }
  public int cond() { return n > 0 ? n : 0; }
  public int boom() { throw new IllegalStateException(); }
  public int inherited() { return base; }
  public String param(String name) { return name; }
  public int calc() { return n + 1; }
}
class Base { protected int base; }
'''


class Triviality(unittest.TestCase):
    def test_parse_and_bind(self):
        with tempfile.TemporaryDirectory() as tmp:
            r,(sha,)=gitrepo(tmp,[{'src/main/java/p/T.java':TRIVIAL_SRC}])
            parse={m['name']:m['trivial'] for m in trees4.parse_files(r,sha,['src/main/java/p/T.java'],(),'all')['M']}
            names=list(parse)
            d=trees4.evidence(r,sha,[(n,'p.T') for n in names])
            bind={z['name']:z['trivial'] for z in d['Z']}
        expect={'empty':'trivial:empty body','emptyComment':'trivial:empty body','lit':'trivial:literal','nul':'trivial:literal','neg':'trivial:literal',
                'con':'trivial:constant','get':'trivial:getter','getThis':'trivial:getter','set':'trivial:setter','set2':'trivial:setter',
                'fluent':'nontrivial','call':'nontrivial','cast':'nontrivial','cond':'nontrivial','boom':'nontrivial','param':'nontrivial','calc':'nontrivial'}
        for k,v in expect.items():
            self.assertEqual(parse[k],v,('parse',k));self.assertEqual(bind[k],v,('bind',k))
        self.assertTrue(parse['ext'].startswith('unresolved'));self.assertEqual(bind['ext'],'trivial:constant')
        self.assertTrue(parse['inherited'].startswith('unresolved'));self.assertEqual(bind['inherited'],'nontrivial')


def bounds_truth(L0,U0,Lm,Lu,Um,Uu):
    """Enumerate every caller configuration consistent with the observed sets; return (gained,lost,net) ranges."""
    G=set();Ls=set();N=set()
    ids=sorted(U0|Um|{'x1','x2'})
    for c0 in (set(s) for k in range(len(U0)+1) for s in itertools.combinations(sorted(U0),k)):
        if not L0<=c0:continue
        for ct in (set(s) for k in range(len(Um)+1) for s in itertools.combinations(sorted(Um),k)):
            if not Lm<=ct:continue
            for un in (set(s) for k in range(len(Uu)+1) for s in itertools.combinations(sorted(Uu),k)):
                if not Lu<=un:continue
                pool=[i for i in sorted(U0) if i not in ct]
                for assign in itertools.product([None]+pool,repeat=len(un)):
                    named=[a for a in assign if a]
                    if len(set(named))!=len(named):continue
                    later=ct|set(named);new=len(un)-len(named)
                    G.add(len(later-c0)+new);Ls.add(len(c0-later));N.add(len(ct)+len(un)-len(c0))
    return (min(G),max(G)),(min(Ls),max(Ls)),(min(N),max(N))


class Bounds(unittest.TestCase):
    def test_sound_and_tight_where_claimed(self):
        cases=0
        for L0,U0 in [(set(),set()),({'a'},{'a'}),({'a'},{'a','b'}),(set(),{'b'})]:
            for Lm,Um in [(set(),set()),({'a'},{'a'}),({'a'},{'a','c'}),(set(),{'b','c'}),({'c'},{'c'})]:
                for Lu,Uu in [(set(),set()),({'u1'},{'u1'}),(set(),{'u1'}),({'u1'},{'u1','u2'})]:
                    g,l,n=bounds_truth(L0,U0,Lm,Lu,Um,Uu)
                    gb=M4.gain_bounds(L0,U0,Lm,Lu,Um,Uu);lb=M4.lost_bounds(L0,U0,Lm,Lu,Um,Uu);nb=M4.net_bounds(L0,U0,Lm,Lu,Um,Uu)
                    self.assertLessEqual(gb[0],g[0]);self.assertGreaterEqual(gb[1],g[1])
                    self.assertLessEqual(lb[0],l[0]);self.assertGreaterEqual(lb[1],l[1])
                    self.assertLessEqual(nb[0],n[0]);self.assertGreaterEqual(nb[1],n[1])
                    if M4.exact(*gb) is not None:self.assertEqual(g[0],g[1])
                    cases+=1
        self.assertGreater(cases,50)
    def test_audit_A08_shape(self):
        # one caller retained, one gained, one lost (identities a retained, b lost, c new)
        g,l,n=M4.gain_bounds({'a','b'},{'a','b'},{'a','c'},set(),{'a','c'},set()),M4.lost_bounds({'a','b'},{'a','b'},{'a','c'},set(),{'a','c'},set()),M4.net_bounds({'a','b'},{'a','b'},{'a','c'},set(),{'a','c'},set())
        self.assertEqual((g,l,n),((1,1),(1,1),(0,0)))


V1='''package p;
public class A {
  public int f(int x) { if (x > 0) { return x; } return 0; }
  public String keep() { return "k"; }
}
'''
V2='''package p;
public class A {
  public int f(int x) { if (x > 0 && x < 9) { for (int i=0;i<x;i++) { if (i==3) return i; } } return 0; }
  public String keep() { return "k"; }
}
'''
V3='''package p;
public class A {
  public int f(int x) { return x; }
  public String keep() { return "k"; }
}
'''


class Metrics(unittest.TestCase):
    def test_increase_decrease_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            r,shas=gitrepo(tmp,[{'src/main/java/p/A.java':V1},{'src/main/java/p/A.java':V2},{'src/main/java/p/A.java':V3}])
            ms=[{m['name']:m for m in intro4.methods_of(trees4.parse_files(r,s,['src/main/java/p/A.java'],(),'all')['M'])} for s in shas]
        cc=[m['f']['complexity'] for m in ms];nest=[m['f']['nesting'] for m in ms]
        self.assertEqual(cc,['2','5','1']);self.assertEqual(nest,['1','3','0'])
        self.assertEqual(len({m['keep']['body_hash'] for m in ms}),1)


HOOK='package p; public abstract class Hook { }'
MAPHOOK='package p; public abstract class MapHook extends Hook { public abstract void createMarkerSet(String a, String b); }'
BLUE0='package p; public class BlueMapHook extends Hook { public Object createMarkerSet(String a, String b) { return a + b; } }'
BLUE1='package p; public class BlueMapHook extends MapHook { @Override public void createMarkerSet(String a, String b) { System.out.println(a + b); } }'
CALLER='package p; class MapManager { void run(MapHook h) { h.createMarkerSet("x", "y"); } }'


class OverridePromotion(unittest.TestCase):
    def test_bluemaphook_maphook(self):
        with tempfile.TemporaryDirectory() as tmp:
            r,(s0,s1)=gitrepo(tmp,[{'src/main/java/p/Hook.java':HOOK,'src/main/java/p/BlueMapHook.java':BLUE0},
                                   {'src/main/java/p/MapHook.java':MAPHOOK,'src/main/java/p/BlueMapHook.java':BLUE1,'src/main/java/p/MapManager.java':CALLER}])
            own=[('createMarkerSet','p.BlueMapHook')]
            res=[]
            for s in (s0,s1):
                d=trees4.evidence(r,s,own);t=M4.Tree(d,trees4.scope_map(r,s))
                st,decl,_=M4.locate(t,dict(signature='p.BlueMapHook#createMarkerSet(String,String)',name='createMarkerSet',owner='p.BlueMapHook',body_hash=''))
                ov=t.override.get((decl['path'],decl['line'],decl['name']))
                o,sites=M4.observe(t,M4.Lineage(r,lambda sha,t=t:t),s0,dict(signature='p.BlueMapHook#createMarkerSet(String,String)',name='createMarkerSet',owner='p.BlueMapHook'),decl)
                res.append((M4.override_status(ov),ov['overridden'] if ov else '',len(o['L_id']),o['U_id'] is not None and len(o['U_id'])))
        self.assertEqual(res[0][0],'no');self.assertEqual(res[1][0],'yes');self.assertEqual(res[1][1],'p.MapHook')
        self.assertEqual(res[1][2],0);self.assertEqual(res[1][3],0)    # the call through a MapHook receiver is not a direct call


class Snapshots(unittest.TestCase):
    def test_rule(self):
        hist=[('c3',300),('c2',200),('c1',100)]
        self.assertEqual(RR.snapshot_sha(hist,'c1',250,1000),'c2')
        self.assertEqual(RR.snapshot_sha(hist,'c1',900,1000),'c3')      # repeated tree when nothing changed
        self.assertIsNone(RR.snapshot_sha(hist,'c1',1200,1000))         # freeze predates target
        self.assertEqual(RR.snapshot_sha(hist,'c2',250,1000),'c2')


A0='package p; public class A { public int keep() { return 1; } public int old() { int s = 0; for (int i = 0; i < 3; i++) s += i; return s; } }'
A1='package p; public class A { public int keep() { return 1; } }'
B1='package p; public class B { public int copy() { return 1; } public int old() { int s = 0; for (int i = 0; i < 3; i++) s += i; return s; } }'


class Introductions(unittest.TestCase):
    def test_identical_body_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            r,(s0,s1)=gitrepo(tmp,[{'src/main/java/p/A.java':A0,'src/test/java/p/ATest.java':'package p; class ATest { void t() {} }'},
                                   {'src/main/java/p/A.java':A1,'src/main/java/p/B.java':B1,'src/test/java/p/ATest.java':'package p; class ATest { void t() {} void u() {} }'}])
            res=intro4.introduce(r,'1',s0,s1)
        new={m['signature']:m for m in res['methods']};aside={a['signature']:a['reason'] for a in res['set_aside']}
        self.assertIn('p.B#copy()',new)                                    # identical short body of a retained declaration: still new
        self.assertEqual(new['p.B#copy()']['trivial'],'trivial:literal')
        self.assertEqual(aside['p.B#old()'],'identical body of a removed or edited declaration')
        self.assertEqual(dict(res['nonfocal']),{'test':1})                 # new test method is never focal


class ShortBodyGate(unittest.TestCase):
    def test_similarity_needs_twelve_tokens(self):
        mk=lambda sig,body,path='src/main/java/p/X.java':dict(signature=sig,name=sig.split('#')[1].split('(')[0],owner=sig.split('#')[0],parameters='0',path=path,
                                                            tokens=intro4.ex.TOKEN.findall(body))
        new=mk('p.FeatureStrategy#isCustom()','{ return false; }','src/main/java/p/FeatureStrategy.java')
        gone=mk('p.GroupEntity#getGroupName()','{ return name; }','src/main/java/p/GroupEntity.java')
        self.assertIsNone(intro4.refactor_v1(new,[gone],[gone]))                       # short bodies: no similarity evidence
        same=mk('p.Other#isCustom()','{ return true; }','src/main/java/p/FeatureStrategyOld.java')
        self.assertEqual(intro4.refactor_v1(new,[same],[])[0],'possible rewritten declaration in related type')   # name evidence kept
        long_new=mk('p.A#sum(int)','{ int s = 0; for (int i = 0; i < n; i++) { s += i; } return s; }')
        long_old=mk('p.B#total(int)','{ int s = 0; for (int i = 0; i < n; i++) { s += i * 1; } return s; }','src/main/java/p/B.java')
        self.assertEqual(intro4.refactor_v1(long_new,[long_old],[long_old])[0],'possible edited move or rename')


class NoAuditIds(unittest.TestCase):
    def test_no_hardcoded_audit_ids(self):
        for f in ('scope.py','intro4.py','measure4.py','run_repo.py','trees4.py'):
            code=(HERE/f).read_text()
            self.assertIsNone(re.search(r'\bA\d\d\b',code),f)


if __name__=='__main__':
    unittest.main(verbosity=1)
