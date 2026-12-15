import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.TypeKind;
import javax.lang.model.util.*;
import javax.tools.*;

/** Reads source using javac's public compiler API. Never loads project processors. */
public class Scan extends TreePathScanner<Void,Void> {
    final Trees trees; final Types types; final Elements elements; final Path root;
    CompilationUnitTree unit; String file, owner="", caller="", pkg="";
    int decisions, nesting, depth;
    Scan(JavacTask task, Path root) {
        trees=Trees.instance(task); types=task.getTypes(); elements=task.getElements(); this.root=root;
    }
    static void row(Object... fields) {
        StringJoiner line=new StringJoiner("\t");
        for(Object f:fields) line.add(Base64.getEncoder().encodeToString(f.toString().getBytes(StandardCharsets.UTF_8)));
        System.out.println(line);
    }
    long start(Tree t){return trees.getSourcePositions().getStartPosition(unit,t);}
    long end(Tree t){return trees.getSourcePositions().getEndPosition(unit,t);}
    long line(long p){return p<0?-1:unit.getLineMap().getLineNumber(p);}
    String signature(ExecutableElement e){
        if(!(e.getEnclosingElement() instanceof TypeElement)) return "";
        TypeElement t=(TypeElement)e.getEnclosingElement();
        StringJoiner args=new StringJoiner(",");
        for(VariableElement p:e.getParameters()) args.add(types.erasure(p.asType()).toString());
        return elements.getBinaryName(t)+"#"+e.getSimpleName()+"("+args+")";
    }
    public Void visitClass(ClassTree t,Void v){
        String prev=owner, prevCaller=caller; Element e=trees.getElement(getCurrentPath());
        owner=e instanceof TypeElement?elements.getBinaryName((TypeElement)e).toString():"";
        caller=owner+"#<initializer>"; super.visitClass(t,v); owner=prev; caller=prevCaller; return null;
    }
    public Void visitMethod(MethodTree t,Void v){
        if(t.getBody()==null || end(t)<0)return null;
        Element e=trees.getElement(getCurrentPath());
        if(!(e instanceof ExecutableElement))return null;
        String old=caller; caller=signature((ExecutableElement)e);
        int d=decisions,n=nesting,h=depth; decisions=1; nesting=0; depth=0;
        scan(t.getBody(),v);
        if(t.getReturnType()!=null){
            try{
                String source=unit.getSourceFile().getCharContent(true).subSequence((int)start(t.getBody()),(int)end(t.getBody())).toString();
                row("M",file,pkg,owner,caller,t.getName(),line(start(t)),line(end(t)-1),e.getModifiers(),t.getParameters().size(),decisions,nesting,source,t.getBody().toString());
            }catch(IOException ex){throw new UncheckedIOException(ex);}
        }
        decisions=d;nesting=n;depth=h;caller=old;return null;
    }
    public Void scan(Tree t,Void v){
        if(t==null)return null;
        boolean nested=false;
        switch(t.getKind()){
        case IF:case FOR_LOOP:case ENHANCED_FOR_LOOP:case WHILE_LOOP:case DO_WHILE_LOOP:case CATCH:case CONDITIONAL_EXPRESSION:
            nested=true;decisions++;break;
        case SWITCH:case SWITCH_EXPRESSION:case TRY:case SYNCHRONIZED:nested=true;break;
        case CONDITIONAL_AND:case CONDITIONAL_OR:decisions++;break;
        case CASE:if(!((CaseTree)t).getExpressions().isEmpty()) decisions++;break;
        default:break;
        }
        if(nested)nesting=Math.max(nesting,++depth);
        Void result=super.scan(t,v);if(nested)depth--;return result;
    }
    void call(Tree t,String name,String kind){
        if(start(t)<0 || end(t)<0 || owner.isEmpty())return;
        Element e=trees.getElement(getCurrentPath());
        String target="";
        if(e instanceof ExecutableElement && e.getKind()==ElementKind.METHOD)
            target=signature((ExecutableElement)e);
        row("C",file,line(start(t)),start(t),pkg,owner,caller,kind,name,target);
    }
    public Void visitMethodInvocation(MethodInvocationTree t,Void v){
        String sel=t.getMethodSelect().toString();String name=sel.substring(sel.lastIndexOf('.')+1);
        if(!name.equals("super")&&!name.equals("this"))call(t,name,"invoke");
        return super.visitMethodInvocation(t,v);
    }
    public Void visitMemberReference(MemberReferenceTree t,Void v){call(t,t.getName().toString(),"reference");return super.visitMemberReference(t,v);}
    public static void main(String[] args)throws Exception{
        Path root=Path.of(args[0]);List<File> files=new ArrayList<>();
        for(String s:Files.readAllLines(Path.of(args[1])))files.add(root.resolve(s).toFile());
        if(files.isEmpty()){row("D",0,0,0,0);return;}
        JavaCompiler compiler=ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> ds=new DiagnosticCollector<>();
        try(StandardJavaFileManager fm=compiler.getStandardFileManager(ds,Locale.ROOT,StandardCharsets.UTF_8)){
            var task=(JavacTask)compiler.getTask(null,fm,ds,List.of("-proc:none","-implicit:none","-classpath",root.resolve("__empty__").toString(),"-sourcepath","","-Xmaxerrs","1000000"),null,fm.getJavaFileObjectsFromFiles(files));
            List<CompilationUnitTree> units=new ArrayList<>();task.parse().forEach(units::add);
            long parse=ds.getDiagnostics().stream().filter(x->x.getKind()==Diagnostic.Kind.ERROR).count();
            task.analyze();Scan s=new Scan(task,root);
            for(var u:units){
                s.unit=u;s.file=root.relativize(Path.of(u.getSourceFile().toUri())).toString();s.pkg=u.getPackageName()==null?"":u.getPackageName().toString();
                s.scan(u,null);
            }
            row("D",files.size(),units.size(),parse,ds.getDiagnostics().stream().filter(x->x.getKind()==Diagnostic.Kind.ERROR).count());
        }
    }
}
