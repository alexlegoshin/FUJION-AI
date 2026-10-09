"""09.10: Pony + LayerDiffuse Attention — что портит альфу в связке ЦУП (через ЦУП: 10 % прозрачных, на диагностике 79 %).
Варианты меняют по одному: сэмплер (euler / euler_ancestral), префиксы score_*, clip skip 2, промпт. Только цифры альфы (картинки не смотрим).
Запуск: LD_SCRIPT=ld_variants.py bash run_ld_diag.sh (ComfyUI старт/стоп, llama-swap стоп/старт)."""
import json, os, shutil, time, urllib.request
import numpy as np
from PIL import Image

C = "http://127.0.0.1:8188"
OUT = os.path.expanduser("~/engines/ComfyUI/output")
DST = os.path.expanduser("~/workspaces/scratch/ld_diag"); os.makedirs(DST, exist_ok=True)
NEG = "lowres, bad anatomy, worst quality, watermark, text, signature"


def get(p):
    return json.load(urllib.request.urlopen(C + p))


def opts(node, inp):
    return get(f"/object_info/{node}")[node]["input"]["required"][inp][0]


def run(wf, tag):
    pid = json.load(urllib.request.urlopen(urllib.request.Request(C + "/prompt", json.dumps({"prompt": wf}).encode(),
                                                                  {"Content-Type": "application/json"})))["prompt_id"]
    t0 = time.time()
    while pid not in (h := get(f"/history/{pid}")):
        time.sleep(3)
    o = h[pid].get("outputs", {}).get("7", {}).get("images", [])
    if not o:
        print(tag, "НЕТ ВЫХОДА", h[pid].get("status"), flush=True); return
    src = os.path.join(OUT, o[0].get("subfolder", ""), o[0]["filename"]); dst = os.path.join(DST, f"var_{tag}.png"); shutil.copy(src, dst)
    a = np.asarray(Image.open(dst).convert("RGBA"))[..., 3].astype(float) / 255
    h5 = np.histogram(a, bins=[0, .05, .5, .95, 1.01])[0] / a.size * 100
    print(f"{tag:42s} {time.time() - t0:4.0f} с | альфа <.05 / .05–.5 / .5–.95 / >.95: {' '.join(f'{x:5.1f}' for x in h5)}", flush=True)


ck = next(c for c in opts("CheckpointLoaderSimple", "ckpt_name") if (os.environ.get("LD_CKPT") or "pony").lower() in c.lower())
cfg = next(c for c in opts("LayeredDiffusionApply", "config") if "SDXL" in c and "Attention" in c)


def wf(prompt, sampler, steps, score, skip, seed=7):
    p = ("score_9, score_8_up, score_7_up, " if score else "") + prompt
    n = ("score_4, score_5, score_6, " if score else "") + NEG
    clip = ["12", 0] if skip else ["1", 1]
    w = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ck}},
         "2": {"class_type": "CLIPTextEncode", "inputs": {"text": p, "clip": clip}},
         "3": {"class_type": "CLIPTextEncode", "inputs": {"text": n, "clip": clip}},
         "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
         "10": {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}},
         "5": {"class_type": "KSampler", "inputs": {"model": ["10", 0], "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": sampler,
                                                    "scheduler": "normal", "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}},
         "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
         "11": {"class_type": "LayeredDiffusionDecodeRGBA", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}},
         "7": {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": "ld_var"}}}
    if skip:
        w["12"] = {"class_type": "CLIPSetLastLayer", "inputs": {"clip": ["1", 1], "stop_at_clip_layer": -2}}
    return w


MUG = "a ceramic coffee mug, isolated object, product shot"
CASES = [("кружка · как ЦУП (euler_a, score, skip2, 25)", (MUG, "euler_ancestral", 25, True, True)),
         ("кружка · euler вместо euler_a", (MUG, "euler", 25, True, True)),
         ("кружка · без score_*", (MUG, "euler_ancestral", 25, False, True)),
         ("кружка · без clip skip", (MUG, "euler_ancestral", 25, True, False)),
         ("кружка · как диагностика (euler, 20, без всего)", (MUG, "euler", 20, False, False))]
if os.environ.get("LD_SET") == "illu":     # 09.10: Illustrious как вид «image» ЦУП: masterpiece, euler_a 25, без score/clip skip
    CASES = [(f"ILLU · {p[:30]}", ("masterpiece, best quality, " + p, "euler_ancestral", 25, False, False)) for p in (
        "a wooden chair", "a red sports car, side view", "a white cat sitting, full body", "a green glass bottle", "a ceramic coffee mug")]
elif os.environ.get("LD_SET") == "illu_iso":   # 09.10: + приписка «isolated object, simple background, no humans»
    CASES = [(f"ISO · {p[:30]}", ("masterpiece, best quality, " + p + ", isolated object, simple background, no humans", "euler_ancestral", 25, False, False))
             for p in ("a wooden chair", "a red sports car, side view", "a ceramic coffee mug")]
elif os.environ.get("LD_SET") == "objects":     # 09.10: разные предметы в настройках ЦУП — насколько надёжна альфа
    CASES = [(f"ЦУП · {p[:34]}", (p, "euler_ancestral", 25, True, True)) for p in (
        "a single red apple with a green leaf, isolated object, simple background, high quality",
        "a white cat sitting, full body",
        "a red sports car, side view",
        "a green glass bottle",
        "a wooden chair")]
for tag, args in CASES:
    run(wf(*args), tag)