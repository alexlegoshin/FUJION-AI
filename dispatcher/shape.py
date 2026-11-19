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
# 12.11: the path runs to the end of the line — a working folder may contain spaces ("Agent Tests", "My Games"); the old patterns stopped
# at the first space, the core prompt then named a folder that does not exist and the agent wrote its files there
CWD_PATTERNS = [r"Working directory: ?`?([^\n`<]+)", r"Current working directory: ?`?([^\n`<]+)",
                r"current working directory is `([^`]+)`", r"Primary working directory: ?([^\n<]+)", r"<cwd>([^<]+)</cwd>"]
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
BRIDGE_TOOL = re.compile(r"(^|_)(win_cmd|job_start|job_status|job_stop|wait_decision|history_search|history_read)$")


def _new_system(agent, level, old):
    if level == "core":
        cwd = find_cwd(old)
        return core_prompt(agent) + (f"\n\nWorking directory: {cwd}" if cwd else "")
    if rule(agent) in old:                     # 08.10: правило уже вписано при запуске (профиль slim) — второй раз не добавляем
        return old
    return (old.rstrip() + "\n\n" + rule(agent)) if old.strip() else rule(agent)   # slim: родной + правило skills


_WIN = {}


def windows_note(bridge=True, agent=None):
    k = (bridge, agent if agent == "prime" else None)
    if k not in _WIN:
        _WIN[k] = slim.windows(*k)
    return _WIN[k]


def has_bridge(body):
    return any(BRIDGE_TOOL.search(_tool_name(t) or "") for t in body.get("tools") or [])


def fit_bridge(text, bridge, agent=None):
    """08.10: в запросе нет инструментов моста — заметку «работай через мост» (в составе core/slim/full) меняем на «Windows недоступна»;
    prime — на «мост из Python: await mcp.call_tool("bridge", …)» (у него MCP не виден в списке инструментов)"""
    w = windows_note(True)
    if not w or w not in text or (bridge and agent != "prime"):
        return text
    i = text.index(w)                          # первая — заменяется, повторы (вписана и при запуске, и Диспетчером) — убираются
    return text[:i] + windows_note(bridge, agent) + text[i + len(w):].replace("\n\n" + w, "").replace(w, "")


def _fit_body(body, anthropic, agent=None):
    """промпт не перестраиваем (stock, агент без форм), но заметка «через мост» могла попасть в него при запуске (slim) — без моста меняем"""
    w, br = windows_note(True), has_bridge(body)
    if not w or (br and agent != "prime"):
        return body
    sys_txt = body.get("system") if anthropic else "\n".join(m.get("content") for m in body.get("messages") or []
                                                          if m.get("role") == "system" and isinstance(m.get("content"), str))
    if not isinstance(sys_txt, str) or w not in sys_txt:
        return body
    b = json.loads(json.dumps(body))
    if anthropic:
        b["system"] = fit_bridge(b["system"], br, agent)
    else:
        b["messages"] = [dict(m, content=fit_bridge(m["content"], br, agent)) if m.get("role") == "system" and isinstance(m.get("content"), str) else m
                         for m in b["messages"]]
    return b


def _full(body, anthropic, agent=None):
    """07.10 (живой прогон TutorScope): full — родной промпт и все инструменты, но заметка про Windows/conda (config/prompts/windows.md)
    дописывается в конец системного промпта: без неё агент на ступени full ставил Python-пакеты в WSL и в conda base"""
    note = windows_note(has_bridge(body), agent)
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
        return _full(body, anthropic, agent)
    if level not in ("core", "slim") or not supported(agent):
        return _fit_body(body, anthropic, agent)
    b = json.loads(json.dumps(body))
    allowed = set(slim.BASE_TOOLS[agent]) | set(keep)
    if b.get("tools"):
        b["tools"] = [t for t in b["tools"] if _tool_name(t) in allowed or BRIDGE_TOOL.search(_tool_name(t) or "")]
    br = has_bridge(b)
    if anthropic:
        b["system"] = fit_bridge(_new_system(agent, level, b.get("system") if isinstance(b.get("system"), str) else ""), br, agent)
    else:
        msgs = b.get("messages") or []
        lead = 0
        while lead < len(msgs) and msgs[lead].get("role") == "system":
            lead += 1
        old = "\n\n".join(m["content"] if isinstance(m.get("content"), str) else "" for m in msgs[:lead])
        b["messages"] = [{"role": "system", "content": fit_bridge(_new_system(agent, level, old), br, agent)}] + msgs[lead:]
    return b
