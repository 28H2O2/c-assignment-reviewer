# C Assignment Reviewer

[简体中文](README.md) | **English**

A local C coursework evaluation and teacher review workbench. Given an assignment's rules, student C submissions, and test inputs, it produces auditable grade suggestions while letting instructors record final scores and comments in a local web UI. The workflow is parameterized per assignment rather than hardcoding a single problem statement.

![C Assignment Reviewer workbench demo](docs/workbench-demo.png)

> All student IDs (`20260001`–`20260005`), names, source code, and comments shown in the screenshot above are completely fictional demo data.

## Quick Start

Requires Python 3.11+ and Clang (or `cc`). Install the CLI in a virtual environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/c-assignment-reviewer init /path/to/new-assignment
```

Edit `assignment.yaml` and `checks.py` inside the initialized folder, place student `.c` files under the configured `submissions/` directory, and run:

```bash
c-assignment-reviewer audit --config /path/to/new-assignment/assignment.yaml
c-assignment-reviewer serve --config /path/to/new-assignment/assignment.yaml
c-assignment-reviewer report --config /path/to/new-assignment/assignment.yaml
```

`serve` binds strictly to `127.0.0.1:8765` by default and opens a browser tab; pass `--no-browser` to skip launching the browser. `report` exports instructor CSV/Markdown gradebooks alongside an anonymized classroom HTML handout. The classroom HTML includes only the `teaching_points` written in `assignment.yaml` and never copies student source code, names, student IDs, or grades.

Try the included fictional demo first:

```bash
c-assignment-reviewer audit --config examples/demo/assignment.yaml
c-assignment-reviewer serve --config examples/demo/assignment.yaml
```

If Python 3.12, Flask, and PyYAML are already installed on your machine, you can also run directly from a checkout without installing the package:

```bash
PYTHONPATH=src python3.12 -m c_assignment_reviewer.cli audit --config examples/demo/assignment.yaml
PYTHONPATH=src python3.12 -m c_assignment_reviewer.cli serve --config examples/demo/assignment.yaml
```

Run the test suite with:

```bash
PYTHONPATH=src python3.12 -m unittest discover -s tests -v
```

## Configuration and Grading

`assignment.yaml` defines the assignment title, questions and test cases, submission directory and filename regexes, rubric tiers, standalone deductions, execution resource limits, and classroom teaching points. The filename discovery regex must define `student_id` and `question` named capture groups; an optional stricter `name_pattern` validates filename formatting. When submissions carry both an outer wrapper ID and an inner filename ID, configure `named_id` to flag mismatches and apply an optional deduction (letter-case differences raise a warning without deducting points). For duplicate files matching the same student and question, the first match is kept and remaining files are logged as audit warnings. An optional `roster` lists enrolled students so completely missing submissions appear with a `0` score.

In `checks.py`, `check(question, source, tests, config)` returns a per-question dictionary:

```python
{"status": "pass", "reasons": ["All checks passed"], "evidence": []}
```

Valid statuses are `pass`, `minor`, and `wrong`. `tests` provides the configured input, expected output, and actual compiler/execution results. An optional `deductions(student_id, files, config)` hook returns `[{"reason": "...", "amount": 0.5}]` for assignment-specific standalone deductions. See the [fictional demo](examples/demo/assignment.yaml) and [configuration reference](skills/c-assignment-reviewer/references/configuration.md).

For tabular stdout tasks, plugins can optionally reuse `c_assignment_reviewer.formatting.check_product_table` as a reference formatting checker. It evaluates column alignment by relative column offsets, accepts both `YYYYMMDD` and `YYYY/MM/DD` dates, and checks price field widths; whether those tolerances apply remains up to each assignment's rubric.

Machine audit output is written to `review-output/audit_results.json`. Instructor-submitted final grades, comments, creation timestamps, and update timestamps are stored separately in `review-output/submission_records.json`. Re-running `audit` refreshes machine suggestions without overwriting saved instructor decisions; CSV and Markdown exports use saved instructor records first and fall back to machine suggestions only for unreviewed students.

## Local Execution Boundaries

Student submissions are compiled and executed inside temporary directories under CPU, memory, process-count, file-size, stdin, and stdout limits. Known file-mutation, command-execution, and networking APIs are rejected before execution. On macOS systems where `sandbox-exec` is available, runs additionally restrict network access and writes outside the temporary directory; when sandbox isolation is unavailable, run records explicitly report `limits-only`. Only run source code that you are authorized to review. `scanf_s` and `printf_s` calls can be evaluated through a compatibility shim without modifying the student's original source file.

## Public Repository Data Boundaries

This repository contains only the reusable workbench, companion agent skill, and fictional demo submissions. Real student submissions, instructor records, audit outputs, and grade exports are excluded via `.gitignore`. Run `python3 scripts/privacy_check.py` to audit tracked files before publishing changes. Never commit real assignment rubrics, student IDs, or classroom review notes into this repository; keep live course working directories outside the repo tree.

## Workbench Features

- **Two-column review workspace**: Left sidebar with a live grading progress bar (plus 25%, 50%, 75%, and 100% milestone dialogs) and filterable/sortable student roster; center pane for question summaries, syntax-highlighted source code, and test evidence; sticky right column for live compile-and-run checks and final grading forms.
- **Inline code annotations**: Per-file `annotations` entries (`error`, `warn`, `comment`, `idea`) render directly under their target source lines with top jump pills and a toggle to show or hide notes.
- **Error & score distribution dialogs**: Top-bar **错误统计** aggregates per-question `reasons` (prefixing messages with `【Category】` enables automatic grouping and deduplicated student counts with one-click navigation); **分数统计** summarizes effective scores, percentages, and class average.
- **Per-question reusable comment library**: Saved per assignment in `output_dir/comment_templates.json`, kept private and separate from `submission_records.json`.
- **Unsaved draft preservation**: Decimal score inputs (validated against `max_score` and `grading.score_step`) and comment edits survive question/student switches, failed saves, and in-flight requests until explicitly saved.
- **Optional local student names & audit extensions**: Custom launch scripts can pass an in-memory `student_names` mapping to `server.serve(...)` for local display without writing names to disk or classroom exports. Optional `diagnostic: true` cases, `version_selection`, and side-by-side similarity views are documented in the [configuration reference](skills/c-assignment-reviewer/references/configuration.md).

Frontend draft regression: open the workbench with `playwright-cli open http://127.0.0.1:8767`, then run `playwright-cli run-code --filename=tests/browser_drafts.js` (API calls are intercepted with fictional data; no real records are modified).

Released under the MIT License.
