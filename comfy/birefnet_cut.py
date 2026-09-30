#!/usr/bin/env python3
"""BiRefNet: вырезать фон. birefnet_cut.py <вход.png> <выход.png>  (окружение ComfyUI; модель /mnt/models/image/birefnet, локально, без сети)
Выход — PNG с альфой + рядом *_на-белом.png (грабля CLAUDE.md: альфу глазами не судить)."""
import sys, time, torch
from PIL import Image
from torchvision import transforms
from transformers import AutoModelForImageSegmentation

src, dst = sys.argv[1], sys.argv[2]
t0 = time.time()
m = AutoModelForImageSegmentation.from_pretrained("/mnt/models/image/birefnet", trust_remote_code=True, local_files_only=True)
m.to("cuda").eval().float()   # Pascal: fp32 надёжнее
t_load = time.time() - t0
im = Image.open(src).convert("RGB")
tf = transforms.Compose([transforms.Resize((1024, 1024)), transforms.ToTensor(), transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
t1 = time.time()
with torch.no_grad():
    pred = m(tf(im).unsqueeze(0).to("cuda"))[-1].sigmoid().cpu()[0].squeeze()
mask = transforms.ToPILImage()(pred).resize(im.size)
out = im.copy(); out.putalpha(mask); out.save(dst)
Image.alpha_composite(Image.new("RGBA", out.size, (255, 255, 255, 255)), out).save(dst.replace(".png", "_на-белом.png"))
print(f"BiRefNet: загрузка {t_load:.1f} с, обработка {time.time() - t1:.1f} с, VRAM пик {torch.cuda.max_memory_allocated() / 2**20:.0f} МиБ -> {dst}")
