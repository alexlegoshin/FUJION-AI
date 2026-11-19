# Development plan and checkpoint

Status verified on 2026-11-19. This file is a condensed implementation ledger, not a verbatim copy of the original plan. The [full numbered plan](rework-plan.md) preserves stages 0–12, their substeps, acceptance criteria, the original twelve requests and later user corrections. That full plan governs the order of work. Planned features below are not marked complete merely because they appear here.

## Current checkpoint

- Stages 0 and 1 are committed: folder relocation, shared agent instructions, folder picker, Windows-side source collection, asynchronous bridge replies and jobs, loop detection, repeated-output collapse, and cache-aware context progress.
- Stage 2 has a working backend checkpoint: the default policy is `manual`; human choices select the model, reasoning, agent form and skill text. Defaults are OmniCoder Q4, reasoning off, core agent, and no skills. The x2 sibling-profile switch remains optional.
- Selecting a model no longer injects a false previous-attempt-failed note.
- The skill catalogue reports estimated token costs. Selected SKILL.md contents are injected into the prompt; the permanent skill list is removed.
- The new manual-mode tests are part of the default Dispatcher test list. Tests of default prompts now check that skills are absent unless explicitly enabled.
- Stage 2 is implemented and its planned three-agent live acceptance passed on 2026-11-19. CUP exposes model/reasoning/form/skill choices, token estimates, x2 pairing and ratings for closed steps. Native terminal activity triggers preloading and maintains a short-lived model lease. Assessment follows the local-assistant/working-model/skip order. See [acceptance evidence](stage2-acceptance.md).
- Queueing, Windows memory priority, context-fit checks and emergency relief must remain active when automatic escalation is retired.
- Verification of the CUP/manual-controls checkpoint on 2026-11-18: all 161 Dispatcher tests, 8 profile tests and 5 isolated CUP API tests pass. JavaScript syntax is checked with Node. CUP API tests use a temporary registry and a mock Dispatcher; they never open terminals or run Windows commands. This is not the live three-agent acceptance required by stage 2.

## Stage 2: complete manual operation

The original substeps 2.1–2.7 and their three-agent acceptance are covered by [the implementation and verification record](stage2-acceptance.md). Existing legacy policy code is retained for regression/bench reproduction; production CUP no longer exposes ladder controls. The list below is the requirement checklist, not the next-work queue. **Next: stage 4.**

1. Add model, reasoning, agent form (core/slim/full), and skill selection to the launch form and session card. Changes apply on the next model request.
2. Expose and use the skill catalogue in CUP, display estimated token costs, and keep all skills off by default.
3. Preload on launch, resume, model change, and typing into an active agent session. Avoid idle model unloading while the session is alive.
4. Allow rating every step in the All steps view, including closed steps. Keep ratings as statistics, independent of model selection.
5. Keep automatic x2 profile pairing as an explicit setting; it uses the same weights for two agent slots.
6. Preserve manual consultant invocation. Retire automatic escalation and hysteresis, document what is retained, and remove obsolete UI and dead code carefully.
7. Preserve task assessment: use the future GTX 960 model when available, otherwise the working model or an explicit assessment skip; record which model assessed the task.
8. Accept with live sessions on at least three agents, model changes during a session, and preloading while typing.

## Stage 3: seamless compaction

Implemented and accepted on all five native clients using the documented test profiles: each resumed the saved file-reading action inside an existing clone after compaction, retrieved a newly created verifier, and preserved tracked files without recloning. The 218 automated checks passed. See [the verification record](stage3-acceptance.md), including the separate exact-acknowledgement model-quality limitation. That supplementary case remains for stage-5 qualification; production defaults are unchanged. **Next: stage 4.**

- Prioritize recent steps and the latest human corrections. Record completed work, the interruption point, and the next action.
- Let the model write its own continuation; do not replay the original task as a fresh assignment.
- Route oversized compaction to the largest supported context window (Q4, 160K); trim old tool output if necessary. A later continue request must recover from overflow.
- Preserve recent full turns in opencode and verify the other four agents.
- Preserve the original history for search. Accept on every agent with a deliberately small window and a repository-already-cloned scenario.

## Stage 4: chat and media

Implemented with the user's 2026-11-19 extension: server/browser chat compaction, original tool-history search, text extraction and CPU OCR from the existing Offline folder, DigUp idle measurement, web tools, reversible media deletion and UI cleanup. All 254 automated tests passed. Functional acceptance and remaining model/visual limitations are recorded in [stage4-acceptance.md](stage4-acceptance.md). User screenshots were reviewed; a complete interactive CUP walkthrough remains pending after the Computer Use URL-safety stop. Next development stage: 5.

Search acceptance was corrected after real user sessions exposed unrelated Bing results. Yahoo, candidate screening, bounded search retries and deduplicated source links are verified in [the search-fix record](search-fix-2026-11-19.md); 47 focused regression tests passed.

- Integrate a local SearXNG instance with search and page-reading tools in chat, a UI switch and source links. Offline/uncensored models must not receive network tools; enforce this server-side too.
- Add single and multiple media deletion to the Windows Recycle Bin, including generated images and videos.
- Accept with two online-capable models, an offline-model refusal, and deletion/restoration of media.

## Stage 5: acceptance and release

- Run scenarios for the original twelve requests across all five agents in fresh project folders.
- Include a real prime bridge request, a long command, repeated job polling, actual compaction and overflow recovery.
- Review fresh transcripts and logs. Test the real large consultant through the full chain, plus chat history search after compaction.
- Update architecture, README, retired-mechanism notes and release documentation, then publish the verified milestone.

## Later stages

6. **GTX 960 assistant:** separate compatible llama.cpp build/server; measure the shared 2 GB VRAM budget with browsers and speech recognition; compare small candidates against previously rated steps; provide task assessment and chat titles with fallback when unavailable.
7. **Station supervisor:** agree on a short specification first; describe desired state and checks; run reporting-only for a week before enabling reversible repairs from an allowlist. Never change security settings. Keep the hardware watchdog independent. The current C: attention threshold is 30 GiB, superseding the old 35 GiB plan.
8. **Context storage on D:** investigate persistent model-slot state and searchable full history, with a CUP option and a disk budget.
9. **Bench:** close baseline-v1 (94/155 runs) as a pilot; retain model qualification batteries. Revisit measurements without obsolete escalation comparisons.
10. **Publications:** prepare workstation and implementation notes, then an article. Any public-history privacy rewrite and force-push require separate explicit authorization.
11. **Keys:** workstation SSH public-key registration and agent credentials remain separate user-controlled setup tasks; never publish private keys or tokens.
12. **Machine follow-ups:** review startup load, restore points, approved firewall work, Office activation, disk maintenance, GPU/display placement, headphone switching and voltage observations as separate tasks. Do not run old administrative scripts or change security settings as a side effect of development.

## Working rules

- Develop in `/home/phoenix/fujion`; the Windows clone is `F:\Documents\Programming\FUJION-AI`. Inspect both worktrees before synchronizing.
- Existing synchronization flow: commit in WSL, push to the Windows clone's `wsl` branch, fast-forward Windows `main`, then push `origin main`. Never reset away unfinished work or force-push as part of routine synchronization.
- New commits and repository documentation are in English; the CUP interface stays Russian.
- Local agents may edit the shared Documents/Agents folder. Documents/Agents_Utilities remains hidden from them. These restrictions describe the local workstation agents, not Codex permissions.
- Preserve old work in archives. Never publish private transcripts, runtime databases, credentials or personal project content with a source checkpoint.
