# Auto Code Formatter (Stack-Based)

This project implements an **Auto Code Formatter** that reads source code, detects nested blocks with a **stack-based algorithm**, and rewrites code into a consistent, readable format.

## Objectives Covered

- Parse and structure programming-language-like text.
- Use stack data structures to detect nested code blocks.
- Apply string-processing techniques for code analysis.
- Automatically reformat source code with consistent indentation and spacing.
- Analyze formatter behavior and efficiency for text-processing workflows.

## Features

1. **Stack-based block detection** for `{ ... }` structures.
2. **Automatic indentation** according to nesting depth.
3. **Spacing normalization** around operators, commas, and parentheses.
4. **C/C++ line normalization** for `#include` and `using` statements.
5. **CLI usage** for real-world workflow integration.
6. **Diff mode (`--diff`)** to inspect changes before overwriting files.
7. **In-place formatting (`--in-place`)** to update source files directly.
8. **Optional NLP annotations (`--annotate-nlp`)** for loop + semantic labeling.
9. **Configurable style**:
   - indent width (`--indent`)
   - tabs/spaces (`--tabs`)
   - maximum blank lines (`--max-blank-lines`)

## Novel Additions

Beyond a basic formatter, this project includes:

- **Unified diff preview** for safe adoption in CI or code review.
- **Validation for unbalanced braces** to catch structural errors early.
- **Loop + semantic analysis** (`analyze_cpp_semantics`) for C++-style code.
- **Annotation mode** that injects comments such as `// [NLP] loop:for_loop ...`.
- **Extensible architecture** (`FormatterConfig` + `AutoCodeFormatter`) for adding rules.

## Algorithm Summary

1. Tokenize source text into symbols and text tokens.
2. Traverse tokens left-to-right.
3. Use a stack push/pop model for `{` and `}` blocks:
   - Push on `{`
   - Pop on `}`
4. Generate output lines and indent by current stack depth.
5. Normalize spacing and collapse excess blank lines.
6. Optionally run rule-based NLP tagging for loops/semantic code blocks.

### Time Complexity

- **Tokenization:** `O(n)`
- **Formatting pass:** `O(n)`
- **NLP scan (optional):** `O(n * r)` where `r` is number of regex rules (small constant)
- **Overall:** effectively linear for practical inputs.

## Usage

```bash
python formatter.py sample.c
python formatter.py sample.c --diff
python formatter.py sample.c --in-place --indent 2
python formatter.py sample.cpp --annotate-nlp
```

## Example

Input:

```c
int main(){int x=1;if(x>0){x=x+1;}return x;}
```

Output:

```c
int main() {
    int x = 1;
    if (x > 0) {
        x = x + 1;
    }
    return x;
}
```
