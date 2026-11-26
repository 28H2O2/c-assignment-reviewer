"""Assignment-specific reusable teacher comments, separate from grade records."""

from datetime import datetime
import json
import threading
from uuid import uuid4

from flask import jsonify, request

from .core import atomic_json, output_path


def register_comments(app, config):
    path = output_path(config, "comment_templates.json")
    lock = threading.Lock()

    def read():
        if not path.exists():
            return {"items": []}
        return json.loads(path.read_text(encoding="utf-8"))

    @app.get("/api/comment-templates")
    def comment_templates():
        with lock:
            return jsonify(read())

    @app.post("/api/comment-templates")
    def save_comment_template():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="请选择题目并填写评语"), 400
        question, text = payload.get("question"), payload.get("text")
        if not isinstance(question, str) or question not in config["questions"] or not isinstance(text, str) or not 1 <= len(text.strip()) <= 2000:
            return jsonify(error="请选择有效题目，评语应为1～2000字"), 400
        text = text.strip()
        item_id = payload.get("id")
        with lock:
            data = read()
            old = next((item for item in data["items"] if item["id"] == item_id), None)
            if item_id is not None and old is None:
                return jsonify(error="该评语已不存在，请刷新后重试"), 404
            duplicate = next((item for item in data["items"] if item["question"] == question and item["text"] == text and item["id"] != item_id), None)
            if duplicate:
                return jsonify(error="该题已保存这条评语"), 409
            if old is None and len(data["items"]) >= 500:
                return jsonify(error="评语库已满，请先整理已有评语"), 400
            item = old or {"id": uuid4().hex}
            item.update(question=question, text=text, updated_at=datetime.now().astimezone().isoformat(timespec="seconds"))
            if old is None:
                data["items"].append(item)
            atomic_json(path, data)
            return jsonify(data)

    @app.delete("/api/comment-templates/<item_id>")
    def delete_comment_template(item_id):
        with lock:
            data = read()
            items = [item for item in data["items"] if item["id"] != item_id]
            if len(items) == len(data["items"]):
                return jsonify(error="该评语已不存在"), 404
            data["items"] = items
            atomic_json(path, data)
            return jsonify(data)
