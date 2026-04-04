 (cd "$(git rev-parse --show-toplevel)" && git apply --3way <<'EOF' 
diff --git a/formatter.py b/formatter.py
new file mode 100644
index 0000000000000000000000000000000000000000..9e4544794733def4f9f6acbc4befc05c509e7d3a
--- /dev/null
+++ b/formatter.py
@@ -0,0 +1,584 @@
+#!/usr/bin/env python3
+"""Auto Code Formatter.
+
+A stack-based formatter for brace-oriented languages (C/C++/Java/JavaScript style).
+It normalizes indentation, spacing around tokens, and line breaks.
+Also includes optional lightweight NLP-style loop/semantic analysis for C++ snippets.
+"""
+
+from __future__ import annotations
+
+import argparse
+import difflib
+import sys
+import re
+from dataclasses import dataclass
+from pathlib import Path
+from typing import Iterable
+
+
+@dataclass
+class FormatterConfig:
+    indent_size: int = 4
+    use_tabs: bool = False
+    max_blank_lines: int = 1
+    space_around_operators: bool = True
+
+    def indent_unit(self) -> str:
+        return "\t" if self.use_tabs else " " * self.indent_size
+
+
+@dataclass
+class LoopInfo:
+    kind: str
+    line: int
+    condition: str
+    body_hint: str
+    semantic: str
+    depth: int
+
+
+@dataclass
+class SemanticBlock:
+    kind: str
+    line: int
+    snippet: str
+
+
+@dataclass
+class CodeBlock:
+    kind: str
+    header: str
+    start_line: int
+    end_line: int
+    depth: int
+
+
+class AutoCodeFormatter:
+    """Formats source code using stack-based block detection."""
+
+    OP_PLACEHOLDERS = {
+        "++": "__OP_INC__",
+        "--": "__OP_DEC__",
+        "==": "__OP_EQ__",
+        "!=": "__OP_NE__",
+        "<=": "__OP_LE__",
+        ">=": "__OP_GE__",
+        "&&": "__OP_AND__",
+        "||": "__OP_OR__",
+        "<<": "__OP_SHL__",
+        ">>": "__OP_SHR__",
+        "+=": "__OP_PLUSEQ__",
+        "-=": "__OP_MINUSEQ__",
+        "*=": "__OP_MULEQ__",
+        "/=": "__OP_DIVEQ__",
+        "%=": "__OP_MODEQ__",
+    }
+
+    OPERATORS = [
+        "=",
+        "+",
+        "-",
+        "*",
+        "/",
+        "%",
+        ">",
+        "<",
+    ]
+
+    LOOP_PATTERNS = {
+        "range_for": re.compile(r"\bfor\s*\(([^;{]+:[^)]+)\)"),
+        "for_loop": re.compile(r"\bfor\s*\(([^;]*);([^;]*);([^)]*)\)"),
+        "while_loop": re.compile(r"\bwhile\s*\(([^)]*)\)"),
+        "do_while": re.compile(r"\bdo\s*\{"),
+    }
+
+    SEMANTIC_RULES: list[tuple[str, re.Pattern[str]]] = [
+        ("prefix_sum", re.compile(r"pre\[i\+1\]\s*=\s*pre\[i\]\s*\+")),
+        ("dsu_find", re.compile(r"par\[x\]\s*=\s*find\(par\[x\]\)")),
+        ("dsu_unite", re.compile(r"par\[find\(")),
+        ("iota_fill", re.compile(r"\biota\b")),
+        ("shuffle", re.compile(r"\bshuffle\b")),
+        ("random_gen", re.compile(r"rand\(\)\s*%")),
+        ("binary_string", re.compile(r"rand\(\)\s*%\s*2")),
+    ]
+    BLOCK_PATTERN = re.compile(
+        r"\b(?P<kw>if|else\s+if|else|for|while|switch|do)\b|"
+        r"(?P<func>[A-Za-z_]\w*(?:::[A-Za-z_]\w*)?\s+[A-Za-z_]\w*\s*\([^;{}]*\)\s*)\{"
+    )
+    RE_SPACES = re.compile(r"\s+")
+    RE_PUNCT = re.compile(r"\s*([(),])\s*")
+    RE_LBRACKET = re.compile(r"\s*\[\s*")
+    RE_RBRACKET = re.compile(r"\s*\]\s*")
+    RE_RPAREN = re.compile(r"\s+\)")
+    RE_LPAREN = re.compile(r"\(\s+")
+    RE_SEMI = re.compile(r"\s+;")
+    RE_QMARK = re.compile(r"\s*\?\s*")
+    RE_COLON = re.compile(r"\s*:\s*")
+    RE_CTRL = re.compile(r"\b(if|for|while|switch|catch)\(")
+    RE_INCLUDE = re.compile(r"#\s*include\s*([<\"].*[>\"])")
+
+    def __init__(self, config: FormatterConfig | None = None) -> None:
+        self.config = config or FormatterConfig()
+
+    def format_code(self, code: str) -> str:
+        tokens = self._tokenize(code)
+        lines = self._build_lines(tokens)
+        lines = self._clean_blank_lines(lines)
+        return "\n".join(lines).rstrip() + "\n"
+
+    def format_with_annotations(self, code: str) -> str:
+        """Format code and inject NLP annotations above detected semantic lines."""
+        formatted = self.format_code(code)
+        loops, semantics = self.analyze_cpp_semantics(code)
+
+        annotations: dict[int, list[str]] = {}
+        for loop in loops:
+            annotations.setdefault(loop.line, []).append(
+                f"// [NLP] loop:{loop.kind} intent:{loop.semantic} depth:{loop.depth}"
+            )
+        for semantic in semantics:
+            annotations.setdefault(semantic.line, []).append(
+                f"// [NLP] semantic:{semantic.kind}"
+            )
+
+        out_lines = formatted.splitlines()
+        result: list[str] = []
+        for index, line in enumerate(out_lines, start=1):
+            if index in annotations:
+                leading = len(line) - len(line.lstrip(" "))
+                prefix = " " * leading
+                for annotation in annotations[index]:
+                    result.append(prefix + annotation)
+            result.append(line)
+        return "\n".join(result).rstrip() + "\n"
+
+    def analyze_cpp_semantics(self, code: str) -> tuple[list[LoopInfo], list[SemanticBlock]]:
+        """Return loop/semantic detections from C++ style code."""
+        source = self._strip_comments_preserve_strings(code)
+        lines = source.split("\n")
+
+        loops: list[LoopInfo] = []
+        semantics: list[SemanticBlock] = []
+        depth = 0
+
+        for line_no, line in enumerate(lines, start=1):
+            stripped = line.strip()
+            depth += stripped.count("{") - stripped.count("}")
+            current_depth = max(0, depth - stripped.count("{") + stripped.count("}"))
+
+            range_match = self.LOOP_PATTERNS["range_for"].search(stripped)
+            if range_match:
+                body = stripped.split(")")[-1].strip()
+                loops.append(
+                    LoopInfo(
+                        kind="range_for",
+                        line=line_no,
+                        condition=range_match.group(1).strip(),
+                        body_hint=body[:30],
+                        semantic=self._infer_loop_semantic(range_match.group(1), body),
+                        depth=current_depth,
+                    )
+                )
+                continue
+
+            for_match = self.LOOP_PATTERNS["for_loop"].search(stripped)
+            if for_match:
+                init, cond, incr = for_match.group(1), for_match.group(2), for_match.group(3)
+                body = stripped[for_match.end() :].strip()
+                loops.append(
+                    LoopInfo(
+                        kind="for_loop",
+                        line=line_no,
+                        condition=f"{init.strip()}; {cond.strip()}; {incr.strip()}",
+                        body_hint=body[:30],
+                        semantic=self._infer_loop_semantic(f"{cond} {incr}", body),
+                        depth=current_depth,
+                    )
+                )
+
+            while_match = self.LOOP_PATTERNS["while_loop"].search(stripped)
+            if while_match and not stripped.startswith("}"):
+                condition = while_match.group(1)
+                body = stripped[while_match.end() :].strip()
+                loops.append(
+                    LoopInfo(
+                        kind="while_loop",
+                        line=line_no,
+                        condition=condition.strip(),
+                        body_hint=body[:30],
+                        semantic=self._infer_loop_semantic(condition, body),
+                        depth=current_depth,
+                    )
+                )
+
+            if self.LOOP_PATTERNS["do_while"].search(stripped):
+                loops.append(
+                    LoopInfo(
+                        kind="do_while",
+                        line=line_no,
+                        condition="(see closing while)",
+                        body_hint="",
+                        semantic="do_while_loop",
+                        depth=current_depth,
+                    )
+                )
+
+            for label, pattern in self.SEMANTIC_RULES:
+                if pattern.search(stripped):
+                    semantics.append(SemanticBlock(kind=label, line=line_no, snippet=stripped[:80]))
+
+        return loops, semantics
+
+    def detect_code_blocks(self, code: str) -> list[CodeBlock]:
+        """Detect major code blocks (functions, loops, and conditionals) with stack tracking."""
+        lines = self.format_code(code).splitlines()
+        block_stack: list[tuple[str, str, int, int]] = []
+        results: list[CodeBlock] = []
+
+        for line_no, raw in enumerate(lines, start=1):
+            line = raw.strip()
+            if not line:
+                continue
+
+            header_kind = ""
+            header_text = ""
+            match = self.BLOCK_PATTERN.search(line)
+            if match:
+                kw = match.group("kw")
+                if kw:
+                    normalized = "else_if" if kw == "else if" else kw.replace(" ", "_")
+                    header_kind = normalized
+                    header_text = line
+                elif match.group("func"):
+                    header_kind = "function"
+                    header_text = line
+
+            opens = line.count("{")
+            closes = line.count("}")
+            # push detected header blocks first (assumes header and opening brace on same line)
+            if header_kind and opens > 0:
+                block_stack.append((header_kind, header_text, line_no, len(block_stack)))
+
+            for _ in range(closes):
+                if block_stack:
+                    kind, header, start, depth = block_stack.pop()
+                    results.append(CodeBlock(kind, header, start, line_no, depth))
+
+        # keep deterministic order by start line
+        return sorted(results, key=lambda block: (block.start_line, block.end_line))
+
+    def _strip_comments_preserve_strings(self, code: str) -> str:
+        placeholders: list[str] = []
+
+        def stash(match: re.Match[str]) -> str:
+            placeholders.append(match.group(0))
+            return f"__STR_{len(placeholders) - 1}__"
+
+        tmp = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', stash, code)
+        tmp = re.sub(r"//.*", "", tmp)
+        tmp = re.sub(r"/\*.*?\*/", "", tmp, flags=re.DOTALL)
+
+        for i, s in enumerate(placeholders):
+            tmp = tmp.replace(f"__STR_{i}__", s)
+        return tmp
+
+    def _infer_loop_semantic(self, condition: str, body: str) -> str:
+        condition = condition.strip()
+        body = body.strip()
+
+        if re.search(r"\b\w+\+\+", condition) or re.search(r"\b\w+\+\+", body):
+            if re.search(r"cout|printf", body):
+                return "output_sequence"
+            if re.search(r"pre\[", body):
+                return "prefix_sum_build"
+            if re.search(r"arr\[|perm\[", body):
+                return "array_fill"
+            if re.search(r"rand\(\)", body):
+                return "random_array_fill"
+            if re.search(r"unite|par\[", body):
+                return "dsu_build_tree"
+            return "counting_iteration"
+
+        if re.search(r"\w+--", condition):
+            return "countdown_loop"
+        if ":" in condition:
+            return "range_based_iteration"
+        if re.search(r"size\(\)|strlen|length\(\)", condition):
+            return "container_traversal"
+        return "generic_loop"
+
+    def _tokenize(self, code: str) -> list[str]:
+        token_pattern = re.compile(
+            r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//.*?$|/\*.*?\*/|\{|\}|\(|\)|;|,|\n|[^\s\{\}\(\);,\n]+)',
+            re.DOTALL | re.MULTILINE,
+        )
+        return [token for token in token_pattern.findall(code) if token is not None]
+
+    def _build_lines(self, tokens: list[str]) -> list[str]:
+        indent_level = 0
+        indent_stack: list[str] = []
+        lines: list[str] = []
+        current_tokens: list[str] = []
+        paren_depth = 0
+        indent_cache = [""]
+
+        def flush_current(force: bool = False) -> None:
+            if not current_tokens and not force:
+                return
+            line_text = self._normalize_spacing(" ".join(current_tokens).strip())
+            if line_text or force:
+                level = max(indent_level, 0)
+                while len(indent_cache) <= level:
+                    indent_cache.append(indent_cache[-1] + self.config.indent_unit())
+                lines.append(f"{indent_cache[level]}{line_text}".rstrip())
+            current_tokens.clear()
+
+        for token in tokens:
+            if token == "\n":
+                flush_current()
+                continue
+
+            if token.startswith("//") or token.startswith("/*"):
+                flush_current()
+                lines.append(f"{self.config.indent_unit() * max(indent_level, 0)}{token.strip()}")
+                continue
+
+            if token == "}":
+                flush_current()
+                if indent_stack:
+                    indent_stack.pop()
+                indent_level = max(0, indent_level - 1)
+                current_tokens.append(token)
+                flush_current()
+                continue
+
+            if token == "{":
+                current_tokens.append(token)
+                flush_current()
+                indent_stack.append("{")
+                indent_level += 1
+                continue
+
+            current_tokens.append(token)
+            if token == "(":
+                paren_depth += 1
+            elif token == ")":
+                paren_depth = max(0, paren_depth - 1)
+            if token == ";" and paren_depth == 0:
+                flush_current()
+
+        flush_current()
+        if indent_stack:
+            raise ValueError("Unbalanced braces detected: some blocks were not closed.")
+        return lines
+
+    def _clean_blank_lines(self, lines: list[str]) -> list[str]:
+        cleaned: list[str] = []
+        blank_run = 0
+        for line in lines:
+            if line.strip() == "":
+                blank_run += 1
+                if blank_run <= self.config.max_blank_lines:
+                    cleaned.append("")
+            else:
+                blank_run = 0
+                cleaned.append(line.rstrip())
+        return cleaned
+
+    def _normalize_spacing(self, line: str) -> str:
+        if not line:
+            return ""
+
+        stripped = line.strip()
+        if stripped.startswith("//") or stripped.startswith("/*"):
+            return stripped
+        if stripped.startswith("#"):
+            return self.RE_INCLUDE.sub(r"#include \1", stripped)
+        if stripped.startswith("using"):
+            compact = " ".join(stripped.split())
+            if compact.startswith("using") and ":" in compact:
+                return "using " + compact.replace(" ", "")[5:]
+            return re.sub(r"\s*;\s*$", ";", compact)
+
+        for op, placeholder in self.OP_PLACEHOLDERS.items():
+            line = line.replace(op, placeholder)
+
+        line = self.RE_SPACES.sub(" ", line)
+        line = self.RE_PUNCT.sub(r"\1 ", line)
+        line = self.RE_LBRACKET.sub("[", line)
+        line = self.RE_RBRACKET.sub("]", line)
+        line = self.RE_RPAREN.sub(")", line)
+        line = self.RE_LPAREN.sub("(", line)
+        line = self.RE_SEMI.sub(";", line)
+
+        if self.config.space_around_operators:
+            for op in self.OPERATORS:
+                escaped = re.escape(op)
+                line = re.sub(rf"\s*{escaped}\s*", f" {op} ", line)
+
+        line = self.RE_SPACES.sub(" ", line).strip()
+        line = self.RE_QMARK.sub(" ? ", line)
+        line = self.RE_COLON.sub(" : ", line)
+        line = self.RE_CTRL.sub(r"\1 (", line)
+        line = re.sub(r"\s+\{", " {", line)
+        for op, placeholder in self.OP_PLACEHOLDERS.items():
+            replacement = op if op in {"++", "--"} else f" {op} "
+            line = line.replace(placeholder, replacement)
+
+        return self.RE_SPACES.sub(" ", line).replace(" )", ")").strip()
+
+
+def format_file(
+    path: Path,
+    formatter: AutoCodeFormatter,
+    in_place: bool,
+    show_diff: bool,
+    annotate_nlp: bool = False,
+) -> str:
+    original = path.read_text(encoding="utf-8")
+    formatted = (
+        formatter.format_with_annotations(original)
+        if annotate_nlp
+        else formatter.format_code(original)
+    )
+
+    if show_diff:
+        diff = difflib.unified_diff(
+            original.splitlines(keepends=True),
+            formatted.splitlines(keepends=True),
+            fromfile=f"{path} (original)",
+            tofile=f"{path} (formatted)",
+        )
+        print("".join(diff), end="")
+
+    if in_place:
+        path.write_text(formatted, encoding="utf-8")
+
+    return formatted
+
+
+def compute_format_metrics(original: str, formatted: str) -> dict[str, int]:
+    original_lines = original.splitlines()
+    formatted_lines = formatted.splitlines()
+    changed_lines = sum(
+        1
+        for i in range(max(len(original_lines), len(formatted_lines)))
+        if (original_lines[i] if i < len(original_lines) else "")
+        != (formatted_lines[i] if i < len(formatted_lines) else "")
+    )
+    return {
+        "input_lines": len(original_lines),
+        "output_lines": len(formatted_lines),
+        "input_chars": len(original),
+        "output_chars": len(formatted),
+        "changed_lines": changed_lines,
+    }
+
+
+def print_metrics(metrics: dict[str, int]) -> None:
+    print("Format metrics:")
+    for key, value in metrics.items():
+        print(f"- {key}: {value}")
+
+
+def print_block_report(blocks: list[CodeBlock]) -> None:
+    print("Detected blocks:")
+    for block in blocks:
+        print(
+            f"- {block.kind:10s} lines {block.start_line:>3}-{block.end_line:<3} "
+            f"depth={block.depth} :: {block.header[:70]}"
+        )
+
+
+def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
+    parser = argparse.ArgumentParser(description="Stack-based auto code formatter")
+    parser.add_argument("input", type=Path, nargs="?", help="Path to source code file")
+    parser.add_argument(
+        "--stdin",
+        action="store_true",
+        help="Read source code from standard input instead of a file path",
+    )
+    parser.add_argument("--in-place", action="store_true", help="Overwrite input file")
+    parser.add_argument("--diff", action="store_true", help="Show unified diff")
+    parser.add_argument("--indent", type=int, default=4, help="Indent size in spaces")
+    parser.add_argument("--tabs", action="store_true", help="Use tabs instead of spaces")
+    parser.add_argument(
+        "--max-blank-lines", type=int, default=1, help="Maximum consecutive blank lines"
+    )
+    parser.add_argument(
+        "--annotate-nlp",
+        action="store_true",
+        help="Insert NLP semantic annotations above detected loops and semantic blocks",
+    )
+    parser.add_argument(
+        "--report-blocks",
+        action="store_true",
+        help="Print detected functions/loops/conditionals using stack-based block detection",
+    )
+    parser.add_argument(
+        "--check",
+        action="store_true",
+        help="Check mode: exit with non-zero status if formatting changes are needed",
+    )
+    parser.add_argument(
+        "--metrics",
+        action="store_true",
+        help="Print formatting metrics (line/char counts and changed lines)",
+    )
+    return parser.parse_args(argv)
+
+
+def main(argv: Iterable[str] | None = None) -> int:
+    args = parse_args(argv)
+    config = FormatterConfig(
+        indent_size=args.indent,
+        use_tabs=args.tabs,
+        max_blank_lines=max(0, args.max_blank_lines),
+    )
+    formatter = AutoCodeFormatter(config)
+
+    if not args.stdin and args.input is None:
+        print("error: input path is required unless --stdin is used")
+        return 2
+
+    try:
+        if args.stdin:
+            original = sys.stdin.read()
+            formatted = (
+                formatter.format_with_annotations(original)
+                if args.annotate_nlp
+                else formatter.format_code(original)
+            )
+        else:
+            original = args.input.read_text(encoding="utf-8")
+            formatted = format_file(
+                args.input,
+                formatter,
+                args.in_place,
+                args.diff,
+                annotate_nlp=args.annotate_nlp,
+            )
+    except ValueError as exc:
+        print(f"Formatting error: {exc}")
+        return 1
+
+    if args.report_blocks:
+        blocks = formatter.detect_code_blocks(original)
+        print_block_report(blocks)
+
+    if args.metrics:
+        print_metrics(compute_format_metrics(original, formatted))
+
+    if args.check and original != formatted:
+        print("Check failed: file is not properly formatted.")
+        return 2
+
+    if not args.in_place:
+        print(formatted, end="")
+
+    return 0
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())
 
EOF
)