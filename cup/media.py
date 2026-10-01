"""Фото и видео в ЦУП (01.10): ComfyUI по кнопке, генерация по тексту, результат — в F:\\Pictures\\FUJION / F:\\Videos\\FUJION.

ComfyUI занимает всю видеокарту → на время работы llama-swap ОСТАНОВЛЕН (Диспетчер отвечает агентам «СТОП: модели
недоступны»), при выключении ComfyUI — снова запущен. Рабочие связки — как на стенде N5 (comfy/comfy_tests.py):
SDXL Illustrious 1024² (~2 мин), LayerDiffuse RGBA (прозрачный фон, экспериментально), Wan 2.1 1.3B видео 480p 2 с (~23 мин).
Qwen-Image не работает (нода GGUF не знает архитектуру) — не предлагается."""
import json, os, random, shutil, subprocess, time, urllib.request

C = "http://127.0.0.1:8188"
ENGINE = "/home/phoenix/engines/ComfyUI"
OUTDIR = f"{ENGINE}/output"
PIC, VID = "/mnt/f/Pictures/FUJION", "/mnt/f/Videos/FUJION"
LOG = "/tmp/comfy.log"
KINDS = {
    "image": {"name": "Картинка 1024×1024 (SDXL Illustrious)", "eta": "~2 мин"},
    "transparent": {"name": "Картинка с прозрачным фоном (LayerDiffuse)", "eta": "~3 мин, экспериментально"},
    "video": {"name": "Видео 2 с, 832×480 (Wan 2.1 1.3B)", "eta": "~25 мин"},
}
NEG_IMG = "lowres, bad anatomy, worst quality, watermark, text, signature"


def _get(path, timeout=10):
    return json.load(urllib.request.urlopen(C + path, timeout=timeout))


def running():
    try:
        _get("/system_stats", 3)
        return True
    except Exception:
        return False


def _sh(cmd):
    return subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True, timeout=120)


def start():
    """llama-swap стоп → ComfyUI в фоне (отдельная группа процессов). Ждать готовности — вызывающему (running())."""
    if running():
        return "уже работает"
    _sh("curl -s -m 20 127.0.0.1:8080/unload >/dev/null; sudo -n systemctl stop llama-swap")
    cmd = (f". /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0; models-up >/dev/null 2>&1; cd {ENGINE} && "
           f"exec .venv/bin/python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch > {LOG} 2>&1")
    subprocess.Popen(["bash", "-lc", cmd], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "запускается"


def stop():
    """ComfyUI стоп → llama-swap старт"""
    # [m] — чтобы шаблон не совпал с командной строкой самого bash (грабля pkill -f)
    _sh("for p in $(pgrep -f '[m]ain.py --listen 127.0.0.1 --port 8188'); do kill $p; done; sleep 4; sudo -n systemctl start llama-swap")
    return "остановлен"


def _opts(info, node, inp):
    spec = info[node]["input"].get("required", {}).get(inp) or info[node]["input"].get("optional", {}).get(inp)
    return spec[0] if spec and isinstance(spec[0], list) else []


def _sdxl(ckpt, prompt, w, h, steps, seed, prefix):
    return {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG_IMG, "clip": ["1", 1]}},
            "4": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
            "5": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": "euler_ancestral",
                                                       "scheduler": "normal", "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}},
            "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
            "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": prefix}}}


def workflow(kind, prompt):
    info = _get("/object_info", 60)
    seed = random.randint(1, 2 ** 31)
    if kind in ("image", "transparent"):
        ck = [c for c in _opts(info, "CheckpointLoaderSimple", "ckpt_name") if "Illustrious" in c] or _opts(info, "CheckpointLoaderSimple", "ckpt_name")
        if not ck:
            raise RuntimeError("нет чекпойнта SDXL в /mnt/models/image/sdxl")
        wf = _sdxl(ck[0], "masterpiece, best quality, " + prompt, 1024, 1024, 25, seed, "fujion_cup")
        if kind == "transparent":
            cfg = next((c for c in _opts(info, "LayeredDiffusionApply", "config") if "SDXL" in c and "Attention" in c), None) if "LayeredDiffusionApply" in info else None
            if not cfg:
                raise RuntimeError("нода LayerDiffuse не найдена")
            wf["5"]["inputs"]["model"] = ["10", 0]
            wf["10"] = {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}}
            wf["11"] = {"class_type": "LayeredDiffusionDecodeRGBA", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}}
            wf["7"]["inputs"]["images"] = ["11", 0]
        return wf, PIC
    if kind == "video":
        un = [u for u in _opts(info, "UNETLoader", "unet_name") if "wan2.1_t2v_1.3B" in u]
        te = [c for c in _opts(info, "CLIPLoader", "clip_name") if "umt5" in c]
        vae = [v for v in _opts(info, "VAELoader", "vae_name") if "wan_2.1_vae" in v]
        if not (un and te and vae):
            raise RuntimeError("нет файлов Wan 2.1 в /mnt/models/video/wan")
        return ({"1": {"class_type": "UNETLoader", "inputs": {"unet_name": un[0], "weight_dtype": "default"}},
                 "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": te[0], "type": "wan"}},
                 "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae[0]}},
                 "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
                 "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
                 "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, static, distorted", "clip": ["2", 0]}},
                 "7": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": 832, "height": 480, "length": 33, "batch_size": 1}},
                 "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "seed": seed, "steps": 20, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple",
                                                            "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0], "denoise": 1.0}},
                 "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
                 "10": {"class_type": "SaveAnimatedWEBP", "inputs": {"images": ["9", 0], "filename_prefix": "fujion_cup_video", "fps": 16, "lossless": False,
                                                                     "quality": 85, "method": "default"}}}, VID)
    raise ValueError(kind)


JOBS = {}   # prompt_id -> {kind, prompt, dest, t0}


def submit(kind, prompt):
    wf, dest = workflow(kind, prompt)
    req = urllib.request.Request(C + "/prompt", json.dumps({"prompt": wf}).encode(), {"Content-Type": "application/json"})
    pid = json.load(urllib.request.urlopen(req, timeout=30))["prompt_id"]
    JOBS[pid] = {"kind": kind, "prompt": prompt, "dest": dest, "t0": time.time()}
    return pid


def job(pid):
    """-> {state: queued|running|done|error, sec, files[], error}"""
    j = JOBS.get(pid, {"t0": time.time(), "dest": PIC})
    h = _get(f"/history/{pid}").get(pid)
    sec = round(time.time() - j["t0"])
    if not h:
        q = _get("/queue")
        state = "running" if any(x[1] == pid for x in q.get("queue_running", [])) else "queued"
        return {"state": state, "sec": sec}
    st = h.get("status", {})
    if st.get("status_str") != "success":
        msgs = [m for m in st.get("messages", []) if m[0] == "execution_error"]
        return {"state": "error", "sec": sec, "error": (msgs[0][1].get("exception_message", "")[:300] if msgs else "ошибка ComfyUI")}
    if "files" not in j:
        os.makedirs(j["dest"], exist_ok=True)
        files = []
        for out in h.get("outputs", {}).values():
            for kind in ("images", "gifs", "videos", "animated"):
                for f in out.get(kind, []) or []:
                    if isinstance(f, dict) and f.get("filename") and f.get("type") == "output":
                        src = os.path.join(OUTDIR, f.get("subfolder", ""), f["filename"])
                        if os.path.exists(src):
                            dst = os.path.join(j["dest"], f["filename"]); shutil.copy(src, dst); files.append(dst)
        j["files"] = files; JOBS[pid] = j
    return {"state": "done", "sec": sec, "files": j["files"]}


def allowed_file(path):
    rp = os.path.realpath(path)
    return any(rp.startswith(d + "/") for d in (PIC, VID)) and os.path.isfile(rp)
