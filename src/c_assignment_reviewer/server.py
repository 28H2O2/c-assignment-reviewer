"""Loopback-only teacher workbench API."""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path

from flask import Flask, abort, jsonify, make_response, request, send_file

from .core import atomic_json, discover, load_records, load_results, output_path, run_source, save_record
from .report import classroom_html, export_grade_text
from .comments import register_comments


def create_app(config: dict, *, student_names: dict[str, str] | None = None) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    record_lock = threading.Lock()
    register_comments(app, config)

    @app.after_request
    def headers(response):
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return send_file(Path(app.static_folder) / "index.html")

    @app.get("/api/results")
    def results():
        try:
            data = load_results(config)
            if student_names:
                for sid, student in data["students"].items():
                    if sid in student_names:
                        student["display_name"] = student_names[sid]
            return jsonify(data)
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc)}), 503

    @app.get("/api/submission-records")
    def records():
        try:
            return jsonify(load_records(config))
        except (ValueError, FileNotFoundError) as exc:
            return jsonify({"error": str(exc)}), 503

    @app.post("/api/submission-records/<sid>")
    def update_record(sid):
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload.get("submitted"), bool):
            return jsonify({"error": "submitted must be a boolean"}), 400
        with record_lock:
            try:
                if payload["submitted"]:
                    student = load_results(config)["students"].get(sid.lower())
                    if student is None:
                        return jsonify({"error": "student not found"}), 404
                    record = save_record(config, sid, payload.get("score", student["final"]), payload.get("comment", student["comment"]))
                else:
                    data = load_records(config)
                    data["records"].pop(sid.lower(), None)
                    atomic_json(output_path(config, "submission_records.json"), data)
                    record = None
            except (ValueError, TypeError) as exc:
                return jsonify({"error": str(exc)}), 400
            except (FileNotFoundError, KeyError) as exc:
                return jsonify({"error": str(exc)}), 404
        return jsonify({"student_id": sid.lower(), "record": record})

    @app.post("/api/run")
    def run():
        payload = request.get_json(silent=True) or {}
        sid = str(payload.get("student_id", "")).lower()
        qid = str(payload.get("question", ""))
        stdin = str(payload.get("stdin", ""))
        if qid not in config["questions"] or not sid:
            return jsonify({"error": "invalid student or question"}), 400
        if config.get("version_selection"):
            item = load_results(config)["students"].get(sid, {}).get("files", {}).get(qid)
        else:
            files, _ = discover(config)
            item = files.get(sid, {}).get(qid)
        if item is None:
            return jsonify({"error": "source file not found"}), 404
        try:
            path = Path(item["path"])
            if item.get("source_sha256"):
                import hashlib
                if hashlib.sha256(path.read_bytes()).hexdigest() != item["source_sha256"]:
                    return jsonify({"error": "源码已变化，请重新审核后运行"}), 409
            limits = dict(config.get("runtime", {}))
            # Only configured fixtures are selectable; never accept compiler/runtime
            # arguments supplied directly by an HTTP client.
            test_index = payload.get("test_index")
            if type(test_index) is int:
                cases = config["questions"][qid]["tests"]
                if not 0 <= test_index < len(cases):
                    return jsonify({"error": "invalid test index"}), 400
                case = cases[test_index]
                if stdin == str(case["input"]):
                    limits.update(case.get("runtime", {}))
            result = run_source(path, stdin, limits)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({**result, "student_id": sid, "question": qid, "filename": item["filename"], "grade_unchanged": True})

    @app.get("/api/export/<kind>")
    def export(kind):
        if kind == "json":
            return send_file(output_path(config, "audit_results.json"), as_attachment=True)
        if kind == "class-report":
            response = make_response(classroom_html(config))
            response.headers["Content-Type"] = "text/html; charset=utf-8"
            response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'"
            return response
        if kind in {"csv", "markdown"}:
            try:
                payload = export_grade_text(config, kind)
            except FileNotFoundError:
                abort(404)
            suffix = "csv" if kind == "csv" else "md"
            mime = "text/csv" if kind == "csv" else "text/markdown"
            return payload, 200, {"Content-Type": f"{mime}; charset=utf-8", "Content-Disposition": f'attachment; filename="grades.{suffix}"'}
        abort(404)

    return app


def serve(
    config: dict, port: int = 8765, open_browser: bool = True, *,
    student_names: dict[str, str] | None = None,
) -> None:
    app = create_app(config, student_names=student_names)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
