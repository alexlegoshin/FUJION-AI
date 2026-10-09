"""B4 (ТЗ §8, §10, §11): страховка Диспетчера.
- Авария сторожа: флаг C:\\ProgramData\\FUJION\\guard_relief.flag свежее N с → модели не грузим, отвечаем «СТОП» (не 503).
- Приоритет Windows: опрос RAM Windows и «чужой» VRAM; Windows тесно → выгрузить модель, отвечать «уступил Windows»
  до восстановления (с гистерезисом). Перед сменой модели — «влезет ли» по таблице VRAM профилей (замер 30.09).
- Очередь: запрос к ДРУГОЙ модели ждёт, пока текущая доделает активные запросы (FIFO), не дёргая llama-swap туда-сюда."""
import asyncio, os, subprocess, time

PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"   # в WSL не в PATH (грабля §17.8)
# 09.10: у службы systemd в PATH нет /usr/lib/wsl/lib — «nvidia-smi» не находился, VRAM всегда None (та же грабля, что у ламп ЦУП)
NVSMI = next((p for p in ("/usr/lib/wsl/lib/nvidia-smi", "/usr/bin/nvidia-smi") if os.path.exists(p)), "nvidia-smi")


class Guard:
    def __init__(self, cfg, profiles):
        self.cfg = cfg or {}
        self.profiles = profiles
        self.mem = {"win_free_gb": None, "vram_used_mib": None, "ts": 0}
        self.fake = None                     # тесты: подмена показаний
        self.yielding = False                # «уступил Windows»
        self.pending_unload = False          # 08.10: уступили посреди ответа — выгрузить, как только запросы закончатся
        self.crit_since = None               # 08.10: с какого момента у Windows критично мало (тогда выгрузка не ждёт конца ответа)
        self.exempt = lambda: False          # 08.10: «система принадлежит монстру» — app ставит: идёт консультация
        self.extreme_since = None            # 08.10: с какого момента Windows задыхается окончательно (тогда и монстра гасим)
        self.unloads = 0                     # 09.10: счётчик выгрузок сторожем — запрос видит, что его модель выгрузили из-под него

        async def _noop(why):
            return None
        self.on_extreme = _noop              # app ставит: прервать консультацию (вернуть в очередь) перед выгрузкой
        self.active = {}                     # модель -> активных запросов
        self.cond = asyncio.Condition()
        self.current = None                  # модель, которой сейчас отданы запросы

    # ---------------- авария сторожа
    def relief(self):
        p = self.cfg.get("relief_flag", "/mnt/c/ProgramData/FUJION/guard_relief.flag")
        try:
            age = time.time() - os.path.getmtime(p)
        except OSError:
            return None
        return age if age <= self.cfg.get("relief_fresh_s", 300) else None

    # ---------------- память
    def read_mem(self):
        if self.fake is not None:
            return dict(self.fake, ts=time.time())
        m = {"ts": time.time(), "win_free_gb": None, "vram_used_mib": None}
        try:
            out = subprocess.run([NVSMI, "--query-gpu=memory.used", "--format=csv,noheader,nounits", "-i", "0"], capture_output=True, text=True, timeout=10).stdout
            m["vram_used_mib"] = int(out.strip().splitlines()[0])
        except Exception:
            pass
        try:
            out = subprocess.run([PS, "-NoProfile", "-Command", "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"], capture_output=True, text=True, timeout=20).stdout
            m["win_free_gb"] = round(int(out.strip()) / 1048576, 2)
        except Exception:
            pass
        return m

    async def poll_forever(self, unload_cb):
        while True:
            self.mem = await asyncio.to_thread(self.read_mem)
            await self.decide(unload_cb)
            await asyncio.sleep(self.cfg.get("poll_s", 10))

    async def decide(self, unload_cb):
        f = self.mem.get("win_free_gb")
        lo, hi = self.cfg.get("win_free_min_gb", 4), self.cfg.get("win_free_resume_gb", 6)
        if f is None:
            return
        # 08.10 (решение Алексея): пока идёт консультация монстра, система — его: не выгружаем и не сбрасываем кэш WSL (сброс выкинул бы
        # его экспертов из памяти). «Уступил» при этом включается — другим агентам и чату отказ; выгрузка, если надо, — после консультации
        exempt = self.exempt()
        if not self.yielding and f < lo:
            # сначала отдать Windows кэш страниц WSL (30.09: 4.7 -> 6.6 ГБ свободно), и только если мало — выгружать модель
            cmd = self.cfg.get("drop_cache_cmd")
            if cmd and self.fake is None and not exempt:
                await asyncio.to_thread(subprocess.run, cmd, shell=True, capture_output=True, timeout=60)
                await asyncio.sleep(self.cfg.get("drop_cache_settle_s", 8))
                self.mem = await asyncio.to_thread(self.read_mem)
                f = self.mem.get("win_free_gb") or 0
                if f >= lo:
                    self.mem["note"] = "кэш WSL сброшен — Windows хватило"
                    return
            self.yielding = self.pending_unload = True
        elif self.yielding and f >= hi:
            self.yielding = self.pending_unload = False
            return
        # выгружаем после текущих ответов, не посреди. 08.10: раньше — только в момент перехода в «уступил»: нехватка пришлась на ответ
        # агента (Алексей открыл тяжёлую программу, пока агент пишет) — модель так и оставалась загруженной, Windows ждала зря
        # 08.10 (живой прогон): критично мало (< win_free_crit_gb дольше win_free_crit_s) — НЕ ждём конца ответа. gen с вытесненными
        # экспертами читал их с диска (процесс в D, 0 токенов за минуты), у Windows было 0.5 ГБ: ответ не кончился бы никогда.
        # Windows главнее (правило Алексея): выгружаем, оборванный запрос агент повторит — и получит «уступил Windows»
        if exempt:
            # …кроме окончательного удушья (Алексей: «гасить, только если система задыхается уже окончательно» — сбой, всё в подкачке
            # на G:): < win_free_extreme_gb подряд win_free_extreme_s — консультация обратно в очередь, монстр выгружается
            self.crit_since = None
            ext, ext_s = self.cfg.get("win_free_extreme_gb", 0.3), self.cfg.get("win_free_extreme_s", 180)
            self.extreme_since = (self.extreme_since or time.time()) if f < ext else None
            if self.extreme_since and time.time() - self.extreme_since >= ext_s:
                self.extreme_since = None
                self.mem["note"] = f"Windows задыхается ({f} ГБ) {ext_s}+ с — монстр выгружен, консультация вернулась в очередь"
                await self.on_extreme(self.mem["note"])
                self.unloads += 1
                await unload_cb()
                cmd = self.cfg.get("drop_cache_cmd")
                if cmd and self.fake is None:
                    await asyncio.to_thread(subprocess.run, cmd, shell=True, capture_output=True, timeout=60)
            return
        crit, crit_s = self.cfg.get("win_free_crit_gb", 1.0), self.cfg.get("win_free_crit_s", 45)
        # 09.10 (живой тест gen): у Windows на грани свободно скачет 0.9 ↔ 1.4 ГБ (она сама ужимает процессы) — один замер ≥ 1 ГБ
        # обнулял отсчёт, выгрузка опоздала на ~40 с. Отсчёт начинается с провала ниже crit и обнуляется, только когда стало ≥ min (2 ГБ)
        if not self.yielding or f >= lo:
            self.crit_since = None
        elif f < crit:
            self.crit_since = self.crit_since or time.time()
        busy = sum(self.active.values()) > 0
        forced = busy and self.crit_since is not None and time.time() - self.crit_since >= crit_s
        if self.yielding and self.pending_unload and (not busy or forced):
            self.pending_unload = False
            if forced:
                self.mem["note"] = f"Windows критично мало ({f} ГБ) {crit_s}+ с — модель выгружена посреди ответа"
            self.unloads += 1
            await unload_cb()
            # кэш файла модели остаётся в памяти WSL — без сброса Windows память не получит (живой прогон: после выгрузки 1.05 ГБ)
            cmd = self.cfg.get("drop_cache_cmd")
            if cmd and self.fake is None:
                await asyncio.to_thread(subprocess.run, cmd, shell=True, capture_output=True, timeout=60)

    def foreign_vram(self, running):
        """чужая VRAM = вся занятая − наша модель (по таблице)."""
        used = self.mem.get("vram_used_mib")
        if used is None:
            return None
        ours = self.cfg.get("vram_mib", {}).get(running, 0) if running else 0
        return max(0, used - ours)

    def refresh_vram(self):
        """09.10: свежий замер VRAM перед отказом «не влезает» — опрос раз в poll_s, а сразу после выгрузки модели в mem ещё старое
        «занято 10.9 ГБ» при «ничего не загружено» (= 10.9 ГБ чужих) — ложный отказ. До 09.10 VRAM не читался вовсе (nvidia-smi без пути)"""
        if self.fake is not None:
            return
        try:
            out = subprocess.run([NVSMI, "--query-gpu=memory.used", "--format=csv,noheader,nounits", "-i", "0"], capture_output=True, text=True, timeout=10).stdout
            self.mem["vram_used_mib"] = int(out.strip().splitlines()[0])
        except Exception:
            pass

    def fits(self, model, running):
        need = self.cfg.get("vram_mib", {}).get(model)
        foreign = self.foreign_vram(running)
        if need is None or foreign is None:
            return True, None                                   # не знаем — не мешаем
        free = self.cfg.get("vram_total_mib", 12288) - foreign
        return free >= need, free

    # ---------------- очередь (§11)
    async def acquire(self, model, timeout):
        async with self.cond:
            ok = await asyncio.wait_for(self.cond.wait_for(lambda: self.current in (None, model) or sum(self.active.values()) == 0), timeout)
            self.current = model
            self.active[model] = self.active.get(model, 0) + 1
            return ok

    async def acquire_any(self, models, timeout):
        """07.10: очередь с «братом»: models — [желанная, равноценная…] (omni-q4x2 и omni-q4 — те же веса). Решение о модели принимается
        при приходе запроса, а пока он ждал, другой запрос мог переключить модель на брата (живой прогон: kimi ждал q4x2, пока opencode
        грузил q4, — и потом гонял её обратно). Берём ту из списка, что сейчас текущая; иначе — первую, когда освободится. -> модель"""
        async with self.cond:
            ok = lambda: self.current in (None, *models) or sum(self.active.values()) == 0
            await asyncio.wait_for(self.cond.wait_for(ok), timeout)
            # брат занят чужими запросами — встаём на него (без перезагрузки); свободен — берём запрошенную (переход одинарная → двойная)
            m = self.current if self.current in models and sum(self.active.values()) > 0 else models[0]
            self.current = m
            self.active[m] = self.active.get(m, 0) + 1
            return m

    async def release(self, model):
        async with self.cond:
            self.active[model] = max(0, self.active.get(model, 0) - 1)
            self.cond.notify_all()
