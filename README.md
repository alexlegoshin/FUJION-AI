# FUJION-AI

**A local AI workstation on old hardware.** Five coding agents, a home-made request router in front of the models, a control panel, a human-approved bridge into Windows, a sandbox, a hardware watchdog and media generation — all on one home PC, no cloud.

> Self-hosted AI workstation: five coding agents (opencode, hermes, kimi-code, prime, claude-code) behind a local model router (llama.cpp / llama-swap), a web control panel, a human-approved bridge to Windows, a bwrap sandbox and a hardware watchdog — on a 2012-era FX-8320 with a TITAN X Pascal.

The repository language is English. The control panel UI (CUP — "ЦУП", Russian for *control centre*) is in Russian.

---

## Hardware and idea

| | |
|---|---|
| CPU | AMD FX-8320, 8 cores, 4.3 GHz, **no AVX2** |
| RAM | 32 GB DDR3 (WSL gets 23.5 GB, Windows always has priority) |
| GPU | NVIDIA TITAN X Pascal 12 GB (sm_61) — models; GTX 960 — browsers, speech recognition |
| OS | Windows 10 + WSL2 (Ubuntu 24.04) |

The goal is to make an old machine work as a full "AI office": agents write code in their own projects, models are swapped to fit the task, a human sees and confirms everything that leaves the sandbox, and Windows is never left without memory.

## What it consists of

```
                 human
                    │
        ┌───────────┴───────────┐
        │   CUP (cup/) :7000    │  panel: chat, agents, media, admin, approvals
        └───────────┬───────────┘
                    │
   agents in a sandbox (sandbox/, bwrap) ── bridge to Windows (bridge/) :7010 ── cmd/PowerShell with approval
                    │
        ┌───────────┴───────────┐
        │ Dispatcher (dispatcher/) :8090 │  sessions, turns, steps, ratings, model choice, memory guard, queue
        └───────────┬───────────┘
                    │
        llama-swap :8080 (models/llama-swap.yaml) ── llama.cpp (sm_61) ── models on D: and C:
```

| Folder | What it is |
|---|---|
| [`dispatcher/`](dispatcher/) | **Dispatcher** — a proxy between agents and models (OpenAI and Anthropic APIs): sessions and human turns, steps and ratings, model choice, yielding memory to Windows, queue, night consultant. Tests in `dispatcher/tests/` |
| [`cup/`](cup/) | **CUP** — the web panel (FastAPI + one page): machine state, chat with models, launching/continuing agents (any sub-folder of Documents can be picked as the working folder), media (ComfyUI), approvals of Windows commands; `cupctl` is a console twin of every button |
| [`bridge/`](bridge/) | **Bridge to Windows** — an MCP server for agents: `win_cmd`, background jobs `job_*`; every command waits for a human decision (or for the policy in light-control mode) |
| [`sandbox/`](sandbox/) | **Agent sandbox** — bwrap: system read-only, writes only to Documents/Pictures/Videos and the agent's own state; deletion goes to a trash folder instead (LD_PRELOAD trap `trashshim.c`); the admin folder is hidden |
| [`agents/`](agents/) | **Agent code** — four MIT agents with full history (git subtree) and claude-code as a submodule. See [`agents/UPSTREAM.md`](agents/UPSTREAM.md) |
| [`config/`](config/) | Agent configs, stock / slim / core profiles, our core system prompt, the shared `AGENTS.md` template, and **`paths.env` — the single file that names every folder of the station** |
| [`skills/`](skills/) | Skills: shared (a submodule on a fork of anthropics/skills) and the ones extracted from agents, catalogues for the prompt |
| [`models/`](models/) | llama-swap model profiles (OmniCoder Q4 with one or two slots, Inkling 2 Mini, Qwen3.6-35B-A3B, the "monster" 122B, offline models) |
| [`bench/`](bench/) | Test bench: token meter, agent runs on tasks, agent-less batteries, reports (Wilson intervals) |
| [`guard/`](guard/) | **Hardware watchdog** (Windows, v2.1 as installed): LibreHardwareMonitor sensors, thresholds, incident archive, tests on recorded CSVs. The WSL side is the `fujion-relief` service (`wsl/system/relief/`), which unloads models on the watchdog's flag |
| [`comfy/`](comfy/) | ComfyUI on Pascal: patches (triton, LayerDiffuse), test workflows, transparent backgrounds |
| [`tools/`](tools/) | Big-file downloaders (HF, Civitai), offline chat, monster stub, utilities |
| [`wsl/`](wsl/) | WSL-side install steps in order (`wsl/install/01…17`) and system services |
| [`apps/`](apps/) | **Third-party programs of the station** with full history: [DigUp](apps/digup) for content search and [Roomy](apps/roomy) for disk space inspection. See [upstream sources and versions](apps/UPSTREAM.md). |
| [`windows/`](windows/) | Windows side: CUP launcher and splash screen, WSL disk compaction at boot, browsers on the GTX 960, models-disk mounting, admin steps (`cmd/`, `steps/`, numbered in the order they were run), small tools, early WSL scripts. Steps 24–27 (a game-modding experiment) are left out on purpose |
| [`docs/`](docs/) | Dispatcher spec, decision history, machine notes, retired mechanics |

## Key mechanics

- **Steps and ratings.** A step is a new human message to an agent. The Dispatcher finds turn boundaries in the agent's request stream itself (service insertions by agents — compaction, notifications, "continue" — do not count), measures time, tokens and tool errors; the human rates 1–7 and sets a complexity. Everything is recorded for statistics.
- **Windows memory comes first.** If Windows runs short of RAM/VRAM the Dispatcher unloads the model (even mid-answer when choking), drops the WSL cache and honestly tells the agent "yielded to Windows".
- **Bridge with approval.** An agent in WSL asks to run a command in Windows — the human allows or denies in CUP; in light-control mode a policy (`bridge/policy.py`) decides, and dangerous things (registry, agreements, installs into the shared environment) still ask.
- **Sandbox and trash.** Agents work in any sub-folder of Documents; the shared folder `Agents` (with `AGENTS.md`, the agents' main instruction) is theirs to read and edit; the admin folder is invisible to them. Deleting a file moves it to the project's `.fujion-trash`.
- **Emergency watchdog.** A Windows task reads the sensors (LibreHardwareMonitor): socket/GPU overheating or a +12V drop → first stops stress tests and models, on critical — shuts the PC down; every incident is archived with the log and a sensor snapshot.
- **Graphics cards.** The TITAN X belongs entirely to the models: browsers and Electron programs go to the GTX 960 (`windows/tools/gpu960.ps1`), and so does speech recognition.

## Folder layout lives in one file

All Windows folders used by the station are named in **`config/paths.env`** (read by `config/paths.py`; any key can be overridden by an environment variable `FUJION_<KEY>`):

| Key | Meaning |
|---|---|
| `DOCS` | the user's Documents; agents read and write, the working folder is any sub-folder |
| `SHARED` | `Documents/Agents` — the shared folder of all agents (their own `AGENTS.md`, machine notes) |
| `PRIVATE` | `Documents/Agents_Utilities` — hidden from agents (admin scripts, snapshots, offline folder, consultant answers) |
| `PICTURES`, `VIDEOS` | extra writable roots |

## Installation (short)

Step by step in [`wsl/install/README.md`](wsl/install/README.md) and in `windows/steps/`. In short:

1. Windows: WSL2 + Ubuntu 24.04, NVIDIA driver, LibreHardwareMonitor, the watchdog (`windows/cmd/FUJION_guard_v21.cmd`).
2. WSL: CUDA 12.9, llama.cpp built for sm_61 (`wsl/install/`), llama-swap, the models disk.
3. Agents: `wsl/install/` (opencode build, hermes uv environment, official installers for kimi/prime/claude-code).
4. Dispatcher, bridge, CUP: `cup/start.sh`; on Windows — the CUP shortcut (`windows/tools/FUJION_CUP.vbs`).

Outside the repository (on the machine): `~/engines/{llama.cpp,ComfyUI,whisper.cpp,piper}` — engines, `/mnt/models` — models on D:, `~/models-nvme` — the "monster" on C:, `~/workspaces` — working folders and bench runs, `~/archive` — retired things.

Paths and names in scripts belong to one particular machine (`/home/phoenix`, drives C:/D:/F:/G:); adjust them for yours — start with `config/paths.env`.

## Agents and licences

| Agent | Version | In the repo as | Licence |
|---|---|---|---|
| opencode | 1.18.32 | subtree, full history | MIT |
| hermes-agent | bddd22be + FUJION patch | subtree, full history | MIT |
| kimi-code | 2.1.1 | subtree, full history | MIT |
| prime-agent | 0.9.8 | subtree, full history | MIT |
| claude-code | 2.1.285 | **submodule** → [alexlegoshin/claude-code-fork](https://github.com/alexlegoshin/claude-code-fork) | © Anthropic, all rights reserved — code is not copied |
| skills (shared) | 8a1541c4 | **submodule** → [alexlegoshin/skills-fork](https://github.com/alexlegoshin/skills-fork) | Apache-2.0, some parts all rights reserved |

Clone with the links: `git clone --recurse-submodules https://github.com/alexlegoshin/FUJION-AI`.

Agent licences sit in their folders unchanged. A licence for FUJION's own code will be added by the author.

## Status

Manual operation includes CUP choices, opt-in skills, preloading on terminal input, active-session model retention, closed-step ratings and assessment fallback. Stage 2 passed [automated and three-agent live acceptance](docs/stage2-acceptance.md).

Compaction now preserves original request history, supplies recent corrections and a model-written continuation, recovers oversized summary requests, and exposes session-scoped history search/read tools. See the [stage-3 verification record](docs/stage3-acceptance.md), [full rework plan](docs/rework-plan.md) and [current progress](docs/development-plan.md).

A working prototype in daily use. The history of decisions and of all live runs is in [`docs/history/`](docs/history/) (Russian). Mechanics that are being retired are described in [`docs/RETIRED.md`](docs/RETIRED.md) — the code stays in history (tag `snapshot-2026-11-05`).

## Stage 4 chat verification

Chat preserves full tool history through compaction, offers opt-in local SearXNG search and reads text from Offline Word documents, PPTX slides, XLSX cells, PDFs, TXT and CSV. Scans and images use local CPU OCR. Legacy DOC uses Antiword at `D:\FUJION\Antiword` (or on the WSL PATH). PPTX, RTF and ODT use Pandoc. Media supports Windows Recycle Bin deletion/restoration and reversible handling of ComfyUI copies. See [the stage-4 verification and limitations](docs/stage4-acceptance.md).
