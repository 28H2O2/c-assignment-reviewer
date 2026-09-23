# 配置与检查插件

每次作业有独立的 `assignment.yaml` 和 `checks.py`。可从 `c-assignment-reviewer init <directory>` 创建模板。

## 必需配置

- `title`：作业标题。
- `sources`：提交目录列表。每项含相对于配置文件的 `path`、`late` 和用于识别文件的 `pattern`。正则必须捕获 `student_id` 和 `question`；可捕获 `named_id` 检查嵌入学号。可另给较严格的 `name_pattern`，识别得到但命名结构不符时产生提醒与配置扣分。
- `questions`：题号到题目定义的映射。每题含 `title`、至少一个 `tests` 项。测试项含 `input`，建议写 `name` 与 `expected`。`teaching_points` 是匿名课堂报告的教师审定文本。
- `plugin`：相对路径，指向检查函数文件。
- `grading.tiers`：`all_pass`、按错误题数索引的 `minor` 和 `wrong`，以及可选 `extra_minor_with_wrong`。键使用字符串题数，例如 `'1'`。

可选配置：`roster`（已知学号列表，用于显示全部未交学生）、`grading.score_step`、`grading.deductions.late`、`grading.deductions.naming`、`runtime.timeout_seconds`、`runtime.max_output_bytes`、`runtime.memory_mb`、`output_dir`、`class_report.title` 和 `class_report.intro`。`minor` 和 `wrong` 档次需覆盖从 1 到题目总数的各个计数。

## 检查函数

```python
def check(question, source, tests, config):
    return {
        "status": "pass",  # pass | minor | wrong
        "reasons": ["可读的判断理由"],
        "evidence": ["输入/输出或源码证据"],
    }
```

`tests` 每项包含 `name`、`input`、`expected` 和 `run`。`run` 包含 `compile_ok`、`compatibility_mode`、`exit_code`、`timed_out`、`duration_ms`、`stdout`、`stderr`、`compile_error`、`sandbox_mode` 与 `output_truncated`。编译失败或超时会由引擎标为 `wrong`，不会调用检查器。

可选 `deductions(student_id, files, config)` 返回独立扣分列表，列表元素为 `{"reason": "具体原因", "amount": 0.5}`。不要把上一次作业的评分口径默认继承到新作业；先从新题目和教师选择中确认。
