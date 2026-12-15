import subprocess
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
import os
from unittest.mock import patch

from collect import integration
from certify import census, certificate
from extract import CACHE, ROOT, JAVA, scan, changes, map_method, snapshot_sha, refactor, production, align_callers, process, NAMES


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.g('init','-q','-b','main')
        self.g('config','user.name','Fixture')
        self.g('config','user.email','fixture@example.invalid')
        self.g('config','commit.gpgsign','false')
        self.g('config','core.hooksPath','/dev/null')
        self.repo=self.root/'.git'

    def g(self,*args):
        return subprocess.check_output(['git','-C',str(self.root),*args],text=True,stderr=subprocess.PIPE).strip()

    def commit(self,path,content):
        (self.root/path).write_text(content)
        self.g('add',path);self.g('commit','-qm','fixture '+path)
        return self.g('rev-parse','HEAD')

    def branch(self):
        first=self.commit('base','base')
        self.g('checkout','-qb','topic')
        a=self.commit('one','one')
        b=self.commit('two','two')
        self.g('checkout','-q','main')
        self.commit('three','three')
        return [a,b]

    def test_merge(self):
        cs=self.branch();pre=self.g('rev-parse','HEAD')
        self.g('merge','--no-ff','-qm','merge','topic')
        self.assertEqual(integration(self.repo,'HEAD',cs,1)[:2],(pre,'merge'))

    def test_squash(self):
        cs=self.branch();pre=self.g('rev-parse','HEAD')
        self.g('merge','--squash','topic');self.g('commit','-qm','squash')
        self.assertEqual(integration(self.repo,'HEAD',cs,1)[:2],(pre,'squash_equivalent'))

    def test_multi_rebase(self):
        cs=self.branch();pre=self.g('rev-parse','HEAD')
        self.g('cherry-pick',*cs)
        self.assertEqual(integration(self.repo,'HEAD',cs,1)[:2],(pre,'rebase_or_single_equivalent'))

    def test_snapshot_boundaries(self):
        history=[('tip',200),('a',40),('post',10),('old',0)]
        self.assertEqual(snapshot_sha(history,'post',35),'post')
        self.assertIsNone(snapshot_sha(history,'post',250))
        self.assertIsNone(snapshot_sha(history,'post',5))

    def test_five_status_rows_and_growth(self):
        def timed(day,path,text):
            stamp=str(1704067200+day*86400)+' +0000'
            with patch.dict(os.environ,{'GIT_AUTHOR_DATE':stamp,'GIT_COMMITTER_DATE':stamp}):
                return self.commit(path,text)
        pre=timed(-1,'A.java','class A {}')
        post=timed(0,'F.java','class F { static int value(int x){return x * 2 + 1;} }')
        timed(60,'C.java','class C { int use(){return F.value(1)+F.value(2);} }')
        tip=timed(200,'readme','coverage')
        name='fixture-'+uuid4().hex
        link=CACHE/(name+'.git');link.symlink_to(self.repo,target_is_directory=True)
        self.addCleanup(link.unlink)
        pr=dict(repo=name,pr_id='1',repo_id='2',reason='',pre=pre,post=post,tip=tip,
                origin='fixture',merged_at='2024-01-01T00:00:00Z')
        out=[[] for _ in NAMES];process(pr,out)
        self.assertEqual(len(out[0]),1)
        self.assertEqual([r['external_count'] for r in out[2]],[0,0,1,1,1])
        self.assertEqual(out[2][1]['sha'],post)
        self.assertEqual(len(out[3]),6)
        self.assertEqual(out[4][0]['n_gained'],1)
        pr['tip']=post;out=[[] for _ in NAMES];process(pr,out)
        self.assertEqual(out[2][-1]['status'],'unobservable')
        self.assertNotIn('external_count',out[2][-1])
        self.assertFalse(out[4][0]['comparable'])

    def test_caller_turnover_and_rename_from_git(self):
        self.commit('F.java','class F { static void hit() {} }')
        self.commit('A.java','class A { void f(){F.hit();} }')
        self.commit('B.java','class B { void f(){F.hit();} }')
        pre=self.commit('C.java','class C { void f(){} }')
        self.commit('A.java','class A { void f(){} }')
        post=self.commit('C.java','class C { void f(){F.hit();} }')
        def calls(sha):return [c for c in scan(self.repo,sha)['calls'] if c['target']=='F#hit()']
        def align(before,after):
            a,b=calls(before),calls(after)
            initial={e['owner'] for e in a};later={e['owner'] for e in b}
            return changes(initial,align_callers(self.repo,before,after,initial,later,a,b))
        turnover=align(pre,post)
        self.assertEqual((turnover['n_gained'],turnover['n_lost'],turnover['net']),(1,1,0))
        pre=self.commit('C.java','class C {\n // stable class content for Git rename detection\n void f(){F.hit();}\n}\n')
        self.g('mv','C.java','Renamed.java')
        post=self.commit('Renamed.java',(self.root/'Renamed.java').read_text().replace('class C','class Renamed'))
        self.assertEqual(align(pre,post)['n_gained'],0)

    def test_unresolved_call_blocks_zero_certificate(self):
        self.commit('A.java','class A { void check() {} void local() { check(); } }')
        sha=self.commit('B.java','class B { MissingType dependency; void run(){dependency.check();} }')
        result=census(self.repo,sha,{'check','absent'})
        self.assertEqual(result['errors'],0)
        upper={c[0] for c in result['sites']['check'] if c[0]!='A'}
        self.assertEqual(upper,{'B'})
        self.assertFalse(certificate(upper,set(),set()))
        self.assertTrue(certificate(set(),set(),set()))
        self.assertTrue(certificate(upper,{'B'},{'B'}))

    def test_virtual_call_uses_declared_receiver(self):
        sha=self.commit('Impl.java','interface Service { int work(); } class Impl implements Service { public int work(){return 1;} int use(Service s){return s.work();} }')
        tree=scan(self.repo,sha)
        self.assertEqual(tree['coverage']['compiler_errors'],0)
        target=[c['target'] for c in tree['calls'] if c['name']=='work']
        self.assertEqual(target,['Service#work()'])

    def test_ast_and_lineage(self):
        code='class F { static int f(int x){return x*2+1;} static String f(String x){return x.trim();} }'
        self.commit('F.java',code)
        self.commit('A.java','class A { int use(){return F.f(1)+F.f(2);} }')
        pre=self.commit('B.java','class B { int use(){return F.f(3);} String s(){return F.f("s");} java.util.function.IntUnaryOperator op=F::f; }')
        a=scan(self.repo,pre); self.assertEqual(a['coverage']['compiler_errors'],0)
        calls=[c for c in a['calls'] if c['target']=='F#f(int)' and c['kind']=='invoke']
        self.assertEqual(len(calls),3);self.assertEqual({c['owner'] for c in calls},{'A','B'})
        self.assertEqual(sum(c['target']=='F#f(java.lang.String)' for c in a['calls']),1)
        self.assertEqual(sum(c['kind']=='reference' for c in a['calls']),1)
        self.g('mv','A.java','C.java');post=self.commit('C.java',(self.root/'C.java').read_text().replace('class A','class C'))
        b=scan(self.repo,post)
        # A short, fully rewritten class is not always recognized as a git rename.
        self.assertEqual(changes({'A','B'},{'B','C'})['n_gained'],1)
        self.assertEqual(changes({'A','B'},{'B','C'})['net'],0)
        renamed=self.commit('F.java',code.replace('int f(','int increment('))
        current=scan(self.repo,renamed)['methods']
        focal=next(m for m in a['methods'] if m['signature']=='F#f(int)')
        self.assertEqual(map_method(focal,a['methods'],current)[0],'present')
        self.assertTrue(refactor(next(m for m in current if m['name']=='increment'),a['methods'],[focal],[focal]))
        self.g('rm','-q','F.java');self.g('commit','-qm','delete')
        deleted=scan(self.repo,self.g('rev-parse','HEAD'))['methods']
        self.assertEqual(map_method(focal,current,deleted,True)[0],'confirmed_removed')
        self.assertFalse(production('src/test/java/FTest.java'))


if __name__=='__main__':
    subprocess.run([str(JAVA/'javac'),'-d',str(CACHE),str(ROOT/'Scan.java'),str(ROOT/'Census.java')],check=True)
    unittest.main(verbosity=2)
