import os
import tempfile
import unittest
from unittest.mock import patch
from common import *
from measure import bounds,identify

class BoundsTests(unittest.TestCase):
    def test_exact_zero_and_exact_turnover(self):
        self.assertEqual(bounds({'A'},{'A'},{'A'},{'A'}),(0,0,0,False))
        self.assertEqual(bounds({'A','B'},{'A','B'},{'B','C'},{'B','C'}),(1,1,1,True))
    def test_binary_known_count_unknown(self):
        self.assertEqual(bounds({'A'},{'A'},{'B'},{'B','C'}),(1,2,None,True))
        self.assertEqual(bounds({'A'},{'A','B'},set(),{'A'}),(0,0,0,False))
    def test_unresolved_upper(self):
        self.assertEqual(bounds(set(),{'A'},set(),{'C'}),(0,1,None,None))
        self.assertEqual(bounds({'A'},None,{'C'},None),(None,None,None,None))
        self.assertEqual(bounds(set(),set(),None,None),(None,None,None,None))
    def test_bruteforce_feasible_sets(self):
        from itertools import combinations
        universe={'A','B','C'}
        sets=[set(c) for n in range(4) for c in combinations(universe,n)]
        for lo0 in sets:
            for up0 in (x for x in sets if lo0<=x):
                for lot in sets:
                    for upt in (x for x in sets if lot<=x):
                        possibilities={len(t-b) for b in sets if lo0<=b<=up0 for t in sets if lot<=t<=upt}
                        low,high,_,_=bounds(lo0,up0,lot,upt)
                        self.assertEqual((low,high),(min(possibilities),max(possibilities)))

class HierarchyTests(unittest.TestCase):
    """Receiver-hierarchy relation from the bind pass on a synthetic fixture (not empirical data)."""
    def test_relation_outcomes(self):
        import trees
        subprocess.run([str(ex.JAVA/'javac'),'-d',str(CACHE),str(HERE/'Evidence.java')],check=True)
        files={
         'p/F.java':'package p; public class F { public int size(){return 0;} public static int make(){return 1;} }',
         'p/Sub.java':'package p; public class Sub extends F { int a(){ return size(); } }',
         'p/G.java':'package p; public class G { public int size(){return 2;} }',
         'p/Missing.java':'package p; public class Missing extends q.Absent { }',
         'p/User.java':"""package p;
import java.util.ArrayList;
import static p.F.make;
public class User {
  int sub(Sub s){ return s.size(); }
  int other(G g){ return g.size(); }
  int lib(ArrayList<String> l){ return l.size(); }
  int broken(q.Absent x){ return x.size(); }
  int inferred(){ var v = q.Absent.create(); return v.size(); }
  int explicitVar(){ var v = new G(); return v.size(); }
  int badParent(Missing m){ return m.size(); }
  int unqualified(){ return size(); }
  int imported(){ return make(); }
  int size(){ return 3; }
}"""}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for k,v in files.items():(root/k).parent.mkdir(parents=True,exist_ok=True);(root/k).write_text(v)
            listing=root/'list';listing.write_text('\n'.join(sorted(files)))
            names=root/'names';names.write_text('size\nmake')
            owners=root/'owners';owners.write_text('size\tp.F\nmake\tp.F')
            out=trees.invoke('bind',root,listing,names,str(root/'empty'),str(root),'21',owners)
            got={}
            for b in out['B']:
                if b['path']=='p/User.java':got[int(b['line'])]=b['focal']
            self.assertEqual(got[5],'p.F=sub')    # receiver is a source subtype
            self.assertEqual(got[6],'p.F=no')     # unrelated source type
            self.assertEqual(got[7],'p.F=no')     # library type cannot extend repository type
            self.assertEqual(got[8],'p.F=?')      # receiver type unresolved
            self.assertEqual(got[9],'p.F=?')      # var initialised from an erroneous expression
            self.assertEqual(got[10],'p.F=no')    # var with clean initialiser
            self.assertEqual(got[11],'p.F=?')     # supertype closure contains an error type
            self.assertEqual(got[12],'p.F=no')    # unqualified; User is not a subtype of F
            self.assertEqual(got[13],'p.F=sub')   # unqualified; static import from F
            sub=[b['focal'] for b in out['B'] if b['path']=='p/Sub.java']
            self.assertEqual(sub,['p.F=sub'])     # unqualified inside a subtype

class ClassifyTests(unittest.TestCase):
    def test_hierarchy_overrides_and_conflicts(self):
        import measure
        m=dict(owner='p.F',signature='p.F#size()',name='size',path='p/F.java',pr_id='x')
        decl=dict(owner='p.F',path='p/F.java',flags='[public]',varargs='false',arity='0')
        t=dict(owner='p.F',outer='p.F')
        site=dict(owner='p.User',outer='p.User',path='p/User.java',arity='0',name='size',line='1')
        full=dict(signature='p.G#size()',receiver='p.G',declaring='p.G',source='',clean_args='true',diagnostic='false')
        b=dict(full,focal='p.F=no')
        self.assertEqual(measure.classify(None,'s',m,decl,site,t,b,'',False)[0],'exclude')
        self.assertEqual(measure.classify(None,'s',m,decl,site,t,b,'',True),('possible','conflict: accepted binding but receiver hierarchy excludes focal type'))
        b=dict(full,focal='p.F=?')
        self.assertEqual(measure.classify(None,'s',m,decl,site,t,b,'',False)[0],'possible')
        anon=dict(owner='?p/F.java@10',outer='p.F')
        self.assertEqual(measure.classify(None,'s',m,dict(decl,owner=anon['owner']),site,anon,dict(full,focal=''),'',False)[0],'exclude')
        self.assertEqual(measure.classify(None,'s',m,dict(decl,owner=anon['owner']),dict(site,outer='p.F'),anon,dict(full,focal=''),'',False)[0],'possible')

class LineageTests(unittest.TestCase):
    def test_same_name_delete_and_reintroduce(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);r=root/'.git'
            def cmd(*args):return subprocess.check_output(['git','-C',tmp,*args],stderr=subprocess.PIPE,text=True).strip()
            cmd('init','-q');cmd('config','user.name','fixture');cmd('config','user.email','fixture@example.invalid')
            cmd('config','commit.gpgsign','false');cmd('config','core.hooksPath','/dev/null')
            path=root/'A.java';path.write_text('class A { int f(){return 1;} }\n');cmd('add','.');cmd('commit','-qm','initial');base=cmd('rev-parse','HEAD')
            (root/'note').write_text('fixture');cmd('add','.');cmd('commit','-qm','unrelated');middle=cmd('rev-parse','HEAD')
            cmd('rm','A.java');cmd('commit','-qm','removed');path.write_text('class A { int f(){return 2;} }\n');cmd('add','.');cmd('commit','-qm','new class');end=cmd('rev-parse','HEAD')
            typ=dict(path='A.java',line='1',owner='A',parent='')
            with patch('measure.tree',return_value={'T':[typ],'type':{('A','A.java'):typ}}):
                self.assertEqual(identify(r,base,middle,'A.java','A')[0],'A.java|A')
                self.assertIsNone(identify(r,base,end,'A.java','A')[0])

if __name__=='__main__':unittest.main(verbosity=2)
