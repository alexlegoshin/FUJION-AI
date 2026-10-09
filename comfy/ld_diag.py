"""09.10: почему LayerDiffuse не даёт альфу. Для каждого чекпойнта — один seed: без LayerDiffuse, Conv, Attention.
Сохраняется сырой кадр VAE и маска декодера (LayeredDiffusionDecode); вывод — ЦИФРАМИ (картинки не смотрим — запрет Алексея):
совпадает ли кадр с LayerDiffuse с кадром без неё (заплатка вообще применяется?), статистика маски.
Запуск: run_ld_diag.sh (llama-swap стоп, ComfyUI старт/стоп). Файлы: ~/workspaces/scratch/ld_diag/"""
import json, os, shutil, sys, time, urllib.request
import numpy as np
from PIL import Image

C = "http://127.0.0.1:8188"
OUT = os.path.expanduser("~/engines/ComfyUI/output")
DST = os.path.expanduser("~/workspaces/scratch/ld_diag"); os.makedirs(DST, exist_ok=True)
PROMPT = "a single red apple with a green leaf, isolated object, simple background, high quality"
NEG = "lowres, worst quality, blurry"


def get(p):
    return json.load(urllib.request.urlopen(C + p))


def opts(node, inp):
    return get(f"/object_info/{node}")[node]["input"]["required"][inp][0]


def run(wf, tag):
    pid = json.load(urllib.request.urlopen(urllib.request.Request(C + "/prompt", json.dumps({"prompt": wf}).encode(),
                                                                  {"Content-Type": "application/json"})))["prompt_id"]
    t0 = time.time()
    while True:
        h = get(f"/history/{pid}")
        if pid in h:
            break
        time.sleep(3)
    h = h[pid]
    st = h.get("status", {})
    files = {}
    for nid, o in h.get("outputs", {}).items():
        for f in o.get("images", []) or []:
            src = os.path.join(OUT, f.get("subfolder", ""), f["filename"])
            dst = os.path.join(DST, f"{tag}_{nid}.png"); shutil.copy(src, dst); files[nid] = dst
    err = [m[1].get("exception_message", "")[:300] for m in st.get("messages", []) if m[0] == "execution_error"]
    print(f"{tag}: {st.get('status_str')} {time.time() - t0:.0f} с {err or ''}", flush=True)
    return files


def wf_for(ck, cfg):
    wf = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ck}},
          "2": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["1", 1]}},
          "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["1", 1]}},
          "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
          "5": {"class_type": "KSampler", "inputs": {"model": ["10", 0] if cfg else ["1", 0], "seed": 7, "steps": 20, "cfg": 6.0,
                                                     "sampler_name": "euler", "scheduler": "normal", "positive": ["2", 0], "negative": ["3", 0],
                                                     "latent_image": ["4", 0], "denoise": 1.0}},
          "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
          "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "ld_diag_vae"}}}
    if cfg:
        wf["10"] = {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}}
        wf["11"] = {"class_type": "LayeredDiffusionDecode", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}}
        wf["12"] = {"class_type": "MaskToImage", "inputs": {"mask": ["11", 1]}}
        wf["13"] = {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": "ld_diag_mask"}}
    return wf


def arr(p, mode):
    return np.asarray(Image.open(p).convert(mode)).astype(float) / 255


cks = opts("CheckpointLoaderSimple", "ckpt_name")
cfgs = opts("LayeredDiffusionApply", "config")
print("чекпойнты:", cks, "\nконфиги LayerDiffuse:", cfgs, flush=True)
which = sys.argv[1:] or ["Illustrious", "pony"]
for name in which:
    ck = next((c for c in cks if name.lower() in c.lower()), None)
    if not ck:
        print("нет чекпойнта", name); continue
    base = run(wf_for(ck, None), f"{name}_base")["7"]
    for kind in (os.environ.get("LD_KINDS") or "Conv,Attention").split(","):
        cfg = next((c for c in cfgs if "SDXL" in c and kind in c), None)
        f = run(wf_for(ck, cfg), f"{name}_{kind}")
        d = np.abs(arr(f["7"], "RGB") - arr(base, "RGB"))
        m = arr(f["13"], "L")
        h = np.histogram(m, bins=[0, .05, .5, .95, 1.01])[0] / m.size * 100
        print(f"  {name} {kind}: кадр VAE отличается от «без LayerDiffuse» на {d.mean() * 100:.2f} % (макс {d.max():.2f}); "
              f"маска min {m.min():.3f} mean {m.mean():.3f} | доли % <.05 / .05–.5 / .5–.95 / >.95: {' '.join(f'{x:.1f}' for x in h)}", flush=True)
