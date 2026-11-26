# C Assignment Reviewer

**简体中文** | [English](README.en-US.md)

本地 C 语言作业评估台。读取一次作业的规则、学生源码与测试输入，生成可核查的建议成绩；教师可以在网页中保存最终分数与评论。它适合将同一套工作流用于之后的不同作业，而不是把某次作业的题意写死在程序里。

**English summary:** A local, configurable C assignment audit and teacher review workbench. Configure tests and checker plugins per assignment, inspect real compiler output, and keep human final grades separately from machine suggestions. The included demo uses fictional submissions only.

![C Assignment Reviewer 工作台示例](docs/workbench-demo.png)

> 图中所示学号（`20260001`–`20260005`）、姓名、代码与评语均为虚构演示数据，不包含任何真实学生信息。

## 快速开始

要求 Python 3.11+、Clang 或 `cc`。安装后使用 `c-assignment-reviewer` 命令：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/c-assignment-reviewer init /path/to/new-assignment
```

编辑新目录中的 `assignment.yaml`、`checks.py`，将学生 `.c` 文件放入配置指定的 `submissions/`。然后运行：

```bash
c-assignment-reviewer audit --config /path/to/new-assignment/assignment.yaml
c-assignment-reviewer serve --config /path/to/new-assignment/assignment.yaml
c-assignment-reviewer report --config /path/to/new-assignment/assignment.yaml
```

`serve` 默认只监听 `127.0.0.1:8765` 并打开浏览器。`--no-browser` 可关闭自动打开。`report` 输出教师用 CSV/Markdown 和匿名课堂 HTML。课堂 HTML 只使用教师在配置里写的 `teaching_points`，不会自动复制学生源码、姓名、学号或成绩。

可以先试虚构示例：

```bash
c-assignment-reviewer audit --config examples/demo/assignment.yaml
c-assignment-reviewer serve --config examples/demo/assignment.yaml
```

若本机已有 Python 3.12、Flask 和 PyYAML，可以不安装项目，直接在仓库目录运行：

```bash
PYTHONPATH=src python3.12 -m c_assignment_reviewer.cli audit --config examples/demo/assignment.yaml
PYTHONPATH=src python3.12 -m c_assignment_reviewer.cli serve --config examples/demo/assignment.yaml
```

仓库自检：`PYTHONPATH=src python3.12 -m unittest discover -s tests -v`。

## 配置和评分

`assignment.yaml` 指定作业标题、题目及输入用例、源码目录和文件名正则、评分档次、独立扣分、运行资源上限、课堂讲评要点。提交文件名的识别正则需包含 `student_id` 和 `question` 命名捕获组；可配置更严格的 `name_pattern` 检查命名结构。如有外层提交 ID 与内层文件名 ID，可另设 `named_id`，不一致时产生命名提醒和可配置扣分。大小写差异只提醒。第一个匹配的重复提交保留，其他文件写入审核警告。可选 `roster` 列出已知学生，使全部未交的学生也显示为 0 分。

`checks.py` 的 `check(question, source, tests, config)` 按题返回：

```python
{"status": "pass", "reasons": ["检查通过"], "evidence": []}
```

状态为 `pass`、`minor` 或 `wrong`。`tests` 含输入、预期值、真实编译与运行结果。可选的 `deductions(student_id, files, config)` 返回 `[{"reason": "...", "amount": 0.5}]`，用于该次作业特有的独立扣分。参考 [虚构示例](examples/demo/assignment.yaml) 和 [配置说明](skills/c-assignment-reviewer/references/configuration.md)。

对于表格输出，可按需复用 `c_assignment_reviewer.formatting.check_product_table` 作为插件中的格式检查示例。它按列的相对位置判断整体对齐，接受 `YYYYMMDD` 和 `YYYY/MM/DD`，并检查价格字段宽度。是否采用这些容许范围，仍由该次作业的要求决定。

审核结果写入 `review-output/audit_results.json`。教师提交的最终分数、评论、首次记录时间和更新时间写入独立的 `review-output/submission_records.json`。重新运行 `audit` 只替换建议结果，不覆盖最终记录；CSV/Markdown 导出以已保存的最终记录为准，未保存的学生才使用建议值。

## 本地运行边界

源码在临时目录编译和运行，设置 CPU、内存、进程、文件大小、标准输入和输出上限。已知文件修改、命令执行和网络调用会在运行前拒绝。在支持 `sandbox-exec` 的 macOS 上尝试限制网络与临时目录外写入；无法启用该隔离时，运行结果会显示 `limits-only`。请只运行你有权审核的源码。`scanf_s`、`printf_s` 可使用兼容模式核查，原始源码不被改写。

## 公开仓库的数据边界

仓库只包含框架、Skill 和虚构演示。真实提交、人工记录、审核结果与导出文件均由 `.gitignore` 排除。运行 `python3 scripts/privacy_check.py` 检查待发布的受控文件。不要把某次作业的真实规则、学号或讲评原文直接加入本仓库；个人作业工作目录应保持在仓库外。

本项目使用 MIT 许可证。

## 工作台特性与复核功能

- **双栏复核布局**：左侧展示批改进度条（含 25%、50%、75%、100% 里程碑提示）与学生名册，支持按状态、待复核、批注、补交与命名提醒筛选及多方式排序；中间集中查看题目摘要、源码与测试证据；右侧固定放置实时编译运行核查与最终评分表单。
- **源码语法高亮与行内批注**：通过结果数据中每题文件的 `annotations` 字段支持 4 类行内批注（`error` 问题、`warn` 提醒、`comment` 有趣注释、`idea` 思路猜测），并提供顶部快捷跳转标签与一键显示/隐藏开关。
- **错误统计与分数统计**：顶部“错误统计”按题汇总 `reasons`（推荐在检查器或复核结果中使用 `【分类名】具体说明` 前缀以便自动按类归并），按学生去重并支持点击学号直接定位；“分数统计”按当前生效成绩统计各分数档人数、占比及均分。数字反映当前建议和已有复核提示，发现误报时请先核查源码及真实输出后再修正检查器。
- **按题常见错误评语库**：右侧“常见错误”可按题保存、编辑、删除常用评语并一键填入当前评论草稿。评语库保存在该次作业的 `output_dir/comment_templates.json`，与最终记录分离且不公开。
- **未保存草稿保护**：最终分数框支持小数输入（受 `max_score` 与 `grading.score_step` 约束）；切换题目或学生、保存失败或保存请求期间继续编辑均保留草稿，仅在点击“保存提交记录”后写入 `submission_records.json`。
- **可选本地姓名显示与审核扩展**：自定义启动脚本时可通过 `server.serve(..., student_names=...)` 仅在内存中传入学号到姓名的映射用于页面显示，不会写入仓库或导出到匿名课堂 HTML；另支持诊断用例 `diagnostic: true`、多版本选择 `version_selection`、预设输入实测与并排相似代码核查，详见 [配置说明](skills/c-assignment-reviewer/references/configuration.md)。

前端草稿回归：先用 `playwright-cli open http://127.0.0.1:8767` 打开工作台，再运行 `playwright-cli run-code --filename=tests/browser_drafts.js`。测试拦截全部成绩接口并使用虚构记录，不写入真实教师记录。
