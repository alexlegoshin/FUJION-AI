# Stage 4: chat, local documents and media

Implemented on DESKTOP-FUJION, 2026-11-19. The user's extension to stage 4 includes chat compaction, a DigUp idle measurement, text extraction/OCR, CUP integration and removal of unnecessary UI explanations/comments. This is functional verification; a complete interactive walkthrough remains pending because the Windows Computer Use tool stopped when it could not verify the browser URL. User-supplied screenshots of chat with/without the status panel and the agents page were reviewed instead.

## Chat continuity

The previous chat implementation already compacted at approximately 60% of the context window and retained the visible conversation in SQLite. Its summarizer could discard the beginning of oversized input. It also kept only shortened tool-result previews in the browser history.

The new implementation:

- Archives original human/model messages and full tool results in private `cup.db` before shortening model input. Search and paged reads are scoped to the conversation, retain stable message numbers, and remain available after compaction. Explicit chat deletion also removes CUP's corresponding evidence rows.
- Uses single-slot Q4/160K for ordinary chat summaries. Offline conversations use their own offline model and route, so their content is not sent to an online-capable summarizer.
- Preserves at least three recent complete turns, quotes the latest three human corrections and asks for completed work, interruption point and a model-written next action. Old acknowledged answer formats are identified as completed turns rather than permanent rules.
- Bounds summary input and retries a genuine context error at most once with smaller input. A missing, truncated or failed summary never replaces the conversation. Concurrent changes cause a conflict instead of overwriting newer messages.
- Checks the context on the server as well as in the browser. During tool loops it may shorten archived tool output while preserving the current human request and tool-call/result pairing. An input that cannot fit safely produces an explicit error rather than silent loss.
- Returns server-generated compaction state to the browser, preserves full visible history and keeps an in-flight reply attached to its original conversation when the user changes chats.

Live Q4 acceptance preserved the complete original conversation, resumed a deferred file read after compaction and obtained an unknown verifier created afterwards. It also recovered the old scanned-PDF number through `search_history`. The model skipped an explicitly requested redundant `read_history` in that combined attempt, so the strict combined-tool scenario was retained as a failed instruction-following case. A separate real follow-up invoked `read_history` and returned the correct old number. No claim is made that compaction fixes model instruction-following limitations documented in stage 3.

## Offline documents

The existing source folder remains `F:\Documents\Agents_Utilities\Offline`, mounted read-only at `/mnt/offline`. No user documents were relocated. Tools accept relative paths within this folder and reject escaping paths and symlinks. Their interface exposes no writes, commands or network access.

OmniCoder receives **text**, not images:

- TXT/Markdown/CSV/JSON and other listed text formats: bounded line reads.
- DOCX: document paragraphs, tables' paragraph text, headers/footers and notes via bounded ZIP/XML extraction. Embedded images are reported and can be OCR'd individually with `images=true, page=N`.
- PDF: one page at a time using the existing Poppler `pdftotext`; pages with no text layer are rendered locally and processed by Tesseract.
- PNG/JPEG/WebP and other supported raster formats: local Tesseract CPU OCR, Russian and English. OCR results are labelled as potentially inaccurate. This does not interpret a photograph, chart or diagram semantically.

Files are limited to 24 MB; output and execution time are bounded. Temporary copies are created on `D:\FUJION\DocumentTemp` and cleaned after each read. Existing Scoop Poppler and Tesseract installations are reused; no document libraries or OCR models were installed into the CUP environment. Bulk search scans bounded text/DOCX/PDF text layers; it does not launch OCR across the folder. Other binary formats, encrypted PDFs and unsupported embedded-image formats produce an explicit error.

Real reads through the chat model returned the verifiers in all five fixtures: TXT, DOCX, text-layer PDF, scanned PDF and PNG. OCR confused some similar Latin/Cyrillic characters but recovered the numeric verifiers. Only dedicated synthetic files were read for acceptance.

## Web tools

SearXNG is installed separately on the user's chosen D: drive, including its environment and package cache: `D:\FUJION\SearXNG` and `D:\FUJION\uv-cache`. Its local settings/secret stay outside Git. Installation follows the [official Python installation documentation](https://docs.searxng.org/admin/installation-searxng.html). The verified source version is `2026.11.19+368baa3`.

`cup/start.sh` starts the search process alongside CUP; it listens only on `127.0.0.1:8137`. The chat Internet checkbox is opt-in. The backend issues and executes `web_search`/`read_page` only when enabled for an online-capable model. Offline-model requests cannot receive network tools even when submitted directly to the Dispatcher. The same boundary rejects execution/write tools. CUP also refuses calls to tools omitted from the enabled set, even if the model invents them.

Source URLs are returned to the browser and rendered as escaped clickable links. Page text is untrusted reference material; scripts/styles are excluded, response size and redirect count are bounded. Each public-page address is checked, pinned to its validated public IP, and uses the original host for TLS SNI. Private/loopback/link-local addresses, credentials and nonstandard ports are refused, including redirect targets.

The current environment gives CAPTCHA/429 for DuckDuckGo/Brave and poor availability for several other engines. No CAPTCHA was bypassed. The working built-in Bing engine is explicitly enabled; the two failing engines are installed but disabled. Result relevance varies, and models sometimes reformulate several times. Both Q4 and Q6 executed real search and read-page calls, read official Python/SearXNG documentation and supplied the source URLs. This is not a guarantee of search ranking quality or model factual accuracy. Empty/error responses remain visible as such.

## Media and CUP

The gallery supports individual removal, selection of multiple images/videos and restoration. Originals go into the actual Windows Recycle Bin using its native API; there is no permanent-delete fallback. Content-identical ComfyUI output copies are moved to a reversible archive on `D:\FUJION\MediaTrash`, with a per-item manifest. Different content with the same filename is untouched. Restore refuses overwrites and restores the WSL copies too. If Windows already restored the original manually, CUP can finish restoring matching archived copies.

Actual batch removal and restoration passed for a small synthetic PNG and MP4, including their ComfyUI copies. Generation models were not started for this test. Failure before recycling rolls back moved copies when the original still exists; manifests and diagnostics are retained on other errors.

CUP includes the Internet switch, offline-model disabled state, source links, concise document/OCR tooltips, compaction events, visible model errors, gallery selection, deletion and restore actions. Long repeated explanations, obsolete ladder text, implementation details and historical comment diaries were removed. The redundant launch-profile selector had only one option; it was removed while preserving the working agent-form choice. Missing measurements display a dash. The Offline counter now includes subfolders and marks bounded/incomplete counts instead of falsely reporting zero.

JavaScript parsing and backend/isolated UI-state checks are recorded below. The browser reached the CUP page, but interactive visual verification was stopped by Computer Use's URL-safety check. No browser-automation fallback was used. User screenshots support review of the rendered layout; they do not prove the complete button workflow. Console commands mirror web enablement, compaction events and media delete/trash/restore operations.

## DigUp idle observation

Before starting inference, search or OCR: seven samples spanning approximately 30 seconds showed no measurable increase in CPU time for either the DigUp tray process or its search-service child. Combined working set was approximately 42.5 MiB. `nvidia-smi` did not list either PID; four Windows GPU-engine/process-memory samples showed no instances for them. Thus no CPU/GPU activity was measured in that idle interval; this does not describe indexing or active-search load. DigUp settings/processes were not changed.

## Verification record

Passed: 204 Dispatcher tests, 37 CUP tests (including document, archive, console, cleanup and activity cases), 8 profile tests and 5 Node UI-state/rendering tests: **254 automated tests**. JavaScript parsing, Python syntax, shell syntax and Git whitespace checks also passed. The Dispatcher suite includes the installed llama-swap TTL test with a toy HTTP process and no model weights. UI tests execute the actual rendering/payload functions in an isolated DOM substitute; they do not replace interactive visual acceptance.

Raw transcripts, databases and synthetic acceptance logs stay private locally. The installed watchdog and its user-adjusted settings are unchanged. Wider stage-5 release/consultant qualification is still separate.
