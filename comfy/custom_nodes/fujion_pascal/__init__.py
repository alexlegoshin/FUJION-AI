"""FUJION: совместимость ComfyUI с TITAN X Pascal (sm_61).
torch 2.14 (torch/_native) подменяет некоторые операции (bmm_outer_product и др.) ядрами triton; triton на Pascal не работает
(и падает ещё на компиляции драйвера) -> ломается энкодер Qwen3-VL у Qwen-Image. Отключаем все triton-подмены при старте.
Надёжнее, чем удалять пакет triton: uv/pip возвращает его как зависимость torch при любой доустановке (30.09)."""
try:
    from torch._native import registry as _reg
    _reg.deregister_op_overrides(disable_dsl_names=["triton"])
    print("[FUJION] torch._native: triton-подмены отключены (Pascal sm_61)")
except Exception as e:   # старый torch без _native — ничего делать не нужно
    print(f"[FUJION] torch._native недоступен ({e}) — пропуск")

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
