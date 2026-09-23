"""Command line entrypoint."""

from __future__ import annotations

import argparse
import shutil
from importlib.resources import files
from pathlib import Path

from .core import atomic_json, audit, load_config, output_path
from .report import write_reports
from .server import serve


def init_workspace(target: Path) -> None:
    target = target.resolve()
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"target is not empty: {target}")
    target.mkdir(parents=True, exist_ok=True)
    starter = files("c_assignment_reviewer").joinpath("starter")
    for name in ("assignment.yaml", "checks.py"):
        target.joinpath(name).write_bytes(starter.joinpath(name).read_bytes())
    target.joinpath("submissions").mkdir(exist_ok=True)
    target.joinpath("late-submissions").mkdir(exist_ok=True)
    print(f"Initialized {target}. Edit assignment.yaml and checks.py, then add C sources to submissions/.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="c-assignment-reviewer")
    commands = parser.add_subparsers(dest="command", required=True)
    init_parser = commands.add_parser("init", help="create a new assignment workspace")
    init_parser.add_argument("directory", type=Path)
    for name in ("audit", "serve", "report"):
        sub = commands.add_parser(name)
        sub.add_argument("--config", type=Path, required=True)
        if name == "serve":
            sub.add_argument("--port", type=int, default=8765)
            sub.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "init":
        init_workspace(args.directory)
        return
    config = load_config(args.config)
    if args.command == "audit":
        result = audit(config)
        atomic_json(output_path(config, "audit_results.json"), result)
        print(f"Audited {result['meta']['student_count']} students and {result['meta']['file_count']} C files.")
        for warning in result["meta"]["warnings"]:
            print("warning:", warning)
    elif args.command == "report":
        for path in write_reports(config).values():
            print(path)
    elif args.command == "serve":
        serve(config, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
