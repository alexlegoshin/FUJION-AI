#!/usr/bin/env python3
"""BiRefNet: вырезать фон. birefnet_cut.py <вход> <выход.png> [--check] [--cpu]
(окружение ComfyUI; модель /mnt/models/image/birefnet, локально, без сети). Без ComfyUI — языковые модели не выключаются.
Видеокарта — если свободно ≥ 3.5 ГБ VRAM (иначе процессор: медленнее, но модели в VRAM не трогаем; --cpu — принудительно).
--check — рядом *_на-белом.png (грабля CLAUDE.md: альфу глазами не судить)."""
import subprocess, sys, time
import torch
from PIL import Image
from torchvision import transforms
from transformers import AutoModelForImageSegmentation

src, dst = sys.argv[1], sys.argv[2]


def free_vram_mib():
    try:
        return int(subprocess.run(["/usr/lib/wsl/lib/nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits", "-i", "0"],
                                  capture_output=True, text=True, timeout=10).stdout.strip())
    except Exception:
        return 0


dev = "cuda" if torch.cuda.is_available() and "--cpu" not in sys.argv and free_vram_mib() >= 3500 else "cpu"
if dev == "cpu":
    torch.set_num_threads(6)                          # FX-8320: 6 потоков, не 8 (грабля system.md)
t0 = time.time()
m = AutoModelForImageSegmentation.from_pretrained("/mnt/models/image/birefnet", trust_remote_code=True, local_files_only=True)
m.to(dev).eval().float()   # Pascal: fp32 надёжнее
t_load = time.time() - t0
im = Image.open(src).convert("RGB")
tf = transforms.Compose([transforms.Resize((1024, 1024)), transforms.ToTensor(), transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
t1 = time.time()
with torch.no_grad():
    pred = m(tf(im).unsqueeze(0).to(dev))[-1].sigmoid().cpu()[0].squeeze()
mask = transforms.ToPILImage()(pred).resize(im.size)
out = im.copy(); out.putalpha(mask); out.save(dst)
if "--check" in sys.argv:
    Image.alpha_composite(Image.new("RGBA", out.size, (255, 255, 255, 255)), out).save(dst.replace(".png", "_на-белом.png"))
peak = torch.cuda.max_memory_allocated() / 2**20 if dev == "cuda" else 0
print(f"BiRefNet ({'видеокарта' if dev == 'cuda' else 'процессор'}): загрузка {t_load:.1f} с, обработка {time.time() - t1:.1f} с, "
      f"VRAM пик {peak:.0f} МиБ -> {dst}")
