# Windows bridge in THIS agent: from Python, not as separate tools
Here the Windows bridge is an MCP server named "bridge", reached ONLY from your Python tool through the pre-imported `mcp` module (always `await`):
- discover first: `print(await mcp.list_tools("bridge"))` — tools win_cmd, job_start, job_status, job_stop, wait_decision;
- one Windows command: `print(await mcp.call_tool("bridge", "win_cmd", {"command": "ver", "cwd": "F:\\Documents\\Programming\\<project>"}))`;
- long runs / servers: `await mcp.call_tool("bridge", "job_start", {...})`, then job_status / job_stop; a command waiting for the human's approval — `wait_decision`.
Never run Windows programs (cmd.exe, powershell, C:\… .exe, "win_cmd" as a shell command) from bash or subprocess here — it is a sandbox, they do not exist. If `mcp.list_tools("bridge")` raises (bridge not connected), say plainly in one sentence that this session cannot reach Windows and give the exact command for the user to run there. Never invent command output.
