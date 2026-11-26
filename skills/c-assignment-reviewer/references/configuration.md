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

## 可选审核扩展

- `allow_external_sources: true`：允许只读源码目录位于工作台之外；插件与输出仍限制在工作台内。默认关闭。
- `version_selection: final-number-score`：源码正则可捕获 `version`，将重复提交作为候选而非丢弃。优先含“最终”或 `final` 的版本，再比较数字后缀；同级按建议分（含独立扣分）最高者选用，仍相同按文件名排序。候选源码、测试证据和选择理由保留在结果内。默认仍保留首份提交。
- 测试项 `diagnostic: true`：诊断运行保留证据，但失败与超时不触发引擎评分。检查插件也必须跳过诊断项的分数判定。默认每个测试均参与评分。
- 插件可返回 `review_flags` 等额外判定字段；这些字段原样保留。可选 `review_source(question, source)` 用于编译失败后收集静态复核证据，`postprocess(students, config)` 用于汇总待复核提示和相似代码。
- 设置选版时，手动运行使用审核结果选定的文件，并校验源码哈希；文件变化后要求重新审核，避免页面证据与运行源码不一致。


## 可选运行证据扩展

测试项可设置 `runtime` 覆盖作业级运行参数；网页通过 `test_index` 选择配置内预设，只有输入仍与预设相同时才应用该预设的运行参数。客户端不能直接传编译选项。

- `compat_gets: true`：在临时目录链接等价行输入实现，兼容当前系统已移除的 `gets`，返回 `compatibility_notes`。原文件不变。
- `rand_sequence: [10, ...]`：临时替换 `rand/srand`，返回固定原始随机数序列及 `rand_calls/rand_exhausted`；不是直接替换学生生成的数组。
- `warmup_runs: 1`、`repeats: 3`：一次编译后预热与重复运行，返回全部 `measurement_runs` 和运行中位 `duration_ms`，计时不含编译。中位耗时超过1秒时追加同样数量的复测。
- `cache_compile: true`：同进程内按源码、编译器、兼容与替身模式复用编译产物，每次运行仍使用独立临时目录。固定随机序列在运行时注入，不影响缓存的编译语义。
- 测试项 `handled_by_plugin: true`：仅把该测试的超时分类交给检查插件，仍属于评分测试；编译失败保持引擎错误判定。与 `diagnostic` 的不参与评分含义不同。

这些扩展默认关闭。插件须处理超时、退出码、截断及无法解析的结果，并避免把测速类失败统一判为算法错误。

## 工作台复核与评语

- **错误聚合与统计弹窗**：工作台顶部的“错误统计”按题汇总 `reasons`，推荐在提示开头使用 `【分类名】具体说明` 前缀以便自动按类归并、按学生去重并支持点击学号直接跳转。“分数统计”按当前生效分数（已保存教师记录优先，未保存取建议分）统计各档分布与均分。
- **源码行内批注（`annotations`）**：审核结果或 `postprocess` 可为 `file["annotations"]` 提供按行批注列表，每项含 `line`（1-based 行号，须在源码行数范围内）、`kind`（`error` / `warn` / `comment` / `idea`）、`title` 与 `text`。前端支持顶部快捷跳转与一键显示/隐藏批注。
- **评语库与草稿保护**：常见评语按题保存在 `output_dir/comment_templates.json`，独立于教师最终记录；未保存的分数与评论草稿在切换题目或学生期间保留，点击“保存提交记录”才写入 `submission_records.json`。
- **本地可选姓名映射**：调用 `server.serve(..., student_names=...)` 可在本地工作台界面学号旁显示对应姓名（仅内存注入 `/api/results`，绝不写入公开仓库、课堂 HTML 或导出报告）。
- **复核重跑**：修正 `checks.py` 或人工复核表后建议提供 `--reuse-runs` 复用已跑用例、只刷新判定与导出，并严格保留 `submission_records.json`。
- 检查器要区分实际错误、格式差异和无法判断；发现误报时保留证据，核查源码及真实输出后再调整。不要因潜在风险或疑似 AI 使用自动扣分，具体口径以题目和教师决定为准。
