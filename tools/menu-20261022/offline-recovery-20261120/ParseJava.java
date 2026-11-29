import com.sun.source.util.JavacTask;
import java.nio.file.Path;
import java.util.List;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaFileObject;
import javax.tools.ToolProvider;

/** Syntax only: deliberately does not resolve or initialize Minecraft/Forge classes. */
public final class ParseJava {
    public static void main(String[] args) throws Exception {
        var compiler = ToolProvider.getSystemJavaCompiler();
        var diagnostics = new DiagnosticCollector<JavaFileObject>();
        try (var manager = compiler.getStandardFileManager(diagnostics, null, null)) {
            var input = manager.getJavaFileObjectsFromPaths(
                    java.util.Arrays.stream(args).map(Path::of).toList());
            var task = (JavacTask) compiler.getTask(null, manager, diagnostics,
                    List.of("-proc:none", "--release", "17"), null, input);
            task.parse();
            int errors = 0;
            for (var d : diagnostics.getDiagnostics()) {
                if (d.getKind() == Diagnostic.Kind.ERROR) {
                    errors++;
                    System.out.println(d.getSource().getName() + ":" + d.getLineNumber()
                            + ":" + d.getCode());
                }
            }
            System.out.println("syntax_errors=" + errors);
            if (errors != 0) System.exit(1);
        }
    }
}
