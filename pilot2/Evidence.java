import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.*;
import javax.tools.*;
import java.nio.file.*;
import java.util.*;
import java.nio.charset.StandardCharsets;

/** Two passes: complete lexical site census, then module-scoped attribution.
 *  The bind pass also reports, per site and focal declaring type, whether the
 *  resolved receiver type (or, for an unqualified call, any lexically enclosing
 *  class or static import) is that type or a subtype of it ("sub"), demonstrably
 *  is not ("no"), or cannot be determined from error-free evidence ("?"). */
public class Evidence extends TreePathScanner<Void,Void> {
    Trees trees; JavacTask task; Path root; Set<String> names; boolean bind;
    CompilationUnitTree unit; String file,pkg,owner="",outer="";
    List<Diagnostic<? extends JavaFileObject>> errors;
    Map<String,List<String>> focal=new HashMap<>();
    Map<Element,Boolean> locals=new HashMap<>();
    CharSequence text;
    boolean errorIn(long start,long end){return errors.stream().anyMatch(d->d.getPosition()>=start && d.getPosition()<end);}
    boolean errorIn(Tree t){long a=pos(t),b=trees.getSourcePositions().getEndPosition(unit,t);return a<0||b<0||errorIn(a,b);}
    static final Set<ElementKind> LOCAL=EnumSet.of(ElementKind.LOCAL_VARIABLE,ElementKind.PARAMETER,ElementKind.EXCEPTION_PARAMETER,ElementKind.RESOURCE_VARIABLE,ElementKind.BINDING_VARIABLE);
    /** Record whether an implicitly typed local (var, implicit lambda parameter) has an error-free origin. */
    public Void visitVariable(VariableTree t,Void v){
        if(bind){
            Element e=trees.getElement(getCurrentPath());
            if(e!=null && LOCAL.contains(e.getKind())){
                Tree ty=t.getType();long a=ty==null?-1:pos(ty),b=ty==null?-1:trees.getSourcePositions().getEndPosition(unit,ty);
                boolean implicit=a<0||b<=a||text.subSequence((int)a,(int)b).toString().equals("var");
                boolean ok=true;
                if(implicit){
                    if(t.getInitializer()!=null)ok=!errorIn(t.getInitializer());
                    else{
                        TreePath p=getCurrentPath();
                        while(p!=null && !(p.getLeaf() instanceof MethodTree) && !(p.getLeaf() instanceof ClassTree))p=p.getParentPath();
                        ok=p!=null && !errorIn(p.getLeaf());
                    }
                }
                locals.put(e,ok);
            }
        }
        return super.visitVariable(t,v);
    }
    /** A receiver chain is trusted when its leftmost name is not an implicitly typed local of erroneous origin. */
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
        Element e=trees.getElement(p);
        if(e==null)return false;
        if(!LOCAL.contains(e.getKind()))return true;
        return locals.getOrDefault(e,false);
    }
    /** Supertype closure free of error types and completion failures. */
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
    TypeElement focalType(String owner){
        if(owner.matches(".*\\$\\d.*"))return null;
        try{
            TypeElement e=task.getElements().getTypeElement(owner.replace('$','.'));
            return e!=null && binary(e).equals(owner)?e:null;
        }catch(Throwable x){return null;}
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
                Element e=trees.getElement(p);
                if(e==null)unknown=true;else search.add(e.asType());
            }
        }
        StringJoiner out=new StringJoiner(";");
        for(String o:owners){
            TypeElement fe=focalType(o);String r;
            if(fe==null||!clean(fe.asType(),new HashSet<>()))r="?";
            else{
                boolean sub=false,undetermined=unknown;
                for(TypeMirror t:search){
                    if(!clean(t,new HashSet<>())){undetermined=true;continue;}
                    try{if(task.getTypes().isSubtype(task.getTypes().erasure(t),task.getTypes().erasure(fe.asType())))sub=true;}
                    catch(Throwable x){undetermined=true;}
                }
                r=sub?"sub":undetermined?"?":"no";
            }
            out.add(o+"="+r);
        }
        return out.toString();
    }
    long pos(Tree t){return trees.getSourcePositions().getStartPosition(unit,t);}
    long line(Tree t){return unit.getLineMap().getLineNumber(pos(t));}
    static void row(Object... xs){StringJoiner s=new StringJoiner("\t");for(Object x:xs)s.add(Base64.getEncoder().encodeToString(x.toString().getBytes(StandardCharsets.UTF_8)));System.out.println(s);}
    String binary(Element el){return el instanceof TypeElement ? task.getElements().getBinaryName((TypeElement)el).toString() : "";}
    String type(TypeMirror m){
        if(m==null||m.getKind()==TypeKind.ERROR)return "";
        if(m instanceof DeclaredType d)return binary(d.asElement());
        return m.toString();
    }
    public Void visitClass(ClassTree t,Void v){
        String old=owner,p=outer;Tree parent=getCurrentPath().getParentPath().getLeaf();
        String name=t.getSimpleName().toString();
        if(parent instanceof CompilationUnitTree) owner=(pkg.isEmpty()?"":pkg+".")+name;
        else if(parent instanceof ClassTree && !old.startsWith("?") && !name.isEmpty())owner=old+"$"+name;
        else owner="?"+file+"@"+pos(t);
        outer=parent instanceof CompilationUnitTree?owner:p;
        if(!bind)row("T",file,line(t),owner,outer,old,t.getModifiers().getFlags(),t.getKind());
        super.visitClass(t,v);owner=old;outer=p;return null;
    }
    public Void visitMethod(MethodTree t,Void v){
        if(!bind && names.contains(t.getName().toString()))row("M",file,line(t),owner,t.getName(),t.getParameters().size(),t.getParameters().toString().contains("..."),t.getModifiers().getFlags());
        return super.visitMethod(t,v);
    }
    public Void visitMethodInvocation(MethodInvocationTree t,Void v){
        Tree sel=t.getMethodSelect();
        String name=sel instanceof MemberSelectTree m?m.getIdentifier().toString():sel instanceof IdentifierTree i?i.getName().toString():"?";
        if((names.contains(name)||name.equals("?"))&&pos(t)>=0){
            if(!bind)row("S",file,pos(t),line(t),owner,outer,name,t.getArguments().size());
            else{
                TreePath here=getCurrentPath();
                Element e=trees.getElement(here);
                String sig="",decl="",recv="",src="";boolean cleanArgs=true;
                for(var arg:t.getArguments()){
                    TypeMirror a=trees.getTypeMirror(new TreePath(here,arg));
                    if(a==null||a.getKind()==TypeKind.ERROR)cleanArgs=false;
                }
                if(sel instanceof MemberSelectTree m){
                    TreePath r=new TreePath(new TreePath(here,sel),m.getExpression());
                    recv=type(trees.getTypeMirror(r));
                }else recv=binary(trees.getScope(here).getEnclosingClass());
                if(e instanceof ExecutableElement x && x.getKind()==ElementKind.METHOD){
                    decl=binary(x.getEnclosingElement());StringJoiner pars=new StringJoiner(",");
                    for(var a:x.getParameters())pars.add(task.getTypes().erasure(a.asType()).toString());
                    sig=decl+"#"+name+"("+pars+")";
                    TreePath dp=trees.getPath(e);
                    if(dp!=null)src=root.relativize(Path.of(dp.getCompilationUnit().getSourceFile().toUri())).toString();
                }
                long start=pos(t),end=trees.getSourcePositions().getEndPosition(unit,t);
                boolean diag=errors.stream().anyMatch(d->d.getSource()!=null && d.getSource().toUri().equals(unit.getSourceFile().toUri()) && d.getPosition()>=start && d.getPosition()<end);
                row("B",file,start,line(t),name,sig,recv,decl,src,cleanArgs,diag,relation(here,sel,name));
            }
        }
        return super.visitMethodInvocation(t,v);
    }
    public static void main(String[] args)throws Exception{
        Evidence s=new Evidence();s.bind=args[0].equals("bind");s.root=Path.of(args[1]);s.names=Set.copyOf(Files.readAllLines(Path.of(args[3])));
        var paths=Files.readAllLines(Path.of(args[2])).stream().map(s.root::resolve).toList();
        var c=ToolProvider.getSystemJavaCompiler();var ds=new DiagnosticCollector<JavaFileObject>();
        try(var fm=c.getStandardFileManager(ds,Locale.ROOT,StandardCharsets.UTF_8)){
            var opts=new ArrayList<>(List.of("-proc:none","-implicit:none","-Xmaxerrs","1000000","-classpath",args[4],"-sourcepath",args[5]));
            if(s.bind){
                opts.addAll(List.of("--release",args[6]));
                for(String l:Files.readAllLines(Path.of(args[7]))){
                    String[] kv=l.split("\t");
                    if(kv.length==2)s.focal.computeIfAbsent(kv[0],k->new ArrayList<>()).add(kv[1]);
                }
            }
            s.task=(JavacTask)c.getTask(null,fm,ds,opts,null,fm.getJavaFileObjectsFromPaths(paths));
            s.trees=Trees.instance(s.task);var units=new ArrayList<CompilationUnitTree>();
            s.task.parse().forEach(units::add);long syntax=ds.getDiagnostics().stream().filter(d->d.getKind()==Diagnostic.Kind.ERROR).count();
            if(s.bind)s.task.analyze();
            s.errors=ds.getDiagnostics().stream().filter(d->d.getKind()==Diagnostic.Kind.ERROR).toList();
            var byfile=new HashMap<String,List<Diagnostic<? extends JavaFileObject>>>();
            for(var d:s.errors)if(d.getSource()!=null)byfile.computeIfAbsent(d.getSource().toUri().toString(),k->new ArrayList<>()).add(d);
            int all=s.errors.size();
            for(var u:units){
                s.unit=u;s.pkg=u.getPackageName()==null?"":u.getPackageName().toString();s.file=s.root.relativize(Path.of(u.getSourceFile().toUri())).toString();
                s.errors=byfile.getOrDefault(u.getSourceFile().toUri().toString(),List.of());
                s.text=u.getSourceFile().getCharContent(true);s.locals.clear();s.scan(u,null);
            }
            row("D",paths.size(),units.size(),syntax,all);
        }
    }
}
