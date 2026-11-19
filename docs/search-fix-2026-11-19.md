# Search correction — 2026-11-19

## Defect and correction to acceptance

Two real CUP conversations exposed unrelated results for multiword queries. One turn made 22 search calls while receiving irrelevant sites and ended with an overconfident answer from memory. The same defect affected a GitHub lookup. Original conversations were inspected and left intact; their contents remain private.

Direct requests to Bing reproduced the bad results without CUP, a model or SearXNG: the page title/search box contained the complete query, but its organic links were unrelated or matched only the first word. This locates the observed defect upstream of CUP's parsing. The exact upstream cause is not established. The previous stage-4 acceptance checked tool execution and a subsequent page read, and failed to reject this search-quality problem; those checks were insufficient.

## Implementation

- SearXNG now explicitly uses Yahoo. Production settings on D: were backed up before changing them, and the startup template matches the new engine. Google/other engines were probed separately; failures are not presented as working fallbacks. No new dependencies or security changes were needed.
- Candidate results must match meaningful query terms, with simple Russian inflection normalization and English plural handling. Obvious unrelated and first-word-only matches are discarded. This lexical screen can reject useful cross-language results and is not semantic validation or a truth guarantee.
- The tool reports `candidates` or `no_relevant_results`, rather than treating any nonempty upstream response as success. The model is instructed to read a relevant page before claiming external verification, and to distinguish knowledge from memory from a successful check.
- Each turn allows at most eight actual searches. Two consecutive failed/empty lookups stop further search. An identical query reuses its per-turn result and stops repetition. The server removes the search definition and refuses subsequent invented search calls, while retaining page/history reads. These controls also apply to tool batches.
- The source footer deduplicates URLs, prioritizes actually read pages and caps the displayed list at twelve. This does not rewrite historical answers or certify every displayed search candidate.
- CUP shutdown has a bounded graceful timeout so an open event stream does not indefinitely retain the old process during a restart.

## Verification

Passed 41 isolated CUP tests and 6 Node UI tests (47), including the exact unrelated/first-word regression shapes, useful Russian/English candidates, offline restrictions, duplicate-query caching, stopping after two misses and source-footer deduplication. Python/JavaScript/shell syntax and Git whitespace checks passed.

Five real multiword probes passed through the updated production tool: three Russian semiconductor queries, a public GitHub repository query and Python asyncio documentation. Yahoo returned results on the requested topics. In a new real Q4 chat, the model made one search, read the matching article through `read_page` and answered with the relevant source. The synthetic chat was hidden after checking; raw evidence and private backups remain on D:.

This fixes the observed search integration failure. It does not guarantee model instruction following, source correctness, future search-engine availability or all possible query languages.
