"""Submission discovery, bounded execution, configurable audit, and durable records."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
import resource
import shutil
import statistics
import subprocess
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

STATUSES = {"pass", "minor", "wrong"}
_SANDBOX_UNAVAILABLE = False
_COMPILE_CACHE: dict[str, tuple[bytes, bytes, bool, list[str]]] = {}
BLOCKED_CALLS = re.compile(
    r"\b(?:system|fork|vfork|exec\w*|posix_spawn\w*|popen|fopen|freopen|remove|unlink|rename|"
    r"open|creat|socket|connect|bind|listen|accept|kill|chmod|chown|chdir)\s*\("
)


def read_c(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def load_config(path: Path) -> dict[str, Any]:
    path = path.resolve()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("assignment.yaml must be a mapping")
    required = {"title", "questions", "sources", "plugin", "grading"}
    missing = required - set(data)
    if missing:
        raise ValueError("missing configuration keys: " + ", ".join(sorted(missing)))
    if not isinstance(data["questions"], dict) or not data["questions"]:
        raise ValueError("questions must be a nonempty mapping")
    for qid, question in data["questions"].items():
        if not isinstance(question, dict) or not isinstance(question.get("tests"), list) or not question["tests"]:
            raise ValueError(f"question {qid} requires tests")
        if any("input" not in item for item in question["tests"]):
            raise ValueError(f"question {qid} has a test without input")
    tiers = data["grading"].get("tiers", {})
    for kind in ("minor", "wrong"):
        if not isinstance(tiers.get(kind), dict) or any(str(count) not in tiers[kind] for count in range(1, len(data["questions"]) + 1)):
            raise ValueError(f"grading.tiers.{kind} needs entries 1..{len(data['questions'])}")
    if "all_pass" not in tiers:
        raise ValueError("grading.tiers.all_pass is required")
    data["_config_path"] = str(path)
    data["_base"] = str(path.parent)
    return data


def workspace_path(config: dict[str, Any], value: str) -> Path:
    base = Path(config["_base"]).resolve()
    result = (base / value).resolve()
    if result != base and base not in result.parents:
        raise ValueError(f"path leaves assignment workspace: {value}")
    return result


def output_path(config: dict[str, Any], name: str) -> Path:
    return workspace_path(config, config.get("output_dir", "review-output")) / name


def load_plugin(config: dict[str, Any]):
    path = workspace_path(config, config["plugin"])
    spec = importlib.util.spec_from_file_location("assignment_checks", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load plugin: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, "check", None)):
        raise ValueError("plugin must define check(question, source, tests, config)")
    return module


def discover(config: dict[str, Any]) -> tuple[dict[str, dict[str, dict[str, Any]]], list[str]]:
    """Match source filename regexes; first source wins on a duplicate."""
    students: dict[str, dict[str, dict[str, Any]]] = {}
    warnings: list[str] = []
    for source in config["sources"]:
        folder = (Path(config["_base"]) / source["path"]).resolve() if config.get("allow_external_sources", False) else workspace_path(config, source["path"])
        pattern = re.compile(source["pattern"], re.IGNORECASE)
        exact_pattern = re.compile(source["pattern"])
        name_pattern = re.compile(source.get("name_pattern", source["pattern"]))
        relaxed_name_pattern = re.compile(source.get("name_pattern", source["pattern"]), re.IGNORECASE)
        if not folder.exists():
            warnings.append(f"missing source directory: {source['path']}")
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.suffix.lower() != ".c":
                continue
            match = pattern.fullmatch(path.name)
            if match is None:
                warnings.append(f"unmatched C file: {path.name}")
                continue
            captures = match.groupdict()
            sid = captures.get("student_id", "").lower()
            qid = captures.get("question", "")
            if not sid or qid not in config["questions"]:
                warnings.append(f"invalid student or question in: {path.name}")
                continue
            named_id = captures.get("named_id") or sid
            structural_issue = relaxed_name_pattern.fullmatch(path.name) is None
            naming_issue = named_id.lower() != sid or structural_issue
            case_note = not naming_issue and (exact_pattern.fullmatch(path.name) is None or name_pattern.fullmatch(path.name) is None or path.suffix != ".c")
            version = captures.get("version") or ""
            item = {
                "path": str(path.resolve()), "filename": path.name,
                "late": bool(source.get("late", False)),
                "naming_issue": naming_issue,
                "naming_note": "embedded ID differs from submitter ID" if named_id.lower() != sid else ("filename structure differs from required pattern" if structural_issue else ("case-only filename difference" if case_note else "")),
                "version_rank": [int("最终" in version or "final" in version.lower()), int(re.search(r"\d+", version).group()) if re.search(r"\d+", version) else 0],
            }
            if config.get("version_selection") == "final-number-score":
                entry = students.setdefault(sid, {}).setdefault(qid, {**item, "candidates": []})
                entry["candidates"].append(item)
                continue
            if qid in students.setdefault(sid, {}):
                warnings.append(f"duplicate source kept first: {sid} / {qid} / {path.name}")
                continue
            students[sid][qid] = item
    return students, warnings


def _clean_for_calls(source: str) -> str:
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    source = re.sub(r"//[^\n]*", "", source)
    source = re.sub(r'"(?:\\.|[^"\\])*"', '""', source)
    return source


def _limits(memory_mb: int, output_bytes: int, cpu_seconds: int) -> None:
    requested = [
        (resource.RLIMIT_CPU, cpu_seconds),
        (resource.RLIMIT_FSIZE, output_bytes),
        (resource.RLIMIT_NOFILE, 32),
        (resource.RLIMIT_AS, memory_mb * 1024 * 1024),
    ]
    if hasattr(resource, "RLIMIT_NPROC"):
        requested.append((resource.RLIMIT_NPROC, 64))
    for kind, amount in requested:
        try:
            _, hard = resource.getrlimit(kind)
            value = min(amount, hard) if hard != resource.RLIM_INFINITY else amount
            resource.setrlimit(kind, (value, value))
        except (OSError, ValueError):
            # macOS may reject individual limits; the remaining limits still apply.
            continue


def _sandbox_command(executable: Path, temp_dir: Path) -> tuple[list[str], str]:
    if _SANDBOX_UNAVAILABLE:
        return [str(executable)], "limits-only"
    sandbox = shutil.which("sandbox-exec")
    if not sandbox:
        return [str(executable)], "limits-only"
    safe_temp = str(temp_dir).replace('"', '\\"')
    profile = (
        "(version 1)\n(deny default)\n(allow process*)\n(allow sysctl-read)\n"
        "(allow file-read*)\n" + f'(allow file-write* (subpath "{safe_temp}"))\n' + "(deny network*)\n"
    )
    return [sandbox, "-p", profile, str(executable)], "macos-sandbox"


def run_source(path: Path, stdin: str, limits: dict[str, Any] | None = None) -> dict[str, Any]:
    global _SANDBOX_UNAVAILABLE
    limits = limits or {}
    timeout = max(0.1, min(float(limits.get("timeout_seconds", 3)), 15))
    output_bytes = max(4096, min(int(limits.get("max_output_bytes", 262144)), 1048576))
    memory_mb = max(64, min(int(limits.get("memory_mb", 256)), 1024))
    if len(stdin.encode("utf-8")) > 16384:
        raise ValueError("stdin exceeds 16 KiB")
    source = read_c(path)
    blocked = sorted(set(BLOCKED_CALLS.findall(_clean_for_calls(source))))
    if blocked:
        return {"compile_ok": False, "compatibility_mode": False, "compile_error": "blocked system call: " + ", ".join(blocked), "exit_code": None, "timed_out": False, "output_truncated": False, "duration_ms": 0, "stdout": "", "stderr": "", "sandbox_mode": "blocked"}
    with tempfile.TemporaryDirectory(prefix="c-assignment-run-") as temp_name:
        temp_dir = Path(temp_name)
        source_file = temp_dir / "student.c"
        executable = temp_dir / "student.out"
        source_file.write_text(source, encoding="utf-8")
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler:
            raise RuntimeError("C compiler not found (clang or cc)")
        command = [compiler, "-std=c11", "-Wall", "-Wextra", "-Wno-unknown-pragmas", str(source_file), "-o", str(executable)]
        compatibility_notes = []
        if limits.get("compat_gets") and re.search(r"\bgets\s*\(", _clean_for_calls(source)):
            header = temp_dir / "compat.h"
            header.write_text("char *review_gets(char *);\n#define gets review_gets\n")
            shim = temp_dir / "gets_compat.c"
            shim.write_text('#include <stdio.h>\nchar *review_gets(char *s) { int c; char *p=s; while ((c=getchar())!=EOF && c!=\'\\n\') *p++=(char)c; *p=0; return c==EOF && p==s ? 0 : s; }\n')
            command.extend(["-include", str(header), str(shim)])
            compatibility_notes.append("gets：临时链接等价逐字符行输入实现，原文件不变")
        sequence = limits.get("rand_sequence")
        if sequence is not None:
            if not isinstance(sequence, list) or not sequence or len(sequence) > 4096 or any(type(v) is not int or not 0 <= v <= 2_147_483_647 for v in sequence):
                raise ValueError("rand_sequence must contain 1..4096 nonnegative C int values")
            stub = temp_dir / "random_stub.c"
            stub.write_text('#include <stdio.h>\n#include <stdlib.h>\nstatic unsigned int calls;\nstatic const char *cursor;\nint review_rand(void){char *end;long value;calls++;if(!cursor)cursor=getenv("REVIEW_RAND_VALUES");if(!cursor||!*cursor)return 0;value=strtol(cursor,&end,10);cursor=*end?end+1:end;return (int)value;}\nvoid review_srand(unsigned int s){(void)s;}\n__attribute__((destructor)) static void report(void){fprintf(stderr,"\\n__review_rand_calls__:%u\\n",calls);}\n')
            command.extend(["-Drand=review_rand", "-Dsrand=review_srand", str(stub)])
        compile_key = hashlib.sha256(json.dumps([source, compiler, bool(limits.get("compat_gets")), sequence is not None], ensure_ascii=False).encode()).hexdigest()
        cached = _COMPILE_CACHE.get(compile_key) if limits.get("cache_compile") else None
        if cached:
            executable.write_bytes(cached[0])
            executable.chmod(0o700)
            compiled = subprocess.CompletedProcess(command, 0, b"", cached[1])
        else:
            compiled = subprocess.run(command, cwd=temp_dir, capture_output=True, timeout=30, check=False)
        compatibility = bool(compatibility_notes)
        if cached:
            compatibility, compatibility_notes = cached[2], list(cached[3])
        if compiled.returncode and re.search(r"\b(?:scanf_s|printf_s)\s*\(", source):
            modified = re.sub(r"\bscanf_s\s*\(", "scanf(", source)
            modified = re.sub(r"\bprintf_s\s*\(", "printf(", modified)
            source_file.write_text(modified, encoding="utf-8")
            compiled = subprocess.run(command, cwd=temp_dir, capture_output=True, timeout=30, check=False)
            compatibility = compiled.returncode == 0
            compatibility_notes.append("scanf_s/printf_s：临时兼容为标准输入输出函数")
        if compiled.returncode:
            return {"compile_ok": False, "compatibility_mode": False, "compile_error": compiled.stderr.decode("utf-8", "replace")[:12000], "exit_code": None, "timed_out": False, "output_truncated": False, "duration_ms": 0, "stdout": "", "stderr": "", "sandbox_mode": "not-run"}
        if limits.get("cache_compile") and not cached:
            _COMPILE_CACHE[compile_key] = (executable.read_bytes(), compiled.stderr, compatibility, list(compatibility_notes))
        run_command, sandbox_mode = _sandbox_command(executable, temp_dir)
        def launch(cmd: list[str], label: str) -> dict[str, Any]:
            started = time.monotonic()
            stdout_file = temp_dir / (label + "-stdout")
            stderr_file = temp_dir / (label + "-stderr")
            with stdout_file.open("wb") as out, stderr_file.open("wb") as err:
                proc = subprocess.Popen(cmd, cwd=temp_dir, stdin=subprocess.PIPE, stdout=out, stderr=err, preexec_fn=lambda: _limits(memory_mb, output_bytes, max(1, math.ceil(timeout))), env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8", **({"REVIEW_RAND_VALUES": ",".join(map(str, sequence))} if sequence is not None else {})})
                try:
                    proc.communicate(stdin.encode("utf-8"), timeout=timeout)
                    timed_out = False
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    timed_out = True
            raw_out = stdout_file.read_bytes()
            raw_err = stderr_file.read_bytes()
            stderr = raw_err[:output_bytes].decode("utf-8", "replace")
            calls = re.search(r"\n__review_rand_calls__:(\d+)\n", stderr) if sequence is not None else None
            if calls:
                stderr = stderr[:calls.start()] + stderr[calls.end():]
            return {"exit_code": proc.returncode, "timed_out": timed_out, "output_truncated": len(raw_out) >= output_bytes or len(raw_err) >= output_bytes, "stdout": raw_out[:output_bytes].decode("utf-8", "replace"), "stderr": stderr, "duration_ms": round((time.monotonic() - started) * 1000, 3), **({"rand_calls": int(calls[1]), "rand_exhausted": int(calls[1]) > len(sequence)} if calls else {})}

        def measured(label):
            global _SANDBOX_UNAVAILABLE
            nonlocal sandbox_mode, run_command
            result = launch(run_command, label)
            if sandbox_mode == "macos-sandbox" and result["exit_code"] == 71 and "sandbox_apply: Operation not permitted" in result["stderr"]:
                _SANDBOX_UNAVAILABLE = True
                sandbox_mode = "limits-only"
                run_command = [str(executable)]
                result = launch(run_command, label + "-fallback")
            return result

        repeats = max(1, min(int(limits.get("repeats", 1)), 5))
        warmups = max(0, min(int(limits.get("warmup_runs", 0)), 1))
        warmup_results = [measured("warmup") for _ in range(warmups)]
        runs = [measured(f"run-{i}") for i in range(repeats)]
        if repeats > 1 and statistics.median(r["duration_ms"] for r in runs) > 1000:
            runs.extend(measured(f"retest-{i}") for i in range(repeats))
        result = runs[0]
        # A later failure must not be hidden by a successful first repetition.
        result = next((r for r in runs if r["timed_out"] or r["exit_code"] != 0), result)
        return {"compile_ok": True, "compatibility_mode": compatibility, "compatibility_notes": compatibility_notes, "compile_error": "", "compile_warnings": compiled.stderr.decode("utf-8", "replace")[:12000], "sandbox_mode": sandbox_mode, **result, "duration_ms": statistics.median(r["duration_ms"] for r in runs), **({"measurement_runs": runs, "warmup_runs": warmup_results, "timing_excludes_compile": True} if repeats > 1 else {})}


def score_statuses(statuses: list[str], grading: dict[str, Any]) -> float:
    if not statuses or all(value == "missing" for value in statuses):
        return 0.0
    wrong = sum(value in {"wrong", "missing"} for value in statuses)
    minor = statuses.count("minor")
    tiers = grading["tiers"]
    if wrong:
        base = float(tiers["wrong"][str(wrong)]) - float(tiers.get("extra_minor_with_wrong", 0)) * minor
    elif minor:
        base = float(tiers["minor"][str(minor)])
    else:
        base = float(tiers["all_pass"])
    return max(0.0, base)


def assess_candidate(item: dict, qid: str, config: dict, plugin) -> dict:
    path = Path(item["path"])
    source = read_c(path)
    tests = []
    for case in config["questions"][qid]["tests"]:
        run = run_source(path, str(case["input"]), {**config.get("runtime", {}), **case.get("runtime", {})})
        tests.append({**case, "name": str(case.get("name", "test")), "run": run})
        if not run["compile_ok"] or (run["timed_out"] and not case.get("diagnostic", False) and not case.get("handled_by_plugin", False)):
            break
    failures = [t for t in tests if not t.get("diagnostic", False) and (not t["run"]["compile_ok"] or (t["run"]["timed_out"] and not t.get("handled_by_plugin", False)))]
    if failures:
        assessment = {"status": "wrong", "reasons": ["编译失败或评分用例超时"], "evidence": [f"{t['name']}: " + (t["run"]["compile_error"][:1000] or "运行超时") for t in failures]}
        # Still collect static review flags without letting a plugin override the failure.
        if callable(getattr(plugin, "review_source", None)):
            assessment.update(plugin.review_source(qid, source))
    else:
        assessment = plugin.check(qid, source, tests, config)
    if not isinstance(assessment, dict) or assessment.get("status") not in STATUSES or not isinstance(assessment.get("reasons"), list) or not isinstance(assessment.get("evidence"), list):
        raise ValueError(f"plugin returned invalid assessment for {qid}")
    return {**item, **assessment, "tests": tests, "source": source, "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def audit(config: dict[str, Any]) -> dict[str, Any]:
    plugin = load_plugin(config)
    discovered, warnings = discover(config)
    qids = list(config["questions"])
    students: dict[str, Any] = {}
    roster = {str(value).lower() for value in config.get("roster", [])}
    for sid in sorted(set(discovered) | roster):
        files = discovered.get(sid, {})
        details: dict[str, Any] = {}
        statuses: dict[str, str] = {}
        for qid in qids:
            item = files.get(qid)
            if item is None:
                statuses[qid] = "missing"
                details[qid] = {"status": "missing", "reasons": ["source file missing"], "evidence": [], "tests": [], "source": "", "filename": "", "path": "", "source_sha256": ""}
                continue
            candidates = item.get("candidates", [item])
            assessments = [assess_candidate(candidate, qid, config, plugin) for candidate in candidates]
            selected = assessments[0]
            if config.get("version_selection"):
                for candidate in assessments:
                    candidate_score = score_statuses([candidate["status"]], config["grading"])
                    deduction_rules = config["grading"].get("deductions", {})
                    for field, rule in (("naming_issue", "naming"), ("late", "late")):
                        if candidate.get(field):
                            candidate_score -= float(deduction_rules.get(rule, 0))
                    if callable(getattr(plugin, "deductions", None)):
                        candidate_score -= sum(float(d["amount"]) for d in plugin.deductions(sid, {qid: candidate}, config))
                    candidate["selection_score"] = max(0, candidate_score)
                ranked = sorted(assessments, key=lambda f: (-f.get("version_rank", [0, 0])[0], -f.get("version_rank", [0, 0])[1], -f["selection_score"], f["filename"]))
                selected = ranked[0]
                selected["candidates"] = [{k: v for k, v in f.items() if k != "candidates"} for f in assessments]
                selected["selection_reason"] = "最终版优先 → 最高数字后缀 → 同级评分最高 → 文件名排序；" + ("仅一份候选" if len(ranked) == 1 else f"共 {len(ranked)} 份候选")
            statuses[qid] = selected["status"]
            details[qid] = selected

        tier = score_statuses(list(statuses.values()), config["grading"])
        files = {qid: detail for qid, detail in details.items() if detail.get("path")}
        deduction_config = config["grading"].get("deductions", {})
        deductions = []
        if any(item.get("late") for item in files.values()) and deduction_config.get("late"):
            deductions.append({"reason": "late submission", "amount": float(deduction_config["late"])})
        if any(item.get("naming_issue") for item in files.values()) and deduction_config.get("naming"):
            deductions.append({"reason": "filename ID mismatch", "amount": float(deduction_config["naming"])})
        if callable(getattr(plugin, "deductions", None)):
            extra = plugin.deductions(sid, details, config)
            if not isinstance(extra, list):
                raise ValueError("plugin deductions() must return a list")
            for deduction in extra:
                if not isinstance(deduction, dict) or not isinstance(deduction.get("reason"), str) or not isinstance(deduction.get("amount"), (int, float)):
                    raise ValueError("invalid plugin deduction")
            deductions.extend(extra)
        final = max(0.0, tier - sum(float(item["amount"]) for item in deductions))
        comments = [f"{qid}: {details[qid]['reasons'][0]}" for qid in qids if statuses[qid] != "pass"]
        students[sid] = {"id": sid, "statuses": statuses, "files": details, "tier": tier, "deductions": deductions, "final": final, "comment": "; ".join(comments + [d["reason"] for d in deductions]) or config.get("pass_comment", "All configured checks passed."), "late": any(item.get("late") for item in files.values()), "naming_notes": [item["naming_note"] for item in files.values() if item.get("naming_note")], "similarity": []}
        if callable(config.get("_progress")):
            config["_progress"](len(students), len(set(discovered) | roster))
    if callable(getattr(plugin, "postprocess", None)):
        plugin.postprocess(students, config)
    return {"meta": {"title": config["title"], "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"), "student_count": len(students), "file_count": sum(len(item.get("candidates", [item])) for files in discovered.values() for item in files.values()), "warnings": warnings, "score_distribution": dict(Counter(str(student["final"]) for student in students.values()))}, "questions": config["questions"], "grading": config["grading"], "students": students}


def load_results(config: dict[str, Any]) -> dict[str, Any]:
    path = output_path(config, "audit_results.json")
    if not path.exists():
        raise FileNotFoundError("run audit before opening the workbench")
    return json.loads(path.read_text(encoding="utf-8"))


def load_records(config: dict[str, Any]) -> dict[str, Any]:
    path = output_path(config, "submission_records.json")
    if not path.exists():
        return {"version": 1, "records": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("records"), dict):
        raise ValueError("invalid submission records")
    return data


def save_record(config: dict[str, Any], sid: str, score: float, comment: str) -> dict[str, Any]:
    results = load_results(config)
    sid = sid.lower()
    if sid not in results["students"]:
        raise KeyError(sid)
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError("score must be finite")
    max_score = float(config["grading"]["tiers"]["all_pass"])
    step = float(config["grading"].get("score_step", 0.5))
    if not 0 <= score <= max_score or not math.isclose(score / step, round(score / step), abs_tol=1e-9):
        raise ValueError(f"score must be from 0 to {max_score:g} in steps of {step:g}")
    if not isinstance(comment, str) or len(comment) > 2000:
        raise ValueError("comment must be text of at most 2000 characters")
    data = load_records(config)
    old = data["records"].get(sid, {})
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    record = {"student_id": sid, "score": float(score), "comment": comment.strip(), "submitted_at": old.get("submitted_at", now), "updated_at": now}
    data["records"][sid] = record
    atomic_json(output_path(config, "submission_records.json"), data)
    return record
