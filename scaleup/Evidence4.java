import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.*;
import javax.tools.*;
import java.nio.file.*;
import java.util.*;
import java.nio.charset.StandardCharsets;

/** Scale-up evidence collector (Evidence3 + syntax-tree triviality, rows M.trivial and Z).
 *  Pilot-3 evidence collector (javac public API, -proc:none, no project code runs).
 *  parse: whole-tree parse-only inventory: types (T), concrete methods with metrics (M), invocation
 *         sites of wanted names (S), method references of wanted names (R).
 *  bind:  module-scoped attribution of the listed files: bindings (B) with the selected declaration's
 *         source line and the receiver-hierarchy relation to each focal type, and override evidence (O)
 *         for declarations of wanted names.
 *  Anonymous and local classes are named Enclosing$N / Enclosing$NName in source order (an approximation
 *  of javac binary names) and are marked non-denotable. */
public class Evidence4 extends TreePathScanner<Void,Void> {
    Trees trees; JavacTask task; Path root; Set<String> names; boolean bind, allBodies;
    CompilationUnitTree unit; String file,pkg,owner="",outer=""; boolean denotable=true;
    Map<String,Integer> counters=new HashMap<>();
    List<Diagnostic<? extends JavaFileObject>> errors=List.of();
    Map<String,List<String>> focal=new HashMap<>();
    Map<Element,Boolean> locals=new HashMap<>();
    CharSequence text;
    int decisions,nesting,depth;

    long pos(Tree t){return trees.getSourcePositions().getStartPosition(unit,t);}
    long end(Tree t){return trees.getSourcePositions().getEndPosition(unit,t);}
    long line(Tree t){long p=pos(t);return p<0?-1:unit.getLineMap().getLineNumber(p);}
    static void row(Object... xs){StringJoiner s=new StringJoiner("\t");for(Object x:xs)s.add(Base64.getEncoder().encodeToString(String.valueOf(x).getBytes(StandardCharsets.UTF_8)));System.out.println(s);}
    String binary(Element el){return el instanceof TypeElement ? task.getElements().getBinaryName((TypeElement)el).toString() : "";}
    String type(TypeMirror m){
        if(m==null||m.getKind()==TypeKind.ERROR)return "";
        if(m instanceof DeclaredType d)return binary(d.asElement());
        return m.toString();
    }
    boolean errorIn(long a,long b){for(var d:errors)if(d.getPosition()>=a&&d.getPosition()<b)return true;return false;}
    boolean errorIn(Tree t){long a=pos(t),b=end(t);return a<0||b<0||errorIn(a,b);}

    // ------------------------------------------------------------------ types
    public Void visitClass(ClassTree t,Void v){
        String old=owner,oldOuter=outer;boolean oldDen=denotable;Tree parent=getCurrentPath().getParentPath().getLeaf();
        String name=t.getSimpleName().toString();
        if(parent instanceof CompilationUnitTree){owner=(pkg.isEmpty()?"":pkg+".")+name;outer=owner;denotable=true;}
        else if(parent instanceof ClassTree && !name.isEmpty()){owner=old+"$"+name;}
        else{int n=counters.merge(old,1,Integer::sum);owner=old+"$"+n+name;denotable=false;}
        if(!bind){
            StringJoiner sup=new StringJoiner(",");
            if(t.getExtendsClause()!=null)sup.add(t.getExtendsClause().toString());
            for(var i:t.getImplementsClause())sup.add(i.toString());
            row("T",file,line(t),owner,outer,parent instanceof ClassTree?old:(parent instanceof CompilationUnitTree?"":old),t.getModifiers().getFlags(),t.getKind(),denotable,sup);
        }
        super.visitClass(t,v);owner=old;outer=oldOuter;denotable=oldDen;return null;
    }

    // ------------------------------------------------------------------ methods
    static String erase(String s){
        s=s.replaceAll("@[\\w.]+(\\([^)]*\\))?\\s*","");
        String prev;do{prev=s;s=s.replaceAll("<[^<>]*>","");}while(!s.equals(prev));
        return s.replace("...","[]").replaceAll("\\s+","");
    }
    public Void visitMethod(MethodTree t,Void v){
        String name=t.getName().toString();
        if(!bind && t.getBody()!=null && t.getReturnType()!=null && pos(t)>=0 && end(t)>=0){
            int d=decisions,n=nesting,h=depth;decisions=1;nesting=0;depth=0;
            scan(t.getBody(),v);
            StringJoiner ps=new StringJoiner(",");boolean varargs=false;
            for(var p:t.getParameters()){String ty=p.getType()==null?"?":p.getType().toString();long pa=pos(p),pb=end(p);if(pa>=0&&pb>pa&&text.subSequence((int)pa,(int)pb).toString().contains("..."))varargs=true;ps.add(erase(ty));}
            String body="";
            if(allBodies||names.contains(name)){
                long a=pos(t.getBody()),b=end(t.getBody());
                if(a>=0&&b>=a)body=text.subSequence((int)a,(int)b).toString();
            }
            row("M",file,line(t),unit.getLineMap().getLineNumber(end(t)-1),owner,name,ps,t.getParameters().size(),varargs,t.getModifiers().getFlags(),decisions,nesting,body,trivial(t,null),t.getReturnType());
            decisions=d;nesting=n;depth=h;
            // nested classes inside the body were already visited by scan(); do not visit twice
            return null;
        }
        if(bind && names.contains(name) && t.getBody()!=null){override(t);if(t.getReturnType()!=null)row("Z",file,line(t),owner,name,trivial(t,getCurrentPath()));}
        return super.visitMethod(t,v);
    }
    public Void scan(Tree t,Void v){
        if(t==null)return null;
        boolean nested=false;
        switch(t.getKind()){
        case IF:case FOR_LOOP:case ENHANCED_FOR_LOOP:case WHILE_LOOP:case DO_WHILE_LOOP:case CATCH:case CONDITIONAL_EXPRESSION:nested=true;decisions++;break;
        case SWITCH:case SWITCH_EXPRESSION:case TRY:case SYNCHRONIZED:nested=true;break;
        case CONDITIONAL_AND:case CONDITIONAL_OR:decisions++;break;
        case CASE:if(!((CaseTree)t).getExpressions().isEmpty())decisions++;break;
        default:break;
        }
        if(nested)nesting=Math.max(nesting,++depth);
        Void r=super.scan(t,v);if(nested)depth--;return r;
    }
    void override(MethodTree t){
        Element e=trees.getElement(getCurrentPath());
        if(!(e instanceof ExecutableElement x)||!(x.getEnclosingElement() instanceof TypeElement te))return;
        Set<String> over=new TreeSet<>(),closure=new TreeSet<>();boolean[] clean={true};
        Deque<TypeMirror> work=new ArrayDeque<>(List.of(te.asType()));Set<String> seen=new HashSet<>();
        while(!work.isEmpty()){
            TypeMirror cur=work.pop();
            try{
                for(TypeMirror s:task.getTypes().directSupertypes(cur)){
                    if(s.getKind()==TypeKind.ERROR||!(s instanceof DeclaredType ds)){if(s.getKind()==TypeKind.ERROR)clean[0]=false;continue;}
                    TypeElement se=(TypeElement)ds.asElement();String bn=binary(se);
                    if(!seen.add(bn))continue;
                    closure.add(bn);
                    for(Element mem:se.getEnclosedElements())
                        if(mem.getKind()==ElementKind.METHOD && mem.getSimpleName().contentEquals(x.getSimpleName()) && task.getElements().overrides(x,(ExecutableElement)mem,te))over.add(bn);
                    work.push(s);
                }
            }catch(Throwable ex){clean[0]=false;}
        }
        boolean annotated=t.getModifiers().getAnnotations().stream().anyMatch(a->a.getAnnotationType().toString().equals("Override")||a.getAnnotationType().toString().equals("java.lang.Override"));
        row("O",file,line(t),binary(te),t.getName(),String.join(",",over),String.join(",",closure),clean[0],annotated);
    }


    // ------------------------------------------------------------------ triviality (protocol v1, section 3)
    static Tree strip(Tree e){while(e instanceof ParenthesizedTree p)e=p.getExpression();return e;}
    ClassTree enclosingClass(){for(TreePath p=getCurrentPath();p!=null;p=p.getParentPath())if(p.getLeaf() instanceof ClassTree c)return c;return null;}
    VariableTree declaredField(String n){
        ClassTree c=enclosingClass();if(c==null)return null;
        for(Tree m:c.getMembers())if(m instanceof VariableTree v&&v.getName().contentEquals(n))return v;
        return null;
    }
    static boolean literal(Tree e){
        e=strip(e);
        if(e instanceof LiteralTree)return true;
        if(e instanceof UnaryTree u&&(u.getKind()==Tree.Kind.UNARY_MINUS||u.getKind()==Tree.Kind.UNARY_PLUS))return strip(u.getExpression()) instanceof LiteralTree;
        return false;
    }
    /** Returns trivial:<reason> | nontrivial | unresolved:<reason>. path!=null enables javac resolution (bind mode). */
    String trivial(MethodTree t,TreePath mpath){
        List<Tree> st=new ArrayList<>();
        for(StatementTree x:t.getBody().getStatements())if(!(x instanceof EmptyStatementTree))st.add(x);
        if(st.isEmpty())return "trivial:empty body";
        if(st.size()>1)return "nontrivial";
        Tree only=st.get(0);
        Set<String> params=new HashSet<>();for(var p:t.getParameters())params.add(p.getName().toString());
        if(only instanceof ReturnTree r){
            if(r.getExpression()==null)return "trivial:empty body";
            Tree e=strip(r.getExpression());
            if(literal(e))return "trivial:literal";
            if(e instanceof IdentifierTree id){
                String n=id.getName().toString();
                if(params.contains(n))return "nontrivial";
                if(mpath!=null)return resolved(new TreePath(new TreePath(new TreePath(mpath,t.getBody()),r),r.getExpression()),"getter");
                VariableTree f=declaredField(n);
                if(f!=null){
                    if(f.getModifiers().getFlags().contains(Modifier.STATIC)&&f.getModifiers().getFlags().contains(Modifier.FINAL)&&f.getInitializer()!=null&&literal(f.getInitializer()))return "trivial:constant";
                    return "trivial:getter";
                }
                return "unresolved:identifier not declared in the declaring class";
            }
            if(e instanceof MemberSelectTree ms){
                Tree q=strip(ms.getExpression());
                if(q instanceof IdentifierTree qi&&qi.getName().contentEquals("this")){
                    if(mpath!=null)return resolved(new TreePath(new TreePath(new TreePath(mpath,t.getBody()),r),r.getExpression()),"getter");
                    return declaredField(ms.getIdentifier().toString())!=null?"trivial:getter":"unresolved:this-field not declared in the declaring class";
                }
                if(mpath!=null)return resolved(new TreePath(new TreePath(new TreePath(mpath,t.getBody()),r),r.getExpression()),"constant-only");
                return "unresolved:qualified name (constant?)";
            }
            return "nontrivial";
        }
        if(only instanceof ExpressionStatementTree es&&strip(es.getExpression()) instanceof AssignmentTree a&&t.getParameters().size()==1){
            String p=t.getParameters().get(0).getName().toString();
            Tree rhs=strip(a.getExpression()),lhs=strip(a.getVariable());
            if(!(rhs instanceof IdentifierTree ri)||!ri.getName().contentEquals(p))return "nontrivial";
            String field=null;
            if(lhs instanceof MemberSelectTree ms&&strip(ms.getExpression()) instanceof IdentifierTree qi&&qi.getName().contentEquals("this"))field=ms.getIdentifier().toString();
            else if(lhs instanceof IdentifierTree li&&!li.getName().contentEquals(p))field=li.getName().toString();
            if(field==null)return "nontrivial";
            if(mpath!=null){
                Element el=trees.getElement(new TreePath(new TreePath(new TreePath(new TreePath(mpath,t.getBody()),es),es.getExpression()),a.getVariable()));
                Element owner=trees.getElement(mpath)==null?null:trees.getElement(mpath).getEnclosingElement();
                if(el==null||owner==null)return "unresolved:setter target unresolved";
                return el.getKind()==ElementKind.FIELD&&el.getEnclosingElement().equals(owner)?"trivial:setter":"nontrivial";
            }
            return declaredField(field)!=null?"trivial:setter":"unresolved:setter field not declared in the declaring class";
        }
        return "nontrivial";
    }
    String resolved(TreePath ep,String kind){
        Element el;try{el=trees.getElement(ep);}catch(Throwable x){el=null;}
        if(el==null)return "unresolved:name not resolved by javac";
        if(el instanceof VariableElement v){
            Object c=null;try{c=v.getConstantValue();}catch(Throwable x){}
            if(c!=null)return "trivial:constant";
            if(kind.equals("getter")&&v.getKind()==ElementKind.FIELD){
                Element m=null;for(TreePath p=ep;p!=null;p=p.getParentPath())if(p.getLeaf() instanceof MethodTree){m=trees.getElement(p);break;}
                if(m!=null&&v.getEnclosingElement().equals(m.getEnclosingElement()))return "trivial:getter";
            }
        }
        return "nontrivial";
    }

    // ------------------------------------------------------------------ calls
    public Void visitMemberReference(MemberReferenceTree t,Void v){
        if(!bind && names.contains(t.getName().toString()))row("R",file,line(t),owner,t.getName());
        return super.visitMemberReference(t,v);
    }
    public Void visitMethodInvocation(MethodInvocationTree t,Void v){
        Tree sel=t.getMethodSelect();
        String name=sel instanceof MemberSelectTree m?m.getIdentifier().toString():sel instanceof IdentifierTree i?i.getName().toString():"?";
        if((names.contains(name)||name.equals("?"))&&pos(t)>=0){
            if(!bind)row("S",file,pos(t),line(t),owner,outer,name,t.getArguments().size());
            else bindSite(t,sel,name);
        }
        return super.visitMethodInvocation(t,v);
    }
    static final Set<ElementKind> LOCAL=EnumSet.of(ElementKind.LOCAL_VARIABLE,ElementKind.PARAMETER,ElementKind.EXCEPTION_PARAMETER,ElementKind.RESOURCE_VARIABLE,ElementKind.BINDING_VARIABLE);
    public Void visitVariable(VariableTree t,Void v){
        if(bind){
            Element e=trees.getElement(getCurrentPath());
            if(e!=null && LOCAL.contains(e.getKind())){
                Tree ty=t.getType();long a=ty==null?-1:pos(ty),b=ty==null?-1:end(ty);
                boolean implicit=a<0||b<=a||text.subSequence((int)a,(int)b).toString().equals("var");
                boolean ok=true;
                if(implicit){
                    if(t.getInitializer()!=null)ok=!errorIn(t.getInitializer());
                    else{TreePath p=getCurrentPath();while(p!=null&&!(p.getLeaf() instanceof MethodTree)&&!(p.getLeaf() instanceof ClassTree))p=p.getParentPath();ok=p!=null&&!errorIn(p.getLeaf());}
                }
                locals.put(e,ok);
            }
        }
        return super.visitVariable(t,v);
    }
    boolean trustedRoot(Tree r){
        while(true){
            if(r instanceof MemberSelectTree m)r=m.getExpression();
            else if(r instanceof MethodInvocationTree mi)r=mi.getMethodSelect();
            else if(r instanceof ParenthesizedTree pt)r=pt.getExpression();
            else if(r instanceof ArrayAccessTree aa)r=aa.getExpression();
            else break;
        }
        if(!(r instanceof IdentifierTree))return true;
        TreePath p=TreePath.getPath(unit,r);if(p==null)return false;
        Element e=trees.getElement(p);if(e==null)return false;
        if(!LOCAL.contains(e.getKind()))return true;
        return locals.getOrDefault(e,false);
    }
    boolean clean(TypeMirror t,Set<String> seen){
        try{
            if(t==null||t.getKind()==TypeKind.ERROR)return false;
            if(t instanceof TypeVariable tv)return clean(tv.getUpperBound(),seen);
            if(t instanceof IntersectionType it){for(var b:it.getBounds())if(!clean(b,seen))return false;return true;}
            if(!(t instanceof DeclaredType d))return t.getKind().isPrimitive()||t.getKind()==TypeKind.ARRAY||t.getKind()==TypeKind.NULL;
            if(!seen.add(binary(d.asElement())))return true;
            for(var s:task.getTypes().directSupertypes(t))if(!clean(s,seen))return false;
            return true;
        }catch(Throwable x){return false;}
    }
    TypeElement focalType(String o){
        if(o.matches(".*\\$\\d.*"))return null;
        try{TypeElement e=task.getElements().getTypeElement(o.replace('$','.'));return e!=null&&binary(e).equals(o)?e:null;}catch(Throwable x){return null;}
    }
    String relation(TreePath here,Tree sel,String name){
        List<String> owners=focal.getOrDefault(name,List.of());
        if(owners.isEmpty())return "";
        List<TypeMirror> search=new ArrayList<>();boolean unknown=false;
        if(sel instanceof MemberSelectTree m){
            TreePath rp=new TreePath(new TreePath(here,sel),m.getExpression());
            if(errorIn(m.getExpression())||!trustedRoot(m.getExpression()))unknown=true;
            else search.add(trees.getTypeMirror(rp));
        }else{
            for(ImportTree imp:unit.getImports()){
                if(!imp.isStatic()||!(imp.getQualifiedIdentifier() instanceof MemberSelectTree q))continue;
                String id=q.getIdentifier().toString();
                if(!id.equals(name)&&!id.equals("*"))continue;
                TypeElement te=task.getElements().getTypeElement(q.getExpression().toString());
                if(te==null)unknown=true;else search.add(te.asType());
            }
            for(TreePath p=here;p!=null;p=p.getParentPath())if(p.getLeaf() instanceof ClassTree){
                Element e=trees.getElement(p);if(e==null)unknown=true;else search.add(e.asType());
            }
        }
        StringJoiner out=new StringJoiner(";");
        for(String o:owners){
            TypeElement fe=focalType(o);String r;
            if(fe==null||!clean(fe.asType(),new HashSet<>()))r="?";
            else{
                boolean sub=false,und=unknown;
                for(TypeMirror t:search){
                    if(!clean(t,new HashSet<>())){und=true;continue;}
                    try{if(task.getTypes().isSubtype(task.getTypes().erasure(t),task.getTypes().erasure(fe.asType())))sub=true;}catch(Throwable x){und=true;}
                }
                r=sub?"sub":und?"?":"no";
            }
            out.add(o+"="+r);
        }
        return out.toString();
    }
    void bindSite(MethodInvocationTree t,Tree sel,String name){
        TreePath here=getCurrentPath();Element e=trees.getElement(here);
        String sig="",decl="",recv="",src="";long declLine=-1;boolean cleanArgs=true;
        for(var arg:t.getArguments()){TypeMirror a=trees.getTypeMirror(new TreePath(here,arg));if(a==null||a.getKind()==TypeKind.ERROR)cleanArgs=false;}
        if(sel instanceof MemberSelectTree m){recv=type(trees.getTypeMirror(new TreePath(new TreePath(here,sel),m.getExpression())));}
        else recv=binary(trees.getScope(here).getEnclosingClass());
        if(e instanceof ExecutableElement x && x.getKind()==ElementKind.METHOD){
            decl=binary(x.getEnclosingElement());StringJoiner pars=new StringJoiner(",");
            for(var a:x.getParameters())pars.add(task.getTypes().erasure(a.asType()).toString());
            sig=decl+"#"+name+"("+pars+")";
            TreePath dp=trees.getPath(e);
            if(dp!=null){
                CompilationUnitTree cu=dp.getCompilationUnit();
                src=root.relativize(Path.of(cu.getSourceFile().toUri())).toString();
                long p=trees.getSourcePositions().getStartPosition(cu,dp.getLeaf());
                if(p>=0)declLine=cu.getLineMap().getLineNumber(p);
            }
        }
        long a=pos(t),b=end(t);
        row("B",file,a,line(t),name,sig,recv,decl,src,declLine,cleanArgs,errorIn(a,b),relation(here,sel,name));
    }

    public static void main(String[] args)throws Exception{
        // args: mode root listing names owners classpath sourcepath release bodies
        Evidence4 s=new Evidence4();s.bind=args[0].equals("bind");s.root=Path.of(args[1]);
        s.names=new HashSet<>(Files.readAllLines(Path.of(args[3])));s.allBodies=args.length>8&&args[8].equals("all");
        for(String l:Files.readAllLines(Path.of(args[4]))){String[] kv=l.split("\t");if(kv.length==2)s.focal.computeIfAbsent(kv[0],k->new ArrayList<>()).add(kv[1]);}
        var paths=Files.readAllLines(Path.of(args[2])).stream().filter(x->!x.isEmpty()).map(s.root::resolve).toList();
        if(paths.isEmpty()){row("D",0,0,0,0);return;}
        var c=ToolProvider.getSystemJavaCompiler();var ds=new DiagnosticCollector<JavaFileObject>();
        try(var fm=c.getStandardFileManager(ds,Locale.ROOT,StandardCharsets.UTF_8)){
            var opts=new ArrayList<>(List.of("-proc:none","-implicit:none","-Xmaxerrs","10000000","-classpath",args[5],"-sourcepath",args[6]));
            if(s.bind)opts.addAll(List.of("--release",args[7]));
            s.task=(JavacTask)c.getTask(null,fm,ds,opts,null,fm.getJavaFileObjectsFromPaths(paths));
            s.trees=Trees.instance(s.task);var units=new ArrayList<CompilationUnitTree>();
            s.task.parse().forEach(units::add);
            long syntax=ds.getDiagnostics().stream().filter(d->d.getKind()==Diagnostic.Kind.ERROR).count();
            if(s.bind)s.task.analyze();
            var all=ds.getDiagnostics().stream().filter(d->d.getKind()==Diagnostic.Kind.ERROR).toList();
            var byfile=new HashMap<String,List<Diagnostic<? extends JavaFileObject>>>();
            for(var d:all)if(d.getSource()!=null)byfile.computeIfAbsent(d.getSource().toUri().toString(),k->new ArrayList<>()).add(d);
            for(var u:units){
                s.unit=u;s.pkg=u.getPackageName()==null?"":u.getPackageName().toString();
                s.file=s.root.relativize(Path.of(u.getSourceFile().toUri())).toString();
                s.errors=byfile.getOrDefault(u.getSourceFile().toUri().toString(),List.of());
                s.text=u.getSourceFile().getCharContent(true);s.locals.clear();s.counters.clear();
                s.scan(u,null);
            }
            row("D",paths.size(),units.size(),syntax,all.size());
        }
    }
}
