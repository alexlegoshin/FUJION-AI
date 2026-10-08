#!/usr/bin/env python3
"""MCP-сервер (stdio) моста к Windows для агентов в песочнице. Инструменты: win_cmd, job_start, job_status, job_stop.
Каждый win_cmd / job_start / job_stop ждёт решения человека в ЦУП (до 10 мин; один вызов — до 25 с, дальше wait_decision). Агент и сессия — из FUJION_AGENT / FUJION_SESSION.
Служба моста — http://127.0.0.1:7010 (bridge/server.py)."""
import json, os, sys, urllib.parse, urllib.request

BR = os.environ.get("FUJION_BRIDGE", "http://127.0.0.1:7010")
AGENT, SESSION = os.environ.get("FUJION_AGENT", "?"), os.environ.get("FUJION_SESSION", "?")
HELLO_SENT = []          # отметка «мост ✓» для ЦУП уже отправлена этим процессом
WAIT = float(os.environ.get("FUJION_BRIDGE_WAIT", 600))
# 07.10: один вызов ждёт решения человека не дольше STEP с — дальше агенту ответ «ждёт подтверждения, вызови wait_decision».
# Раньше вызов висел до 10 мин, и клиент MCP агента обрывал его своим таймаутом («Request timed out») — агент решал, что инструмент
# недоступен, хотя человек потом разрешал и команда выполнялась. 25 с — меньше таймаута любого из наших агентов.
STEP = float(os.environ.get("FUJION_BRIDGE_STEP", 25))
PENDING = ("⏳ Команда ЖДЁТ решения человека в пульте FUJION (запрос {id}). Она НЕ отклонена и инструмент доступен. "
           "Вызови wait_decision с request_id=\"{id}\" — он подождёт ещё и вернёт результат или отказ. Не повторяй команду заново.")

TOOLS = [
    {"name": "win_cmd", "description": "Run ONE Windows command on the host (not in Linux): cmd.exe by default, PowerShell with shell=powershell (cmdlets like Get-ChildItem / Start-Process "
     "work ONLY there). Quotes are fine either way. A human may need to approve it in the FUJION control panel first (can take minutes): "
     "if the reply says the command is WAITING for the human, it is NOT refused — call wait_decision with the given request_id until you get the result; "
     "you get its output and exit code, or a refusal. Max 2 minutes — for long runs use job_start. cmd syntax: chain with && , not ';'. "
     "Facts about this PC: bare `python`/`python3` on the Windows PATH is NOT reliable (Store stub or whatever the user installed) — the real interpreter is C:\\anaconda3\\python.exe "
     "(Python 3.13, many packages). Do NOT install software (scoop/winget/pip install) to work around a missing tool — ask the human instead. "
     "To serve a static site for the human use job_start.",
     "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "shell": {"type": "string", "enum": ["cmd", "powershell"], "description": "default cmd"},
                                                       "cwd": {"type": "string", "description": "Absolute folder, either /mnt/e/Documents/Agents/proj or E:\\Documents\\Agents\\proj"}}, "required": ["command"]}},
    {"name": "job_start", "description": "Start a long-running Windows command in the background (simulation, build, local web server). Needs human approval. Output goes to <cwd>/.jobs/<id>.log; "
     "the reply says whether the process is still alive after ~6 s and whether its port listens (a busy port is refused at once — pick another, e.g. 8100-8199). cmd by default, shell=powershell for PowerShell; use C:\\anaconda3\\python.exe (not bare `python`). "
     "Example web server: command `C:\\anaconda3\\python.exe -m http.server 8000`, cwd = the site folder.",
     "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "shell": {"type": "string", "enum": ["cmd", "powershell"]},
                                                       "cwd": {"type": "string", "description": "Absolute folder, /mnt/e/... or E:\\..."}}, "required": ["command"]}},
    {"name": "wait_decision", "description": "Wait for the human decision on a win_cmd / job_start / job_stop request that is still waiting for approval "
     "(the earlier reply said so and gave request_id). Returns the command result, a refusal, or 'still waiting' — then call it again. No approval needed.",
     "inputSchema": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]}},
    {"name": "job_status", "description": "Is the background job still running, and the last lines of its log. No approval needed.",
     "inputSchema": {"type": "object", "properties": {"job": {"type": "string"}}, "required": ["job"]}},
    {"name": "job_stop", "description": "Stop a background job. Needs human approval.",
     "inputSchema": {"type": "object", "properties": {"job": {"type": "string"}}, "required": ["job"]}},
]


def http(method, path, obj=None, timeout=30):
    req = urllib.request.Request(BR + path, json.dumps(obj).encode() if obj is not None else None, {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def result(iid):
    w = http("GET", f"/wait/{urllib.parse.quote(iid)}?timeout={STEP}&final=0", timeout=STEP + 150)
    if w["state"] == "pending":
        return PENDING.format(id=iid), False
    if w["state"] == "running":
        return (f"⏳ Команда разрешена и ещё ВЫПОЛНЯЕТСЯ (запрос {iid}). Вызови wait_decision с request_id=\"{iid}\" — получишь вывод, "
                "когда она закончится. Не повторяй команду заново."), False
    if w["state"] == "denied":
        return f"ОТКАЗ: {w['output']}", True
    head = f"код {w['code']}" + (f", задача {w['job']}" if w.get("job") else "")
    return f"{head}\n{w['output']}", (w["code"] or 0) != 0


def ask(kind, command, cwd=None, shell="cmd"):
    r = http("POST", "/request", {"kind": kind, "command": command, "cwd": cwd, "shell": shell, "agent": AGENT, "session": SESSION})
    return result(r["id"])


def call(name, a):
    try:
        if name == "win_cmd":
            return ask("win_cmd", a["command"], a.get("cwd") or os.getcwd(), a.get("shell") or "cmd")
        if name == "job_start":
            return ask("job_start", a["command"], a.get("cwd") or os.getcwd(), a.get("shell") or "cmd")
        if name == "job_stop":
            return ask("job_stop", a["job"])
        if name == "wait_decision":
            return result(str(a.get("request_id") or "").strip())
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
            try:      # 07.10: агент получил инструменты моста — отметка для ЦУП («мост ✓»; у hermes без пакета mcp её не было бы)
                http("POST", "/hello", {"agent": AGENT, "session": SESSION, "pid": os.getpid()}, timeout=3)
                HELLO_SENT.append(1)
            except Exception:
                pass
        elif meth == "tools/call":
            p = m.get("params") or {}
            if not HELLO_SENT:   # 08.10: prime зовёт инструмент сразу, без tools/list — отметка «мост ✓» и по первому вызову
                try:
                    http("POST", "/hello", {"agent": AGENT, "session": SESSION, "pid": os.getpid()}, timeout=3)
                except Exception:
                    pass
                HELLO_SENT.append(1)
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
