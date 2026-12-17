"""slim.py — урезанные профили агентов (01.10, идея Алексея: у агента остаётся ядро — базовые инструменты, короткий
полезный промпт; skills — файлами по требованию, в промпте только имена + правило).

Уровни (для сравнения на стенде «до/после»):
  stock — агент как есть (этот модуль не вызывается);
  slim  — малый ПОСТОЯННЫЙ набор инструментов (сменится список — сломается кэш промпта) + skills по требованию
          (skills/RULE-<агент>.md, собирает skills/build_index.py); родной системный промпт агента остаётся;
  core  — slim + родной системный промпт заменён нашим ядром config/prompts/core.md (без брендинга, облачных функций,
          субагентов и примеров) + особенности инструмента агента (config/prompts/<агент>.md, если есть).

profile(agent, cfgdir, level) -> dict(args=[доп. аргументы CLI], over=[(файл, куда накрыть в песочнице)],
                                      opencode={поля в opencode.json}, kimi_toml=строки верхнего уровня config.toml)
Агенты: opencode | hermes | kimi | prime | claude. Один модуль для `cup agent` и стенда."""
import os

FUJION = "/home/phoenix/fujion"
SKILLS = f"{FUJION}/skills"
PROMPTS = f"{FUJION}/config/prompts"
HOME = "/home/phoenix"
SKILL_DIR = {"claude": "claude-code"}          # имя папки skills, если отличается от имени агента

# базовые наборы (что остаётся у модели); всё остальное — выключено
BASE = {
    "opencode": "bash, read, edit, write, grep, glob, webfetch",          # убраны task, todowrite, skill (−2.2K ток + список skills)
    "claude": "Bash,Read,Edit,Write,WebFetch",                             # убраны Agent (+2.2K список субагентов), Cron*, Worktree, Workflow…
    "kimi": "Read, Write, Edit, Bash, Grep, Glob, FetchURL",               # убраны Cron*, Agent/Swarm, Goal*, PlanMode, Todo, Task*
    "hermes": "terminal,file,web",                                         # убраны delegate, memory, browser*, tts, clarify, skills
    "prime": "ipython",                                                    # и так один инструмент; убран список skills (−1.7K)
}


# точные имена инструментов базового набора в запросах агентов — для Диспетчера: он сам урезает запрос полного агента
# до core на нижних ступенях лестницы (dispatcher/shape.py), агент при этом запущен как есть (stock)
BASE_TOOLS = {
    "opencode": {"bash", "read", "edit", "write", "grep", "glob", "webfetch"},
    "claude": {"Bash", "Read", "Edit", "Write", "WebFetch", "Glob", "Grep"},
    "kimi": {"Read", "Write", "Edit", "Bash", "Grep", "Glob", "FetchURL"},
    "hermes": {"terminal", "process", "read_file", "write_file", "patch", "search_files", "web_search", "web_extract"},
    "prime": {"ipython"},
}


def windows(bridge=True, agent=None):
    """07.10: заметка «разработка — в Windows через мост, Python — conda-env в Windows» отдельно — для формы full (родной промпт как есть + она).
    08.10: bridge=False — для запроса БЕЗ инструментов моста (мост не подключился): «Windows отсюда недоступна — так и скажи»
    (prime по заметке про мост искал win_cmd в shell — 12 попыток вместо честного ответа).
    prime: MCP у него не инструменты, а Python-модуль `mcp` (await mcp.call_tool("bridge", …)) — свой заголовок + общие правила"""
    rd = lambda n: open(f"{PROMPTS}/{n}", encoding="utf-8").read().strip() if os.path.exists(f"{PROMPTS}/{n}") else ""
    note = (rd("windows-prime.md") + "\n\n" + rd("windows.md")).strip() if agent == "prime" else rd("windows.md" if bridge else "windows-nobridge.md")
    return (note + "\n\n" + shared_notes()).strip()


AGENTS_MAX = 8000        # characters: the shared file is editable by every agent — it must not eat the context


def shared_notes():
    """11.11: the main instruction of local agents — F:\\Documents\\Agents\\AGENTS.md (shared folder, agents may edit it).
    cup/start.sh takes a snapshot of it when the stack starts (config/prompts/.agents-snapshot.md), so the launcher and the Dispatcher
    see the same text during one session (the Dispatcher swaps the Windows note by exact match); no snapshot — the template from the repo"""
    for f in (f"{PROMPTS}/.agents-snapshot.md", f"{PROMPTS}/AGENTS.default.md"):
        if os.path.exists(f):
            t = open(f, encoding="utf-8-sig").read().replace("\r\n", "\n").strip()
            if t:
                return t if len(t) <= AGENTS_MAX else t[:AGENTS_MAX] + "\n[the shared notes are longer than the limit — the rest is in the file]"
    return ""


def rule(agent):
    """правило skills + (07.10, Алексей) заметка «разработка — в Windows через мост, WSL не трогать» (config/prompts/windows.md).
    Идёт и в slim (добавкой к родному промпту), и в core (в составе ядра), и в формы Диспетчера (shape.py)"""
    # 12.11 (правки 05.11, п. 11): списка skills в промпте больше нет (правило стояло у 28 сессий из 31, файлы skills/ не открыл никто) —
    # skills включает человек в ЦУП, их текст кладёт в системный промпт Диспетчер (dispatcher/skills.py). Остаётся заметка про Windows
    return windows(True).rstrip() + "\n"


def core(agent):
    """наше ядро + особенности инструмента агента + правило skills"""
    parts = [open(f"{PROMPTS}/core.md", encoding="utf-8").read().strip()]
    extra = f"{PROMPTS}/{agent}.md"
    if os.path.exists(extra):
        parts.append(open(extra, encoding="utf-8").read().strip())
    parts.append(rule(agent).strip())
    return "\n\n".join(parts) + "\n"


def profile(agent, cfgdir, level="slim", *, resume=False):
    assert level in ("slim", "core"), level
    os.makedirs(cfgdir, exist_ok=True)
    r = rule(agent)
    full = core(agent) if level == "core" else None
    rf = os.path.join(cfgdir, "skills-rule.md")
    open(rf, "w", encoding="utf-8").write(r)
    if agent == "opencode":
        oc = {"permission": {"task": "deny", "todowrite": "deny", "skill": "deny"}}
        if full:   # промпт агента build заменяется целиком (окружение opencode добавит сам)
            pf = os.path.join(cfgdir, "core-prompt.md"); open(pf, "w", encoding="utf-8").write(full)
            oc["agent"] = {"build": {"prompt": "{file:" + pf + "}"}}
        else:
            oc["instructions"] = [rf]
        return dict(args=[], over=[], opencode=oc)
    if agent == "claude":
        sp = ["--system-prompt", full] if full else ["--append-system-prompt", r]
        return dict(args=["--tools", BASE["claude"]] + sp, over=[], opencode={})
    if agent == "kimi":
        af = os.path.join(cfgdir, "fujion-agent.md")
        body = full if full else "${base_prompt}\n\n" + r      # без ${base_prompt} файл агента — это ВЕСЬ промпт
        open(af, "w", encoding="utf-8").write(
            "---\nname: fujion\ndescription: FUJION main agent (slim tool set, skills on demand)\n"
            f"tools: {BASE['kimi']}, mcp__bridge__*\nsubagents: []\n---\n{body}")
        # builtin_product_skills = false — убирает из промпта встроенные skills «про сам kimi» (вынесены файлами в skills/kimi)
        # Kimi restores the bound profile on resume and rejects a new --agent-file.
        return dict(args=[] if resume else ["--agent-file", af], over=[], opencode={}, kimi_toml="builtin_product_skills = false\n")
    if agent == "hermes":
        # SOUL.md — личность hermes («You are Hermes Agent…») в начале промпта; в core заменяется ядром целиком
        soul = os.path.join(HOME, ".hermes", "SOUL.md")
        base = open(soul, encoding="utf-8").read() if os.path.exists(soul) else ""
        sf = os.path.join(cfgdir, "SOUL.md")
        open(sf, "w", encoding="utf-8").write(full if full else ((base.rstrip() + "\n\n" + r) if base.strip() else r))
        # core: заплатка FUJION в agents/hermes-agent/agent/system_prompt.py — без обвязки hermes (docs, steering, профили, WSL)
        return dict(args=["-t", BASE["hermes"]], over=[(sf, soul)], opencode={}, env={"FUJION_CORE_PROMPT": "1"} if full else {})
    if agent == "prime":
        sp = ["--system-prompt", full] if full else ["--append-system-prompt", r]
        return dict(args=["-ns"] + sp, over=[], opencode={})
    raise ValueError(agent)
