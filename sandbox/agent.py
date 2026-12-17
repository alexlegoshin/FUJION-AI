#!/usr/bin/env python3
"""Agent sandbox (access rules: decisions of 27–30.09 and 11.11; folder layout — config/paths.env):
  the system is read-only; writable: F:\\Documents (including Agents, the shared folder of all agents), F:\\Pictures, F:\\Videos
  and the agent's own state folders; F:\\Documents\\Agents_Utilities is hidden; the working folder is any subfolder of F:\\Documents;
  internet is open; everything the agent starts dies with the sandbox (--unshare-pid).
  Models: through the Dispatcher /a/<agent>/<id>/v1 when it runs, otherwise llama-swap directly; free-* are not offered to agents.
agent.py <opencode|hermes|kimi|prime|claude> [folder] [--check] [--stock|--slim|--core] [--rid ID] [--resume]
  folder — path relative to F:\\Documents (Programming/MyProject), a Windows path or a /mnt/... path; none — the scratch folder
  --rid — launch id (set by the control panel); --resume — continue the agent's last session in this folder
  --check — test the sandbox without starting the agent; profile (config/slim.py): slim by default, --stock — as is, --core — core prompt
  --bypass — the agent does not ask for permissions itself; rm/unlink in the sandbox move files to the folder's trash (.fujion-trash)"""
import json, os, secrets, shlex, subprocess, sys, time, urllib.request

sys.path.insert(0, "/home/phoenix/fujion/config")
import slim   # noqa: E402  урезанный профиль: базовые инструменты + skills по требованию (01.10); --stock — агент «как есть»

HOME = "/home/phoenix"
import paths  # noqa: E402  folder layout — config/paths.env (the only place where Windows folders are named)
RW_ALWAYS = paths.RW_ROOTS      # the user's Documents (with Agents, the shared folder of all agents), Pictures, Videos
HIDDEN = paths.HIDDEN           # Agents_Utilities — not for agents: an empty folder inside the sandbox
MODELS = {"auto": 262144, "omni-q4": 262144, "omni-q4x2": 131072, "gen": 131072, "inkling-mini": 65536}
VISION_MODELS = {"auto", "gen", "inkling-mini"}
STATE = {"opencode": [f"{HOME}/.local/share/opencode", f"{HOME}/.cache/opencode", f"{HOME}/.local/state/opencode", f"{HOME}/.config/opencode"],
         "hermes": [f"{HOME}/.hermes"], "kimi": [f"{HOME}/.kimi-code"], "prime": [f"{HOME}/.prime"], "claude": [f"{HOME}/.claude", f"{HOME}/.claude.json"]}
CMD = {"opencode": ["opencode"], "hermes": [f"{HOME}/fujion/agents/hermes-agent/.venv/bin/hermes", "chat"], "kimi": [f"{HOME}/.kimi-code/bin/kimi"],
       "prime": ["prime-agent", "--provider", "fujion"],
       # 01.10: «auto»-режим claude-code проверяет команды облачным классификатором Anthropic — локально его нет, он блокирует Bash
       # («Auto mode could not evaluate this action»). acceptEdits: правки сам, команды спрашивает в терминале.
       "claude": ["claude", "--permission-mode", "acceptEdits"]}


DISP = "http://127.0.0.1:8090"


def base_url(agent, rid):
    """-> (адрес, как, Диспетчер сам задаёт форму агента?)"""
    try:
        st = json.load(urllib.request.urlopen(f"{DISP}/admin/state", timeout=2))
        return f"{DISP}/a/{agent}/{rid}", "Диспетчер", bool(st.get("shapes_agents"))
    except Exception:
        return "http://127.0.0.1:8080", "llama-swap напрямую (Диспетчер не запущен)", False


SNAP_ROOT = paths.SNAPSHOTS
SNAP_SKIP = {"venv", ".venv", "node_modules", ".git", "__pycache__", ".fujion-trash", ".jobs"}
SNAP_MAX = 300 * 1024 * 1024


def snapshot_project(project):
    """02.10: перед запуском агента — копия проекта (без venv/node_modules/.git…), чтобы порча файлов агентом была обратимой
    (в первой же сессии сайта Q4 затёрла до 0 байт три фото заказчика). Не больше SNAP_MAX; ошибка снимка запуску не мешает."""
    import shutil, time
    try:
        total = 0
        for dp, dn, fn in os.walk(project):
            dn[:] = [d for d in dn if d not in SNAP_SKIP]
            for f in fn:
                try:
                    total += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
        if total == 0:
            return None
        if total > SNAP_MAX:
            print(f"снимок проекта пропущен: {total // 1048576} МБ больше лимита {SNAP_MAX // 1048576} МБ")
            return None
        dst = f"{SNAP_ROOT}/{paths.rel(project).replace(chr(92), '__')}/{time.strftime('%Y-%m-%d_%H%M')}"   # Programming__TutorScope/<time>
        if os.path.exists(dst):
            return dst
        shutil.copytree(project, dst, ignore=shutil.ignore_patterns(*SNAP_SKIP))
        return dst
    except Exception as e:
        print("снимок проекта не сделан:", e)
        return None


def estimate(agent, rid, project):
    """оценка до загрузки: Диспетчер считает файлы проекта + промпт агента, выбирает профиль и грузит его
    (если на запуск поставлена фиксация модели — грузит её)"""
    try:
        req = urllib.request.Request(f"{DISP}/admin/estimate", json.dumps({"agent": agent, "rid": rid, "project": project, "preload": True}).encode(),
                                     {"Content-Type": "application/json"}, method="POST")
        return json.load(urllib.request.urlopen(req, timeout=60))
    except Exception:
        return None


def configs(cfgdir, url, default="omni-q4"):
    os.makedirs(cfgdir, exist_ok=True)
    json.dump({"$schema": "https://opencode.ai/config.json", "autoupdate": False, "share": "disabled", "model": f"fujion/{default}", "small_model": f"fujion/{default}",
               "compaction": {"auto": True, "tail_turns": 3, "preserve_recent_tokens": 12000},
               "provider": {"fujion": {"npm": "@ai-sdk/openai-compatible", "name": "FUJION", "options": {"baseURL": f"{url}/v1"},
                                       "models": {m: {"name": m, "attachment": m in VISION_MODELS, "modalities": {"input": ["text", "image"] if m in VISION_MODELS else ["text"], "output": ["text"]},
                                                      "limit": {"context": c, "output": 8192}} for m, c in MODELS.items()}}}},
              open(f"{cfgdir}/opencode.json", "w"))
    # context_length: hermes сжимает историю по нему (порог % окна); у нашего /v1/models окна нет — без него угадывал (01.10 вечер)
    # background_review: после хода hermes сам гонял «обзор навыков» (до 16 запросов к модели от имени пользователя) —
    # на локальных моделях это минуты впустую и мусорные «шаги» в таблице (01.10 вечер) — выключен
    open(f"{cfgdir}/hermes.yaml", "w").write(f'model:\n  provider: "custom"\n  base_url: "{url}/v1"\n  default: "{default}"\n  api_key: "local"\n'
                                             f'  context_length: {MODELS[default]}\n'
                                             'auxiliary:\n  background_review:\n    enabled: false\n'
                                             # 07.10: «tool search» hermes прятал MCP-инструменты (мост к Windows) за tool_search/tool_call:
                                             # формы core/slim Диспетчера их вырезали, а в full локальная модель не справлялась с двухшаговым
                                             # вызовом — мост у hermes был недостижим. Выключено: инструменты моста видны модели напрямую
                                             'tools:\n  tool_search:\n    enabled: "off"\n')
    open(f"{cfgdir}/kimi.toml", "w").write(f'default_model = "{default}"\n[providers.fujion]\ntype = "openai"\nbase_url = "{url}/v1"\napi_key = "local"\n'
                                           + "".join(f'[models."{m}"]\nprovider = "fujion"\nmodel = "{m}"\nmax_context_size = {c}\n' for m, c in MODELS.items()))
    json.dump({"providers": {"fujion": {"baseUrl": f"{url}/v1", "api": "openai-completions", "apiKey": "local",
                                        "models": [{"id": m, "name": m, "contextWindow": c, "maxTokens": 8192} for m, c in MODELS.items()]}}},
              open(f"{cfgdir}/prime.json", "w"))


BRIDGE = "http://127.0.0.1:7010"
MCP_BRIDGE = f"{HOME}/fujion/bridge/mcp_bridge.py"


def bridge_up():
    try:
        urllib.request.urlopen(f"{BRIDGE}/pending", timeout=2)
        return True
    except Exception:
        return False


def win_mode_text():
    """режим моста (ЦУП → Управление; общий, меняется на ходу — без перезапуска агента)"""
    try:
        p = json.load(urllib.request.urlopen(f"{DISP}/admin/settings", timeout=2)).get("perms", "normal")
    except Exception:
        p = "?"
    return {"normal": "каждая команда ждёт «Разрешить» в ЦУП",
            "light": "ЛАЙТ-КОНТРОЛЬ — обычные команды сразу, удаление/установка спросят, реестр и система запрещены",
            "bypass": "BYPASS — ПОЛНЫЙ ДОСТУП, всё выполняется без проверок"}.get(p, "режим не узнал (Диспетчер не ответил)")


def add_bridge(agent, cfgdir, rid):
    """мост к Windows (решение Алексея 01.10): MCP-сервер bridge/mcp_bridge.py в конфиг агента. Каждая команда ждёт
    «Разрешить» в ЦУП (до 10 мин). -> (доп. аргументы, доп. накрытия, доп. окружение)."""
    env = {"FUJION_AGENT": agent, "FUJION_SESSION": rid}
    if agent == "prime":
        # 08.10: prime 0.9.8 умеет stdio-MCP (`prime-agent mcp add`, ~/.prime/agent/settings.json → mcpServers). Без моста он
        # нашёл mcp_bridge.py и звал мост из своего Python в обход (агент «?», сессия «?»). Переменные — ссылками на окружение запуска
        sp = f"{HOME}/.prime/agent/settings.json"
        try:
            s = json.load(open(sp)) if os.path.exists(sp) else {}
            s.setdefault("mcpServers", {})["bridge"] = {"type": "stdio", "command": "python3", "args": [MCP_BRIDGE],
                                                        "env": {k: {"env": k} for k in env}, "callTimeoutMs": 660000}
            with open(sp + ".tmp", "w") as fh:
                json.dump(s, fh, indent=2)
            os.replace(sp + ".tmp", sp)
        except Exception:
            pass
        return [], [], dict(env)
    if agent == "opencode":
        f = f"{cfgdir}/opencode.json"; c = json.load(open(f))
        c["mcp"] = {"bridge": {"type": "local", "command": ["python3", MCP_BRIDGE], "environment": env, "enabled": True,
                                  # 02.10: это ещё и предел ОДНОГО вызова инструмента (opencode: requestTimeout). С 15 с команда, ждущая «Разрешить» в ЦУП
                                  # дольше, обрывалась у агента «MCP error -32001: Request timed out», но потом выполнялась (человек разрешил) — агент об этом не знал
                                  "timeout": 660000}}
        json.dump(c, open(f, "w"))
        return [], [], {}
    if agent == "claude":
        f = f"{cfgdir}/mcp.json"
        json.dump({"mcpServers": {"bridge": {"command": "python3", "args": [MCP_BRIDGE], "env": env}}}, open(f, "w"))
        return ["--mcp-config", f], [], {"MCP_TOOL_TIMEOUT": "660000"}
    if agent == "kimi":
        f = f"{cfgdir}/kimi-mcp.json"
        json.dump({"mcpServers": {"bridge": {"command": "python3", "args": [MCP_BRIDGE], "env": env}}}, open(f, "w"))
        dst = f"{HOME}/.kimi-code/mcp.json"
        if not os.path.exists(dst):
            open(dst, "w").write("{}")
        return [], [(f, dst)], {}
    if agent == "hermes":
        open(f"{cfgdir}/hermes.yaml", "a").write(
            f'mcp_servers:\n  bridge:\n    command: python3\n    args: ["{MCP_BRIDGE}"]\n    timeout: 660\n'
            f'    env:\n      FUJION_AGENT: "{agent}"\n      FUJION_SESSION: "{rid}"\n')
        return [], [], {}
    return [], [], {}


def apply_slim(agent, cfgdir, level="slim", *, resume=False):
    """профиль slim/core поверх конфигов -> (доп. аргументы, доп. накрытия)"""
    p = slim.profile(agent, cfgdir, level, resume=resume)
    if p.get("opencode"):
        f = f"{cfgdir}/opencode.json"; c = json.load(open(f)); c.update(p["opencode"]); json.dump(c, open(f, "w"))
    if p.get("kimi_toml"):
        f = f"{cfgdir}/kimi.toml"; t = open(f).read(); open(f, "w").write(p["kimi_toml"] + t)
    return p["args"], p["over"], p.get("env") or {}


def bwrap(agent, project, cfgdir, url, inner, extra_over=(), extra_env=None):
    env = {"HOME": HOME, "PATH": f"{HOME}/.local/bin:{HOME}/.bun/bin:/usr/local/bin:/usr/bin:/bin", "TERM": os.environ.get("TERM", "xterm-256color"),
           "LANG": "C.UTF-8", "COLORTERM": os.environ.get("COLORTERM", "truecolor"),
           # 07.10: prime по умолчанию шлёт «агрегированную аналитику» наружу (PRIME_AGENT_TELEMETRY), DO_NOT_TRACK — общий стандарт отказа
           "DO_NOT_TRACK": "1", "PRIME_AGENT_TELEMETRY": "0"}
    if agent == "prime":
        # 07.10: первый запуск prime спрашивает «Share agent traces with Prime Intellect?» — по умолчанию выбрано «Share»
        # (один Enter — и переписка с агентом уходит наружу). Отказ записываем заранее; включить — только руками (/traces)
        sp = f"{HOME}/.prime/agent/settings.json"
        try:
            s = json.load(open(sp)) if os.path.exists(sp) else {}
            if "agentTraces" not in s:
                s["agentTraces"] = {"enabled": False}
                json.dump(s, open(sp, "w"), indent=2)
        except Exception:
            pass
    over = []
    env.update(extra_env or {})
    if agent == "opencode":
        env["OPENCODE_CONFIG"] = f"{cfgdir}/opencode.json"
    elif agent == "hermes":
        over = [(f"{cfgdir}/hermes.yaml", f"{HOME}/.hermes/config.yaml")]
    elif agent == "kimi":
        over = [(f"{cfgdir}/kimi.toml", f"{HOME}/.kimi-code/config.toml")]
        # 08.10: папка проекта — доверенная заранее (как у claude): иначе «Trust this folder?» на каждом новом проекте.
        # Формат kimi 2.1.1: ~/.kimi-code/workspace-trust/wd_<имя папки строчными>_<sha256(путь как есть)[:12]> = {"root", "trustedAt" (мс)}
        # (сверено с файлами, которые kimi создал сам: todocli, samosvaly-landing, TutorScope -> wd_tutorscope_aad963eb181b)
        try:
            import hashlib, time
            td =f"{HOME}/.kimi-code/workspace-trust"
            tf = f"{td}/wd_{os.path.basename(project.rstrip('/')).lower()}_{hashlib.sha256(project.encode()).hexdigest()[:12]}"
            if not os.path.exists(tf):
                os.makedirs(td, mode=0o700, exist_ok=True)
                with open(tf, "w") as fh:
                    json.dump({"root": project, "trustedAt": int(time.time() * 1000)}, fh, separators=(",", ":"))
                os.chmod(tf, 0o600)
        except Exception:
            pass
    elif agent == "prime":
        over = [(f"{cfgdir}/prime.json", f"{HOME}/.prime/agent/models.json")]
    elif agent == "claude":
        # через Диспетчер — "auto" (модель и ступень выбирает он; старт — Q4), напрямую в llama-swap — omni-q4
        m = "auto" if url.startswith(DISP) else "omni-q4"
        # 07.10: ~/.claude.json в песочнице — отдельно подмонтированный файл, а claude-code сохраняет его через «временный файл + rename»
        # в $HOME (только чтение) — сохранение молча не проходило: онбординг, доверие к папке, подтверждение режима — при КАЖДОМ запуске.
        # CLAUDE_CONFIG_DIR=~/.claude: глобальный конфиг — ~/.claude/.claude.json, папка на запись. Прежний файл переносится копией один раз
        cfg_json = f"{HOME}/.claude/.claude.json"
        if not os.path.exists(cfg_json) and os.path.exists(f"{HOME}/.claude.json"):
            import shutil
            shutil.copy2(f"{HOME}/.claude.json", cfg_json)
        env["CLAUDE_CONFIG_DIR"] = f"{HOME}/.claude"
        # 07.10: папка проекта — доверенная заранее: запуск агента в ней из ЦУП и есть доверие (агент в песочнице). Иначе вопрос
        # «trust this folder?» на каждом новом проекте, и по умолчанию там выбрано «No, exit» — случайный Enter закрывал агента
        try:
            d = json.load(open(cfg_json)) if os.path.exists(cfg_json) else {}
            pr = d.setdefault("projects", {}).setdefault(project, {})
            if not pr.get("hasTrustDialogAccepted"):
                pr["hasTrustDialogAccepted"] = True
                with open(cfg_json + ".tmp", "w") as fh:
                    json.dump(d, fh, indent=2)
                os.replace(cfg_json + ".tmp", cfg_json)
        except Exception:
            pass
        env.update(ANTHROPIC_BASE_URL=url, ANTHROPIC_AUTH_TOKEN="local", ANTHROPIC_MODEL=m, ANTHROPIC_SMALL_FAST_MODEL=m,
                   ANTHROPIC_DEFAULT_HAIKU_MODEL=m, ANTHROPIC_DEFAULT_SONNET_MODEL=m, ANTHROPIC_DEFAULT_OPUS_MODEL=m,
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1", DISABLE_TELEMETRY="1",
                   CLAUDE_CODE_MAX_CONTEXT_TOKENS=str(MODELS[m]), CLAUDE_CODE_AUTO_COMPACT_WINDOW=str(MODELS[m]),
                   # 07.10 (живой прогон): запрос ждал слот модели (другой агент читал 70K) — ~90 с без событий потока, и claude-code
                   # решал, что сеть умерла: «Waiting for API response · will retry in 3m 46s». Локально первый байт может идти минуты
                   # (загрузка gen ~2.5 мин + очередь + чтение контекста) — таймауты потока 15 мин, запроса 30 мин
                   CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS="900000", CLAUDE_STREAM_IDLE_TIMEOUT_MS="900000",
                   CLAUDE_BYTE_STREAM_IDLE_TIMEOUT_MS="900000", API_TIMEOUT_MS="1800000")
    bw = ["bwrap", "--ro-bind", "/", "/", "--unshare-pid", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--die-with-parent",
          # 01.10: без этого агент запускал cmd.exe / reg.exe напрямую (WSL interop) — в обход моста и подтверждений ЦУП.
          # Сокеты interop живут в /run/WSL: пустая tmpfs поверх — Windows-программы из песочницы не запускаются, Windows — только мостом.
          "--tmpfs", "/run/WSL"]
    for p in RW_ALWAYS + [project] + STATE[agent] + [cfgdir]:
        if os.path.exists(p):
            bw += ["--bind", p, p]
    for src, dst in list(over) + list(extra_over):
        bw += ["--ro-bind", src, os.path.realpath(dst)]
    # Agents_Utilities is not for agents (decision of 11.11): it holds _outside\*.cmd that the user runs elevated (tampering with
    # them = a way to admin), my transcripts and the project snapshots. An empty tmpfs covers it inside the sandbox.
    # Until 11.11 `Claude Code` was bound read-only (default of 30.09, confirmed 09.10).
    for h in HIDDEN:
        if os.path.exists(h):
            bw += ["--tmpfs", h]
    if agent == "prime":
        # 08.10: демон prime хранит «рабочих» в общем ~/.prime/agent/daemon-workers и при старте «усыновляет» записи прошлых запусков —
        # а их процессы умерли вместе с песочницей (--unshare-pid). Демон зависал на этом, клиент 30 с ждал приветствия и закрывался.
        # Своя пустая папка на каждый запуск; продолжение сессии (-c) живёт в ~/.prime/agent/sessions и от этого не зависит
        bw += ["--tmpfs", f"{HOME}/.prime/agent/daemon-workers"]
    bw += ["--chdir", project, "--clearenv"]
    for k, v in env.items():
        bw += ["--setenv", k, v]
    return bw + ["--"] + inner


# режим bypass (01.10, ЦУП → Управление): агент не спрашивает разрешений сам; удаление rm/unlink — в корзину проекта
# (trash_rm.py поверх бинарников), Windows — мост решает сам по правилам (bridge/policy.py: реестр и система — отказ)
BYPASS_ARGS = {"claude": ["--permission-mode", "bypassPermissions"], "kimi": ["--auto"], "hermes": ["--yolo"]}
TRASH_RM = f"{HOME}/fujion/sandbox/trash_rm.py"


def apply_bypass(agent, cfgdir):
    """-> (доп. аргументы, доп. накрытия)"""
    if agent == "claude":
        CMD["claude"] = [x for x in CMD["claude"] if x not in ("--permission-mode", "acceptEdits")]
    if agent == "opencode":
        f = f"{cfgdir}/opencode.json"; c = json.load(open(f))
        c["permission"] = {"external_directory": "allow", "doom_loop": "allow"}
        json.dump(c, open(f, "w"))
    # 09.10: корзину для rm теперь держит LD_PRELOAD-ловушка (trash_env) во всех режимах, кроме bypass — trash_rm.py не накрываем
    return BYPASS_ARGS.get(agent, []), []


# 09.10 (решение Алексея после живого прогона prime: os.remove из Python удалил файл насовсем, мимо rm-обёртки): «в лайт-контроле
# ловить, в bypass пусть делает что хочет». LD_PRELOAD-ловушка unlink/unlinkat/remove (trashshim.c): файл под корнем — в
# <корень>/.fujion-trash/<время запуска>/…; режим читает на лету из dispatcher/settings.json (bypass — удаляет по-настоящему)
TRASH_SO = f"{HOME}/fujion/sandbox/lib/libfujiontrash.so"


def trash_env(project):
    if not os.path.exists(TRASH_SO):
        print("ВНИМАНИЕ: нет lib/libfujiontrash.so — удаление из программ пойдёт мимо корзины (sandbox/build_trashshim.sh)")
        return {}
    return {"LD_PRELOAD": TRASH_SO, "FUJION_TRASH_ROOTS": ":".join([project] + paths.RW_ROOTS),
            "FUJION_TRASH_STAMP": time.strftime("%Y-%m-%d_%H%M%S")}


# продолжить последнюю сессию агента в этом проекте (01.10, ЦУП «Продолжить»).
# 07.10: hermes — `chat --resume latest` (последняя сессия этой папки). Было `hermes --continue chat`: у --continue необязательный
# аргумент-имя, и hermes искал сессию с названием «chat» — «Продолжить» у hermes не работал никогда («No session found matching 'chat'»)
CONTINUE = {"claude": ["--continue"], "opencode": ["--continue"], "kimi": ["--continue"], "prime": ["-c"], "hermes": ["--resume", "latest"]}


def main():
    argv = sys.argv[1:]
    rid = None
    if "--rid" in argv:                       # id запуска задаёт ЦУП (реестр запусков, фиксация по адресу до первого запроса)
        i = argv.index("--rid"); rid = argv[i + 1]; del argv[i:i + 2]
    a = [x for x in argv if not x.startswith("--")]
    if not a or a[0] not in CMD:
        sys.exit(__doc__)
    agent = a[0]
    try:
        project = paths.project_dir(a[1] if len(a) > 1 else "")      # any subfolder of Documents; none — the scratch folder
    except ValueError as e:
        sys.exit(str(e))
    os.makedirs(project, exist_ok=True)
    if "--check" not in argv:
        sp = snapshot_project(project)
        if sp:
            print(f"снимок проекта перед запуском: {paths.win(sp)}")
    rid = rid or secrets.token_hex(3)
    resume = "--resume" in argv
    if resume:
        CMD[agent] = CMD[agent] + CONTINUE[agent]
    url, how, shapes = base_url(agent, rid)
    cfgdir = f"{HOME}/workspaces/agent-cfg/{agent}-{rid}"
    configs(cfgdir, url, default="auto" if how == "Диспетчер" else "omni-q4")     # 01.10 вечер: без Диспетчера — тоже Q4
    # Диспетчер с лестницей полноты сам задаёт форму агента (core → slim → full) — агент запускается как есть
    level = "stock" if ("--stock" in sys.argv or (shapes and "--slim" not in sys.argv and "--core" not in sys.argv)) else \
            ("core" if "--core" in sys.argv else "slim")
    if how == "Диспетчер" and "--check" not in sys.argv:
        e = estimate(agent, rid, project)
        if e:
            p = e.get("project") or {}
            print(f"оценка: ~{e['need_tokens'] // 1000}K токенов ({p.get('files', 0)} файлов проекта) → {e['model']} — {e['why']}"
                  + (" · загружается" if e.get("preloading") else ""))
            if e.get("pin_note"):
                print("фиксация не влезает: " + e["pin_note"])
    args, over, xenv = ([], [], {}) if level == "stock" else apply_slim(agent, cfgdir, level, resume=resume)
    if agent == "claude":
        hook_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_read.py")
        read_hook = {"matcher": "Read", "hooks": [
            {"type": "command", "command": f"python3 {shlex.quote(hook_path)}"}
        ]}
        args += ["--settings", json.dumps({"hooks": {"PreToolUse": [read_hook]}})]
    win = bridge_up() and "--no-bridge" not in sys.argv
    if win:
        a2, o2, e2 = add_bridge(agent, cfgdir, rid)
        args, over, xenv = args + a2, list(over) + o2, dict(xenv, **e2)
        if agent == "hermes" and "-t" in args:
            # Hermes uses explicit toolsets as its MCP server allowlist as well.
            args[args.index("-t") + 1] += ",bridge"
    elif agent == "prime":
        # 08.10: у prime мост записан в общий ~/.prime/agent/settings.json — без моста убираем, чтобы не висел с прошлого запуска
        sp = f"{HOME}/.prime/agent/settings.json"
        try:
            s = json.load(open(sp))
            if (s.get("mcpServers") or {}).pop("bridge", None) is not None:
                json.dump(s, open(sp, "w"), indent=2)
        except Exception:
            pass
    bypass = "--bypass" in sys.argv
    if bypass:
        a3, o3 = apply_bypass(agent, cfgdir)
        args, over = args + a3, list(over) + o3
    xenv = dict(xenv, FUJION_PROJECT=project, **trash_env(project))
    if "--check" in sys.argv:
        probe = ("set +e; echo \"пишу проект: $(touch probe_ok && echo да || echo НЕТ)\"; rm -f probe_ok; "
                 f"echo \"пишу ~/fujion: $(touch {HOME}/fujion/probe 2>/dev/null && echo ДА-ПЛОХО || echo нет — правильно)\"; "
                 "echo \"пишу /etc: $(touch /etc/probe 2>/dev/null && echo ДА-ПЛОХО || echo нет — правильно)\"; "
                 f"echo \"вижу Agents_Utilities: $(ls -A '{paths.PRIVATE}' 2>/dev/null | wc -l) объектов (должно быть 0)\"; "
                 f"echo \"пишу общую папку Agents: $(touch '{paths.SHARED}/.probe' 2>/dev/null && echo да && rm -f '{paths.SHARED}/.probe' || echo НЕТ)\"; "
                 "echo \"пишу F:/Pictures: $(touch /mnt/f/Pictures/.probe && echo да && rm -f /mnt/f/Pictures/.probe || echo НЕТ)\"; "
                 "echo \"интернет: $(curl -s -m 8 -o /dev/null -w %{http_code} https://pypi.org/simple/ || echo нет)\"; "
                 "echo \"Windows напрямую (cmd.exe): $(/mnt/c/Windows/System32/cmd.exe /c ver 2>/dev/null | grep -q Windows && echo ДА-ПЛОХО || echo нет — только мостом)\"; "
                 "echo \"процессы видны: $(ls /proc | grep -c '^[0-9]')\"")
        subprocess.run(bwrap(agent, project, cfgdir, url, ["bash", "-c", probe]))
        print(f"агент {agent}: {' '.join(CMD[agent])} · модели: {how}")
        return
    print(f"FUJION · {agent} в песочнице · папка {paths.win(project)} · модели: {how} · профиль: {level} · запуск {rid}"
          + (" · ПРОДОЛЖЕНИЕ последней сессии" if resume else "")
          + (" (форму задаёт Диспетчер: core → slim → full)" if shapes and level == "stock" else "")
          + (" · мост к Windows: " + win_mode_text() if win and agent != "prime" else "")
          + (" · агент не спрашивает разрешений" if bypass else "")
          + " · удаление файлов → корзина .fujion-trash (кроме режима bypass)")
    os.execvp("bwrap", bwrap(agent, project, cfgdir, url, CMD[agent] + args, over, xenv))


if __name__ == "__main__":
    main()
