"""Caller classification, identities, bounds and per-snapshot metrics (protocol v1, section 4).

Site rules are the pilot-3 'p3' rules (no per-method rules) with one addition: a site in a file whose production
scope is uncertain can only be 'possible'. Non-production files never enter the census (trees4 candidates).

Bounds over stable caller identities (day-0 identity of each later caller class via Lineage):
  gained  low = |L_t \\ U_0| + max(0, |Lu_t| - |U_0 \\ L_t|)     high = |U_t \\ L_0| + |Uu_t|
  lost    low = max(0, |L_0 \\ U_t| - |Uu_t|)                    high = |U_0 \\ L_t|
  net     [ (|L_t|+|Lu_t|) - |U_0| , (|U_t|+|Uu_t|) - |L_0| ]
(L = confirmed, U = possible incl. confirmed; Lu/Uu = classes whose day-0 identity is unknown; each such class is
either new or one day-0 caller not present under a mapped identity). A bound is None when a needed set is unknown.
"""
from su import *
import trees4
import intro4

# ----------------------------------------------------------------------------- trees

class Tree:
    def __init__(self,d,sm=None):
        self.d=d;self.sha=d['sha'];self.T=d['T'];self.D=d['D'][0];self.sm=sm or {}
        self.type={(v['owner'],v['path']):v for v in d['T']}
        self.byname=defaultdict(list);self.decl=defaultdict(list)
        for v in d['S']:self.byname[v['name']].append(v)
        for v in d['M']:self.decl[v['name']].append(v)
        self.binding={(v['path'],v['offset'],v['name']):v for v in d['B']}
        self.override={(v['path'],v['line'],v['name']):v for v in d.get('O',[])}
        self.trivial={(v['path'],v['line'],v['name']):v['trivial'] for v in d.get('Z',[])}
        self.failed_modules=[x['module'] for x in d.get('runs',[]) if not str(x.get('status','')).startswith('ok')]
    def denotable(self,t):
        return t.get('denotable','false' if t['owner'].startswith('?') else 'true')=='true'
    def complete(self):
        return (not self.byname.get('?')) and self.D['syntax']=='0' and self.D['files']==self.D['parsed']
    def scope_of(self,path):
        return self.sm.get(path,{}).get('cls','unknown')


def vis(flags):
    return next((s for s in ('public','protected','private') if s in flags),'package')


def hierarchy(b,owner):
    rel=dict(x.rsplit('=',1) for x in (b.get('focal') or '').split(';') if '=' in x)
    return rel.get(owner,'')


def unique_arity(tree,owner,name,arity):
    return [v for v in tree.decl[name] if v['owner']==owner and (v['arity']==arity or v['varargs']=='true')]


def classify(tree,focal,decl,site,t,b):
    """(action, reason) for one same-name invocation site: pilot-3 p3 rules + caller scope."""
    if site['owner']==decl['owner'] and site['path']==decl['path']:return 'exclude','same declaring class'
    if vis(decl['flags'])=='private' and site['outer']!=t['outer']:return 'exclude','outside private lexical nest'
    if decl['varargs']=='false' and decl['arity']!=site['arity']:return 'exclude','incompatible fixed arity'
    if not tree.denotable(t) and site['outer']!=t['outer']:return 'exclude','focal type anonymous/local; not denotable outside its top-level class'
    rel=hierarchy(b,focal['owner']) if b else ''
    if rel=='no':return 'exclude','resolved receiver/enclosing type hierarchy excludes focal declaring type'
    if not b:return 'possible','no binding at parse-only offset'
    clean=b['diagnostic']=='false' and b['clean_args']=='true' and rel=='sub'
    if not clean:
        if rel!='sub':return 'possible','receiver hierarchy undetermined'
        return 'possible','diagnostic or error-typed argument in call'
    to_focal=(b.get('decl_line') and b['source']==decl['path'] and b['decl_line']==decl['line']) or (not b.get('decl_line') and b['signature']==focal['signature'])
    if to_focal:
        if len(unique_arity(tree,decl['owner'],site['name'],site['arity']))!=1:return 'possible','clean binding to focal but same-arity overloads exist'
        if tree.scope_of(site['path'])!='production':return 'possible','caller file production scope uncertain'
        return 'accept','clean binding to focal declaration; receiver subtype; sole same-arity declaration'
    if not b['signature']:return 'possible','unresolved member despite clean receiver'
    return 'possible','clean binding to another declaration; overload/override not independently checked'


# ----------------------------------------------------------------------------- caller lineage

class Lineage:
    """Identity of a caller class at a later revision in the base (day-0) revision (pilot-2/3 rules)."""
    def __init__(self,r,tree_of):
        self.r=r;self.tree_of=tree_of;self.cache={}
    def types(self,sha,path):
        return trees4.types_for(self.r,sha,[path])
    def has_type(self,sha,owner,path):
        return any(t['owner']==owner for t in self.types(sha,path))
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
    def methods_of(self,rev,path,owner):
        k=('m',rev,path)
        if k not in self.cache:self.cache[k]=intro4.methods_of(trees4.parse_files(self.r,rev,[path],(),'all')['M'])
        return {(x['name'],x['body_hash']) for x in self.cache[k] if x['owner']==owner and x['nloc']>=2}
    def identify(self,base,sha,path,owner):
        k=('id',base,sha,path,owner)
        if k not in self.cache:self.cache[k]=self._identify(base,sha,path,owner)
        return self.cache[k]
    def _identify(self,base,sha,path,owner):
        t=self.tree_of(sha).type.get((owner,path))
        if not t:return None,'missing type declaration'
        if base==sha or (path not in self.modified(base,sha) and self.has_type(base,owner,path)):
            return path+'|'+owner,'unchanged path history'
        line=self.decl_line(sha,t)
        for begin,end,orig,oldpath in self.blame(base,sha,path):
            if begin<=line<end:
                anchor=orig+line-begin
                cands=[v for v in self.types(base,oldpath) if self.decl_line(base,v)==anchor]
                if len(cands)==1:return oldpath+'|'+cands[0]['owner'],'first-parent declaration line'
        if not self.has_type(base,owner,path) and not t['parent']:
            hist=git(self.r,'log','--first-parent','--diff-merges=first-parent','--follow','-M80%','--format=','--name-status',base+'..'+sha,'--',path).splitlines()
            moves=[v.split('\t') for v in hist if v.startswith('R')]
            if moves and not any(v.startswith(('A\t','D\t')) for v in hist):
                oldpath=moves[-1][1];types=[q for q in self.types(base,oldpath) if not q['parent']]
                if len(types)==1:
                    a=self.methods_of(base,oldpath,types[0]['owner']);b=self.methods_of(sha,path,owner)
                    if len(a&b)>=2:return oldpath+'|'+types[0]['owner'],'continuous Git rename with two preserved method bodies'
        return None,'changed or new declaration; lineage unverified'


# ----------------------------------------------------------------------------- observation of one method in one tree

def observe(tree,lineage,base,focal,decl):
    t=tree.type.get((decl['owner'],decl['path']))
    if t is None:return None,[]
    lower=set();upper=set();lo_id=set();up_id=set();lo_un=set();up_un=set();why=Counter();exc=Counter();acc=Counter();unmapped=0;sites=[]
    for site in tree.byname[focal['name']]:
        key=(site['path'],site['offset'],site['name']);b=tree.binding.get(key,{})
        action,reason=classify(tree,focal,decl,site,t,b)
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
        sites.append(dict(action=action,reason=reason,caller=site['owner'],caller_path=site['path'],caller_scope=tree.scope_of(site['path']),offset=site['offset'],line=site['line'],arity=site['arity'],
                          binding=b.get('signature',''),receiver=b.get('receiver',''),receiver_hierarchy=hierarchy(b,focal['owner']) if b else '',
                          diagnostic=b.get('diagnostic',''),clean_args=b.get('clean_args',''),class_id=ident or '',identity_rule=rule or ''))
    # a mapped identity seen both as confirmed and unmapped cannot occur; unmapped sets exclude mapped ones
    assert lower<=upper and lo_id<=up_id
    safe=tree.complete() and not tree.failed_modules
    return dict(decl=decl,type=t,L=lower,U=upper if safe else None,L_id=lo_id,U_id=up_id if safe else None,Lu=lo_un,Uu=up_un if safe else None,safe=safe,
                unmapped=unmapped,uncertainty=why,exclusions=exc,acceptances=acc),sites


def gain_bounds(L0,U0,Lm,Lu,Um,Uu):
    low=high=None
    if U0 is not None:
        avail=len(U0-Lm)   # v1 fix: pilot 3 used U0-Um, unsound when an unmapped class re-identifies a possibly-present caller
        low=len(Lm-U0)+max(0,len(Lu)-avail)
    if Um is not None and Uu is not None and L0 is not None:high=len(Um-L0)+len(Uu)
    return low,high


def lost_bounds(L0,U0,Lm,Lu,Um,Uu):
    low=0 if Um is None or Uu is None else max(0,len(L0-Um)-len(Uu))
    high=None if U0 is None else len(U0-Lm)
    return low,high


def net_bounds(L0,U0,Lm,Lu,Um,Uu):
    lo_t=len(Lm)+len(Lu);hi_t=None if Um is None or Uu is None else len(Um)+len(Uu)
    low=None if U0 is None else lo_t-len(U0)
    high=None if hi_t is None else hi_t-len(L0)
    return low,high


def day0_sets(o0):
    """Day-0 identity sets; U0 unknown if the census was incomplete or any day-0 class lacks an identity."""
    L0=o0['L_id'];U0=o0['U_id'] if o0['U_id'] is not None and not o0['Uu'] else None
    return L0,U0


def endpoint(o0,ot):
    L0,U0=day0_sets(o0)
    args=(L0,U0,ot['L_id'],ot['Lu'],ot['U_id'],ot['Uu'])
    g=gain_bounds(*args);l=lost_bounds(*args);n=net_bounds(*args)
    if g[0] is None:g=(0,g[1])
    return g,l,n


def exact(low,high):
    return low if low is not None and low==high else None


def binary(low,high):
    return True if low else False if high==0 else None


# ----------------------------------------------------------------------------- locating a focal declaration

def locate(tree,ref):
    """Map a declaration (ref: signature, name, owner, body_hash) into a tree.
    Order: same signature; unique same-name declaration with identical body; unique same-owner same-name
    declaration (signature change, original signature absent)."""
    same=[v for v in tree.decl[ref['name']] if f"{v['owner']}#{v['name']}({v['params']})"==ref['signature']]
    if len(same)==1:return 'present',same[0],'signature'
    if len(same)>1:return 'ambiguous identity',None,'duplicate signature'
    named=tree.decl[ref['name']]
    if not named:return 'absent',None,'no production declaration with this name'
    hits=[v for v in named if intro4.methods_of([v])[0]['body_hash']==ref['body_hash']]
    if len(hits)==1:return 'present',hits[0],'unique body match (moved or renamed)'
    owner=[v for v in named if v['owner']==ref['owner']]
    if len(owner)==1 and not hits:return 'present',owner[0],'same owner and name; signature changed'
    return 'ambiguous identity',None,'signature changed; no unique body or owner match'


def type_access(tree,t):
    acc=vis(t['flags']);cur=t
    while cur.get('parent'):
        cur=tree.type.get((cur['parent'],cur['path']))
        if not cur:break
        a=vis(cur['flags'])
        if a=='private':acc='private'
        elif a=='package' and acc!='private':acc='package'
    return acc


def override_status(o):
    if not o:return '?'
    if o['overridden'] or o['annotated']=='true':return 'yes'
    return 'no' if o['clean']=='true' else '?'


def role(decl,t,ov):
    flags=decl['flags']
    if ov=='yes':return 'override/implementation'
    if t.get('kind')=='INTERFACE':return 'interface default/static'
    if 'static' in flags:return 'static'
    return 'instance' if ov=='no' else 'instance (override unknown)'
