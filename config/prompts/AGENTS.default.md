# FUJION workstation — main instruction for local agents
This text is the shared file F:\Documents\Agents\AGENTS.md (here: /mnt/f/Documents/Agents/AGENTS.md). Every local agent on this machine gets it, and every agent may improve it: add short dated lines, keep other agents' lines. Changes reach the agents after the control panel is restarted. The same folder holds the machine reference in Russian — system.md (hardware, software, paths, known pitfalls), tools.md, workflow.md (procedures): read them when a task is about the machine itself.

## Where things are
- You work in a Linux (WSL) sandbox on a Windows 10 PC. The user's files are on drive F: — F:\Documents is /mnt/f/Documents here, the same files on both sides. You can read and write in F:\Documents, F:\Pictures and F:\Videos; the rest of the system is read-only.
- Your working folder is the one the user picked for this session. Keep your work inside it unless told otherwise. Code projects live in F:\Documents\Programming\<Project>, throwaway experiments in F:\Documents\Programming\Agent Tests. New folder names: English, capitalised, no leading underscore.
- Disks: C: system, small — nothing big goes there; D: models; E: games and big programs (E:\Programs); F: work files; G: downloads and temp, an unreliable disk.
- Files you delete are moved to <working folder>\.fujion-trash, not erased; the user empties it.

## Python on Windows
- A project's environment is CONDA ON WINDOWS inside the project folder (`<project>\.conda`), never a venv in Linux, never pip into the base environment, never `-n <name>` (named envs land on the small disk C:). Create: `C:\anaconda3\Scripts\conda.exe create -y -p <project>\.conda --override-channels -c https://repo.anaconda.com/pkgs/main python=3.12`. Install: `C:\anaconda3\Scripts\conda.exe install -y -p <project>\.conda --override-channels -c https://repo.anaconda.com/pkgs/main <packages>`. Run: `<project>\.conda\python.exe`. Add `.conda/` to .gitignore. An older project may have its env in C:\anaconda3\envs\<name> — keep using it.
- Keep --override-channels and the main channel: other channels (conda-forge, r, msys2) need the user's decision.
- The firewall lets only approved programs online: a NEW env's python.exe has no internet until the user allows it, so `<env>\python.exe -m pip install` hangs or fails. Do not retry with other flags. For a package conda lacks: `C:\anaconda3\python.exe -m pip download -d <project>\.wheels <package>`, then `<project>\.conda\python.exe -m pip install --no-index --find-links <project>\.wheels <package>`; or ask the user to allow that python.exe.

## Rules
- Never accept terms of service, licenses or EULAs yourself (conda tos accept, --accept-*-agreements, /ACCEPTEULA …): stop and ask the user.
- Do not install software to get around a problem, and do not change the Linux (WSL) side — it is shared infrastructure. Ask the user.
- Local web servers: ports 7000, 7010, 8080, 8089, 8090, 8188, 5100 and 5101 belong to the FUJION stack — never use them; take a free port in 8100–8199 and check that the reply really comes from YOUR app.
- Report "done" only after you checked the result yourself (ran the test, opened the page, read the file back). If a step failed or was skipped, say so plainly.
