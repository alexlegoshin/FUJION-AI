#!/usr/bin/env python3
"""MCP-сервер (stdio) моста к Windows для агентов в песочнице. Инструменты: win_cmd, job_start, job_status, job_stop.
Каждый win_cmd / job_start / job_stop ждёт решения человека в ЦУП (до 10 мин). Агент и сессия — из FUJION_AGENT / FUJION_SESSION.
Служба моста — http://127.0.0.1:7010 (bridge/server.py)."""
import json, os, sys, urllib.parse, urllib.request

BR = os.environ.get("FUJION_BRIDGE", "http://127.0.0.1:7010")
AGENT, SESSION = os.environ.get("FUJION_AGENT", "?"), os.environ.get("FUJION_SESSION", "?")
WAIT = float(os.environ.get("FUJION_BRIDGE_WAIT", 600))

TOOLS = [
    {"name": "win_cmd", "description": "Run ONE Windows cmd.exe command on the host (not in Linux). A human must approve it in the FUJION control panel first; "
     "you get its output and exit code, or a refusal. Max 2 minutes — for long runs use job_start. Notes: cmd.exe syntax (chain with && , not ';'); "
     "bare `python`/`python3` on the Windows PATH is only a Microsoft Store stub — use C:\\anaconda3\\python.exe; to serve a static site for the human use a job.",
     "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "cwd": {"type": "string", "description": "Absolute folder, either /mnt/e/Documents/Agents/proj or E:\\Documents\\Agents\\proj"}}, "required": ["command"]}},
    {"name": "job_start", "description": "Start a long-running Windows command in the background (simulation, build, local web server). Needs human approval. Output goes to <cwd>/.jobs/<id>.log; "
     "the reply says whether the process is still alive after 2 s. cmd.exe syntax; use C:\\anaconda3\\python.exe, not `python` (Store stub).",
     "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "cwd": {"type": "string", "description": "Absolute folder, /mnt/e/... or E:\\..."}}, "required": ["command"]}},
    {"name": "job_status", "description": "Is the background job still running, and the last lines of its log. No approval needed.",
     "inputSchema": {"type": "object", "properties": {"job": {"type": "string"}}, "required": ["job"]}},
    {"name": "job_stop", "description": "Stop a background job. Needs human approval.",
     "inputSchema": {"type": "object", "properties": {"job": {"type": "string"}}, "required": ["job"]}},
]


def http(method, path, obj=None, timeout=30):
    req = urllib.request.Request(BR + path, json.dumps(obj).encode() if obj is not None else None, {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def ask(kind, command, cwd=None):
    r = http("POST", "/request", {"kind": kind, "command": command, "cwd": cwd, "agent": AGENT, "session": SESSION})
    w = http("GET", f"/wait/{r['id']}?timeout={WAIT}", timeout=WAIT + 30)
    if w["state"] == "denied":
        return f"ОТКАЗ: {w['output']}", True
    head = f"код {w['code']}" + (f", задача {w['job']}" if w.get("job") else "")
    return f"{head}\n{w['output']}", (w["code"] or 0) != 0


def call(name, a):
    try:
        if name == "win_cmd":
            return ask("win_cmd", a["command"], a.get("cwd") or os.getcwd())
        if name == "job_start":
            return ask("job_start", a["command"], a.get("cwd") or os.getcwd())
        if name == "job_stop":
            return ask("job_stop", a["job"])
        if name == "job_status":
            s = http("GET", f"/job/{urllib.parse.quote(a['job'])}")
            return json.dumps(s, ensure_ascii=False, indent=1), False
        return f"нет инструмента {name}", True
    except Exception as e:
        return f"мост недоступен или ошибка: {e}", True


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            m = json.loads(line)
        except json.JSONDecodeError:
            continue
        mid, meth = m.get("id"), m.get("method")
        if mid is None:                      # уведомления (notifications/initialized) — без ответа
            continue
        if meth == "initialize":
            res = {"protocolVersion": (m.get("params") or {}).get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                   "serverInfo": {"name": "fujion-bridge", "version": "0.1"}}
        elif meth == "tools/list":
            res = {"tools": TOOLS}
        elif meth == "tools/call":
            p = m.get("params") or {}
            text, err = call(p.get("name"), p.get("arguments") or {})
            res = {"content": [{"type": "text", "text": text}], "isError": err}
        elif meth == "ping":
            res = {}
        else:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"нет метода {meth}"}}) + "\n"); sys.stdout.flush()
            continue
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n"); sys.stdout.flush()


if __name__ == "__main__":
    main()
