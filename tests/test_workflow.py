from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from c_assignment_reviewer.cli import init_workspace
from c_assignment_reviewer.core import audit, atomic_json, discover, load_config, load_records, output_path, read_c, run_source, save_record, score_statuses
from c_assignment_reviewer.report import classroom_html, export_grade_text, write_reports
from c_assignment_reviewer.server import create_app


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="c-review-test-")
        self.workspace = Path(self.temp.name) / "fictional"
        shutil.copytree(ROOT / "examples" / "demo", self.workspace, ignore=shutil.ignore_patterns("review-output", "__pycache__"))
        self.config = load_config(self.workspace / "assignment.yaml")

    def tearDown(self):
        self.temp.cleanup()

    def test_discovery_late_duplicate_case_and_named_id(self):
        folder = self.workspace / "late-submissions"
        folder.mkdir()
        (folder / "TASK_1_demoC.C").write_text('int main(void){return 0;}')
        self.config["sources"].append({"path": "late-submissions", "late": True, "pattern": r"^TASK_(?P<question>1|2)_(?P<student_id>[A-Za-z0-9-]+)\.c$"})
        files, warnings = discover(self.config)
        self.assertEqual(len(files), 3)
        self.assertTrue(files["democ"]["1"]["late"])
        self.assertIn("case-only", files["democ"]["1"]["naming_note"])
        (folder / "TASK_1_demoA.c").write_text('int main(void){return 0;}')
        _, warnings = discover(self.config)
        self.assertTrue(any("duplicate" in text for text in warnings))
        (folder / "BAD_demoD.c").write_text('int main(void){return 0;}')
        _, warnings = discover(self.config)
        self.assertTrue(any("unmatched" in text for text in warnings))
        self.config["sources"] = [{"path": "submissions", "late": False, "pattern": r"^TASK_(?P<question>1|2)_(?P<student_id>demoA|demoB)_(?P<named_id>[A-Za-z0-9-]+)\.c$"}]
        target = self.workspace / "submissions" / "TASK_1_demoA_otherID.c"
        target.write_text('int main(void){return 0;}')
        files, _ = discover(self.config)
        self.assertTrue(files["demoa"]["1"]["naming_issue"])
        self.config["sources"][0]["pattern"] = r"^TASK_?(?P<question>1|2)_(?P<student_id>[A-Za-z0-9-]+)\.c$"
        self.config["sources"][0]["name_pattern"] = r"^TASK_(?P<question>1|2)_(?P<student_id>[A-Za-z0-9-]+)\.c$"
        (self.workspace / "submissions" / "TASK1_demoC.c").write_text('int main(void){return 0;}')
        files, _ = discover(self.config)
        self.assertTrue(files["democ"]["1"]["naming_issue"])

    def test_runtime_compile_timeout_output_compatibility_and_block(self):
        source = self.workspace / "runtime.c"
        source.write_text('int main(void){ this is invalid; }')
        self.assertFalse(run_source(source, "")["compile_ok"])
        source.write_text('int main(void){for(;;){} }')
        self.assertTrue(run_source(source, "", {"timeout_seconds": 0.5})["timed_out"])
        source.write_text('#include <stdio.h>\nint main(void){for(;;) putchar(\'x\');}')
        big = run_source(source, "", {"max_output_bytes": 4096, "timeout_seconds": 0.5})
        self.assertLessEqual(len(big["stdout"].encode()), 4096)
        self.assertTrue(big["output_truncated"])
        source.write_text('#include <stdio.h>\nint main(void){int n;scanf_s("%d",&n);printf("%d",n);}')
        compat = run_source(source, "42\n")
        self.assertTrue(compat["compile_ok"])
        self.assertTrue(compat["compatibility_mode"])
        self.assertIn("42", compat["stdout"])
        source.write_text('#include <stdio.h>\nint main(void){fopen("x","w");}')
        blocked = run_source(source, "")
        self.assertFalse(blocked["compile_ok"])
        self.assertEqual(blocked["sandbox_mode"], "blocked")

    def test_audit_record_reaudit_and_reports(self):
        first = audit(self.config)
        self.assertEqual((first["meta"]["student_count"], first["meta"]["file_count"]), (2, 4))
        self.assertEqual(first["students"]["demoa"]["final"], 5.0)
        self.assertEqual(first["students"]["demob"]["final"], 3.5)
        atomic_json(output_path(self.config, "audit_results.json"), first)
        saved = save_record(self.config, "demoA", 4.5, "Teacher checked an edge case.")
        second = audit(self.config)
        atomic_json(output_path(self.config, "audit_results.json"), second)
        preserved = load_records(self.config)["records"]["demoa"]
        self.assertEqual(preserved["score"], 4.5)
        self.assertEqual(preserved["comment"], "Teacher checked an edge case.")
        self.assertEqual(preserved["submitted_at"], saved["submitted_at"])
        updated = save_record(self.config, "demoA", 5.0, "Updated teacher comment.")
        self.assertEqual(updated["submitted_at"], saved["submitted_at"])
        paths = write_reports(self.config)
        self.assertTrue(all(path.exists() for path in paths.values()))
        self.assertIn("Updated teacher comment.", export_grade_text(self.config, "csv"))
        classroom = classroom_html(self.config)
        self.assertNotIn("demoa", classroom.lower())
        self.assertNotIn("demob", classroom.lower())
        self.assertNotIn("5.0", classroom)
        self.assertIn("Read both values", classroom)

    def test_http_flow_and_validation(self):
        atomic_json(output_path(self.config, "audit_results.json"), audit(self.config))
        client = create_app(self.config).test_client()
        self.assertEqual(client.get("/api/results").status_code, 200)
        self.assertEqual(client.get("/api/submission-records").json["records"], {})
        self.assertEqual(client.post("/api/submission-records/demoA", json={"submitted": True, "score": 4.25, "comment": "no"}).status_code, 400)
        saved = client.post("/api/submission-records/demoA", json={"submitted": True, "score": 4.5, "comment": "Reviewed."})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(client.get("/api/submission-records").json["records"]["demoa"]["score"], 4.5)
        run = client.post("/api/run", json={"student_id": "demoA", "question": "1", "stdin": "7 4\n"})
        self.assertEqual(run.status_code, 200)
        self.assertTrue(run.json["grade_unchanged"])
        self.assertIn("11", run.json["stdout"])
        self.assertEqual(client.get("/api/export/csv").status_code, 200)
        self.assertEqual(client.get("/api/export/class-report").status_code, 200)
        self.assertIn("'unsafe-inline'", client.get("/api/export/class-report").headers["Content-Security-Policy"])
        self.assertEqual(client.post("/api/submission-records/demoA", json={"submitted": False}).status_code, 200)
        self.assertEqual(client.get("/api/submission-records").json["records"], {})

    def test_score_contract_and_init(self):
        self.assertEqual(score_statuses(["pass", "minor"], self.config["grading"]), 4)
        self.assertEqual(score_statuses(["wrong", "minor"], self.config["grading"]), 3)
        self.assertEqual(score_statuses(["missing", "missing"], self.config["grading"]), 0)
        self.config["roster"] = ["demoAbsent"]
        self.assertEqual(audit(self.config)["students"]["demoabsent"]["final"], 0)
        target = Path(self.temp.name) / "initialized"
        init_workspace(target)
        self.assertTrue((target / "assignment.yaml").exists())
        self.assertTrue((target / "checks.py").exists())
        self.assertTrue((target / "submissions").is_dir())
        self.assertTrue((target / "late-submissions").is_dir())


if __name__ == "__main__":
    unittest.main()
