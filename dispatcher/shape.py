"""Форма агента на ступени лестницы (01.10, «эскалация по полноте агента»): core → slim → full.

Агент запущен как есть (stock). Диспетчер сам приводит его запрос к форме ступени:
  core — базовые инструменты (config/slim.py → BASE_TOOLS) + наш промпт-ядро (config/prompts/core.md + особенности агента +
         правило skills) вместо родного;
  slim — базовые инструменты + РОДНОЙ промпт агента + правило skills;
  full — как пришёл.
Внутри ступени изменённое начало промпта одинаково от запроса к запросу — кэш цел; смена формы = смена начала промпта =
перечитывание контекста (цена ступени). Подниматься безопасно: в истории только вызовы базовых инструментов."""
import json, re, sys

sys.path.insert(0, "/home/phoenix/fujion/config")
import slim  # noqa: E402

LEVELS = ("core", "slim", "full")
CWD_PATTERNS = [r"Working directory: ?`?([^\s`<]+)", r"Current working directory: ?`?([^\s`<]+)",
                r"current working directory is `([^`]+)`", r"Primary working directory: ?([^\s<]+)", r"<cwd>([^<]+)</cwd>"]
_CORE, _RULE = {}, {}


def supported(agent):
    return agent in slim.BASE_TOOLS


def core_prompt(agent):
    if agent not in _CORE:
        _CORE[agent] = slim.core(agent).strip()
    return _CORE[agent]


def rule(agent):
    if agent not in _RULE:
        _RULE[agent] = slim.rule(agent).strip()
    return _RULE[agent]


def find_cwd(text):
    for p in CWD_PATTERNS:
        m = re.search(p, text or "")
        if m:
            return m.group(1).strip()
    return None


def _tool_name(t):
    return t.get("name") or (t.get("function") or {}).get("name")


# мост к Windows (MCP bridge) — на всех ступенях: имена у агентов разные (bridge_win_cmd, mcp__bridge__win_cmd, mcp_bridge_win_cmd…)
BRIDGE_TOOL = re.compile(r"(^|_)(win_cmd|job_start|job_status|job_stop|wait_decision)$")   # wait_decision — с 07.10


def _new_system(agent, level, old):
    if level == "core":
        cwd = find_cwd(old)
        return core_prompt(agent) + (f"\n\nWorking directory: {cwd}" if cwd else "")
    return (old.rstrip() + "\n\n" + rule(agent)) if old.strip() else rule(agent)   # slim: родной + правило skills


_WIN = []


def windows_note():
    if not _WIN:
        _WIN.append(slim.windows())
    return _WIN[0]


def _full(body, anthropic):
    """07.10 (живой прогон TutorScope): full — родной промпт и все инструменты, но заметка про Windows/conda (config/prompts/windows.md)
    дописывается в конец системного промпта: без неё агент на ступени full ставил Python-пакеты в WSL и в conda base"""
    note = windows_note()
    if not note:
        return body
    b = json.loads(json.dumps(body))
    if anthropic:
        s = b.get("system")
        if isinstance(s, str):
            b["system"] = (s.rstrip() + "\n\n" + note) if s.strip() else note
        elif isinstance(s, list):
            b["system"] = s + [{"type": "text", "text": note}]
        else:
            b["system"] = note
        return b
    msgs = b.get("messages") or []
    lead = 0
    while lead < len(msgs) and msgs[lead].get("role") == "system":
        lead += 1
    if lead and isinstance(msgs[lead - 1].get("content"), str):
        msgs[lead - 1] = dict(msgs[lead - 1], content=msgs[lead - 1]["content"].rstrip() + "\n\n" + note)
    else:
        msgs.insert(lead, {"role": "system", "content": note})
    b["messages"] = msgs
    return b


def shape(body, agent, anthropic, level, keep=()):
    """level: core | slim | full. keep — имена инструментов, которые оставить всегда (escalate). -> новый body"""
    if level == "full" and supported(agent):
        return _full(body, anthropic)
    if level not in ("core", "slim") or not supported(agent):
        return body
    b = json.loads(json.dumps(body))
    allowed = set(slim.BASE_TOOLS[agent]) | set(keep)
    if b.get("tools"):
        b["tools"] = [t for t in b["tools"] if _tool_name(t) in allowed or BRIDGE_TOOL.search(_tool_name(t) or "")]
    if anthropic:
        b["system"] = _new_system(agent, level, b.get("system") if isinstance(b.get("system"), str) else "")
    else:
        msgs = b.get("messages") or []
        lead = 0
        while lead < len(msgs) and msgs[lead].get("role") == "system":
            lead += 1
        old = "\n\n".join(m["content"] if isinstance(m.get("content"), str) else "" for m in msgs[:lead])
        b["messages"] = [{"role": "system", "content": _new_system(agent, level, old)}] + msgs[lead:]
    return b
