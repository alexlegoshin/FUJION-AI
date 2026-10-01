#!/usr/bin/env python3
"""run_agents.py — стенд N4: агент × модель × режим × задача × повтор (baseline v1, агенты «в стоке»).
  run_agents.py <набор> <сетка.json>    сетка: [{"agent","model","mode","task","rep"}...]  (порядок = порядок прогона)
Каждая клетка: рабочая папка из seed → счётчик (meter :8089) начинает прогон с режимом → агент в bwrap (система ro,
запись — рабочая папка и состояние агента, конфиг агента подменён стендовым с адресом :8090) → таймаут/зацикливание →
скрытые тесты → строка в results/<набор>/runs.jsonl. Уже сделанные клетки пропускаются (продолжение после обрыва)."""
import hashlib, json, os, shutil, signal, subprocess, sys, time, urllib.request
from visible_check import visible
sys.path.insert(0, "/home/phoenix/fujion/config")
import slim   # noqa: E402

HOME = "/home/phoenix"; B = f"{HOME}/fujion/bench"
METER = f"http://127.0.0.1:{os.environ.get('METER_PORT', '8089')}"   # 01.10: 8089 — :8090 отдан Диспетчеру (пассивный журнал)
SAMPLING = {"nothink": {"chat_template_kwargs": {"enable_thinking": False}, "temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0, "presence_penalty": 1.5},
            "think": {"chat_template_kwargs": {"enable_thinking": True}, "temperature": 0.6, "top_p": 0.95, "top_k": 20, "min_p": 0, "presence_penalty": 0}}
STRIP = ["reasoning_effort", "reasoning", "thinking", "thinking_budget", "temperature", "top_p", "top_k", "min_p", "presence_penalty", "frequency_penalty"]
TIMEOUT = {"gen": 1800}          # остальные — 600 с
VIA_DISPATCHER = os.environ.get("METER_UPSTREAM_PORT") == "8090"   # счётчик шлёт в Диспетчер (run_n4.sh … с BENCH_VIA_DISPATCHER=1)
TASK_TIMEOUT = {"t5_parser": 1200}   # 01.10: на 600 с t5 обрывался в 11 прогонах из 14 — исход неизвестен (цензура), а не провал
CTX = {"omni-q6": 131072, "omni-q6x2": 65536, "omni-q4": 163840, "omni-q4x2": 81920, "gen": 65536}


def http(method, path, obj=None, timeout=10):
    req = urllib.request.Request(METER + path, json.dumps(obj).encode() if obj is not None else None, {"Content-Type": "application/json"}, method=method)
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def configs(cfgdir, model):
    """Стендовые конфиги агентов: адрес — счётчик :8089, одна модель (та, что в клетке)."""
    os.makedirs(cfgdir, exist_ok=True)
    ctx = CTX.get(model, 65536)
    json.dump({"$schema": "https://opencode.ai/config.json", "autoupdate": False, "share": "disabled", "model": f"bench/{model}", "small_model": f"bench/{model}",
               "provider": {"bench": {"npm": "@ai-sdk/openai-compatible", "name": "bench", "options": {"baseURL": f"{METER}/v1"},
                                      "models": {model: {"name": model, "attachment": model == "gen", "limit": {"context": ctx, "output": 8192}}}}}},
              open(f"{cfgdir}/opencode.json", "w"))
    open(f"{cfgdir}/hermes.yaml", "w").write(f'model:\n  provider: "custom"\n  base_url: "{METER}/v1"\n  default: "{model}"\n  api_key: "local"\n  context_length: {ctx}\n')
    open(f"{cfgdir}/kimi.toml", "w").write(f'default_model = "{model}"\n[providers.fujion]\ntype = "openai"\nbase_url = "{METER}/v1"\napi_key = "local"\n'
                                           f'[models."{model}"]\nprovider = "fujion"\nmodel = "{model}"\nmax_context_size = {ctx}\n')
    json.dump({"providers": {"fujion": {"baseUrl": f"{METER}/v1", "api": "openai-completions", "apiKey": "local",
                                        "models": [{"id": model, "name": model, "contextWindow": ctx, "maxTokens": 8192, "input": ["text", "image"] if model == "gen" else ["text"]}]}}},
              open(f"{cfgdir}/prime.json", "w"))


def agent_cmd(agent, model, prompt, W, cfgdir, tmo, profile="stock"):
    """Команда агента + что смонтировать в песочнице (rw — состояние агента; ro-поверх — стендовый конфиг)."""
    env = {"HOME": HOME, "PATH": f"{HOME}/.local/bin:{HOME}/.bun/bin:/usr/local/bin:/usr/bin:/bin", "TERM": "dumb", "NO_COLOR": "1", "LANG": "C.UTF-8"}
    rw, over = [], []
    if agent == "opencode":
        env["OPENCODE_CONFIG"] = f"{cfgdir}/opencode.json"; env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"
        rw = [f"{HOME}/.local/share/opencode", f"{HOME}/.cache/opencode", f"{HOME}/.local/state/opencode", f"{HOME}/.config/opencode"]
        cmd = ["opencode", "run", "-m", f"bench/{model}", prompt]
    elif agent == "hermes":
        rw = [f"{HOME}/.hermes"]; over = [(f"{cfgdir}/hermes.yaml", f"{HOME}/.hermes/config.yaml")]
        cmd = [f"{HOME}/fujion/agents/hermes-agent/.venv/bin/hermes", "chat", "-q", prompt, "--oneshot", "--yolo", "-m", model,
               "--max-turns", "40", "--run-budget", str(tmo)]
    elif agent == "kimi":
        rw = [f"{HOME}/.kimi-code"]; over = [(f"{cfgdir}/kimi.toml", f"{HOME}/.kimi-code/config.toml")]
        cmd = [f"{HOME}/.kimi-code/bin/kimi", "-p", prompt, "-m", model]   # -p уже без подтверждений; с --auto не сочетается
    elif agent == "prime":
        rw = [f"{HOME}/.prime"]; over = [(f"{cfgdir}/prime.json", f"{HOME}/.prime/agent/models.json")]
        cmd = ["prime-agent", "-p", "--offline", "--no-session", "--daemon-socket", f"/tmp/prime-{os.getpid()}-{int(time.time())}.sock", "--provider", "fujion", "--model", model, prompt]   # свой сокет на прогон
    elif agent == "claude":
        env.update(ANTHROPIC_BASE_URL=METER, ANTHROPIC_AUTH_TOKEN="local", ANTHROPIC_MODEL=model, ANTHROPIC_SMALL_FAST_MODEL=model,
                   ANTHROPIC_DEFAULT_HAIKU_MODEL=model, ANTHROPIC_DEFAULT_SONNET_MODEL=model, ANTHROPIC_DEFAULT_OPUS_MODEL=model,
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1", DISABLE_TELEMETRY="1", CLAUDE_CODE_MAX_OUTPUT_TOKENS="8192",
                   CLAUDE_CODE_MAX_CONTEXT_TOKENS=str(CTX.get(model, 65536)))   # модель ему неизвестна — иначе считает окно 200K
        rw = [f"{HOME}/.claude", f"{HOME}/.claude.json"]
        cmd = ["claude", "-p", prompt, "--dangerously-skip-permissions", "--model", model]
    else:
        raise ValueError(agent)
    if profile in ("slim", "core"):   # 01.10: урезанные профили (config/slim.py): базовые инструменты + skills по требованию (+ ядро промпта)
        p = slim.profile(agent, cfgdir, profile)
        if p.get("opencode"):
            f = f"{cfgdir}/opencode.json"; c = json.load(open(f)); c.update(p["opencode"]); json.dump(c, open(f, "w"))
        if p.get("kimi_toml"):
            f = f"{cfgdir}/kimi.toml"; t = open(f).read(); open(f, "w").write(p["kimi_toml"] + t)
        at = 2 if agent == "hermes" else 1          # hermes: после подкоманды chat
        cmd = cmd[:at] + p["args"] + cmd[at:]
        over = over + p["over"]
        env.update(p.get("env") or {})
    bw = ["bwrap", "--ro-bind", "/", "/", "--unshare-pid", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", W, W, "--die-with-parent", "--new-session"]   # unshare-pid: всё, что агент запустил (демоны), умирает вместе с песочницей
    for p in rw:
        if os.path.exists(p):
            bw += ["--bind", p, p]
    for src, dst in over:   # конфиги агентов — ссылки в ~/fujion/config: накрываем НАСТОЯЩИЙ файл (bwrap не кладёт файл поверх ссылки)
        bw += ["--ro-bind", src, os.path.realpath(dst)]
    bw += ["--chdir", W, "--clearenv"]
    for k, v in env.items():
        bw += ["--setenv", k, v]
    return bw + ["--"] + cmd


def hidden(W, task):
    shutil.copy(f"{B}/tasks/{task}/hidden_test.py", W)
    try:
        r = subprocess.run(["timeout", "180", "python3", "-m", "unittest", "hidden_test"], cwd=W, capture_output=True, text=True, timeout=200)
        out = (r.stdout + r.stderr).strip().splitlines()
    except subprocess.TimeoutExpired:
        return 0, -1, "тесты зависли"
    import re
    tail = " ".join(out[-3:])
    m = re.search(r"Ran (\d+) test", " ".join(out)); total = int(m.group(1)) if m else 0
    bad = sum(int(x) for x in re.findall(r"(?:failures|errors)=(\d+)", tail))
    if total == 0:
        return 0, -1, tail[-200:]
    return total - bad, total, tail[-200:]


def main():
    name, grid = sys.argv[1], json.load(open(sys.argv[2]))
    R = f"{B}/results/{name}"; os.makedirs(R, exist_ok=True)
    out = f"{R}/runs.jsonl"
    done = {json.loads(l)["cell"] for l in open(out)} if os.path.exists(out) else set()
    os.environ["METER_LOGDIR"] = f"{R}/meter"
    for i, c in enumerate(grid):
        prof = c.get("profile", "stock")   # stock — агент как есть (baseline-v1); slim — config/slim.py
        cell = f"{c['agent']}.{c['model']}.{c['mode']}.{c['task']}.r{c.get('rep', 1)}" + ("" if prof == "stock" else f".{prof}")
        if cell in done:
            continue
        rid = f"{time.strftime('%m%d_%H%M%S')}_{cell}"
        W = f"{HOME}/workspaces/bench-runs/{name}/{rid}"; os.makedirs(W)
        seed = f"{B}/tasks/{c['task']}/seed"
        if os.path.isdir(seed):
            shutil.copytree(seed, W, dirs_exist_ok=True)
        prompt = open(f"{B}/tasks/{c['task']}/prompt.txt").read().strip()
        cfgdir = f"{R}/cfg/{c['model']}"; configs(cfgdir, c["model"])
        tmo = max(TIMEOUT.get(c["model"], 600), TASK_TIMEOUT.get(c["task"], 0))
        if VIA_DISPATCHER:   # 01.10: через Диспетчер — его адрес агента, пороги стенда мягче (лестница должна успеть сработать)
            http("POST", "/_run", {"id": rid, "max_requests": 80, "max_repeats": 6, "force": SAMPLING[c["mode"]], "strip": STRIP,
                                   "prefix": f"/a/{c['agent']}/b{int(time.time()) % 1000000}"})
        else:
            http("POST", "/_run", {"id": rid, "max_requests": 40, "max_repeats": 3, "force": SAMPLING[c["mode"]], "strip": STRIP})
        t0 = time.time(); why = "сам завершил"
        log = open(f"{W}/.agent.log", "w")
        p = subprocess.Popen(agent_cmd(c["agent"], c["model"], prompt, W, cfgdir, tmo, prof), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        while p.poll() is None:
            time.sleep(3)
            st = http("GET", "/_stats")
            if st.get("stuck"):
                why = "застрял: " + st["stuck"]; break
            if time.time() - t0 > tmo:
                why = f"таймаут {tmo} с"; break
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM); time.sleep(5)
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        wall = round(time.time() - t0, 1); log.close()
        st = http("GET", "/_stats")
        vis, vis_tail = visible(W)   # до скрытых тестов: что видел бы сам агент (его тесты в репозитории)
        ok, total, tail = hidden(W, c["task"])
        solved = total > 0 and ok == total
        # исход (01.10): таймаут без решения — цензура (не дали досчитать), а не провал; провал = ложное «готово» или застревание
        outcome = "solved" if solved else ("censored" if why.startswith("таймаут") else ("false_done" if why == "сам завершил" else "stuck"))
        rec = dict(cell=cell, run=rid, **c, rc=p.returncode, why=why, outcome=outcome, timeout=tmo, wall=wall, passed=ok, total=total, solved=solved,
                   hidden_sha=hashlib.sha256(open(f"{B}/tasks/{c['task']}/hidden_test.py", "rb").read()).hexdigest()[:12],
                   visible=vis, visible_tail=vis_tail,
                   requests=st["requests"], first_prompt=st["first_prompt_tokens"], max_prompt=st["max_prompt_tokens"], tools=st["tools_count"],
                   prompt_tokens=st["prompt_tokens"], cached_tokens=st["cached_tokens"], gen_tokens=st["gen_tokens"],
                   prefill_s=round(st["prompt_ms"] / 1000, 1), gen_s=round(st["gen_ms"] / 1000, 1), llm_s=round(st["wall_in_llm"], 1),
                   agent_s=round(wall - st["wall_in_llm"], 1), tool_calls=st["tool_calls"], max_repeat=st["max_repeat"], errors=st["errors"],
                   tests=tail, workspace=W)
        open(out, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"[{i + 1}/{len(grid)}] {cell:40} {'РЕШИЛ' if rec['solved'] else 'нет  '} {ok}/{total}  {wall:6.0f} с  запросов {st['requests']:2}  "
              f"промпт1 {st['first_prompt_tokens']}  префилл {rec['prefill_s']} с  генерация {rec['gen_s']} с  агент {rec['agent_s']} с  {why}", flush=True)


if __name__ == "__main__":
    main()
