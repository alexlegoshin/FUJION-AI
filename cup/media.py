"""Фото и видео в ЦУП (01.10): ComfyUI по кнопке, генерация по тексту, результат — в F:\\Pictures\\FUJION / F:\\Videos\\FUJION.

ComfyUI занимает всю видеокарту → на время работы llama-swap ОСТАНОВЛЕН (Диспетчер отвечает агентам «СТОП: модели
недоступны»), при выключении ComfyUI — снова запущен. Рабочие связки — как на стенде N5 (comfy/comfy_tests.py):
SDXL Illustrious 1024² (~2 мин), LayerDiffuse RGBA (прозрачный фон, экспериментально), Wan 2.1 1.3B видео 480p 2 с (~23 мин).
Qwen-Image не работает (нода GGUF не знает архитектуру) — не предлагается."""
import filecmp, json, os, random, shutil, subprocess, time, urllib.request

C = "http://127.0.0.1:8188"
ENGINE = "/home/phoenix/engines/ComfyUI"
OUTDIR = f"{ENGINE}/output"
PIC, VID = "/mnt/f/Pictures/FUJION", "/mnt/f/Videos/FUJION"
LOG = "/tmp/comfy.log"
MODELS = "/mnt/models"
INPUT = f"{ENGINE}/input"
# вид -> название, время, нужна ли входная картинка, файл модели (вид показывается, только если модель на месте)
ALL_KINDS = {
    # 09.10 (Алексей): tags — рядом с названием в списке: стиль, цензура, фон. Только известное; «не проверяли» — так и пишем
    "image": {"name": "Картинка 1024×1024 (SDXL Illustrious)", "eta": "~2 мин", "need": "image/sdxl/Illustrious-XL-v2.0.safetensors",
              "tags": "аниме/иллюстрация · без цензуры (обучена на Danbooru) · фон обычный"},
    "pony": {"name": "Картинка 1024×1024 (Pony V6 XL)", "eta": "~2 мин", "need": "image/sdxl/ponyDiffusionV6XL.safetensors",
             "tags": "аниме/мульт, животные · БЕЗ ЦЕНЗУРЫ (проверено) · «Negative:» в тексте не понимает · фон обычный"},
    # энкодер Qwen3-VL из GGUF загрузчик GGUF раскладывает неверно (12288 вместо 4096) — официальный safetensors (Comfy-Org), 8.7 ГБ
    "qwen": {"name": "Картинка Qwen-Image 2.1 (точный текст на картинке)", "eta": "", "need": "image/qwen-image/qwen3vl_8b_int8_convrot.safetensors",
             "min_size": 9_300_000_000, "tags": "реализм, надписи · без жёсткой цензуры (обнажённую натуру рисует — проверено 09.10) · фон обычный"},
    # 01.10: LayerDiffuse на нашей связке не даёт альфу (декодер прозрачности отдаёт 1 везде) — прозрачный фон = SDXL + BiRefNet
    "transparent": {"name": "Картинка с прозрачным фоном (SDXL + вырезание фона BiRefNet)", "eta": "~3 мин", "need": "image/birefnet/model.safetensors",
                    "tags": "ПРОЗРАЧНЫЙ ФОН ✓ (вырезка после генерации) · Illustrious — без цензуры"},
    # 09.10 (LayerDiffuse Attention + заплатка lora→LoRAAdapter; просмотр МОИХ тестовых картинок): предмет LayerDiffuse вырезает чисто,
    # решает композиция модели. Pony на предметы («стул», «машина») рисует женщин — и с «no humans», и с отрицанием «1girl»; Illustrious
    # на голое «стул» — аниме-сцену с девочкой, а с припиской «isolated object, simple background, no humans» — отдельный предмет
    # (стул, машина, яблоко — чисто; кружка — нарисовала фон). Фон у Illustrious — ровная серая пелена → уровни 0.55–0.9 чистят в ноль.
    # SDXL base не нужна (вопрос Алексея «а стоит?»)
    "alpha": {"name": "Предмет на прозрачном фоне сразу (Illustrious + LayerDiffuse)", "eta": "~3 мин",
              "need": "image/sdxl/layer_xl_transparent_attn.safetensors",
              "tags": "ПРОЗРАЧНЫЙ ФОН ✓ родной · для ПРЕДМЕТОВ (сам допишет «отдельно, без людей») · ~3 из 4 чисто, сырой — в «вход»"},
    "pony_alpha": {"name": "Персонаж/животное на прозрачном фоне (Pony V6 + LayerDiffuse)", "eta": "~3.5 мин",
                   "need": "image/sdxl/layer_xl_transparent_attn.safetensors",
                   "tags": "ПРОЗРАЧНЫЙ ФОН ✓ родной · предметы НЕ умеет (рисует людей) · вокруг бывает дымка — рядом копия «без дымки» · БЕЗ ЦЕНЗУРЫ"},
    "video": {"name": "Видео 2 с, 832×480 по тексту (Wan 2.1 1.3B)", "eta": "~25 мин", "need": "video/wan/wan2.1_t2v_1.3B_fp16.safetensors",
              "tags": "видео · без жёсткой цензуры (обнажённую натуру рисует — проверено 09.10)"},
    "vace": {"name": "Видео 2 с из картинки (Wan VACE 1.3B: картинка — первый кадр)", "eta": "~25 мин", "image": True,
             "need": "video/wan/wan2.1_vace_1.3B_fp16.safetensors", "tags": "видео из картинки · цензура: сама не проверялась (основа — та же Wan 1.3B, что у «Видео», там цензуры нет)"},
}
TRANSPARENT = "Conv"        # (не используется видами с 09.10 — alpha/pony_alpha берут Attention после заплатки lora→LoRAAdapter)
QWEN_SIDE, QWEN_STEPS = 768, 16   # Qwen-Image 2.1 GGUF Q6 на TITAN X — как на стенде


def kinds():
    """виды, чьи модели на диске целиком (докачиваемый файл с конечным именем — по размеру)"""
    ok = lambda d: os.path.exists(os.path.join(MODELS, d["need"])) and os.path.getsize(os.path.join(MODELS, d["need"])) >= d.get("min_size", 0)
    return {k: {x: v for x, v in d.items() if x not in ("need", "min_size")} for k, d in ALL_KINDS.items() if ok(d)}


KINDS = kinds()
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


def collect_all():
    """09.10: готовое копируется в F: только при опросе (job) — а страницу могли закрыть/уйти с вкладки, пока шла генерация. Перед
    выключением ComfyUI — забрать всё готовое, иначе результат оставался в output ComfyUI и в галерею не попадал"""
    for pid, j in list(JOBS.items()):
        if "files" not in j:
            try:
                job(pid)
            except Exception:
                pass


def stop():
    """ComfyUI стоп → llama-swap старт"""
    collect_all()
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


def _vace_i2v(unet, te, vae, image_name, prompt, seed, w=832, h=480, length=33, steps=20):
    """Wan 2.1 VACE 1.3B: картинка = первый кадр (control_video = [картинка, серые…], control_masks = [0, 1…]) — как на стенде"""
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
                                                             "length": length, "batch_size": 1, "strength": 1.0, "control_video": ["14", 0], "control_masks": ["18", 0]}},
            "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple",
                                                       "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["7", 2], "denoise": 1.0}},
            "19": {"class_type": "TrimVideoLatent", "inputs": {"samples": ["8", 0], "trim_amount": ["7", 3]}},
            "9": {"class_type": "VAEDecode", "inputs": {"samples": ["19", 0], "vae": ["3", 0]}},
            "10": {"class_type": "SaveAnimatedWEBP", "inputs": {"images": ["9", 0], "filename_prefix": "fujion_cup_vace", "fps": 16, "lossless": False,
                                                                "quality": 85, "method": "default"}}}


def workflow(kind, prompt, image=None):
    info = _get("/object_info", 60)
    seed = random.randint(1, 2 ** 31)
    if kind in ("pony", "pony_alpha"):
        ck = [c for c in _opts(info, "CheckpointLoaderSimple", "ckpt_name") if "pony" in c.lower()]
        if not ck:
            raise RuntimeError("нет Pony V6 в /mnt/models/image/sdxl")
        # Pony V6: префиксы качества score_*, clip skip 2 (рекомендация автора модели)
        wf = _sdxl(ck[0], "score_9, score_8_up, score_7_up, " + prompt, 1024, 1024, 25, seed, "fujion_cup_pony")
        wf["3"]["inputs"]["text"] = "score_4, score_5, score_6, " + NEG_IMG
        wf["12"] = {"class_type": "CLIPSetLastLayer", "inputs": {"clip": ["1", 1], "stop_at_clip_layer": -2}}
        wf["2"]["inputs"]["clip"] = wf["3"]["inputs"]["clip"] = ["12", 0]
        if kind == "pony_alpha":
            # 09.10: РОДНОЙ прозрачный фон — LayerDiffuse «SDXL, Attention Injection» (нужна заплатка lora -> LoRAAdapter, comfy/patches 3).
            # Проверено цифрами (comfy/ld_diag.py): Pony — 79 % прозрачных, 18 % непрозрачных, кромка 3.5 %; Illustrious — каша
            cfg = next((c for c in _opts(info, "LayeredDiffusionApply", "config") if "SDXL" in c and "Attention" in c), None) \
                if "LayeredDiffusionApply" in info else None
            if not cfg:
                raise RuntimeError("нода LayerDiffuse не найдена")
            wf["10"] = {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}}
            wf["5"]["inputs"]["model"] = ["10", 0]
            wf["11"] = {"class_type": "LayeredDiffusionDecodeRGBA", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}}
            wf["7"]["inputs"].update(images=["11", 0], filename_prefix="fujion_cup_pony_alpha")
        return wf, PIC
    if kind == "qwen":
        un = [u for u in _opts(info, "UnetLoaderGGUF", "unet_name") if "qwen-image" in u.lower()] if "UnetLoaderGGUF" in info else []
        te = [c for c in _opts(info, "CLIPLoader", "clip_name") if c.startswith("qwen3vl_8b")]
        vae = [v for v in _opts(info, "VAELoader", "vae_name") if "qwen_image" in v]
        qt = next((t for t in _opts(info, "CLIPLoader", "type") if t == "qwen_image"), None)
        if not (un and te and vae and qt):
            raise RuntimeError("нет файлов Qwen-Image в /mnt/models/image/qwen-image")
        return ({"1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": un[0]}},
                 "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": te[0], "type": qt}},
                 "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae[0]}},
                 "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3.1}},
                 "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
                 "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
                 "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": QWEN_SIDE, "height": QWEN_SIDE, "batch_size": 1}},
                 "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "seed": seed, "steps": QWEN_STEPS, "cfg": 2.5, "sampler_name": "euler",
                                                            "scheduler": "simple", "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0], "denoise": 1.0}},
                 "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
                 "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "fujion_cup_qwen"}}}, PIC)
    if kind == "vace":
        if not image or not os.path.exists(os.path.join(INPUT, image)):
            raise RuntimeError("нужна картинка — первый кадр видео")
        un = [u for u in _opts(info, "UNETLoader", "unet_name") if "vace" in u.lower()]
        te = [c for c in _opts(info, "CLIPLoader", "clip_name") if "umt5" in c]
        vae = [v for v in _opts(info, "VAELoader", "vae_name") if "wan_2.1_vae" in v]
        if not (un and te and vae):
            raise RuntimeError("нет файлов Wan VACE в /mnt/models/video/wan")
        return _vace_i2v(un[0], te[0], vae[0], image, prompt, seed), VID
    if kind in ("image", "transparent", "alpha"):
        ck = [c for c in _opts(info, "CheckpointLoaderSimple", "ckpt_name") if "Illustrious" in c] or _opts(info, "CheckpointLoaderSimple", "ckpt_name")
        if not ck:
            raise RuntimeError("нет чекпойнта SDXL в /mnt/models/image/sdxl")
        if kind == "alpha":             # 09.10: LayerDiffuse Attention на Illustrious, предмет отдельно; фон чистится в job (уровни)
            cfg = next((c for c in _opts(info, "LayeredDiffusionApply", "config") if "SDXL" in c and "Attention" in c), None) \
                if "LayeredDiffusionApply" in info else None
            if not cfg:
                raise RuntimeError("нода LayerDiffuse не найдена")
            wf = _sdxl(ck[0], "masterpiece, best quality, " + prompt + ", isolated object, simple background, no humans", 1024, 1024, 25, seed,
                       "fujion_cup_alpha")
            wf["10"] = {"class_type": "LayeredDiffusionApply", "inputs": {"model": ["1", 0], "config": cfg, "weight": 1.0}}
            wf["5"]["inputs"]["model"] = ["10", 0]
            wf["11"] = {"class_type": "LayeredDiffusionDecodeRGBA", "inputs": {"samples": ["5", 0], "images": ["6", 0], "sd_version": "SDXL", "sub_batch_size": 16}}
            wf["7"]["inputs"]["images"] = ["11", 0]
            return wf, PIC
        if kind == "transparent":       # объект на простом фоне — дальше BiRefNet вырезает (job)
            return _sdxl(ck[0], "masterpiece, best quality, " + prompt + ", isolated, simple plain background, centered", 1024, 1024, 25, seed,
                         "fujion_cup_obj"), PIC
        wf = _sdxl(ck[0], "masterpiece, best quality, " + prompt, 1024, 1024, 25, seed, "fujion_cup")
        if kind == "layerdiffuse":      # не используется (см. ALL_KINDS) — оставлено для отладки
            cfg = next((c for c in _opts(info, "LayeredDiffusionApply", "config") if "SDXL" in c and TRANSPARENT in c), None) if "LayeredDiffusionApply" in info else None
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


def save_input(name, data):
    """входная картинка (видео из картинки) -> папка input ComfyUI, имя без пробелов, не затираем"""
    base = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in os.path.basename(name)) or "image.png"
    os.makedirs(INPUT, exist_ok=True)
    root, ext = os.path.splitext(base)
    dst, k = os.path.join(INPUT, base), 1
    while os.path.exists(dst):
        dst = os.path.join(INPUT, f"{root}_{k}{ext}"); k += 1
    open(dst, "wb").write(data)
    return os.path.basename(dst)


CUT = "/home/phoenix/fujion/comfy/birefnet_cut.py"
LEVELS = "/home/phoenix/fujion/comfy/alpha_levels.py"


def cutout(name, data):
    """BiRefNet: вырезать фон — без ComfyUI (языковые модели не выключаются); вход и результат — в F:\\Pictures\\FUJION"""
    base = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in os.path.basename(name)) or "image.png"
    src_dir = os.path.join(PIC, "вход")
    os.makedirs(src_dir, exist_ok=True)
    src = os.path.join(src_dir, base)
    open(src, "wb").write(data)
    stem = os.path.splitext(base)[0]
    dst, k = os.path.join(PIC, f"{stem}_без-фона.png"), 1
    while os.path.exists(dst):
        dst = os.path.join(PIC, f"{stem}_без-фона_{k}.png"); k += 1
    t0 = time.time()
    p = subprocess.run(["bash", "-lc", f". /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0; {ENGINE}/.venv/bin/python {CUT} '{src}' '{dst}'"],
                       capture_output=True, text=True, timeout=900)
    if p.returncode or not os.path.exists(dst):
        raise RuntimeError((p.stderr or p.stdout or "BiRefNet упал")[-400:])
    return {"file": dst, "sec": round(time.time() - t0), "log": p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""}


FAMILY = {"image": "sdxl", "pony": "sdxl", "pony_alpha": "sdxl", "alpha": "sdxl", "transparent": "sdxl", "qwen": "qwen", "video": "wan", "vace": "wan"}
LAST_FAMILY = [None]


def free():
    """выгрузить модели ComfyUI (VRAM и RAM). 01.10: модели разных семейств копились в RAM -> WSL упёрлась в лимит и зависла"""
    try:
        urllib.request.urlopen(urllib.request.Request(C + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                                      {"Content-Type": "application/json"}), timeout=60).read()
    except Exception:
        pass


def submit(kind, prompt, image=None):
    if LAST_FAMILY[0] and LAST_FAMILY[0] != FAMILY.get(kind):      # сменилось семейство моделей — прежние из памяти долой
        free()
    LAST_FAMILY[0] = FAMILY.get(kind)
    wf, dest = workflow(kind, prompt, image)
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
    if j.get("cutting"):                                # вырезание фона идёт (опрос каждые 3 с — второй раз не запускать)
        return {"state": "running", "sec": sec, "note": "вырезаю фон"}
    if "files" not in j:
        j["cutting"] = j.get("kind") == "transparent"; JOBS[pid] = j
        os.makedirs(j["dest"], exist_ok=True)
        files = []
        for out in h.get("outputs", {}).values():
            for kind in ("images", "gifs", "videos", "animated"):
                for f in out.get(kind, []) or []:
                    if isinstance(f, dict) and f.get("filename") and f.get("type") == "output":
                        src = os.path.join(OUTDIR, f.get("subfolder", ""), f["filename"])
                        if os.path.exists(src):
                            dst = os.path.join(j["dest"], f["filename"])
                            # 02.10: счётчик имён ComfyUI после сброса output начинается заново -> прежний файл на F: затирался.
                            # Файл с тем же именем, но другим содержимым не трогаем: кладём рядом с суффиксом _N.
                            if os.path.exists(dst) and not filecmp.cmp(src, dst, shallow=False):
                                root, ext = os.path.splitext(dst); k = 1
                                while os.path.exists(f"{root}_{k}{ext}"):
                                    k += 1
                                dst = f"{root}_{k}{ext}"
                            shutil.copy(src, dst); files.append(dst)
        if j.get("kind") == "alpha" and files:
            # 09.10: у Illustrious фон — ровная полупрозрачная пелена → уровни 0.55–0.9 в основной файл; сырой RGBA — в «вход»
            out = []
            for f in files:
                raw = os.path.join(PIC, "вход", os.path.basename(f))
                os.makedirs(os.path.dirname(raw), exist_ok=True); os.replace(f, raw)
                p = subprocess.run([f"{ENGINE}/.venv/bin/python", LEVELS, raw, f, "0.55", "0.9"], capture_output=True, text=True, timeout=120)
                out.append(f if p.returncode == 0 and os.path.exists(f) else raw)
            files = out
        if j.get("kind") == "pony_alpha" and files:
            # 09.10: LayerDiffuse оставляет полупрозрачную дымку вокруг предмета. Алексей: «это не проблема — там само изображение с
            # дымом» → основной файл как есть; рядом копия «…_без_дымки» с уровнями альфы (comfy/alpha_levels.py, питон ComfyUI)
            extra = []
            for f in files:
                clean = os.path.splitext(f)[0] + "_без_дымки.png"
                p = subprocess.run([f"{ENGINE}/.venv/bin/python", LEVELS, f, clean], capture_output=True, text=True, timeout=120)
                if p.returncode == 0 and os.path.exists(clean):
                    extra.append(clean)
            files = files + extra
        if j.get("kind") == "transparent" and files:
            # прозрачный фон: выгрузить модели ComfyUI (освободить VRAM) и вырезать фон BiRefNet; исходник с фоном — в «вход»
            try:
                urllib.request.urlopen(urllib.request.Request(C + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                                              {"Content-Type": "application/json"}), timeout=30).read()
            except Exception:
                pass
            out = []
            for f in files:
                r = cutout(os.path.basename(f), open(f, "rb").read())
                os.replace(f, os.path.join(PIC, "вход", os.path.basename(f)))
                out.append(r["file"])
            files = out
        j["files"] = files; j["cutting"] = False; JOBS[pid] = j
    return {"state": "done", "sec": sec, "files": j["files"]}


def allowed_file(path):
    rp = os.path.realpath(path)
    return any(rp.startswith(d + "/") for d in (PIC, VID)) and os.path.isfile(rp)
