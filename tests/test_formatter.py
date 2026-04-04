 (cd "$(git rev-parse --show-toplevel)" && git apply --3way <<'EOF' 
diff --git a/tests/test_formatter.py b/tests/test_formatter.py
new file mode 100644
index 0000000000000000000000000000000000000000..b5b5fd5e66ebd8c0a2c1a8a0e7bdfa630ee9d28b
--- /dev/null
+++ b/tests/test_formatter.py
@@ -0,0 +1,134 @@
+import io
+import tempfile
+import unittest
+from contextlib import redirect_stdout
+from pathlib import Path
+
+from formatter import AutoCodeFormatter, FormatterConfig, compute_format_metrics, main
+
+
+CPP_SNIPPET = r'''
+#include          <bits/stdc++.h>
+#include     "./kii"
+using namespace        std;
+using std::cout;
+int par[505];
+int find(int x){return par[x]==x?x:par[x]=find(par[x]);}
+void unite(int a,int b){par[find(a)]=find(b);}
+int main(){srand(time(0));int t=5;cout<<t<<"\n";while(t--){
+// n=nodes, m=edges, k=strings, q=queries, R=grid rows, C=grid cols
+int n=rand()%10+3,m=rand()%15+n-1,k=rand()%5+1,q=rand()%10+1,R=rand()%5+2,C=rand()%5+2;
+for(int i=1;i<=n;i++)par[i]=i;
+cout<<n<<" "<<m<<" "<<k<<" "<<q<<" "<<R<<" "<<C<<"\n";
+}
+return 0;}
+'''
+
+
+class FormatterTests(unittest.TestCase):
+    def setUp(self) -> None:
+        self.formatter = AutoCodeFormatter(FormatterConfig(indent_size=4))
+
+    def test_basic_formatting(self) -> None:
+        src = "int main(){int x=1;if(x>0){x=x+1;}return x;}"
+        expected = (
+            "int main() {\n"
+            "    int x = 1;\n"
+            "    if (x > 0) {\n"
+            "        x = x + 1;\n"
+            "    }\n"
+            "    return x;\n"
+            "}\n"
+        )
+        self.assertEqual(self.formatter.format_code(src), expected)
+
+    def test_unbalanced_braces(self) -> None:
+        src = "int main(){ if(x){ return 1; }"
+        with self.assertRaises(ValueError):
+            self.formatter.format_code(src)
+
+    def test_cpp_snippet_formatting_and_semantic_analysis(self) -> None:
+        formatted = self.formatter.format_code(CPP_SNIPPET)
+        self.assertIn("#include <bits/stdc++.h>", formatted)
+        self.assertIn("using namespace std;", formatted)
+        self.assertIn("while (t--) {", formatted)
+        self.assertIn("cout << t << \"\\n\";", formatted)
+
+        loops, semantics = self.formatter.analyze_cpp_semantics(CPP_SNIPPET)
+        loop_kinds = {loop.kind for loop in loops}
+        semantic_kinds = {semantic.kind for semantic in semantics}
+
+        self.assertIn("while_loop", loop_kinds)
+        self.assertIn("for_loop", loop_kinds)
+        self.assertIn("dsu_unite", semantic_kinds)
+        self.assertIn("random_gen", semantic_kinds)
+
+    def test_nlp_annotation_mode(self) -> None:
+        annotated = self.formatter.format_with_annotations(CPP_SNIPPET)
+        self.assertIn("// [NLP] loop:while_loop", annotated)
+        self.assertIn("// [NLP] semantic:random_gen", annotated)
+
+    def test_stack_block_detection(self) -> None:
+        src = "int main(){if(x){for(int i=0;i<3;i++){x++;}}else{x--;}}"
+        blocks = self.formatter.detect_code_blocks(src)
+        kinds = [block.kind for block in blocks]
+        self.assertIn("function", kinds)
+        self.assertIn("if", kinds)
+        self.assertIn("for", kinds)
+        self.assertIn("else", kinds)
+
+    def test_edge_case_spacing_ternary_and_indexing(self) -> None:
+        src = "int f(int x,int i){return arr[ i ]==x?arr[i]:arr[ i+1 ];}"
+        formatted = self.formatter.format_code(src)
+        self.assertIn("arr[i] == x ? arr[i] : arr[i + 1];", formatted)
+
+    def test_metrics_and_check_mode(self) -> None:
+        original = "int main(){return 0;}"
+        formatted = self.formatter.format_code(original)
+        metrics = compute_format_metrics(original, formatted)
+        self.assertGreaterEqual(metrics["changed_lines"], 1)
+
+        with tempfile.TemporaryDirectory() as temp_dir:
+            test_file = Path(temp_dir) / "sample.cpp"
+            test_file.write_text(original, encoding="utf-8")
+            exit_code = main([str(test_file), "--check"])
+            self.assertEqual(exit_code, 2)
+
+    def test_stdin_feature(self) -> None:
+        src = "int main(){return 0;}"
+        stdin_backup = io.StringIO(src)
+        output = io.StringIO()
+        import sys
+
+        original_stdin = sys.stdin
+        try:
+            sys.stdin = stdin_backup
+            with redirect_stdout(output):
+                exit_code = main(["--stdin"])
+        finally:
+            sys.stdin = original_stdin
+
+        self.assertEqual(exit_code, 0)
+        self.assertIn("int main() {", output.getvalue())
+
+    def test_no_merge_conflict_markers_in_project_files(self) -> None:
+        tracked_files = [
+            Path("formatter.py"),
+            Path("README.md"),
+            Path("requirements.txt"),
+            Path("tests/test_formatter.py"),
+            Path("aa.ipynb"),
+        ]
+        markers = ("<<<" + "<<<<", "====" + "===", ">>>>" + ">>>")
+        for file_path in tracked_files:
+            text = file_path.read_text(encoding="utf-8")
+            for marker in markers:
+                self.assertNotIn(
+                    marker,
+                    text,
+                    msg=f"Found merge conflict marker {marker!r} in {file_path}",
+                )
+
+
+if __name__ == "__main__":
+    unittest.main()
 
EOF
)