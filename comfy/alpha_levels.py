"""09.10: чистка дымки в альфе LayerDiffuse (Pony/Illustrious дают полупрозрачную пелену 0.1–0.4 вокруг предмета; сам предмет вырезан
чисто). Уровни: a' = clip((a - lo) / (hi - lo)). Пороги 0.25–0.6 выбраны глазами на тестовых картинках: 0.45–0.85 проедал дыры в бледной коже лица; фон кружек всё равно
пятнами (там модель нарисовала фон). alpha_levels.py <вход.png> <выход.png> [lo=0.25] [hi=0.6]"""
import sys
import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
lo = float(sys.argv[3]) if len(sys.argv) > 3 else 0.25
hi = float(sys.argv[4]) if len(sys.argv) > 4 else 0.6
im = Image.open(src).convert("RGBA")
a = np.asarray(im.getchannel("A")).astype(np.float32) / 255
im.putalpha(Image.fromarray((np.clip((a - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)))
im.save(dst)
