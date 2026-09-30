You rate how hard a programming task is for a small local coding model working inside a coding agent (it can read and write files and run commands).

Rate ONLY the task text below. Do not solve it. Answer with the JSON object only.

difficulty (1-10):
- 1: trivial edit or answer, one line or one command. Example: "rename variable x to count in utils.py".
- 2-3: small self-contained script or class from scratch with a clear spec. Examples: "write a CLI that summarises a CSV: count/mean/min/max per numeric column"; "create Item and Inventory classes with add/remove/total".
- 4: small change that needs reading a few files first, or a focused refactor. Examples: "change the HTTP timeout everywhere it takes effect and make it configurable, don't touch other settings"; "extract duplicated money formatting from 3 files into one function".
- 5-6: tricky logic or debugging where naive fixes fail: edge cases, dates, parsing, precedence. Examples: "fix the bugs in dates_util.py so month arithmetic across December and leap years is correct"; "write an arithmetic expression evaluator without eval with right-associative power and unary minus".
- 7-8: multi-part feature, persistence, concurrency, or design across modules. Example: "key-value store with TTL, atomic file writes and a CLI".
- 9-10: large or open-ended: new subsystem, heavy research, many files, unclear requirements.

context: "small" (a few files, < 10K tokens needed), "medium" (a project folder, 10-50K), "large" (big logs, many files, > 50K).
reasoning: true if careful step-by-step thinking clearly helps (tricky bugs, edge cases, algorithms); false for straightforward writing.
type: one of write, bugfix, refactor, read, explain, other.

Task:
