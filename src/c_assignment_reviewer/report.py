"""Private grade exports and an anonymous, curated classroom report."""

from __future__ import annotations

import csv
import html
import io
import json
from pathlib import Path
from typing import Any

from .core import load_records, load_results, output_path


def effective_grade(student: dict[str, Any], records: dict[str, Any]) -> tuple[float, str]:
    record = records.get(student["id"].lower())
    if record:
        return float(record["score"]), record["comment"]
    return float(student["final"]), student["comment"]


def export_grade_text(config: dict[str, Any], kind: str) -> str:
    results = load_results(config)
    records = load_records(config)["records"]
    qids = list(config["questions"])
    chinese = config.get("language") == "zh-CN"
    if kind == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["学号", *[f"第{qid}题" for qid in qids], "建议分", "最终分", "已保存人工记录", "最终评论"] if chinese else ["student_id", *[f"question_{qid}" for qid in qids], "suggested_score", "final_score", "submitted", "final_comment"])
        for student in results["students"].values():
            score, comment = effective_grade(student, records)
            labels = {"pass": "正确", "minor": "小错误", "wrong": "错误", "missing": "未交"}
            writer.writerow([student["id"], *[labels.get(student["statuses"][qid], student["statuses"][qid]) if chinese else student["statuses"][qid] for qid in qids], student["final"], score, student["id"].lower() in records, comment])
        return buffer.getvalue()
    if kind == "markdown":
        lines = [f"# {config['title']} grading review", "", "Teacher final records take precedence over audit suggestions.", "", "| Student | Suggested | Final | Submitted | Comment |", "|---|---:|---:|---|---|"]
        if chinese:
            lines = [f"# {config['title']} · 成绩表", "", "已保存教师记录优先于初评建议；未保存记录的最终分栏暂用建议分。", "", "| 学号 | 建议分 | 最终分 | 已保存人工记录 | 评论 |", "|---|---:|---:|---|---|"]
        for student in results["students"].values():
            score, comment = effective_grade(student, records)
            clean_comment = comment.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {student['id']} | {student['final']:g} | {score:g} | {'yes' if student['id'].lower() in records else 'no'} | {clean_comment} |")
        return "\n".join(lines) + "\n"
    raise ValueError("unknown grade export kind")


def classroom_html(config: dict[str, Any]) -> str:
    """Only instructor-authored teaching points enter the class report."""
    title = html.escape(config.get("class_report", {}).get("title") or config["title"] + " review")
    intro = html.escape(config.get("class_report", {}).get("intro", "Review the requirements and test with more than one input."))
    slides = [f'<section class="slide"><span class="eyebrow">PROGRAMMING LAB</span><h1>{title}</h1><p class="lead">{intro}</p></section>']
    for qid, question in config["questions"].items():
        points = question.get("teaching_points", [])
        if not isinstance(points, list):
            raise ValueError(f"teaching_points for {qid} must be a list")
        items = "".join(f"<li>{html.escape(str(point))}</li>" for point in points)
        slides.append(f'<section class="slide"><span class="eyebrow">QUESTION {html.escape(str(qid))}</span><h2>{html.escape(str(question.get("title", qid)))}</h2><ul>{items}</ul></section>')
    if config.get("language") == "zh-CN":
        slides.append('<section class="slide"><span class="eyebrow">提交前自查</span><h2>检查清单</h2><ul><li>编译实际准备提交的源码。</li><li>运行官方样例与不同输入。</li><li>核对计算结果与题面方法要求。</li><li>检查题号、学号与文件命名。</li></ul></section>')
    else:
        slides.append('<section class="slide"><span class="eyebrow">BEFORE SUBMITTING</span><h2>Checklist</h2><ul><li>Compile the exact submitted source.</li><li>Run the sample and a different input.</li><li>Compare the complete output with the requirement.</li><li>Check source filenames and question numbers.</li></ul></section>')
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>""" + title + """</title><style>
:root{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#17334b;background:#e7edee}*{box-sizing:border-box}body{margin:0}.deck{max-width:1500px;margin:auto;padding:20px 20px 75px}.slide{display:none;position:relative;min-height:min(84vh,900px);aspect-ratio:16/9;background:#f9f8f3;padding:6%;flex-direction:column;box-shadow:0 12px 42px #1234}.slide.active{display:flex}.slide:before{content:"";position:absolute;left:0;right:0;top:0;height:7px;background:#145a92}.eyebrow{font-size:16px;font-weight:750;letter-spacing:.1em;color:#145a92}h1{font-size:clamp(45px,6vw,95px);line-height:1.1;margin-top:auto}h2{font-size:clamp(35px,4.5vw,68px)}.lead{margin-bottom:auto}p,li{font-size:clamp(19px,2vw,31px);line-height:1.6}li+li{margin-top:13px}.controls{position:fixed;bottom:13px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:20px;padding:8px 12px;background:#143f66;color:white;border-radius:7px}.controls button{font:inherit;font-size:24px;color:white;background:none;border:0;min-width:40px;min-height:40px;cursor:pointer}:focus-visible{outline:3px solid orange}button:disabled{opacity:.4}@media(max-width:700px){.deck{padding:0 0 70px}.slide{aspect-ratio:auto;min-height:calc(100dvh - 70px);padding:26px 22px;box-shadow:none}}@media print{@page{size:landscape;margin:0}.deck{padding:0}.slide,.slide.active{display:flex!important;height:100vh;min-height:100vh;break-after:page;box-shadow:none}.controls{display:none}}
</style></head><body><main class="deck">""" + "".join(slides) + """</main><nav class="controls" aria-label="Slides"><button id="prev" aria-label="Previous slide">←</button><output id="counter"></output><button id="next" aria-label="Next slide">→</button></nav><script>
(()=>{const s=[...document.querySelectorAll('.slide')],p=document.querySelector('#prev'),n=document.querySelector('#next'),c=document.querySelector('#counter');let i=0;function show(v){i=Math.max(0,Math.min(s.length-1,v));s.forEach((x,j)=>x.classList.toggle('active',j===i));p.disabled=i===0;n.disabled=i===s.length-1;c.value=(i+1)+' / '+s.length;history.replaceState(null,'','#slide-'+(i+1))}p.onclick=()=>show(i-1);n.onclick=()=>show(i+1);window.onkeydown=e=>{if(['ArrowRight','PageDown'].includes(e.key))show(i+1);if(['ArrowLeft','PageUp'].includes(e.key))show(i-1)};const m=/#slide-(\\d+)/.exec(location.hash);show(m?Number(m[1])-1:0)})();
</script></body></html>"""


def write_reports(config: dict[str, Any]) -> dict[str, Path]:
    outputs = {
        "csv": output_path(config, "grades.csv"),
        "markdown": output_path(config, "grades.md"),
        "class-report": output_path(config, "class_report.html"),
    }
    outputs["csv"].parent.mkdir(parents=True, exist_ok=True)
    outputs["csv"].write_text(export_grade_text(config, "csv"), encoding="utf-8-sig")
    outputs["markdown"].write_text(export_grade_text(config, "markdown"), encoding="utf-8")
    outputs["class-report"].write_text(classroom_html(config), encoding="utf-8")
    return outputs
