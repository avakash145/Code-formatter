import unittest

from formatter import AutoCodeFormatter, FormatterConfig


CPP_SNIPPET = r'''
#include          <bits/stdc++.h>
#include     "./kii"
using namespace        std;
using std::cout;
int par[505];
int find(int x){return par[x]==x?x:par[x]=find(par[x]);}
void unite(int a,int b){par[find(a)]=find(b);}
int main(){srand(time(0));int t=5;cout<<t<<"\n";while(t--){
// n=nodes, m=edges, k=strings, q=queries, R=grid rows, C=grid cols
int n=rand()%10+3,m=rand()%15+n-1,k=rand()%5+1,q=rand()%10+1,R=rand()%5+2,C=rand()%5+2;
for(int i=1;i<=n;i++)par[i]=i;
cout<<n<<" "<<m<<" "<<k<<" "<<q<<" "<<R<<" "<<C<<"\n";
}
return 0;}
'''


class FormatterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.formatter = AutoCodeFormatter(FormatterConfig(indent_size=4))

    def test_basic_formatting(self) -> None:
        src = "int main(){int x=1;if(x>0){x=x+1;}return x;}"
        expected = (
            "int main() {\n"
            "    int x = 1;\n"
            "    if (x > 0) {\n"
            "        x = x + 1;\n"
            "    }\n"
            "    return x;\n"
            "}\n"
        )
        self.assertEqual(self.formatter.format_code(src), expected)

    def test_unbalanced_braces(self) -> None:
        src = "int main(){ if(x){ return 1; }"
        with self.assertRaises(ValueError):
            self.formatter.format_code(src)

    def test_cpp_snippet_formatting_and_semantic_analysis(self) -> None:
        formatted = self.formatter.format_code(CPP_SNIPPET)
        self.assertIn("#include <bits/stdc++.h>", formatted)
        self.assertIn("using namespace std;", formatted)
        self.assertIn("while (t--) {", formatted)
        self.assertIn("cout << t << \"\\n\";", formatted)

        loops, semantics = self.formatter.analyze_cpp_semantics(CPP_SNIPPET)
        loop_kinds = {loop.kind for loop in loops}
        semantic_kinds = {semantic.kind for semantic in semantics}

        self.assertIn("while_loop", loop_kinds)
        self.assertIn("for_loop", loop_kinds)
        self.assertIn("dsu_unite", semantic_kinds)
        self.assertIn("random_gen", semantic_kinds)

    def test_nlp_annotation_mode(self) -> None:
        annotated = self.formatter.format_with_annotations(CPP_SNIPPET)
        self.assertIn("// [NLP] loop:while_loop", annotated)
        self.assertIn("// [NLP] semantic:random_gen", annotated)


if __name__ == "__main__":
    unittest.main()
