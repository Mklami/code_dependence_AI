"""General, fully automated site classification and L/U bounds (no per-method rules, no manual witnesses).

Two rule sets share the parse-only census and the module-scoped bind pass:
  p2auto  pilot-2 rules minus AUDITED patterns and pilot-1 manual witnesses; still uses agreement with the
          pilot-1 whole-tree binding, so it applies only to the frozen cohort.
  p3      single-pass rules that scale to new repositories: a site is accepted only on a clean binding to the
          focal declaration (no diagnostic in the call, error-free argument types, receiver hierarchy 'sub'
          with an error-free supertype closure, and no same-name same-arity sibling in the focal type).
"""
from common3 import *
from functools import lru_cache

# ---------------------------------------------------------------------------- trees

class Tree:
    def __init__(self,d):
        self.d=d
        self.T=d['T'];self.D=d['D'][0]
        self.type={(v['owner'],v['path']):v for v in d['T']}
        self.byname=defaultdict(list);self.decl=defaultdict(list)
        for v in d['S']:self.byname[v['name']].append(v)
        for v in d['M']:self.decl[v['name']].append(v)
        self.binding={(v['path'],v['offset'],v['name']):v for v in d['B']}
        self.override={(v['path'],v['line'],v['name']):v for v in d.get('O',[])}
    def denotable(self,t):
        return t.get('denotable','false' if t['owner'].startswith('?') else 'true')=='true'
    def complete(self):
        return (not self.byname.get('?')) and self.D['syntax']=='0' and self.D['files']==self.D['parsed']

def vis(flags):
    return next((s for s in ('public','protected','private') if s in flags),'package')

def hierarchy(b,owner):
    rel=dict(x.rsplit('=',1) for x in (b.get('focal') or '').split(';') if '=' in x)
    return rel.get(owner,'')

# ---------------------------------------------------------------------------- lineage of caller classes

class Lineage:
    """Map a caller class at a later revision to its identity in the base revision (pilot-2 rules)."""
    def __init__(self,repo,tree_of,methods_of):
        self.r=repo;self.tree_of=tree_of;self.methods_of=methods_of;self.cache={}
    def src(self,sha,path):
        return subprocess.run(['git','--git-dir',str(self.r),'show',sha+':'+path],capture_output=True).stdout.decode(errors='replace').splitlines()
    def modified(self,base,sha):
        k=('mod',base,sha)
        if k not in self.cache:self.cache[k]=set(git(self.r,'log','--first-parent','--diff-merges=first-parent','--format=','--name-only',base+'..'+sha).splitlines())
        return self.cache[k]
    def decl_line(self,sha,t):
        first=int(t['line']);simple=t['owner'].split('$')[-1].split('.')[-1]
        if not simple or simple[0].isdigit() or t['owner'].startswith('?'):return first
        pat=re.compile(r'\b(?:class|record|interface|enum)\s+'+re.escape(simple)+r'\b')
        lines=self.src(sha,t['path'])
        return next((i for i,l in enumerate(lines[first-1:first+45],first) if pat.search(l)),first)
    def blame(self,base,sha,path):
        k=('blame',base,sha,path)
        if k not in self.cache:
            text=subprocess.run(['git','--git-dir',str(self.r),'blame','--first-parent','--incremental',base+'..'+sha,'--',path],capture_output=True,text=True).stdout
            seg=[];h=None
            for line in text.splitlines():
                m=re.fullmatch(r'([0-9a-f]{40}) (\d+) (\d+) (\d+)',line)
                if m:h,orig,final,n=m.groups()
                elif line.startswith('filename ') and h==base:seg.append((int(final),int(final)+int(n),int(orig),line[9:]))
            self.cache[k]=sorted(seg)
        return self.cache[k]
    def identify(self,base,sha,path,owner):
        k=('id',base,sha,path,owner)
        if k in self.cache:return self.cache[k]
        self.cache[k]=res=self._identify(base,sha,path,owner)
        return res
    def _identify(self,base,sha,path,owner):
        t=self.tree_of(sha).type.get((owner,path));old=self.tree_of(base)
        if not t:return None,'missing type declaration'
        if base==sha or (path not in self.modified(base,sha) and (owner,path) in old.type):
            return path+'|'+owner,'unchanged path history'
        line=self.decl_line(sha,t)
        for begin,end,orig,oldpath in self.blame(base,sha,path):
            if begin<=line<end:
                anchor=orig+line-begin
                cands=[v for v in old.T if v['path']==oldpath and self.decl_line(base,v)==anchor]
                if len(cands)==1:return oldpath+'|'+cands[0]['owner'],'first-parent declaration line'
        if (owner,path) not in old.type and not t['parent']:
            hist=git(self.r,'log','--first-parent','--diff-merges=first-parent','--follow','-M80%','--format=','--name-status',base+'..'+sha,'--',path).splitlines()
            moves=[v.split('\t') for v in hist if v.startswith('R')]
            if moves and not any(v.startswith(('A\t','D\t')) for v in hist):
                oldpath=moves[-1][1];types=[q for q in old.T if q['path']==oldpath and not q['parent']]
                if len(types)==1:
                    a=self.methods_of(base,oldpath,types[0]['owner']);b=self.methods_of(sha,path,owner)
                    if len(a&b)>=2:return oldpath+'|'+types[0]['owner'],'continuous Git rename with two preserved method bodies'
        return None,'changed or new declaration; lineage unverified'

# ---------------------------------------------------------------------------- classification

def unique_arity(tree,owner,name,arity):
    return [v for v in tree.decl[name] if v['owner']==owner and (v['arity']==arity or v['varargs']=='true')]

def classify(variant,tree,focal,decl,site,t,b,prior=''):
    """Return (action, reason). focal: dict(owner, signature, name, path, line)."""
    if site['owner']==decl['owner'] and site['path']==decl['path']:return 'exclude','same declaring class'
    if vis(decl['flags'])=='private' and site['outer']!=t['outer']:return 'exclude','outside private lexical nest'
    if decl['varargs']=='false' and decl['arity']!=site['arity']:return 'exclude','incompatible fixed arity'
    if not tree.denotable(t) and site['outer']!=t['outer']:return 'exclude','focal type anonymous/local; not denotable outside its top-level class'
    rel=hierarchy(b,focal['owner']) if b else ''
    if variant=='p2auto':
        action,why=_p2auto(tree,focal,decl,site,b,prior)
        if rel=='no' and action=='accept':return 'possible','conflict: accepted binding but receiver hierarchy excludes focal type'
        if rel=='no' and action=='possible':return 'exclude','resolved receiver/enclosing type hierarchy excludes focal declaring type'
        return action,why
    if rel=='no':return 'exclude','resolved receiver/enclosing type hierarchy excludes focal declaring type'
    if not b:return 'possible','no binding at parse-only offset'
    clean=b['diagnostic']=='false' and b['clean_args']=='true' and rel=='sub'
    if not clean:
        if rel!='sub':return 'possible','receiver hierarchy undetermined'
        return 'possible','diagnostic or error-typed argument in call'
    to_focal=(b.get('decl_line') and b['source']==decl['path'] and b['decl_line']==decl['line']) or (not b.get('decl_line') and b['signature']==focal['signature'])
    if to_focal:
        if len(unique_arity(tree,decl['owner'],site['name'],site['arity']))==1:
            return 'accept','clean binding to focal declaration; receiver subtype; sole same-arity declaration'
        return 'possible','clean binding to focal but same-arity overloads exist'
    if not b['signature']:return 'possible','unresolved member despite clean receiver'
    return 'possible','clean binding to another declaration; overload/override not independently checked'

def _p2auto(tree,focal,decl,site,b,prior):
    if not b:return 'possible','no binding at parse-only offset'
    named=b['signature']==focal['signature'];agreement=bool(prior) and prior==b['signature']
    safe=(agreement and b['receiver']==b['declaring'] and bool(b['source']) and b['diagnostic']=='false'
          and b['clean_args']=='true' and b['receiver'] and not b['receiver'].startswith('<'))
    if safe:
        target=b['declaring'];decls=[v for v in tree.decl[site['name']] if v['owner']==target and (v['arity']==site['arity'] or v['varargs']=='true')]
        if len(decls)==1 and decls[0]['path']==b['source'] and (named or target!=focal['owner']):
            return ('accept','exact source receiver and unique arity; agreeing bindings') if named else ('exclude','other exact source receiver and declaration; agreeing bindings')
    if (b['receiver']==b['declaring'] and b['declaring'].startswith(('javafx.','java.')) and not b['source']
        and b['clean_args']=='true' and b['diagnostic']=='false' and b['signature'] and b['declaring']!=focal['owner']):
        return 'exclude','exact library receiver and selected library declaration under pinned classpath'
    if not b['signature']:return 'possible','unresolved receiver or member'
    if b['diagnostic']=='true' or b['clean_args']=='false':return 'possible','diagnostic or error-typed argument'
    return 'possible','receiver/overload/source binding lacks independent corroboration'

# ---------------------------------------------------------------------------- bounds

def bounds(l0,u0,lt,ut):
    low=None if lt is None or u0 is None else len(lt-u0)
    high=None if ut is None or l0 is None else len(ut-l0)
    return low,high

def observe(variant,repo,tree,lineage,base,focal,decl_path,decl_line,prior_of=lambda key:''):
    """Classify every same-name site for one focal method in one tree. Returns observation and site rows."""
    decls=[v for v in tree.decl[focal['name']] if v['path']==decl_path and v['line']==str(decl_line)]
    if len(decls)!=1:return None,[]
    decl=decls[0];t=tree.type[decl['owner'],decl['path']]
    lower=set();upper=set();lo_id=set();up_id=set();lo_un=set();up_un=set();why=Counter();exc=Counter();acc=Counter();unmapped=0;sites=[]
    for site in tree.byname[focal['name']]:
        key=(site['path'],site['offset'],site['name']);b=tree.binding.get(key,{})
        action,reason=classify(variant,tree,focal,decl,site,t,b,prior_of(key))
        ident=rule=''
        if action!='exclude':
            local=site['path']+'|'+site['owner'];upper.add(local)
            ident,rule=lineage.identify(base,tree.sha,site['path'],site['owner'])
            if ident is None:unmapped+=1;up_un.add(local)
            else:up_id.add(ident)
            if action=='accept':
                lower.add(local);acc[reason]+=1
                if ident is not None:lo_id.add(ident)
                else:lo_un.add(local)
            else:why[reason]+=1
        elif reason!='same declaring class':exc[reason]+=1
        sites.append(dict(action=action,reason=reason,caller=site['owner'],caller_path=site['path'],offset=site['offset'],line=site['line'],arity=site['arity'],
                          binding=b.get('signature',''),receiver=b.get('receiver',''),receiver_hierarchy=hierarchy(b,focal['owner']) if b else '',
                          diagnostic=b.get('diagnostic',''),clean_args=b.get('clean_args',''),class_id=ident or '',identity_rule=rule or ''))
    assert lower<=upper and lo_id<=up_id
    safe=tree.complete()
    return dict(decl=decl,type=t,L=lower,U=upper if safe else None,L_id=lo_id,U_id=up_id if safe else None,Lu=lo_un,Uu=up_un if safe else None,safe=safe,
                n_upper=len(upper) if safe else None,unmapped=unmapped,uncertainty=why,exclusions=exc,acceptances=acc),sites

def gain_bounds(L0,U0,Lm,Lu,Um,Uu):
    """Bounds on |callers_t - callers_0| over stable identities.
    L0/U0: day-0 lower/upper identity sets (U0 None if unknown). Lm/Um: mapped lower/upper identities at t
    (Um None if unknown). Lu/Uu: caller classes at t whose base identity is unknown (Uu None if unknown).
    An unmapped class is either new or a re-identified day-0 caller; each day-0 caller can absorb at most one
    unmapped class, and only if it is not already present under a mapped identity."""
    low=high=None
    if U0 is not None:
        avail=len(U0-(Um if Um is not None else Lm))
        low=len(Lm-U0)+max(0,len(Lu)-avail)
    if Um is not None and Uu is not None and L0 is not None:
        high=len(Um-L0)+len(Uu)
    return low,high

def endpoint(obs0,obst,present=True):
    """min/max gained at a follow-up relative to day 0 (stable identities, unmapped classes counted soundly)."""
    if obs0 is None or obst is None:return None,None
    U0=obs0['U_id'] if obs0['U_id'] is not None and not obs0.get('Uu') else None
    low,high=gain_bounds(obs0['L_id'],U0,obst['L_id'],obst.get('Lu',set()),obst['U_id'],obst.get('Uu'))
    if low is None and present:low=0
    return low,high

def summarize(low,high):
    exact=low if low is not None and low==high else None
    binary=True if low else False if high==0 else None
    return exact,binary
