#!/bin/bash
# Заплатки ComfyUI под FUJION (TITAN X Pascal, ComfyUI 0.38). Идемпотентно. Вызывается из wsl/install/15_comfyui.sh.
E=~/engines/ComfyUI
# 1) torch 2.14 (_native) отправляет некоторые операции (bmm_outer_product) в ядра triton; triton на Pascal (sm_61) не работает,
#    а без Python.h даже не компилирует драйвер -> падение Qwen3-VL-энкодера. Без triton torch берёт обычные ядра.
~/.local/bin/uv pip uninstall -q --python $E/.venv/bin/python triton 2>/dev/null && echo "  triton удалён" || echo "  triton уже нет"
#    Плюс (главное, 30.09): модуль-нода fujion_pascal отключает triton-подмены torch при старте — uv возвращает triton
#    при любой доустановке, удаление пакета одно не спасает.
ln -sfn ~/fujion/comfy/custom_nodes/fujion_pascal $E/custom_nodes/fujion_pascal && echo "  нода fujion_pascal подключена"
# 1б) ComfyUI-GGUF (6ea2651) не угадывает qwen_image по тензорам, а GGUF Qwen-Image 2.1 от unsloth — БЕЗ метаданных
#     (ни одного KV). Ядро ComfyUI 0.38 Qwen-Image 2.1 знает (model_detection: qwen_image21) — подсказываем ноде архитектуру.
G=$E/custom_nodes/ComfyUI-GGUF/loader.py
if ! grep -q 'FUJION: qwen_image без метаданных' $G; then
  python3 - $G <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
old = "        from .tools.convert import detect_arch\n        try:\n            arch_str = detect_arch(set(val[0] for val in tensors)).arch"
new = ("        from .tools.convert import detect_arch\n"
       "        _names = set(val[0] for val in tensors)\n"
       "        try:\n"
       "            if any(n.endswith('txt_in.text_norm.weight') for n in _names) and any('img_mlp' in n for n in _names):\n"
       "                arch_str = 'qwen_image'   # FUJION: qwen_image без метаданных (unsloth Qwen-Image 2.1 GGUF)\n"
       "            else:\n"
       "                arch_str = detect_arch(_names).arch")
assert old in s, "шаблон не найден — нода обновилась, проверить вручную"
open(p, "w").write(s.replace(old, new))
PY
  echo "  ComfyUI-GGUF: qwen_image без метаданных"
else
  echo "  ComfyUI-GGUF: уже пропатчено"
fi
# 2) ComfyUI-layerdiffuse зовёт JoinImageWithAlpha().join_image_with_alpha — в ComfyUI 0.38 нода переписана (V3 API), метода нет.
#    Старый метод делал alpha' = 1 - alpha, а нода передавала alpha = 1 - mask -> итог: альфа = mask. Считаем сами.
F=$E/custom_nodes/ComfyUI-layerdiffuse/layered_diffusion.py
if grep -q 'return JoinImageWithAlpha().join_image_with_alpha(image, alpha)' $F; then
  python3 - $F <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("""        alpha = 1.0 - mask
        return JoinImageWithAlpha().join_image_with_alpha(image, alpha)""",
"""        # FUJION: ComfyUI 0.38 — у JoinImageWithAlpha больше нет join_image_with_alpha (V3 API). Альфа = mask.
        m = mask.to(image)
        if m.dim() == 2:
            m = m.unsqueeze(0)
        if m.shape[1:] != image.shape[1:3]:
            m = torch.nn.functional.interpolate(m.unsqueeze(1), size=image.shape[1:3], mode="bilinear").squeeze(1)
        return (torch.cat((image[..., :3], m.unsqueeze(-1)), dim=-1),)""")
open(p, "w").write(s)
PY
  grep -q '^import torch' $F || sed -i '1i import torch' $F
  echo "  layerdiffuse: заплатка JoinImageWithAlpha"
else
  echo "  layerdiffuse: уже пропатчено"
fi
# 3) (09.10) LayerDiffuse «SDXL, Attention Injection» подаёт веса старым форматом ("lora", [up, down, …]) — ComfyUI 0.38 его не знает
#    («patch type not recognized lora …attn1.to_q.weight» на каждый слой) и МОЛЧА выбрасывает: кадр с LayerDiffuse совпадал с кадром
#    без неё (0.13 %), альфы не было. Оборачиваем в comfy.weight_adapter.LoRAAdapter((up, down, alpha, mid, dora, reshape)).
if ! grep -q 'FUJION: lora -> LoRAAdapter' $F; then
  python3 - $F <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
old = """            elif len(v) == 2 and v[0] == "diff":
                return ("diff", [v[1][0], {"pad_weight": True}])
            else:
                return v"""
new = """            elif len(v) == 2 and v[0] == "diff":
                return ("diff", [v[1][0], {"pad_weight": True}])
            elif len(v) == 2 and v[0] == "lora":
                import comfy.weight_adapter   # FUJION: lora -> LoRAAdapter (ComfyUI 0.38 не знает старый формат)
                return comfy.weight_adapter.LoRAAdapter(set(), tuple(v[1][:6]))
            else:
                return v"""
assert old in s, "шаблон не найден — нода обновилась, проверить вручную"
open(p, "w").write(s.replace(old, new))
PY
  echo "  layerdiffuse: заплатка lora -> LoRAAdapter"
else
  echo "  layerdiffuse: lora уже пропатчено"
fi
