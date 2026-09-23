# 成绩冻结与隐私

- `audit_results.json` 是建议判定及证据，重新执行审核会替换它。
- `submission_records.json` 是教师最终记录，按学号保存最终分数、评论、首次提交时间、更新时间。审核命令不写此文件。
- `report` 中的私有 CSV 与 Markdown 优先使用教师最终记录；匿名课堂 HTML 只使用配置里的 `teaching_points`，不读取学生记录。
- 在公开仓库内只放虚构示例。发布前运行 `scripts/privacy_check.py`，并检查 `git ls-files`、`git diff --cached` 和提交历史。不要仅靠 `.gitignore` 保证隐私。
- 如果旧作业已有最终成绩，先备份并核对记录数，再调整检查器；自动建议变动应单独标注，不应静默改变教师记录。
