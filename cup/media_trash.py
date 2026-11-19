"""Windows Recycle Bin plus reversible archive of matching ComfyUI output copies."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import uuid

import media
import paths

ROOT = Path(os.environ.get('FUJION_MEDIA_TRASH', '/mnt/d/FUJION/MediaTrash'))
LOCK = threading.Lock()


def recycle(op, path, recycled=None):
    data = base64.b64encode(json.dumps({'op': op, 'path': paths.win(path), 'recycled': recycled}, ensure_ascii=False).encode()).decode()
    script = str(Path(__file__).resolve().parents[1] / 'windows/tools/media_recycle.ps1')
    # Windows must see the source copy on F:, rather than the WSL clone's UNC path.
    script = os.environ.get('FUJION_RECYCLE_SCRIPT', '/mnt/f/Documents/Programming/FUJION-AI/windows/tools/media_recycle.ps1')
    exe = os.environ.get('FUJION_POWERSHELL', '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe')
    r = subprocess.run([exe, '-NoProfile', '-NonInteractive', '-File', paths.win(script), '-Payload', data],
                       capture_output=True, timeout=45)
    if r.returncode:
        raise RuntimeError(r.stderr.decode('utf-8', errors='replace')[-800:])
    return json.loads(r.stdout.decode('utf-8-sig'))


def digest(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def save(folder, data):
    temp = folder / 'manifest.tmp'
    temp.write_text(json.dumps(data, ensure_ascii=False))
    temp.replace(folder / 'manifest.json')


def delete(files):
    if not isinstance(files, list) or not 1 <= len(files) <= 60:
        raise ValueError('нужно выбрать от 1 до 60 файлов')
    # Validate the whole selection before touching any files.
    for p in files:
        if not isinstance(p, str) or not media.allowed_file(p) or Path(p).is_symlink():
            raise ValueError('недопустимый файл медиа')
    results = []
    with LOCK:
        ROOT.mkdir(parents=True, exist_ok=True)
        for p in dict.fromkeys(files):
            folder = ROOT / uuid.uuid4().hex
            folder.mkdir()
            data = {'id': folder.name, 'path': p, 'ts': time.time(), 'copies': [], 'state': 'prepared'}
            save(folder, data)
            try:
                sha = digest(p)
                data['sha256'] = sha
                output = Path(media.OUTDIR).resolve()
                # Never follow a symlink out of Comfy output, or remove a same-name different image.
                matches = list(output.rglob(Path(p).name))[:1000] if output.exists() else []
                for src in matches:
                    if src.is_file() and not src.is_symlink() and output in src.resolve().parents and digest(src) == sha:
                        dst = folder / f'copy-{len(data["copies"])}{src.suffix}'
                        shutil.move(str(src), dst)
                        data['copies'].append({'original': str(src), 'archive': str(dst)})
                        save(folder, data)
                data.update(recycle('delete', p))
                data['state'] = 'deleted'
            except Exception as e:
                data['state'] = 'error'
                data['error'] = str(e)
                # Roll back WSL moves if the Windows original was not recycled.
                if Path(p).exists():
                    for c in data['copies']:
                        if Path(c['archive']).exists() and not Path(c['original']).exists():
                            shutil.move(c['archive'], c['original'])
            save(folder, data)
            results.append(data)
    return results


def items():
    if not ROOT.exists():
        return []
    out = []
    for p in ROOT.glob('*/manifest.json'):
        try:
            d = json.loads(p.read_text())
            if d['state'] != 'restored':
                out.append({k: d.get(k) for k in ('id', 'path', 'ts', 'state', 'error')})
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda d: d['ts'], reverse=True)[:100]


def restore(iid):
    if len(iid) != 32 or any(c not in '0123456789abcdef' for c in iid):
        raise ValueError('неверный ID')
    with LOCK:
        folder = ROOT / iid
        data = json.loads((folder / 'manifest.json').read_text())
        if data['state'] != 'deleted':
            raise ValueError('файл не находится в корзине ЦУПа')
        for c in data['copies']:
            if Path(c['original']).exists():
                raise ValueError('на месте WSL-копии уже есть файл; перезапись запрещена')
        if Path(data['path']).exists():
            if digest(data['path']) != data.get('sha256'):
                raise ValueError('файл уже существует и отличается; перезапись запрещена')
        else:
            recycle('restore', data['path'], data['recycled'])
        for c in data['copies']:
            Path(c['original']).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(c['archive'], c['original'])
        data['state'] = 'restored'
        save(folder, data)
        return {'ok': True}
