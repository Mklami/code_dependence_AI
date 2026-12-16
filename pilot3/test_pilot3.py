"""Synthetic fixture tests for pilot 3 (not empirical observations)."""
import tempfile
import unittest
from common3 import *
import measure3 as M3
import deps3, trees3, controls3, measure_sample3

def tree(sites,bindings,decls,types):
    d=dict(T=types,M=decls,S=sites,B=bindings,O=[],D=[dict(files='1',parsed='1',syntax='0',errors='0')])
    t=M3.Tree(d);t.sha='x';return t

class ClassifyP3(unittest.TestCase):
    def setUp(self):
        self.ty=dict(path='p/F.java',line='1',owner='p.F',outer='p.F',parent='',flags='[public]',kind='CLASS',denotable='true')
        self.decl=dict(path='p/F.java',line='3',owner='p.F',name='m',params='String',arity='1',varargs='false',flags='[public]')
        self.site=dict(path='p/U.java',offset='10',line='5',owner='p.U',outer='p.U',name='m',arity='1')
        self.focal=dict(owner='p.F',signature='p.F#m(String)',name='m')
        self.t=tree([self.site],[],[self.decl],[self.ty])
    def b(self,**kw):
        base=dict(signature='p.F#m(java.lang.String)',receiver='p.F',declaring='p.F',source='p/F.java',decl_line='3',clean_args='true',diagnostic='false',focal='p.F=sub')
        base.update(kw);return base
    def test_clean_binding_accepts(self):
        self.assertEqual(M3.classify('p3',self.t,self.focal,self.decl,self.site,self.ty,self.b())[0],'accept')
    def test_no_per_method_rules(self):
        src=(HERE/'measure3.py').read_text()
        code=src.split('"""',2)[2];self.assertNotIn('AUDITED',code);self.assertNotIn('witness',code.split('def _p2auto')[0])
    def test_unclean_is_possible(self):
        for kw in (dict(diagnostic='true'),dict(clean_args='false'),dict(focal='p.F=?')):
            self.assertEqual(M3.classify('p3',self.t,self.focal,self.decl,self.site,self.ty,self.b(**kw))[0],'possible',kw)
    def test_hierarchy_excludes(self):
        self.assertEqual(M3.classify('p3',self.t,self.focal,self.decl,self.site,self.ty,self.b(focal='p.F=no'))[0],'exclude')
    def test_other_declaration_not_excluded_without_hierarchy(self):
        self.assertEqual(M3.classify('p3',self.t,self.focal,self.decl,self.site,self.ty,self.b(decl_line='9',source='p/G.java',signature='p.G#m(java.lang.String)'))[0],'possible')
    def test_overload_blocks_accept(self):
        d2=dict(self.decl,line='7',params='Object')
        t=tree([self.site],[],[self.decl,d2],[self.ty])
        self.assertEqual(M3.classify('p3',t,self.focal,self.decl,self.site,self.ty,self.b())[0],'possible')
    def test_bounds_bruteforce(self):
        from itertools import combinations
        U={'A','B','C'};S=[set(c) for n in range(4) for c in combinations(U,n)]
        for l0 in S:
            for u0 in (x for x in S if l0<=x):
                for lt in S:
                    for ut in (x for x in S if lt<=x):
                        poss={len(t-b) for b in S if l0<=b<=u0 for t in S if lt<=t<=ut}
                        self.assertEqual(M3.bounds(l0,u0,lt,ut),(min(poss),max(poss)))

class UnmappedBounds(unittest.TestCase):
    def test_bruteforce_with_unmapped_classes(self):
        # Universe of base identities; unmapped classes at t are either new or one distinct base identity.
        from itertools import combinations,product
        base=['A','B','C'];sets=[set(c) for n in range(4) for c in combinations(base,n)]
        for c0 in sets:                     # true day-0 callers (exactly known here: L0=U0=c0)
            for mapped in sets:             # true callers at t that are mapped
                for k in range(0,3):        # unmapped classes at t
                    # every consistent assignment: each unmapped class is new or a distinct base identity not in mapped
                    free=[x for x in base if x not in mapped]
                    outcomes=set()
                    for assign in product([None]+free,repeat=k):
                        ids=[a for a in assign if a];
                        if len(ids)!=len(set(ids)):continue
                        callers_t=set(mapped)|set(ids)
                        outcomes.add(len(callers_t-c0)+sum(1 for a in assign if a is None))
                    Lu={f'u{i}' for i in range(k)}
                    low,high=M3.gain_bounds(c0,c0,set(mapped),Lu,set(mapped),Lu)
                    self.assertLessEqual(low,min(outcomes));self.assertGreaterEqual(high,max(outcomes))
                    self.assertEqual(low,min(outcomes))

class Evidence3Fixture(unittest.TestCase):
    def test_inventory_naming_metrics_override(self):
        trees3.compile_evidence()
        files={'p/Base.java':'package p; public abstract class Base { public abstract void hook(); }',
               'p/A.java':"""package p;
public class A extends Base {
  public void hook(){ if (true && false) { for(;;){ break; } } }
  public static int util(String s, int... xs){ return s == null ? 0 : 1; }
  Runnable r = new Runnable(){ public void run(){ util("x"); } };
  class Inner { int k(){ return util("y"); } }
}"""}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for k,v in files.items():(root/k).parent.mkdir(parents=True,exist_ok=True);(root/k).write_text(v)
            (root/'list').write_text('\n'.join(files));(root/'names').write_text('hook\nutil');(root/'owners').write_text('hook\tp.A\nutil\tp.A')
            out=trees3.run(['parse',root,root/'list',root/'names',root/'owners',root/'empty','','21','all'])
            M={(m['owner'],m['name']):m for m in out['M']}
            self.assertEqual(M['p.A','util']['params'],'String,int[]');self.assertEqual(M['p.A','util']['varargs'],'true')
            self.assertEqual(M['p.A','hook']['decisions'],'4')  # 1 + if + && + for
            self.assertEqual(M['p.A','hook']['nesting'],'2')
            self.assertIn(('p.A$1','run'),M);self.assertIn(('p.A$Inner','k'),M)
            T={t['owner']:t for t in out['T']}
            self.assertEqual(T['p.A$1']['denotable'],'false');self.assertEqual(T['p.A$Inner']['denotable'],'true')
            self.assertEqual(len([s for s in out['S'] if s['name']=='util']),2)
            out=trees3.run(['bind',root,root/'list',root/'names',root/'owners',root/'empty',str(root),'21','wanted'])
            O={o['name']:o for o in out['O']}
            self.assertEqual(O['hook']['overridden'],'p.Base');self.assertEqual(measure_sample3.override_status(O['hook']),'yes')
            self.assertEqual(measure_sample3.override_status(O['util']),'no')
            lines={b['line']:b for b in out['B']}
            self.assertTrue(all(b['decl_line']=='4' for b in out['B']))

class DepsFixture(unittest.TestCase):
    def test_gradle_variables(self):
        files={'build.gradle.kts':'val paperVersion = "1.21-R0.1-SNAPSHOT"\nrepositories { maven("https://repo.example.org/m2/") }\ndependencies {\n compileOnly("io.papermc:paper-api:$paperVersion")\n testImplementation("junit:junit:4.13")\n implementation("a.b:c:${cVersion}")\n}',
               'gradle.properties':'cVersion=2.0\n'}
        var=deps3.gradle_vars(files);coords,boms,repos=deps3.gradle_coords(files,var)
        self.assertEqual(coords['io.papermc','paper-api'],('1.21-R0.1-SNAPSHOT','gradle-variable'))
        self.assertEqual(coords['a.b','c'],('2.0','gradle-variable'))
        self.assertNotIn(('junit','junit'),coords);self.assertEqual(repos,['https://repo.example.org/m2/'])
    def test_pom_interpolation(self):
        self.assertEqual(deps3.interp('${a}-${b}',{'a':'${b}','b':'1'}),'1-1')
    def test_release(self):
        self.assertEqual(deps3.release_of({'pom.xml':'<maven.compiler.release>17</maven.compiler.release>'}),'17')

class AuditZeroGain(unittest.TestCase):
    def test_round_robin_cap_and_pointers(self):
        import audit3
        meth=[dict(method_id=f'{pr}-{i}',origin='agent_attributed',cross_class_opportunity='True',exact_gained='0',pr_id=pr,repo='o/r',pr=pr,
                   signature=f'p.C#m{i}()',override_day0='yes' if i%3==0 else 'no') for pr,n in (('big',42),('mid',13),('s1',2),('s2',1)) for i in range(n)]
        meth.append(dict(meth[0],method_id='x',origin='no_detected_agent'))
        rows=[]
        def add(stratum,m,q):rows.append(dict(stratum=stratum,_mid=m['method_id'],pr=m['pr']))
        audit3.zero_gain(rows,meth,[],{},add)
        per=Counter(r['pr'] for r in rows)
        self.assertEqual(len(rows),30);self.assertNotIn('x',[r['_mid'] for r in rows])
        self.assertEqual((per['s1'],per['s2']),(2,1));self.assertLessEqual(abs(per['big']-per['mid']),1)
        self.assertTrue(all(r['github_search'].startswith('https://github.com/search?q=repo%3Ao/r') for r in rows))

class ControlSearch(unittest.TestCase):
    def test_resolution(self):
        txt='package q;\nimport p.Util;\nclass C { void f(){ Util.go(); } }'
        self.assertTrue(controls3.resolves(txt,'p.Util','Util','p'))
        self.assertFalse(controls3.resolves('package q;\nimport r.Util;\n','p.Util','Util','p'))
        self.assertTrue(controls3.resolves('package p;\n','p.Util','Util','p'))

if __name__=='__main__':unittest.main(verbosity=2)
