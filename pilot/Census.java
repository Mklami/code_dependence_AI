import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.nio.file.*;
import java.util.*;
import java.io.*;
import javax.tools.*;

/** Parse-only upper bound on caller classes, independent of javac attribution. */
public class Census extends TreePathScanner<Void,Void> {
    Set<String> names;
    String owner="", pkg="", file="";
    CompilationUnitTree unit;
    Trees trees;
    Census(JavacTask t, Set<String> names){this.names=names;trees=Trees.instance(t);}
    public Void visitClass(ClassTree t,Void v){
        String previous=owner;
        Tree parent=getCurrentPath().getParentPath().getLeaf();
        if(parent instanceof CompilationUnitTree)
            owner=(pkg.isEmpty()?"":pkg+".")+t.getSimpleName();
        else if(parent instanceof ClassTree && !previous.startsWith("?") && t.getSimpleName().length()>0)
            owner=previous+"$"+t.getSimpleName();
        else owner="?"+file+"@"+trees.getSourcePositions().getStartPosition(unit,t);
        super.visitClass(t,v);owner=previous;return null;
    }
    public Void visitMethodInvocation(MethodInvocationTree t,Void v){
        Tree s=t.getMethodSelect();
        String name=s instanceof IdentifierTree ? ((IdentifierTree)s).getName().toString() :
                    s instanceof MemberSelectTree ? ((MemberSelectTree)s).getIdentifier().toString() : "?";
        if(names.contains(name)||name.equals("?"))
            Scan.row("site",name,owner,file,trees.getSourcePositions().getStartPosition(unit,t));
        return super.visitMethodInvocation(t,v);
    }
    public static void main(String[] args)throws Exception{
        Path root=Path.of(args[0]);var files=Files.readAllLines(Path.of(args[1]));
        var names=new HashSet<>(Files.readAllLines(Path.of(args[2])));
        var compiler=ToolProvider.getSystemJavaCompiler();var ds=new DiagnosticCollector<JavaFileObject>();
        try(var fm=compiler.getStandardFileManager(ds,Locale.ROOT,java.nio.charset.StandardCharsets.UTF_8)){
            var task=(JavacTask)compiler.getTask(null,fm,ds,List.of("-proc:none","-Xmaxerrs","1000000"),null,
                fm.getJavaFileObjectsFromPaths(files.stream().map(root::resolve).toList()));
            var scanner=new Census(task,names);int count=0;
            for(var u:task.parse()){
                count++;scanner.unit=u;scanner.pkg=u.getPackageName()==null?"":u.getPackageName().toString();
                scanner.file=root.relativize(Path.of(u.getSourceFile().toUri())).toString();scanner.scan(u,null);
            }
            Scan.row("coverage",count,ds.getDiagnostics().stream().filter(x->x.getKind()==Diagnostic.Kind.ERROR).count());
        }
    }
}
