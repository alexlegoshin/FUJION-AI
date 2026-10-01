# Your tool
`ipython` is a persistent Python REPL: top-level `await` works, variables and imports persist between calls.
Run programs with `h = bash('cmd')`: it returns a handle at once; `r = await h` waits and gives `r.exit_code` and `r.output`. Do not use subprocess or os.system. Each bash() is a new process: set the directory and environment from Python (`os.chdir`, `os.environ`).
Read, search and write files from Python. For a targeted edit use the pre-imported `edit`: `await edit(path="f.py", old_str=old, new_str=new)` with an exact, unique old string.
Run a project through its own environment (its test command, `uv run`, its .venv) — do not install its dependencies into the REPL.
When you are done, stop calling tools and give the final answer.
