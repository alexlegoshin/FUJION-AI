"""Bounded, read-only document access inside the user's Offline folder."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import zipfile
import xml.etree.ElementTree as ET

MAX_FILE = 24_000_000
TEXT_EXT = {'.txt', '.md', '.csv', '.tsv', '.json', '.yaml', '.yml', '.xml', '.html', '.py', '.log', '.ini'}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff'}


class Folder:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def resolve(self, path='.'):
        p = (self.root / path).resolve()
        if p != self.root and self.root not in p.parents:
            raise PermissionError('выход из Offline запрещён')
        return p

    def text(self, p, page=1, ocr=True, images=False):
        if p.stat().st_size > MAX_FILE:
            raise ValueError('файл больше 24 МБ')
        ext = p.suffix.lower()
        if ext == '.docx':
            with zipfile.ZipFile(p) as z:
                media = [n for n in z.namelist() if n.startswith('word/media/') and Path(n).suffix.lower() in IMAGE_EXT]
                if images:
                    if page < 1 or page > len(media):
                        raise ValueError(f'встроенное изображение недоступно (всего: {len(media)})')
                    item = media[page-1]
                    if z.getinfo(item).file_size > MAX_FILE:
                        raise ValueError('встроенное изображение больше 24 МБ')
                    cache = Path(os.environ.get('FUJION_DOCUMENT_TMP', '/mnt/d/FUJION/DocumentTemp'))
                    cache.mkdir(parents=True, exist_ok=True)
                    with tempfile.TemporaryDirectory(prefix='docx-', dir=cache) as tmp:
                        image = Path(tmp) / ('embedded' + Path(item).suffix)
                        image.write_bytes(z.read(item))
                        return f'[Изображение DOCX {page}/{len(media)}]\n' + extract(image)
                names = [n for n in z.namelist() if n == 'word/document.xml' or
                         n.startswith(('word/header', 'word/footer', 'word/footnotes', 'word/endnotes')) and n.endswith('.xml')]
                if sum(z.getinfo(n).file_size for n in names) > 12_000_000:
                    raise ValueError('слишком большой распакованный документ')
                out = []
                for n in names:
                    tree = ET.fromstring(z.read(n))
                    for par in tree.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
                        out.append(''.join(t.text or '' for t in par.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')))
                return '\n'.join(out) + (f'\n[Встроенных изображений: {len(media)}. Для OCR: images=true, page=1..{len(media)}]' if media else '')
        if ext == '.pdf' or ext in IMAGE_EXT:
            return extract(p, page, ocr)
        if ext not in TEXT_EXT:
            raise ValueError('формат пока недоступен; поддерживаются текст, DOCX, PDF и изображения с текстом')
        return p.read_text(encoding='utf-8', errors='replace')[:2_000_000]

    def call(self, name, arguments):
        try:
            a = json.loads(arguments) if isinstance(arguments, str) else arguments
            a = a or {}
            p = self.resolve(a.get('path', '.'))
            if name == 'list_dir':
                return '\n'.join(x.name + ('/' if x.is_dir() else '') for x in sorted(p.iterdir())[:300]) or '(пусто)'
            if name == 'read_file':
                lines = self.text(p, max(1, int(a.get('page') or 1)), images=bool(a.get('images'))).splitlines()
                start = max(1, int(a.get('start') or 1))
                count = max(1, min(200, int(a.get('lines') or 200)))
                out = '\n'.join(f'{i+1}: {lines[i]}' for i in range(start-1, min(len(lines), start-1+count)))[:16000]
                return out + f'\n[Всего строк: {len(lines)}; следующая: {start+count}]'
            if name == 'grep':
                # Literal matching avoids executing arbitrary expensive regexes from a model.
                query = str(a.get('pattern') or '').casefold()
                if not query:
                    return 'нужен непустой pattern (буквальная строка)'
                hits, checked, deadline = [], 0, time.monotonic() + 15
                files = [p] if p.is_file() else p.rglob('*')
                for f in files:
                    if checked >= 300 or time.monotonic() > deadline:
                        break
                    if not f.is_file() or f.suffix.lower() not in TEXT_EXT | {'.pdf', '.docx'}:
                        continue
                    try:
                        f = self.resolve(str(f.relative_to(self.root)))
                        checked += 1
                        for i, line in enumerate(self.text(f, ocr=False).splitlines(), 1):
                            if query in line.casefold():
                                hits.append(f'{f.relative_to(self.root)}:{i}: {line[:250]}')
                            if len(hits) >= 40:
                                return '\n'.join(hits)
                    except (OSError, ValueError, PermissionError, ImportError):
                        continue
                return '\n'.join(hits) or f'не найдено (проверено файлов: {checked}, предел: 300)'
            return 'инструмент недоступен'
        except Exception as e:
            return f'ОШИБКА чтения: {e}'


def winpath(p):
    if os.name == 'nt':
        return str(p)
    return subprocess.check_output(['wslpath', '-w', str(p)], text=True).strip()


def extract(p, page=1, ocr=True):
    """Existing Poppler/Tesseract binaries, CPU only. All temporary document copies on D:."""
    home = os.environ.get('FUJION_WINDOWS_HOME', '/mnt/c/Users/Alexey Legoshin')
    apps = Path(home) / 'scoop/apps'
    poppler = os.environ.get('FUJION_POPPLER', str(apps / 'poppler/current/bin'))
    tess = os.environ.get('FUJION_TESSERACT', str(apps / 'tesseract/current/tesseract.exe'))
    cache = Path(os.environ.get('FUJION_DOCUMENT_TMP', '/mnt/d/FUJION/DocumentTemp'))
    cache.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OMP_THREAD_LIMIT='2')
    env['WSLENV'] = env.get('WSLENV', '') + ':OMP_THREAD_LIMIT'

    def run(args):
        r = subprocess.run(args, capture_output=True, timeout=90, env=env)
        if r.returncode:
            raise ValueError(r.stderr.decode('utf-8', errors='replace')[-600:])
        return r.stdout.decode('utf-8', errors='replace')[:500_000]

    with tempfile.TemporaryDirectory(prefix='read-', dir=cache) as tmp:
        src = Path(tmp) / ('input' + p.suffix.lower())
        shutil.copyfile(p, src)
        if p.suffix.lower() == '.pdf':
            # One page per call: bounded OCR and a stable model-visible page cursor.
            text = run([str(Path(poppler) / 'pdftotext.exe'), '-f', str(page), '-l', str(page), '-layout', winpath(src), '-'])
            if text.strip():
                return f'[PDF страница {page}; следующая: page={page+1}]\n{text}'
            if not ocr:
                return '[Скан PDF: для распознавания используй read_file с page]'
            prefix = Path(tmp) / 'scan'
            run([str(Path(poppler) / 'pdftoppm.exe'), '-f', str(page), '-l', str(page), '-scale-to', '2200', '-singlefile', '-png', winpath(src), winpath(prefix)])
            src = Path(str(prefix) + '.png')
        text = run([tess, winpath(src), 'stdout', '-l', 'rus+eng', '--psm', '3'])
        return f'[OCR CPU, русский+английский; возможны ошибки распознавания; страница {page}]\n{text}'
