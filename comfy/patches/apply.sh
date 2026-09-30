#!/bin/bash
# Заплатки ComfyUI под FUJION (TITAN X Pascal, ComfyUI 0.38). Идемпотентно. Вызывается из wsl/install/15_comfyui.sh.
E=~/engines/ComfyUI
# 1) torch 2.14 (_native) отправляет некоторые операции (bmm_outer_product) в ядра triton; triton на Pascal (sm_61) не работает,
#    а без Python.h даже не компилирует драйвер -> падение Qwen3-VL-энкодера. Без triton torch берёт обычные ядра.
~/.local/bin/uv pip uninstall -q --python $E/.venv/bin/python triton 2>/dev/null && echo "  triton удалён" || echo "  triton уже нет"
#    Плюс (главное, 30.09): модуль-нода fujion_pascal отключает triton-подмены torch при старте — uv возвращает triton
#    при любой доустановке, удаление пакета одно не спасает.
ln -sfn ~/fujion/comfy/custom_nodes/fujion_pascal $E/custom_nodes/fujion_pascal && echo "  нода fujion_pascal подключена"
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
