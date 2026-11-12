"""Правила моста к Windows для режима bypass (01.10, решение Алексея: «не проверять за агентами», но удаление — только с
предупреждением, реестр и система — никогда). classify(command) -> (allow | ask | deny, причина).

  deny  — реестр (запись), системные папки (запись), службы, задачи планировщика, загрузка и диски, безопасность
          (файрвол, Защитник, права, политики), пользователи и повышение прав, питание, управление WSL, обфускация
          (base64, iex, mshta…), безвозвратная очистка Корзины. В bypass — отказ сразу; в обычном режиме — красная метка.
  ask   — удаление, перенос и перезапись, установка программ, завершение процессов, git push / reset --hard / clean,
          запись по абсолютному пути вне папки проекта. В bypass — ждёт человека, как раньше.
  allow — остальное. В bypass выполняется без вопроса.

ЭТО НЕ ГРАНИЦА БЕЗОПАСНОСТИ: разбор строки команды обходится (скрипт, который агент написал сам и запустил python-ом,
может всё, что может Алексей). Граница — песочница (система только чтение, Windows только мостом) и человек в обычном режиме."""
import re

I = re.I
SYS_PATH = r"(?:[a-z]:\\windows|\\system32|\\syswow64|[a-z]:\\program files|[a-z]:\\programdata|[a-z]:\\boot|[a-z]:\\recovery|\$env:windir|%windir%|%systemroot%|%programfiles)"
WRITE_VERB = r"(?:\b(?:del|erase|rd|rmdir|copy|xcopy|robocopy|move|ren|rename|mklink|icacls|takeown|attrib|md|mkdir)\b|Set-Content|Add-Content|Out-File|New-Item|Remove-Item|Copy-Item|Move-Item|Rename-Item)"

DENY = [
    (r"\breg(?:\.exe)?\s+(?:add|delete|import|load|unload|restore|copy|save|flags)\b", "запись в реестр"),
    (r"\bregedit\b|\bregini\b|\bregsvr32\b", "реестр / регистрация библиотек"),
    (r"\bHK(?:LM|CU|CR|U|CC):|Registry::|HKEY_(?:LOCAL_MACHINE|CURRENT_USER|CLASSES_ROOT|USERS)", "реестр из PowerShell"),
    (r"(?:Set|New|Remove|Rename)-ItemProperty", "реестр из PowerShell"),
    (rf"{SYS_PATH}.*{WRITE_VERB}|{WRITE_VERB}.*{SYS_PATH}|>\s*\"?{SYS_PATH}", "запись в системные папки"),
    (r"\bsc(?:\.exe)?\s+(?:config|create|delete|stop|start|failure|sdset)\b|\bnet\s+(?:stop|start|user|localgroup|share)\b", "службы / пользователи"),
    (r"(?:Stop|Start|Set|New|Remove|Restart|Suspend)-Service\b", "службы"),
    (r"\bschtasks(?:\.exe)?\s+/(?:create|delete|change|run|end)\b|(?:Register|Unregister|Set|Start)-ScheduledTask", "задачи планировщика"),
    (r"\b(?:bcdedit|bcdboot|diskpart|mountvol|vssadmin|wbadmin|fsutil|manage-bde|pnputil|devcon)\b", "загрузка, диски, драйверы"),
    (r"\bformat\s+[a-z]:|\bchkdsk\b.*\s/[fr]\b|\bcipher\s+/w\b|(?:Initialize|Clear)-Disk|Format-Volume|(?:Set|Remove|New)-Partition", "диски"),
    (r"\bnetsh\b|NetFirewall|\bsimplewall\b|MpPreference|\bMpCmdRun\b|\bicacls\b|\bcacls\b|\btakeown\b|\bsecedit\b|\bgpupdate\b|\bauditpol\b|Set-ExecutionPolicy",
     "безопасность: файрвол, Защитник, права, политики"),
    (r"\brunas\b|-Verb\s+RunAs|Add-LocalGroupMember|(?:New|Set|Remove)-LocalUser|\bnet\s+localgroup\b", "повышение прав / учётные записи"),
    (r"\bshutdown\b|(?:Restart|Stop)-Computer|\blogoff\b|\bpowercfg\b", "питание / перезагрузка"),
    (r"\bsetx\b.*\s/m\b|\[Environment\]::SetEnvironmentVariable\(.*Machine", "системные переменные среды"),
    (r"\s-e(?:nc|ncodedcommand)?\s+[A-Za-z0-9+/=]{16,}|FromBase64String|Invoke-Expression|\biex\b|DownloadString|\bmshta\b|\brundll32\b|\bcertutil\b.*-urlcache|\bbitsadmin\b|\bwmic\b|\bwscript\b|\bcscript\b",
     "скрытый запуск / загрузка и исполнение"),
    (r"\bwsl(?:\.exe)?\s+--?(?:shutdown|unregister|terminate|import|export|set-default|mount|unmount|install|update)\b", "управление WSL (стек FUJION)"),
    (r"Clear-RecycleBin|\brd\s+/s\s+/q\s+[a-z]:\\\$Recycle", "безвозвратная очистка Корзины"),
]
# 07.10 (живой прогон TutorScope): opencode в лайт-контроле сам выполнил `conda tos accept … r, msys2` — принял условия Anaconda
# от имени Алексея. Соглашения, лицензии, EULA принимает только человек. По СЫРОЙ строке: программа часто указана путём (…\conda.exe)
AGREE = (r"\bconda(?:\.exe|\.bat)?\s+tos\s+accept\b|--accept-(?:package|source)-agreements|--accept-?licen[cs]es?\b|--accept-eula|/ACCEPTEULA|-AcceptEula"
         r"|\bsdkmanager\b.*--licenses|\bCONDA_PLUGINS_AUTO_ACCEPT_TOS\b")
ASK = [
    (r"\b(?:del|erase|rd|rmdir)\b|Remove-Item|\bri\b|\brm\b|Clear-Content", "удаление"),
    (r"\brobocopy\b.*\s/(?:mir|purge|mov|move)\b|\bmove\b|Move-Item|\bmv\b", "перенос / зеркалирование"),
    (r"\b(?:copy|xcopy)\b.*\s/y\b|Copy-Item\b.*-Force|Set-Content|Out-File", "перезапись"),
    # 07.10: только команда установки, а не слово «scoop» где угодно (путь C:\Users\…\scoop\shims\python3.exe считался «установкой»
    # и в bypass ждал человека — 13 из 16 таких вопросов 02.10). `scoop list`, `winget show` — просто чтение
    (r"\b(?:winget|choco|scoop)(?:\.exe|\.cmd|\.ps1)?\s+(?:install|uninstall|update|upgrade|remove|import|reset|add|bucket)\b|\bmsiexec\b"
     r"|Install-Package|\bpip3?\s+install\b.*--user", "установка программ"),
    (r"\btaskkill\b|Stop-Process|\bkill\b", "завершение процессов"),
    (r"\bgit\s+(?:push|reset\s+--hard|clean\s+-[a-z]*f|checkout\s+--\s|restore\b|branch\s+-D)", "git: наружу или с потерей правок"),
]


def _outside_writes(command, cwd_win):
    """запись перенаправлением > по абсолютному пути вне папки проекта"""
    for m in re.finditer(r"(?<![>&\d])>(?!>)\s*\"?([^\s\"&|<>]+)", command):
        t = m.group(1)
        if t.lower() in ("nul", "con") or t.startswith("&"):
            continue
        if re.match(r"[a-z]:\\|\\\\", t, I) and not (cwd_win and t.lower().startswith(cwd_win.lower().rstrip("\\") + "\\")):
            return t
    return None


WRITE_TARGET = r"(?:Set-Content|Add-Content|Out-File)\b[^|;\n]*?-(?:Literal)?(?:File)?Path\s+['\"]?([^'\"\s;|]+)"


def _overwrite_in_project(c, cwd_win):
    """09.10 (живой прогон prime): «перезапись» спрашивала человека даже про свой файл в своей папке — 3 клика подряд на один и тот же
    count_lines.py в primetest. Все цели Set-Content/Add-Content/Out-File (-Path/-LiteralPath/-FilePath) внутри папки проекта → не
    спрашивать. Цель вне проекта (агент писал в чужой TutorScope), без -Path или с «..» — спрашивать, как раньше"""
    targets = re.findall(WRITE_TARGET, c, I)
    if not targets or not cwd_win:
        return False
    root = cwd_win.lower().rstrip("\\") + "\\"
    for t in targets:
        if t.startswith(("$", "%")) or ".." in t or (re.match(r"[a-z]:[\\/]|\\\\", t, I) and not t.replace("/", "\\").lower().startswith(root)):
            return False
    return True


def _shared_env_install(c):
    """07.10 (живой прогон TutorScope): установка пакетов в ОБЩЕЕ окружение — conda base / Python без окружения проекта / npm -g.
    Агент сделал `C:\\anaconda3\\python.exe -m pip install fastapi …` в base, лайт-контроль пропустил (правило знало только --user).
    В окружение проекта (…\\envs\\<имя>\\…, venv, conda -n/-p <не base>) — без вопроса. -> причина или None"""
    if re.search(r"\bconda(?:\.exe|\.bat)?\s+(?:install|remove|uninstall|update|upgrade)\b", c, I):
        m = re.search(r"(?:\s-n|--name)[\s=]+\"?([\w.\-]+)|(?:\s-p|--prefix)[\s=]+\S+", c, I)
        if not m or (m.group(1) or "").lower() == "base":
            return "conda: установка в base"
    if re.search(r"\bpip3?(?:\.exe)?\s+install\b|-m\s+pip\s+install\b", c, I):
        # 22.10: окружение проекта теперь в папке проекта — <проект>\.conda\python.exe (не C:\anaconda3\envs)
        if not re.search(r"[\\/]envs[\\/]|[\\/]\.?venv[\\/]|[\\/]\.conda[\\/]|\bconda(?:\.exe|\.bat)?\s+run\s+(?:-n|--name|-p|--prefix)\s+(?!base\b)", c, I):
            return "pip: установка в общий Python (не в окружение проекта)"
    if re.search(r"\bnpm(?:\.cmd)?\s+(?:install|i|uninstall|update)\b.*\s(?:-g|--global)\b", c, I):
        return "npm: глобальная установка"
    return None


CONDA_OWN = re.compile(r"^(?:https?://repo\.anaconda\.com/pkgs/(?:main|msys2|r)/?|defaults|pkgs/main)$", I)
CONDA_VERB = r"\b(?:conda|mamba|micromamba)(?:\.exe|\.bat)?\s+(?:create|install|update|upgrade|search|download|env\s+(?:create|update)|config)\b"


def _foreign_channel(c):
    """12.11 (правки 05.11, п. 8, lab_atom 28.10): `conda create … -c conda-forge` повис на metadata — 93 опроса подряд; мост пропустил.
    Канал, кроме нашего зеркала repo.anaconda.com/pkgs/main, — внешний источник пакетов: решает человек. -> причина или None"""
    if not re.search(CONDA_VERB, c, I):
        return None
    head = re.split(r"\s(?:run|exec)\s", c, maxsplit=1)[0]            # после `conda run … python -c "…"` флаг -c — уже не канал
    chans = [m.group(1).strip("\"'") for m in re.finditer(r"(?:^|\s)(?:-c|--channel)[\s=]+(\S+)", head, I)]
    bad = [x for x in chans if not CONDA_OWN.match(x)]
    if bad:
        return "conda: канал " + ", ".join(bad)
    m = re.search(r"conda-forge|bioconda|anaconda\.org|--add\s+channels|--set\s+channel_priority", head, I)
    if m:
        return f"conda: внешний канал / настройка каналов ({m.group(0)})"
    return None


def _no_paths(c):
    """07.10: «ask»-правила смотрят на команды, а не на пути: имя папки (…\\scoop\\…, …\\rm\\…, …\\move\\…) — не команда.
    Пути (в кавычках и без, с \\ или /) заменяются заглушкой; ключи вида /y /s /mir остаются."""
    c = re.sub(r'"[^"]*[\\/][^"]*"', " PATH ", c)
    c = re.sub(r"'[^']*[\\/][^']*'", " PATH ", c)
    return re.sub(r"(?<!\S)(?!/[A-Za-z?]{1,4}(?:\s|$))\S*[\\/]\S*", " PATH ", c)


def classify(command, kind="win_cmd", cwd_win=None):
    if kind == "job_stop":
        return "allow", "остановка своей задачи"
    c = command or ""
    for rx, why in DENY:                      # запрет — по сырой строке (системные пути важны)
        if re.search(rx, c, I):
            return "deny", why
    if re.search(AGREE, c, I):
        return "ask", "принятие соглашения / лицензии от имени человека"
    why = _foreign_channel(c)
    if why:
        return "ask", f"чужой источник пакетов — {why} (в проекте — только зеркало repo.anaconda.com/pkgs/main)"
    why = _shared_env_install(c)              # по сырой строке: тут путь (…\envs\…) и решает
    if why:
        return "ask", f"установка в общее окружение — {why}"
    words = _no_paths(c)
    for rx, why in ASK:
        if re.search(rx, words, I):
            if why == "перезапись" and _overwrite_in_project(c, cwd_win):
                continue
            return "ask", why
    t = _outside_writes(c, cwd_win)
    if t:
        return "ask", f"запись вне папки проекта: {t}"
    return "allow", "обычная команда"
