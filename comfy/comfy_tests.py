#!/usr/bin/env python3
"""N5: тесты ComfyUI через API (ComfyUI уже запущен на 127.0.0.1:8188). Каждый тест: время, пик VRAM, файл результата.
comfy_tests.py [sdxl layer qwen wan]   Результаты: F:\\Pictures\\FUJION-tests, F:\\Videos\\FUJION-tests; журнал bench/results/n5_*.jsonl"""
import json, os, shutil, subprocess, sys, threading, time, urllib.request

C = "http://127.0.0.1:8188"; OUTDIR = os.path.expanduser("~/engines/ComfyUI/output")
PIC, VID = "/mnt/f/Pictures/FUJION-tests", "/mnt/f/Videos/FUJION-tests"
LOG = f"/home/phoenix/fujion/bench/results/n5_{time.strftime('%m%d_%H%M')}.jsonl"
for d in (PIC, VID):
    os.makedirs(d, exist_ok=True)


def get(p):
    return json.load(urllib.request.urlopen(C + p, timeout=60))


INFO = get("/object_info")


def has(node):
    return node in INFO


def opts(node, inp):
    """допустимые значения входа-списка у ноды (имена моделей и т.п.)"""
    spec = INFO[node]["input"].get("required", {}).get(inp) or INFO[node]["input"].get("optional", {}).get(inp)
    return spec[0] if spec and isinstance(spec[0], list) else []


def vram():
    return int(subprocess.run("/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i 0", shell=True, capture_output=True, text=True).stdout.strip() or 0)


def free():
    """выгрузить модели ComfyUI из VRAM и RAM (01.10: SDXL + umt5 + VACE разом в RAM -> WSL упёрлась в 23.5 ГБ, подкачка на HDD, зависла)"""
    try:
        urllib.request.urlopen(urllib.request.Request(C + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                                      {"Content-Type": "application/json"}), timeout=60).read()
        time.sleep(3)
    except Exception as e:
        print("free:", e, flush=True)


def run(name, wf, dest, timeout=3600):
    free()
    peak = [0]; stop = threading.Event()
    def mon():
        while not stop.is_set():
            peak[0] = max(peak[0], vram()); time.sleep(2)
    threading.Thread(target=mon, daemon=True).start()
    t0 = time.time()
    req = urllib.request.Request(C + "/prompt", json.dumps({"prompt": wf}).encode(), {"Content-Type": "application/json"})
    try:
        pid = json.load(urllib.request.urlopen(req))["prompt_id"]
    except urllib.error.HTTPError as e:
        err = e.read().decode()[:600]; stop.set()
        rec = dict(test=name, ok=False, error=err); print(f"{name}: ОШИБКА ВОРКФЛОУ {err}", flush=True)
        open(LOG, "a").write(json.dumps(rec, ensure_ascii=False) + "\n"); return rec
    while time.time() - t0 < timeout:
        h = get(f"/history/{pid}")
        if pid in h:
            break
        time.sleep(3)
    stop.set(); sec = round(time.time() - t0, 1)
    h = h.get(pid, {}); st = h.get("status", {})
    files = []
    for node_out in h.get("outputs", {}).values():
        for kind in ("images", "gifs", "videos", "animated"):
            for f in node_out.get(kind, []) or []:
                if isinstance(f, dict) and f.get("filename"):
                    src = os.path.join(OUTDIR, f.get("subfolder", ""), f["filename"])
                    if os.path.exists(src):
                        shutil.copy(src, dest); files.append(os.path.join(dest, f["filename"]))
    ok = st.get("status_str") == "success" and bool(files)
    msgs = [m for m in st.get("messages", []) if m[0] == "execution_error"]
    rec = dict(test=name, ok=ok, sec=sec, vram_peak_mib=peak[0], files=files, error=(msgs[0][1].get("exception_message", "")[:400] if msgs else None))
    if "layerdiffuse" in name and files:          # файл есть — ещё не значит, что есть прозрачность (30.09 так и было)
        try:
            from PIL import Image
            a = Image.open(files[0]).convert("RGBA").getchannel("A")
            tr = sum(1 for v in a.getdata() if v < 10) / (a.size[0] * a.size[1]) * 100
            rec["transparent_pct"] = round(tr, 1)
            rec["ok"] = ok and tr > 5
            if tr <= 5:
                rec["error"] = f"прозрачности нет ({tr:.1f} % прозрачных пикселей)"
        except Exception as e:
            rec["error"] = f"проверка альфы не удалась: {e}"
    open(LOG, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{name}: {'ОК' if ok else 'НЕТ'} {sec} с, пик VRAM {peak[0]} МиБ, {files or rec['error']}", flush=True)
    return rec


def base_sdxl(ckpt, prompt, neg, w, h, steps, seed, prefix, extra_model=None):
    wf = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
          "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
          "3": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["1", 1]}},
          "4": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
          "5": {"class_type": "KSampler", "inputs": {"model": extra_model or ["1", 0], "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": "euler_ancestral",
                                                     "scheduler": "normal", "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}},
          "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
          "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": prefix}}}
    return wf


tests = sys.argv[1:] or ["sdxl", "layer", "qwen", "wan"]
ck = [c for c in opts("CheckpointLoaderSimple", "ckpt_name") if "Illustrious" in c]
print("чекпойнты:", opts("CheckpointLoaderSimple", "ckpt_name"), "| есть ноды: GGUF", has("UnetLoaderGGUF"), "LayerDiffuse", has("LayeredDiffusionApply"), flush=True)

if "sdxl" in tests and ck:
    run("sdxl_1024", base_sdxl(ck[0], "masterpiece, best quality, a cozy wooden cabin in a snowy pine forest at dusk, warm light in windows, detailed",
                               "lowres, bad anatomy, worst quality, watermark, text", 1024, 1024, 25, 42, "fujion_sdxl"), PIC)

for lt, kind in (("layer", "Attention"), ("layerconv", "Conv")):
    if lt not in tests or not ck or not has("LayeredDiffusionApply"):
        continue
    cfgs = opts("LayeredDiffusionApply", "config")
    cfg = next((c for c in cfgs if "SDXL" in c and kind in c), None)
    if not cfg:
        print(f"{lt}: нет конфига SDXL {kind} в ноде: {cfgs}", flush=True); continue
    wf = base_sdxl(ck[0], "masterpiece, best quality, a single red apple with a green leaf, studio product shot", "lowres, worst quality, background",
                   1024, 1024, 25, 7, f"fujion_{lt}", extra_model=["10", 0])
    wf["10"] = {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}}
    wf["11"] = {"class_type": "LayeredDiffusionDecodeRGBA", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}}
    wf["7"]["inputs"]["images"] = ["11", 0]
    run(f"layerdiffuse_{kind.lower()}_rgba", wf, PIC)

if "qwen" in tests and has("UnetLoaderGGUF"):
    un = [u for u in opts("UnetLoaderGGUF", "unet_name") if "qwen-image" in u.lower()]
    # 01.10: энкодер — официальный safetensors Comfy-Org (GGUF-энкодер Qwen3-VL нода раскладывала неверно: 12288 вместо 4096)
    te = [c for c in opts("CLIPLoader", "clip_name") if c.startswith("qwen3vl_8b")]
    types = opts("CLIPLoader", "type"); vae = [v for v in opts("VAELoader", "vae_name") if "qwen_image" in v]
    qt = "qwen_image" if "qwen_image" in types else None
    print("qwen-image: unet", un, "te", te, "тип", qt, "vae", vae, flush=True)
    if un and te and vae and qt:
        wf = {"1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": un[0]}},
              "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": te[0], "type": qt}},
              "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae[0]}},
              "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3.1}},
              "5": {"class_type": "CLIPTextEncode", "inputs": {"text": 'A neat hand-painted wooden sign on a brick wall that says "FUJION", soft daylight, photo', "clip": ["2", 0]}},
              "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
              "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 768, "height": 768, "batch_size": 1}},
              "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "seed": 3, "steps": 16, "cfg": 2.5, "sampler_name": "euler", "scheduler": "simple",
                                                         "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0], "denoise": 1.0}},
              "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
              "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "fujion_qwenimage"}}}
        run("qwen_image_768", wf, PIC, timeout=5400)
    else:
        rec = dict(test="qwen_image_768", ok=False, error=f"нет нужных файлов/типов: unet {un} te {te} type {qt} vae {vae}")
        open(LOG, "a").write(json.dumps(rec, ensure_ascii=False) + "\n"); print(rec, flush=True)

if "wan" in tests:
    un = [u for u in opts("UNETLoader", "unet_name") if "wan2.1_t2v_1.3B" in u]
    te = [c for c in opts("CLIPLoader", "clip_name") if "umt5" in c]; vae = [v for v in opts("VAELoader", "vae_name") if "wan_2.1_vae" in v]
    print("wan: unet", un, "te", te, "vae", vae, flush=True)
    if un and te and vae:
        wf = {"1": {"class_type": "UNETLoader", "inputs": {"unet_name": un[0], "weight_dtype": "default"}},
              "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": te[0], "type": "wan"}},
              "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae[0]}},
              "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
              "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "a red fox running through fresh snow in a forest, cinematic, smooth camera", "clip": ["2", 0]}},
              "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, static, distorted", "clip": ["2", 0]}},
              "7": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": 832, "height": 480, "length": 33, "batch_size": 1}},
              "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "seed": 11, "steps": 20, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple",
                                                         "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0], "denoise": 1.0}},
              "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
              "10": {"class_type": "SaveAnimatedWEBP", "inputs": {"images": ["9", 0], "filename_prefix": "fujion_wan", "fps": 16, "lossless": False, "quality": 85, "method": "default"}}}
        run("wan_t2v_480p_33f", wf, VID, timeout=5400)
def vace_i2v(unet, te, vae, image_name, prompt, w=832, h=480, length=33, steps=20, seed=5, prefix="fujion_vace"):
    """Wan 2.1 VACE 1.3B: видео из картинки — картинка = первый кадр, остальное дорисовывается.
    control_video = [картинка, серые кадры…], control_masks = [0 (держать), 1 (дорисовать)…]; без 14B-модели i2v"""
    return {"1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
            "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": te, "type": "wan"}},
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
            "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
            "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, static, distorted, morphing", "clip": ["2", 0]}},
            "11": {"class_type": "LoadImage", "inputs": {"image": image_name}},
            "12": {"class_type": "ImageScale", "inputs": {"image": ["11", 0], "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}},
            "13": {"class_type": "EmptyImage", "inputs": {"width": w, "height": h, "batch_size": length - 1, "color": 0x7F7F7F}},
            "14": {"class_type": "ImageBatch", "inputs": {"image1": ["12", 0], "image2": ["13", 0]}},
            "15": {"class_type": "EmptyImage", "inputs": {"width": w, "height": h, "batch_size": 1, "color": 0x000000}},
            "16": {"class_type": "EmptyImage", "inputs": {"width": w, "height": h, "batch_size": length - 1, "color": 0xFFFFFF}},
            "17": {"class_type": "ImageBatch", "inputs": {"image1": ["15", 0], "image2": ["16", 0]}},
            "18": {"class_type": "ImageToMask", "inputs": {"image": ["17", 0], "channel": "red"}},
            "7": {"class_type": "WanVaceToVideo", "inputs": {"positive": ["5", 0], "negative": ["6", 0], "vae": ["3", 0], "width": w, "height": h,
                                                             "length": length, "batch_size": 1, "strength": 1.0, "control_video": ["14", 0],
                                                             "control_masks": ["18", 0]}},
            "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple",
                                                       "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["7", 2], "denoise": 1.0}},
            "19": {"class_type": "TrimVideoLatent", "inputs": {"samples": ["8", 0], "trim_amount": ["7", 3]}},
            "9": {"class_type": "VAEDecode", "inputs": {"samples": ["19", 0], "vae": ["3", 0]}},
            "10": {"class_type": "SaveAnimatedWEBP", "inputs": {"images": ["9", 0], "filename_prefix": prefix, "fps": 16, "lossless": False, "quality": 85,
                                                                "method": "default"}}}


if "layerdbg" in tests and ck and has("LayeredDiffusionApply"):
    # 01.10: альфа не доходит до файла — сохраняем сырую маску декодера (LayeredDiffusionDecode) и картинку VAE отдельно
    cfg = next((c for c in opts("LayeredDiffusionApply", "config") if "SDXL" in c and "Conv" in c), None)
    wf = base_sdxl(ck[0], "masterpiece, best quality, a single red apple with a green leaf, studio product shot", "lowres, worst quality, background",
                   1024, 1024, 25, 7, "fujion_ldbg_vae", extra_model=["10", 0])
    wf["10"] = {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}}
    wf["11"] = {"class_type": "LayeredDiffusionDecode", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}}
    wf["12"] = {"class_type": "MaskToImage", "inputs": {"mask": ["11", 1]}}
    wf["13"] = {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": "fujion_ldbg_mask"}}
    wf["14"] = {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": "fujion_ldbg_fg"}}
    run("layerdiffuse_debug_mask", wf, PIC)

if "vace" in tests:
    un = [u for u in opts("UNETLoader", "unet_name") if "vace" in u.lower()]
    te = [c for c in opts("CLIPLoader", "clip_name") if "umt5" in c]; vae = [v for v in opts("VAELoader", "vae_name") if "wan_2.1_vae" in v]
    src = "/mnt/f/Pictures/FUJION/fujion_cup_00001_.png"                     # картонный робот Алексея
    shutil.copy(src, os.path.expanduser("~/engines/ComfyUI/input/fujion_vace_in.png"))
    print("vace: unet", un, "te", te, "vae", vae, flush=True)
    if un and te and vae:
        run("wan_vace_i2v_480p_33f", vace_i2v(un[0], te[0], vae[0], "fujion_vace_in.png",
                                              "the cardboard robot slowly turns its head and waves, soft daylight from the window, gentle camera push-in"), VID, timeout=5400)
print("журнал:", LOG)
