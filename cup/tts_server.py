"""Озвучка для чата ЦУП (01.10 вечер): Piper держит голоса в памяти (загрузка один раз), отдаёт WAV.
Запуск — пультом по требованию: ~/engines/piper/.venv/bin/python tts_server.py  (127.0.0.1:5100, только локально).
POST /tts?voice=irina&rate=1.0  тело — текст (UTF-8)  -> audio/wav.   GET /voices -> список.
CPU, без видеокарты: модели в VRAM не трогает.
07.10: 2 потока (TTS_THREADS) — gen держит 6 из 8 ядер экспертами, лишний поток роняет его вывод в разы; синтез при 2 потоках
не медленнее «авто» (2.5 с на 10.7 с звука). GPU не вышло: onnxruntime-gpu 1.30 — CUDA 13 (без Pascal/Maxwell),
1.22 (CUDA 12) — без ядер sm_52 и падает в cuDNN 9.27 на TITAN (среда — ~/archive/2026-10-07/piper-venv-gpu-ort)."""
import io, os, threading, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import onnxruntime as ort
from piper import PiperVoice, SynthesisConfig

THREADS = int(os.environ.get("TTS_THREADS", 2))

DIR = "/mnt/models/audio/piper"
VOICES = {os.path.basename(f).split("-")[1]: os.path.join(DIR, f) for f in sorted(os.listdir(DIR)) if f.endswith(".onnx")}
CACHE, LOCK = {}, threading.Lock()


def voice(name):
    with LOCK:
        if name not in CACHE:
            v = PiperVoice.load(VOICES[name])
            so = ort.SessionOptions(); so.intra_op_num_threads = THREADS; so.inter_op_num_threads = 1
            v.session = ort.InferenceSession(VOICES[name], sess_options=so, providers=["CPUExecutionProvider"])
            CACHE[name] = v
        return CACHE[name]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if urlparse(self.path).path == "/voices":
            import json
            return self._send(200, json.dumps(list(VOICES)).encode(), "application/json")
        self._send(404, b"", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/tts":
            return self._send(404, b"", "text/plain")
        q = parse_qs(u.query)
        name = (q.get("voice") or ["irina"])[0]
        if name not in VOICES:
            return self._send(400, f"нет голоса {name}".encode(), "text/plain; charset=utf-8")
        rate = float((q.get("rate") or ["1.0"])[0])
        text = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace").strip()[:5000]
        if not text:
            return self._send(400, b"empty", "text/plain")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice(name).synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0 / max(0.5, min(rate, 2.0))))
        self._send(200, buf.getvalue(), "audio/wav")


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("TTS_PORT", 5100))), H).serve_forever()
