# Full workstation rework plan

This is the full numbered plan agreed on 2026-11-11, translated into English and cross-checked against the final conversation on 2026-11-12, the twelve original requests, and the bug review. The numbering and acceptance criteria are preserved. This document describes requirements, not proof that they have been completed. The current implementation ledger is in [development-plan.md](development-plan.md).

Later corrections take precedence: the C: attention threshold is **30 GiB**, not the original 35 GiB. Preserve the user's installed watchdog configuration, including the +12 V thresholds **11.0 / 10.65 V** and relief-flag recovery changes verified on 2026-11-18. Private ratings, transcripts and databases stay in local archives, even where an earlier draft proposed public CSV copies. Existing machine configurations must be inspected before acting on the historical machine-maintenance list.

## Stage 0. Foundation: relocate CUP to F: and use one repository

- **0.1 Snapshot.** Tag the existing WSL work and archive all databases before changing it.
- **0.2 One repository.** Replace the WSL Git history with the public FUJION-AI history while preserving files, environments and databases. Keep the Windows clone as a second clone. Installed Windows scripts remain in their live location; the repository contains source copies.
- **0.3 Language.** New commits, README and documentation are English. CUP stays Russian. Do not rewrite old Russian history before the separately authorized privacy cleanup in stage 10.
- **0.4 Paths.** Replace hardcoded paths with one settings file. Documents, including Agents, Pictures and Videos are writable. Agents_Utilities is hidden from local agents. Snapshots, Offline and Monster live inside Agents_Utilities. Update the bridge, project trash roots, prompts and tests.
- **0.5 Agent instructions.** Give all five agents the shared AGENTS.md: folder layout, Windows through the bridge, project-local environments, restrictions and how to update shared notes. Keep administrative Claude instructions separate from the agents' instructions. If those administrative instructions move, preserve backups and integrity checks of shared notes.
- **0.6 Folder picker.** Show the Documents tree, any subfolder or a new folder, and recent folders. Provide the same capability through cupctl. No fixed agent-projects directory.
- **0.7 Clean start.** Archive launches, chat and agent histories in WSL; do not destroy them. Export the previous 84 rated steps to local CSV archives and start with a clean steps database.
- **0.8 Complete the source collection.** Include Windows steps 24–45 except the unrelated game-modding experiment, new tools and appropriate machine documentation.
- **0.9 Acceptance.** Check all five sandboxes, Windows bridge, offline-folder access, Dispatcher/bridge/trash/profile tests, the Windows launcher and a small task for every agent. Commit and push the verified work.

## Stage 1. Quick fixes — original requests 2, 4 and 8

- **1.1 Honest bridge replies.** Immediately return an ID and an accurate state: running, awaiting approval, done or denied. Say unavailable only when the service is actually unavailable.
- **1.2 Background commands.** Automatically run long installs, tests and builds as background jobs.
- **1.3 prime arguments.** Parse string-form tool arguments rather than crashing.
- **1.4 Conda channels.** Ask the human before using conda-forge or other non-default channels.
- **1.5 Job polling.** Wait for changes and return only new log lines.
- **1.6 Polling loops.** After repeated identical results, tell the agent how long nothing has changed and suggest another task or asking the human. Show a loop indicator on the CUP session card.
- **1.7 Repeated output.** Collapse consecutive identical tool results without repeatedly invalidating the prompt cache.
- **1.8 Context progress.** Account for slot cache: e.g. context 89K, 32K cached, 55 of the remaining 57K read. Separate reading, thinking and writing.
- **Acceptance.** Reproduce the stuck lab_atom job, run a 60-second command, and verify a real prime request.

## Stage 2. Manual operation — original requests 5, 3, 6 and 11, plus task assessment

- **2.1 Retire the ladder.** Remove automatic escalation, failure hysteresis and automatic model switching; describe the retired mechanisms. Retain the queue, Windows memory priority, context/memory fit checks and emergency handling. Keep the large consultant available by manual invocation.
- **2.2 Launch and session choices.** Provide model, reasoning on/off, agent form and skill choices in both the launch form and session card. Allow changes during a session, applied on the next turn.
- **2.3 x2 pairing.** Keep automatic sibling profiles: the same weights with two slots, so agents do not repeatedly evict one another. Provide a settings switch.
- **2.4 Preloading.** Preload on launch, Resume, model change and when the human starts typing into the agent window. While the session is alive, idle TTL must not unload its model.
- **2.5 Ratings.** Add a slider to every step in All steps, including closed steps. Store ratings without changing model selection.
- **2.6 Skills.** Remove the permanent skill lists from prompts. The previous review found no skill reads in 31 sessions. CUP displays skill choices with estimated token cost; selected SKILL.md text goes into the prompt. All skills are off by default.
- **2.7 Task assessment.** Try the GTX 960 assistant, fall back to the working model, otherwise explicitly skip. Until stage 6, retain working-model assessment. Record which model assessed the step.
- **Acceptance.** Live sessions with three agents, changing model during a session, and preloading triggered by typing.

## Stage 3. Seamless compaction — request 7 and the overflow part of request 8

- **3.1 Recent state.** Enrich each agent's compaction request with recent steps, the human's corrections verbatim, completed work, interruption point and next action.
- **3.2 Self-continuation.** The model writes a next-request-to-self section, replacing replay of the old human task.
- **3.3 Oversized compaction.** Use the largest-context model (Q4, 160K); if still too large, trim old tool output. Continue after a failure must not repeat the same overflow.
- **3.4 Full recent turns.** Enable opencode's recent-turn preservation setting and check the equivalent behavior of the other four agents.
- **3.5 Full history.** Preserve the original transcript before compaction and make it searchable by the agent.
- **Acceptance.** A deliberately small context and an already-cloned-repository scenario for every agent.

## Stage 4. Chat and media — requests 9 and 10

- **4.1 SearXNG.** Run it in WSL with its own environment, started with CUP, listening only on localhost.
- **4.2 Chat search.** Add search and read-page tools, a chat switch and source links. Treat page text as untrusted data, with a size limit. Do not issue these tools to offline/uncensored models; enforce the restriction in the Dispatcher too.
- **4.3 Media deletion.** Add deletion for individual images/videos and multiple selection. Move files to the Windows Recycle Bin and account for the corresponding WSL copy.
- **Acceptance.** Search using two supported models, refusal for an offline model, and deletion/restoration from the Recycle Bin.

## Stage 5. Verification and release — request 12

- **5.1 Live runs.** Use all five agents in fresh folders, with a scenario for every original request.
- **5.2 Review logs again.** Review agent transcripts plus Dispatcher, bridge, CUP, llama-swap and watchdog logs; record and fix bugs.
- **5.3 Real consultant.** Test the real large model through the entire chain at night; the previous check only used a stub. Test actual chat compaction and history search too.
- **5.4 Documentation.** Update README, architecture, retired mechanisms, changelog, the Dispatcher specification's manual-mode status and appropriate local machine/workflow notes.
- **5.5 Release.** Tag and push the verified version. The user then works with it and collects new feedback.

## Stage 6. GTX 960 assistant

- **6.1 Separate server.** Build llama.cpp for GTX 960 and run a separate persistent server independent of TITAN model swaps.
- **6.2 Memory budget.** Measure the 2 GB shared with browsers and on-demand speech recognition (previously about 1.2 GB). Aim for roughly 1.0–1.2 GB including context for the assistant; consider smaller speech models or CPU speech recognition as measurements dictate.
- **6.3 Candidates.** Compare three or four small models up to about 2B with reliable structured output. Use the archived 84 assessed steps, output validity and latency as evaluation material.
- **6.4 Integration.** Connect task assessment and chat naming; later use it for supervisor failure summaries.
- **Acceptance.** Measure before/after assessment latency, avoid service requests on TITAN, and verify fallback when the assistant is unavailable.

## Stage 7. Station supervisor

- **7.1 Specification.** Present a short specification for the user's approval.
- **7.2 Desired-state checks.** Watchdog pulse, sensors, SMART, APM after startup/sleep, WSL compaction, actual Chrome placement on GTX 960, Downloads cleanup, free C: space and disk layout, TEMP location, FUJION scheduled tasks, CUP services when CUP is open, assistant availability, shared-instruction integrity and +12 V events. Use the current 30 GiB C: threshold and the user's installed watchdog settings.
- **7.3 Observe first.** One week of reporting-only operation, without administrative repairs.
- **7.4 Reversible repairs.** An explicit allowlist only. Installing a SYSTEM task needs the user's UAC action. Never change security settings.
- **7.5 Visibility.** CUP indicator, Windows notifications and a daily summary from the assistant.
- **7.6 Disk map.** Maintain one disk-layout document. Keep the overheat watchdog independent.

## Stage 8. Context storage on D:

- Save model-slot state on D: so returning to a large session need not reread the prompt. The original motivating measurement was 92K tokens reread in 7.5 minutes.
- Preserve searchable full history before compaction.
- Add a CUP option and a disk-space limit.

## Stage 9. Bench

- Close baseline-v1 (94 of 155 runs) as a documented pilot and drop escalation-mode comparisons.
- Retain model qualification batteries. The notebook also proposed optional skills on/off and reasoning on/off comparisons on three tasks.

## Stage 10. Publications

- Clean personal information from public repository history only with separate explicit authorization for history rewriting and force-push.
- Write the machine note, implementation note with measurements, then the article. Preserve the assessed-step evidence for what automatic escalation did and did not achieve.

## Stage 11. Keys and access

- The development assistant prepares the workstation SSH key; the user registers its public part.
- The user creates the GitHub token and local agents' SSH key. Review the bridge policy for git push. Do not create, replace or publish credentials merely because this future task appears in the plan.

## Stage 12. Machine follow-ups

- Restore points with storage on E:.
- User-operated simplewall work: review stale entries, DigUp outbound blocking and the previously discussed program permissions. Check current state first; Codex does not alter security settings.
- Check Office activation.
- HDD maintenance; the user decides display placement on GTX 960; headphone-switch tray control.
- Observe +12 V using the user's corrected thresholds; preserve incident archives.
- Windows Phone work: an Elite x3 app is a separate project; SDK 7.0/7.1 troubleshooting is by request. Do not reinstall already working tools.
- Audio and a second monitor after the laboratory move. The private notebook also contains unrelated web/side-project reminders; these remain private and separately authorized rather than being silently dropped or published here.
- **Added on 2026-11-12:** review Windows startup load, including AnyDesk, to improve performance within the existing hardware. Do not disable anything without the user's signal.

## Order and traceability

Stages 0–5 run in order. Stage 6 may follow stage 2 earlier if assessment on GTX 960 is needed sooner; the supervisor follows the main fixes. Preserve verified past work rather than repeating relocation, instruction moves or history resets.

| Original request | Plan coverage | Review regression to preserve |
|---|---|---|
| 1. Collect all workstation sources | 0.1–0.9 | Keep old mechanics and installed-source corrections; do not publish private databases |
| 2. Context progress | 1.8 | Cached tokens must not inflate unread work |
| 3. Preload while typing | 2.4 | Active agent with a fixed model, not only a new launch |
| 4. Bridge timeout | 1.1–1.3 | Command keeps running after the client deadline; string-form prime arguments |
| 5. Manual operation | 2.1–2.3, 2.7 | Keep ratings and task assessment; no automatic ladder/hysteresis |
| 6. Rate all steps | 2.5 | Closed steps are editable outside the management tab |
| 7. Compaction | 3.1–3.5 | Latest corrections, already-completed work and no task replay |
| 8. Polling/overflow | 1.2, 1.4–1.7, 3.3 | lab_atom: 93 polls, 49 identical; continue after overflow must recover |
| 9. Chat search | 4.1–4.2 | Real web tools, not only transcript search; offline restriction |
| 10. Media deletion | 4.3 | Recycle Bin and multi-selection |
| 11. Skills | 2.2, 2.6 | Selected skills actually reach the prompt; no permanent unused lists |
| 12. Bug review | 5.1–5.5 | All five agents and logs, not just unit tests |
