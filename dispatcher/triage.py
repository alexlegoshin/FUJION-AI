"""B3 (ТЗ §5): оценка задачи КАК СОВЕТ, не как решение (AUC априорной оценки ~0.55–0.59 — почти монетка).
- Только на новом ходе, не служебном. Делает текущая загруженная модель; ничего не перезагружаем ради оценки.
- Только если у загруженного профиля ≥ 2 слотов (оценка во втором слоте, id_slot=1) — иначе вытеснит кэш промпта агента.
- Вслепую: промпт skills/triage.md без слова о маршруте и других моделях. Строгий JSON (json_schema), temp 0, ≤ 80 токенов.
- В фоне: запрос агента не ждёт. Результат — в таблицу advice журнала; маршрут пока не трогает (калибровка по журналу)."""
import json, os, time

SCHEMA = {"type": "object", "properties": {
    "difficulty": {"type": "integer", "minimum": 1, "maximum": 10},
    "context": {"type": "string", "enum": ["small", "medium", "large"]},
    "reasoning": {"type": "boolean"},
    "type": {"type": "string", "enum": ["write", "bugfix", "refactor", "read", "explain", "other"]}},
    "required": ["difficulty", "context", "reasoning", "type"]}


class Triage:
    def __init__(self, cfg, profiles, base_dir):
        self.cfg = cfg or {}
        self.profiles = profiles
        p = self.cfg.get("prompt", "skills/triage.md")
        self.prompt = open(p if os.path.isabs(p) else os.path.join(base_dir, p), encoding="utf-8").read()

    def should(self, rec, running, target=None):
        if not self.cfg.get("enabled", True) or not rec.get("turn_new") or rec.get("service") or rec.get("client") == "offline":
            return None
        if target and running != target:        # запрос уходит в ДРУГУЮ модель — оценка на старой вызвала бы перезагрузки туда-сюда
            return None
        if not running or self.profiles.get(running, {}).get("slots", 1) < 2 or self.profiles.get(running, {}).get("uncensored"):
            return None
        return running

    async def rate(self, client, up, model, user_text, est_tokens):
        text = user_text[: self.cfg.get("max_chars", 12000)]
        body = {"model": model, "messages": [{"role": "user", "content": self.prompt + text + f"\n\n(request size: ~{est_tokens} tokens)"}],
                "max_tokens": 80, "temperature": 0, "id_slot": 1, "cache_prompt": False,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "json_schema": {"name": "triage", "schema": SCHEMA}}}
        t0 = time.monotonic()
        try:
            r = await client.post(up + "/v1/chat/completions", json=body, timeout=self.cfg.get("timeout_s", 20))
            j = json.loads(r.json()["choices"][0]["message"]["content"])
            ok = isinstance(j.get("difficulty"), int) and 1 <= j["difficulty"] <= 10
            return (j if ok else None), round((time.monotonic() - t0) * 1000), None if ok else "мусор"
        except Exception as e:
            return None, round((time.monotonic() - t0) * 1000), str(e)[:200]
