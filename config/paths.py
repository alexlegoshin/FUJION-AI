"""paths.py — folder layout of the station, read from config/paths.env (the only place where Windows folders are named).

  DOCS      the user's Documents; agents read/write, the working folder is any subfolder
  SHARED    shared folder of all agents (AGENTS.md, machine notes) — read/write
  PRIVATE   hidden from agents (admin scripts, snapshots, offline folder, consultant answers)
Helpers: win(p) — /mnt/f/x to the Windows form; lin(p) — the reverse; project_dir(p) — absolute working folder or ValueError; rel(p)."""
import os
import re

_ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "paths.env")
BS = chr(92)        # a backslash


def _load():
    d = {}
    with open(_ENV, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            d[k.strip()] = os.environ.get("FUJION_" + k.strip(), v.strip().strip('"'))
    return d


P = _load()
DOCS, SHARED, PRIVATE = P["DOCS"], P["SHARED"], P["PRIVATE"]
SNAPSHOTS, OFFLINE, MONSTER = P["SNAPSHOTS"], P["OFFLINE"], P["MONSTER"]
PICTURES, VIDEOS, SCRATCH, ICON_AGENT = P["PICTURES"], P["VIDEOS"], P["SCRATCH"], P["ICON_AGENT"]
RW_ROOTS = [DOCS, PICTURES, VIDEOS]          # writable inside the sandbox (plus the agent's own state folders)
HIDDEN = [PRIVATE]                           # replaced by an empty folder inside the sandbox
BAD_CHARS = set("'\"`$;|&<>*?:\n\r\t")       # not allowed in a working-folder path: it travels through shell command lines


def win(p):
    """/mnt/f/Documents/x -> the Windows form of the path (other paths are returned unchanged)"""
    m = re.match("^/mnt/([a-z])(?:/(.*))?$", p or "")
    return m.group(1).upper() + ":" + BS + (m.group(2) or "").replace("/", BS) if m else p


def lin(p):
    """a Windows path (either slash) -> /mnt/<drive>/... (other paths are returned unchanged)"""
    m = re.match("^([A-Za-z]):[/" + BS + BS + "]*(.*)$", p or "")
    return ("/mnt/" + m.group(1).lower() + "/" + m.group(2).replace(BS, "/")).rstrip("/") if m else p


def inside(p, root):
    return p == root or p.startswith(root.rstrip("/") + "/")


def project_dir(p, allow_root=False):
    """working folder of an agent: an absolute WSL path, a Windows path or a path relative to DOCS -> absolute WSL path.
    Must be a subfolder of DOCS and outside PRIVATE; ValueError with a message for the human otherwise."""
    p = (p or "").strip()
    if not p:
        return SCRATCH
    drive = bool(re.match("^[A-Za-z]:", p))
    if BAD_CHARS & set(p[2:] if drive else p):          # the drive colon is fine, any other one is not
        raise ValueError("в пути к папке недопустимые знаки (кавычки, $ ; | & < > * ? :)")
    if drive:
        p = lin(p)
    if not p.startswith("/"):
        p = os.path.join(DOCS, p.replace(BS, "/"))
    p = os.path.normpath(p)
    if not inside(p, DOCS) or (p == DOCS and not allow_root):
        raise ValueError(f"рабочая папка — любая подпапка {win(DOCS)} (получено: {win(p)})")
    if any(inside(p, h) for h in HIDDEN):
        raise ValueError(f"{win(PRIVATE)} агентам недоступна")
    return p


def rel(p):
    """a path inside DOCS as shown to the human, with backslashes: Programming / TutorScope; outside DOCS — the Windows path"""
    return os.path.relpath(p, DOCS).replace("/", BS) if inside(p, DOCS) and p != DOCS else win(p)
