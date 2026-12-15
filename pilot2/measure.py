"""Evaluate each parse-only candidate separately, and bound gains in baseline class identities."""
from common import *
from collections import defaultdict
from functools import lru_cache
from bisect import bisect_right
import re
from trees import ANCHOR, CONTROL

def vis(flags):
    return next((s for s in ('public','protected','private') if s in flags),'package')

@lru_cache(maxsize=128)
def source(r,sha,path):
    return subprocess.check_output(['git','--git-dir',str(r),'show',sha+':'+path]).decode(errors='replace').splitlines()

@lru_cache(maxsize=24)
def tree(sha):
    d=json.loads((CACHE/('tree-'+sha+'.json')).read_text())
    d['type']={(v['owner'],v['path']):v for v in d['T']}
    d['byname']=defaultdict(list);d['decl']=defaultdict(list)
    for v in d['S']:d['byname'][v['name']].append(v)
    for v in d['M']:d['decl'][v['name']].append(v)
    d['binding']={(v['path'],v['offset'],v['name']):v for v in d['B']}
    return d

@lru_cache(maxsize=24)
def original(sha,r):
    d=ex.scan(r,sha)
    return {(v['path'],str(v['offset']),v['name']):v['target'] for v in d['calls'] if v['kind']=='invoke'}

@lru_cache(maxsize=None)
def modified(r,base,sha):
    return set(git(r,'log','--first-parent','--diff-merges=first-parent','--format=','--name-only',base+'..'+sha).splitlines())

@lru_cache(maxsize=128)
def lineage(r,base,sha,path):
    cmd=['git','--git-dir',str(r),'blame','--first-parent','--incremental',base+'..'+sha,'--',path]
    text=subprocess.check_output(cmd,text=True);segments=[]
    for line in text.splitlines():
        m=re.fullmatch(r'([0-9a-f]{40}) (\d+) (\d+) (\d+)',line)
        if m:h,orig,final,n=m.groups()
        elif line.startswith('filename ') and h==base:segments.append((int(final),int(final)+int(n),int(orig),line[9:]))
    return sorted(segments)

def decl_line(r,sha,t):
    first=int(t['line']);simple=t['owner'].split('$')[-1].split('.')[-1]
    if t['owner'].startswith('?'):return first
    pattern=r'\b(?:class|record|interface|enum)\s+'+re.escape(simple)+r'\b'
    return next((i for i,line in enumerate(source(r,sha,t['path'])[first-1:first+45],first) if re.search(pattern,line)),first)

@lru_cache(maxsize=None)
def identify(r,base,sha,path,owner):
    """Follow the actual declaration line through first-parent blame; withhold uncertain rewrites."""
    t=tree(sha)['type'].get((owner,path));old=tree(base)
    if not t:return None,'missing type declaration'
    if base==sha or (path not in modified(r,base,sha) and (owner,path) in old['type']):
        return path+'|'+owner,'unchanged path history'
    line=decl_line(r,sha,t)
    for begin,end,orig,oldpath in lineage(r,base,sha,path):
        if begin<=line<end:
            anchor=orig+line-begin
            candidates=[v for v in old['T'] if v['path']==oldpath and decl_line(r,base,v)==anchor]
            if len(candidates)==1:
                return oldpath+'|'+candidates[0]['owner'],'first-parent declaration line'
    if (owner,path) not in old['type'] and not t['parent']:
        # A rename percentage alone can reflect shared license boilerplate.
        # Require one continuous rename chain plus preserved method implementations.
        history=git(r,'log','--first-parent','--diff-merges=first-parent','--follow','-M80%','--format=','--name-status',base+'..'+sha,'--',path).splitlines()
        moves=[v.split('\t') for v in history if v.startswith('R')]
        if moves and not any(v.startswith(('A\t','D\t')) for v in history):
            oldpath=moves[-1][1];types=[q for q in old['T'] if q['path']==oldpath and not q['parent']]
            if len(types)==1:
                def anchors(rev,f,cls):
                    return {(m['name'],m['body_hash']) for m in ex.scan(r,rev)['methods'] if m['path']==f and m['owner']==cls and len(m['tokens'])>=12}
                if len(anchors(base,oldpath,types[0]['owner']) & anchors(sha,path,owner))>=2:
                    return oldpath+'|'+types[0]['owner'],'continuous Git rename with two preserved method bodies'
    return None,'changed or new declaration; lineage unverified'

def bounds(l0,u0,lt,ut):
    low=None if lt is None or u0 is None else len(lt-u0)
    high=None if ut is None or l0 is None else len(ut-l0)
    return low,high,low if low is not None and low==high else None,True if low is not None and low>0 else False if high==0 else None

def qualified_static(r,sha,path,site,focal):
    owner=focal['owner'];simple=owner.split('.')[-1]
    lines=source(r,sha,path)
    # Explicit imported target, sole declaration at this arity, original+revised binding agree.
    return ('import '+owner+';' in [l.strip() for l in lines] and
            re.search(r'\b'+re.escape(simple)+r'\s*\.\s*'+re.escape(site['name'])+r'\s*\(',lines[int(site['line'])-1]) is not None)

# Receiver and argument forms inspected in the integrated source of #3249/#3250.
# The rules recheck the syntax at every revision and require both symbol passes
# to select the same repository declaration. They are an audited subset.
AUDITED={
'addColorSelectedListener':('MainWindowController.java','rawDataFileColorPicker.addColorSelectedListener((newValue) ->','ColorPickerMenuItem rawDataFileColorPicker;'),
'renameGroup':('GroupableTreeView.java','custom.renameGroup(oldName, newName)','instanceof CustomGroupingStrategy<T> custom'),
'moveItem':('GroupableTreeCell.java','ownerTreeView.moveItem(draggedItem.getValue(), targetParent, targetIndex)','GroupableTreeView<T> ownerTreeView;'),
'formatLogRecord':('StartupSplash.java','formatLogRecord(record)','public void publish(final @Nullable LogRecord record)'),
'edit':('MainWindowController.java','featureListsList.edit(selectedItem.getValue())','GroupableTreeView<FeatureList> featureListsList;')}
def audited(r,sha,m,site,b,prior):
    rule=AUDITED.get(m['name'])
    if not rule or m['pr_id'] not in {'4120443798','4112069762'}:return False
    if prior!=m['signature'] or b.get('source')!=m['path'] or b.get('declaring')!=m['owner']:return False
    # Recovery can spell TreeItem<T> differently before its library is available.
    # Join a refined signature only through the unique same-file declaration at
    # this arity and the independently inspected receiver/argument form.
    alternatives=[v for v in tree(sha)['decl'][m['name']] if v['owner']==m['owner'] and (v['arity']==site['arity'] or v['varargs']=='true')]
    if len(alternatives)!=1:return False
    ending,expr,typed=rule
    if not site['path'].endswith('/'+ending):return False
    lines=source(r,sha,site['path'])
    if expr not in lines[int(site['line'])-1] or not any(typed in line for line in lines):return False
    if m['name']=='formatLogRecord':return site['outer']==m['owner'] and site['owner'].startswith('?')
    return b.get('receiver')==m['owner']

def hierarchy(b,m):
    """Receiver-hierarchy relation reported by the bind pass for this focal declaring type."""
    rel=dict(x.rsplit('=',1) for x in (b.get('focal') or '').split(';') if '=' in x)
    return rel.get(m['owner'],'')

def classify(r,sha,m,decl,s,t,b,prev,witness):
    action,why=classify_site(r,sha,m,decl,s,t,b,prev,witness)
    rel=hierarchy(b,m)
    # A compile-time declaration can belong to the focal type only if the static
    # receiver type (or, unqualified, an enclosing class/static import) is that
    # type or a subtype. "no" is emitted only for error-free supertype closures.
    if rel=='no' and action=='accept':return 'possible','conflict: accepted binding but receiver hierarchy excludes focal type'
    if rel=='no' and action=='possible':return 'exclude','resolved receiver/enclosing type hierarchy excludes focal declaring type'
    return action,why

def classify_site(r,sha,m,decl,s,t,b,prev,witness):
    if s['owner']==decl['owner'] and s['path']==decl['path']:return 'exclude','same declaring class'
    if vis(decl['flags'])=='private' and s['outer']!=t['outer']:return 'exclude','outside private lexical nest'
    if decl['varargs']=='false' and decl['arity']!=s['arity']:return 'exclude','incompatible fixed arity'
    # Anonymous and local classes are not denotable outside their enclosing
    # top-level class, so no expression elsewhere can have that static type.
    if t['owner'].startswith('?') and s['outer']!=t['outer']:return 'exclude','focal type anonymous/local; not denotable outside its top-level class'
    if witness:return 'accept','source-inspected receiver at frozen site'
    if audited(r,sha,m,s,b,prev):return 'accept','source-inspected typed receiver/argument pattern with two agreeing bindings'
    if not b:return 'possible','no binding at parse-only offset'
    named=b['signature']==m['signature'];agreement=bool(prev) and prev==b['signature']
    safe=(agreement and b['receiver']==b['declaring'] and bool(b['source']) and b['diagnostic']=='false'
          and b['clean_args']=='true' and b['receiver'] and not b['receiver'].startswith('<'))
    if safe:
        target=b['declaring']
        decls=[v for v in tree(sha)['decl'][s['name']] if v['owner']==target and (v['arity']==s['arity'] or v['varargs']=='true')]
        # Require a unique applicable arity on the exact source receiver.
        if len(decls)==1 and decls[0]['path']==b['source'] and (named or target!=m['owner']):
            return ('accept','exact source receiver and unique arity; agreeing bindings') if named else ('exclude','other exact source receiver and declaration; agreeing bindings')
    if (b['receiver']==b['declaring'] and b['declaring'].startswith(('javafx.','java.')) and not b['source']
        and b['clean_args']=='true' and b['diagnostic']=='false' and b['signature'] and b['declaring']!=m['owner']):
        return 'exclude','exact library receiver and selected library declaration under pinned classpath'
    if named and agreement and 'static' in decl['flags'] and b['source']==m['path'] and qualified_static(r,sha,s['path'],s,m):
        same=[v for v in tree(sha)['decl'][s['name']] if v['owner']==decl['owner'] and (v['arity']==s['arity'] or v['varargs']=='true')]
        if len(same)==1:return 'accept','imported explicit static receiver; sole source overload and agreeing bindings'
    if not b['signature']:return 'possible','unresolved receiver or member'
    if b['diagnostic']=='true' or b['clean_args']=='false':return 'possible','diagnostic or error-typed argument'
    return 'possible','receiver/overload/source binding lacks independent corroboration'

def obstacle(s):
    """Why the first pilot withheld this endpoint, from its own exported fields."""
    if s['external_complete']=='True':return 'certified in pilot 1: '+s['certificate']
    up=set(json.loads(s['possible_external_classes'] or '[]'));obs=set(json.loads(s['external_set'] or '[]'))
    if int(s['plausible_unresolved']):return f"{s['plausible_unresolved']} unresolved same-name invocation(s); {len(up-obs)} upper-bound class(es) not witnessed"
    if not up-obs:return 'all upper-bound classes had resolved edges, but the compilation had errors and no pinned source witness existed'
    return f"{len(up-obs)} upper-bound class(es) whose same-name calls resolved to other declarations; parse-only bound could not exclude them"

def distinct(vals):return json.dumps(sorted(set(vals)),ensure_ascii=False)

def main():
    ms=read('methods');M={m['method_id']:m for m in ms};ss=read('snapshots');P={p['pr_id']:p for p in read('pull_requests')}
    orig_growth={g['method_id']:g for g in read('growth')}
    wit={(w['method_id'],w['sha'],w['path'],w['line']) for w in read('source_witnesses')}
    anchor=next(m for m in ms if m['pr_id']==ANCHOR);examples=[s for s in ss if s['method_id']==anchor['method_id']]
    p=P[ANCHOR];control=next(m for m in ex.scan(repo(p),p['post'])['methods'] if m['name']==CONTROL)
    control=dict(control,method_id='control-resetHealth',pr_id=ANCHOR,origin='validation_control',post=p['post'])
    M[control['method_id']]=control
    ss=ss+[dict(s,method_id=control['method_id'],signature=control['signature'],path=control['path'],start=next(v['line'] for v in tree(s['sha'])['decl'][CONTROL] if v['owner']==control['owner'])) for s in examples]
    observations=[];edges=[];unknown=[];coverage=[];internal={};review=[]
    for s in sorted(ss,key=lambda s:s['sha']):
        mid=s['method_id'];m=M[mid];p=P[m['pr_id']];r=repo(p);sha=s['sha'];d=tree(sha);base=p['post']
        declarations=[v for v in d['decl'][m['name']] if v['path']==s['path'] and v['line']==s['start']]
        assert len(declarations)==1,(mid,sha,declarations);decl=declarations[0];t=d['type'][decl['owner'],decl['path']]
        lower=set();upper=set();lower_ids=set();upper_ids=set();reasons=Counter();excluded=Counter();accepted=Counter();unmapped=0
        owner_access=vis(t['flags']);ancestry=[t['owner']];parent=t['parent']
        while parent:
            pt=d['type'][parent,t['path']];ancestry.append(pt['owner']);parent=pt['parent']
            if vis(pt['flags'])=='private':owner_access='private'
        for site in d['byname'][m['name']]:
            key=site['path'],site['offset'],site['name'];b=d['binding'].get(key,{});prior=original(sha,r).get(key,'')
            action,why=classify(r,sha,m,decl,site,t,b,prior,(mid,sha,site['path'],site['line']) in wit)
            ident='';identity_rule=''
            if action!='exclude':
                local=site['path']+'|'+site['owner'];upper.add(local)
                ident,identity_rule=identify(r,base,sha,site['path'],site['owner'])
                if ident is None:unmapped+=1
                else:upper_ids.add(ident)
                if action=='accept':
                    lower.add(local);accepted[why]+=1
                    if ident is not None:lower_ids.add(ident)
                else:reasons[why]+=1
            elif site['owner']!=decl['owner'] or site['path']!=decl['path']:excluded[why]+=1
            edges.append(dict(method_id=mid,day=s['day'],sha=sha,action=action,reason=why,caller=site['owner'],caller_path=site['path'],offset=site['offset'],arity=site['arity'],baseline_binding=prior,module_binding=b.get('signature',''),receiver=b.get('receiver',''),receiver_hierarchy=hierarchy(b,m),decl_source=b.get('source',''),diagnostic=b.get('diagnostic',''),clean_args=b.get('clean_args',''),class_id=ident,identity_rule=identity_rule,source=link(p,sha,site['path'],site['line'])))
        assert lower<=upper and lower_ids<=upper_ids
        safe=not d['byname']['?'] and d['D'][0]['syntax']=='0' and d['D'][0]['files']==d['D'][0]['parsed'] and s['status']=='present'
        day=int(s['day'])
        internal[mid,day]=(lower_ids,upper_ids if safe and unmapped==0 else None,len(upper) if safe else None)
        observations.append(dict(method_id=mid,origin=m['origin'],day=day,sha=sha,status=s['status'],visibility=vis(decl['flags']),type_access=owner_access,type_chain=distinct(ancestry),outer_type=t['outer'],L=distinct(lower),U=distinct(upper) if safe else '',L_stable=distinct(lower_ids),U_stable=distinct(upper_ids) if safe and not unmapped else '',unmapped_sites=unmapped,uncertainty=json.dumps(reasons),exclusions=json.dumps(excluded),acceptances=json.dumps(accepted),source=link(p,sha,s['path'],s['start'])))
    O={(o['method_id'],o['day']):o for o in observations}
    for mid,m in M.items():
        ld,ud,_=internal[mid,0];binary=[]
        for day in (0,30,60,90,180):
            o=O[mid,day];lt,ut,n=internal[mid,day]
            low,high,count,any_new=bounds(ld,ud,lt,ut)
            # When identities cannot be aligned, cardinality still bounds the maximum.
            if high is None and n is not None:high=n
            if low is None:low=0 if o['status']=='present' else None
            if ud==set():low=len(json.loads(o['L']))
            if day==0:low=high=0
            count=low if low is not None and low==high else None
            any_new=True if low and low>0 else False if high==0 else None
            o.update(min_gained=low,max_gained=high,exact_count=count,any_gain=any_new)
            if day:binary.append(any_new)
        if mid.startswith('control'):continue
        b=O[mid,0];z=O[mid,180];pr=P[m['pr_id']];old=orig_growth[mid]
        original0=next(s for s in ss if s['method_id']==mid and s['day']=='0')
        coverage.append(dict(method_id=mid,repo=pr['repo'],pr=pr['number'],origin=m['origin'],signature=m['signature'],visibility=b['visibility'],type_access=b['type_access'],outer_type=b['outer_type'],visibility_day180=z['visibility'],visibility_changed=any(O[mid,k]['visibility']!=b['visibility'] for k in (30,60,90,180)),baseline_observed=original0['observed_external'],old_exact=old['comparable'],new_exact=z['exact_count'],min_gained=z['min_gained'],max_gained=z['max_gained'],binary=z['any_gain'],ever_gain=True if any(x is True for x in binary) else False if all(x is False for x in binary) else None,source=b['source']))
        if old['comparable']=='False':
            for day in [0,180]:
                o=O[mid,day];s=next(s for s in ss if s['method_id']==mid and int(s['day'])==day)
                unknown.append(dict(method_id=mid,priority='caller-positive' if int(original0['observed_external']) else 'zero witnessed',day=day,old_certificate=s['certificate'],old_observed=s['external_set'],old_upper=s['possible_external_classes'],old_same_name_unresolved=s['plausible_unresolved'],old_obstacle=obstacle(s),exclusions=o['exclusions'],acceptances=o['acceptances'],residual_classes=distinct(set(json.loads(o['U']))-set(json.loads(o['L']))),site_reasons=o['uncertainty'],unmapped_sites=o['unmapped_sites'],source=o['source'],evidence_needed='resolve listed possible-only sites and trace any unmapped type' if o['U']!=o['L'] or o['unmapped_sites'] else 'endpoint resolved'))
    save('coverage_by_method',coverage);save('unknown_reasons',sorted(unknown,key=lambda r:(r['priority'],r['method_id'],r['day'])))
    save('caller_bounds',[o for o in observations if o['origin']!='validation_control'])
    save('control_bounds',[o for o in observations if o['origin']=='validation_control']);save('site_evidence',edges)
    print(Counter((int(c['baseline_observed'])>0,c['new_exact'] is not None) for c in coverage))

if __name__=='__main__':main()
