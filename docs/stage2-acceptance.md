# Stage 2 acceptance — 2026-11-19

This milestone implements the manual-operation stage in [the full rework plan](rework-plan.md). It is not the five-agent release acceptance in stage 5.

## Implemented behavior

- Production model/reasoning/form/skill choices are manual and fixed for a human turn. CUP no longer offers escalation ladders or automatic mode; the previous policy fixtures remain available for historical regression and bench work.
- The large consultant requires explicit invocation in manual mode. An existing queue does not start merely because its night window opens.
- Launch/resume uses the selected model. Changing a pin or typing into the native agent terminal requests preloading. Loading uses `GET /upstream/<model>/props`, not a one-token generation request. Requests for the same model coalesce.
- Preloading preserves another live agent's model and an already-loaded x2 sibling. Queueing, fit checks, Windows memory priority and watchdog relief retain precedence. Speculative work is cancelled by explicit unload.
- A terminal sends only its agent ID, launch ID and activity event. Input bytes, key names, screen text and project content are not transmitted by the activity monitor. Networking is outside the keyboard input path. Terminal size changes and exit status are preserved.
- A liveness lease is renewed every 20 seconds and expires after 75 seconds if a window disappears without closing normally. Health requests extend TTL only while a live window owns the loaded model. They do not reload an unloaded process. Normal idle TTL applies after the last lease closes or expires.
- Every step, including a closed step, can be rated from All steps. In manual mode these ratings are statistics only; they neither change model choice nor extend a one-turn pin.
- Selected skills and their estimated token costs are exposed through CUP and cupctl; selected skill text reaches the actual model prompt.
- Task assessment uses a configured local GTX 960 server first, then the working model, then an explicit skip. The separate server is intentionally unconfigured until stage 6. The recorded assessor distinguishes `gtx960:<model>` from the working model. An unavailable or malformed assistant response does not break the agent request. Disabling assessment records a skip instead of leaving an endless assessing indicator.

## Automated verification

- **183 Dispatcher tests passed** in 148.422 seconds, including the existing regression suite, manual choices, closed-step ratings, warmup leases, assessment fallback and the optional real llama-swap TTL acceptance.
- **6 CUP tests passed**, including a real POSIX PTY relay with resize, input, exit status and activity notifications to a local test HTTP endpoint. That endpoint receives no input text.
- **8 agent-profile tests passed.**
- JavaScript syntax and shell syntax were checked. The later removal of retired ladder rendering changed only CUP markup/JavaScript; its syntax was checked again.

The llama-swap acceptance uses the installed v260 executable, an HTTP model substitute, a two-second TTL, a separate local port and an isolated HOME/config/data/cache. It loads no model weights and uses no GPU inference. Repeated health requests keep the substitute alive; stopping them allows TTL unload; health requests after TTL or manual unload return 409 without restarting it.

## Live local acceptance

The production stack was started with the existing model disk and the user's corrected watchdog. No watchdog thresholds or security settings were changed.

| Agent | Observed models | Result |
|---|---|---|
| OpenCode | `omni-q4` then `omni-q6` | Passed in the same native agent process and logical session |
| Hermes | `omni-q4x2` | Passed |
| Kimi | `omni-q4x2` | Passed |

OpenCode additionally verified:

1. Manual unload while its window remained alive. Heartbeats did not restart the model.
2. Native typing reloaded the chosen model before submitting the next message.
3. A selected PDF skill was present in the real forwarded prompt.
4. The next human turn used Q6 without restarting the agent or changing its logical session.
5. A closed step accepted a rating.

The tests used fresh folders and synthetic prompts. Test launches were hidden afterwards; synthetic steps were labelled and the artificial human score removed from quality statistics. Detailed terminal logs and test transcripts remain in the workstation's private local archive, not this public repository. No live large-consultant run was attempted; that belongs to stage 5.

## llama-swap protocol references

The implementation was checked against the installed build `v260 (fcefa7b)`: [upstream passthrough](https://github.com/mostlygeek/llama-swap/blob/fcefa7b/internal/server/api.go), [TTL and request activity](https://github.com/mostlygeek/llama-swap/blob/fcefa7b/internal/process/process_command.go), and [ignorePaths configuration](https://github.com/mostlygeek/llama-swap/blob/fcefa7b/internal/config/upstream.go). The station config retains the static-file ignore pattern and adds `^/health$`, so TTL maintenance cannot autoload a stopped model.

## Next stage

Continue with stage 3: recent-turn-aware compaction, model-written continuation, overflow recovery and preserved searchable full history. The real five-agent and large-consultant acceptance remains in stage 5; do not infer its completion from this milestone.
