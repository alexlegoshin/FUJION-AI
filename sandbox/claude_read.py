"""Translate drive paths in Claude's Read calls for files in the current WSL project."""

import json
import os
from pathlib import Path, PureWindowsPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "config"))
import paths


def project_file(value, project):
    if not isinstance(value, str) or not project:
        return None
    windows_project = paths.win(project)
    if windows_project == project:
        return None
    # Claude resolves a drive path as a relative Linux path before running the hook.
    value = value.removeprefix(project.rstrip("/") + "/")
    source = PureWindowsPath(value)
    if not source.is_absolute():
        return None
    try:
        relative = source.relative_to(windows_project)
        if any(part == ".." or ":" in part for part in relative.parts):
            return None
        root = Path(project).resolve()
        target = root.joinpath(*relative.parts)
        if not target.resolve().is_relative_to(root):
            return None
    except (OSError, ValueError, RuntimeError):
        return None
    return str(target)


if __name__ == "__main__":
    event = json.load(sys.stdin)
    if event.get("tool_name") == "Read":
        args = event.get("tool_input") or {}
        path = project_file(args.get("file_path"), os.environ.get("FUJION_PROJECT"))
        if path:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "updatedInput": {**args, "file_path": path}
            }}))
