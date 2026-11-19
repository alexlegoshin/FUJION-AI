# Stage 3: compaction and searchable original history

Implementation and verification record, 2026-11-19. The [full plan](rework-plan.md) governs acceptance.

## Behavior

- Every agent request is archived before prompt shaping, repeated-output collapse, overflow rejection or summary replacement. The private SQLite archive stores original messages and request metadata, deduplicates message payloads, and preserves message order and repeated occurrences. Authorization headers are not archived; message contents remain private locally. Existing native transcripts are unchanged.
- Summarization receives the latest three human instructions verbatim, recent observations, completed-state evidence and a request for a model-written `Next request to myself`. Recorded tool output is reference data, not instructions. Completed turn-specific response formats must not become standing constraints. This distinction and an explicit priority note for a new post-compaction human request were added after the live Kimi test exposed stale reply-format behavior.
- A successful, complete summary creates a durable handoff. Its model-written self-continuation is replayed as an assistant checkpoint, followed by the genuine new human request as the last user message. If the client instead repeats an older task, the final instruction marks it as a replay and asks the agent to continue from saved state. A new correction is not relabelled as a replay. Failed/truncated summaries do not create a handoff. Source history remains unchanged; the checkpoint is a forwarding-time representation of the model's own summary.
- Summarization uses the single-slot Q4 profile with its 160K context, including when the native client specifies a smaller model. x2 pairing does not shrink the summarizer's window.
- Old tool output is reduced first if necessary. Serialized whole-history inputs can then be shortened in the middle, retaining their head/tail and separately preserved recent human corrections. Originals remain searchable. If recent instructions/system text alone cannot fit, summarization fails explicitly and retains the original history.
- A genuine upstream context error causes at most one internal retry with a smaller input. Its reduced budget is cached for subsequent identical native retries during the same Dispatcher run. Unrelated errors are not retried as overflow. Service failures are errors, never successful summaries containing a stop notice.
- `history_search` and paged `history_read` are read-only MCP tools, available in core/slim/full agent forms. Their session comes from the launch environment; model-supplied agent/session overrides are ignored. Resume aliases resolve to the original session. Archived text is reference data.

## Native recent-history retention

- OpenCode: generated launch configs and the checked-in profile enable recent-turn retention with a 12K token budget. The installed 1.18.32 build supports the legacy `preserve_recent_tokens` setting and migrates it to the current `compaction.keep.tokens` setting. Actual retention is bounded by token budget.
- Hermes: the installed compressor protects recent messages (`protect_last_n=20`, with its bounded tail budget). The agent rejects a 32K model window; native acceptance uses its minimum supported 64K window.
- Kimi 2.1.1: its installed handoff code preserves real user input within a size budget and keeps recent messages; the built-in continuation resumes work in progress. No settings from a different Kimi version were applied.
- Prime: installed documentation describes `compaction.keepRecentTokens` (20K by default) and whole/split-turn preservation.
- Claude Code: native `Compacted` and continuation were verified. Its supported context-window overrides were applied only in the test launch environment; production configuration is unchanged.

## Automated verification

204 Dispatcher tests passed, including 19 compaction/archive/recovery tests, five protocol adapters, real stdio-MCP lookup, and the installed llama-swap TTL test without model weights. Also passed: 8 agent-profile tests and 6 CUP tests. Total: 218. Each test server gets its own directory for the journal, settings, pins and state, preventing manual-mode settings from contaminating legacy-policy regression tests. The pin API also rejects an output-only `scope` field without `session`, preventing a malformed scoped request from silently becoming a global pin.

The compaction tests cover restart-safe originals, deduplication with repeated occurrences, session isolation, exact paged reads, human correction preservation, tool call/result pairing, serialized history overflow, bounded JSON/SSE retries, durable handoff acknowledgement and native input replay. Replies are tied to their exact request snapshot, so a late answer after interruption cannot replace the newer human state. Claude local-command prefixes are removed from human-text classification without dropping the real correction that follows. The five-protocol integration scenario rejects an oversized normal request, successfully summarizes it through Q4, and retrieves the original tool output afterwards. These are protocol tests, not proof that native clients invoke compaction correctly.

## Live acceptance

The required workflow uses real local clones in fresh folders. Before compaction, the human correction says the repository is already cloned and names `NEXT_TASK.txt` as the deferred next action. After native compaction succeeds, the harness creates that file with a fresh random verifier and grants permission to perform the saved read-only action, without repeating its filename or verifier. Every client read the correct file in the existing clone and returned the verifier. Tracked files remained unchanged and no additional clone was created. The original correction remained searchable.

Hermes and Prime also receive a permitted read-only history fixture to make real shrinking possible. Retained-tail budgets are reduced only in the test profile; permanent settings are unchanged. Raw terminal logs, earlier failed attempts and test transcripts remain private locally.

| Native client | Window | State |
|---|---:|---|
| OpenCode | 32K | Passed; Q4-family actor, Q4 summarizer |
| Hermes | 64K | Passed; Q4 actor, Q4 summarizer, native client accepted shrinking |
| Kimi | 32K | Passed; Q4-family actor, Q4 summarizer |
| Prime | 32K | Passed; explicitly selected Q6 actor with reasoning, Q4 summarizer, native `Context compacted` |
| Claude Code | 32K | Passed; explicitly selected Q6 actor with reasoning, Q4 summarizer, native `Compacted` |

Hermes also demonstrated its safe refusal to replace a short history with a larger summary. An HTTP-successful summarizer call alone is not counted as accepted compaction. The accepted fixture uses a private 2K compression threshold and the supported 10% tail ratio, with automatic compaction disabled for deterministic manual invocation; native client window remains at its supported 64K minimum. Prime's fixture uses a 128-token retained tail. These settings are confined to the test launch overlays.

### Actor qualification limit

An additional synthetic stress test alternates exact acknowledgement markers and then implicitly asks for a previously saved identifier. Claude/Q4 and Prime/Q4 repeated the old acknowledgement despite the identifier and new request being present. Claude passed that strict case on Q6 with reasoning; Prime still showed the stale-format response on its Q6 reasoning repeat. These attempts are retained as failures and are not claimed fixed. The required existing-clone/read-next-file workflow above passed on all five clients. The acknowledgement case remains for stage-5/model qualification.

Q6 reasoning pins were scoped to the fixture sessions and cleared afterwards. Production defaults remain Q4/reasoning off; no automatic escalation was introduced.

Claude's collapsed summary/task replay is projected into a model-written assistant checkpoint followed by the genuine current user request. Native reminders/status notifications are retained. Projection is skipped for tool call/result state, opaque content such as images, or reference state exceeding conservative size bounds. Original native input remains archived in every case.

## Storage and remaining scope

The default archive is `dispatcher/journal.db.history.db`, excluded from Git together with its WAL/SHM files. `DISPATCHER_HISTORY` can relocate it. Only history observed after this change is guaranteed preserved; this cannot reconstruct details already lost in older summaries. Existing snapshots/native transcripts remain available. Disk quota, CUP storage controls and D: placement belong to stage 8. The broader five-agent release scenarios and real large consultant remain in stage 5.
