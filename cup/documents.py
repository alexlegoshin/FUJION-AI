"""Bounded, read-only document access inside the user's Offline folder."""
import json
import os
from pathlib import Path
import posixpath
import shutil
import subprocess
import tempfile
import time
import zipfile
import xml.etree.ElementTree as ET

MAX_FILE = 24_000_000
MAX_OFFICE_XML = 24_000_000
TEXT_EXT = {'.txt', '.md', '.csv', '.tsv', '.json', '.yaml', '.yml', '.xml', '.html', '.py', '.log', '.ini'}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff'}
WORD_XML = {'.docx', '.docm', '.dotx', '.dotm'}
WORD_BINARY = {'.doc', '.dot'}
EXCEL_XML = {'.xlsx', '.xlsm', '.xltx', '.xltm'}
PANDOC_READERS = {
    '.pptx': 'pptx', '.pptm': 'pptx', '.ppsx': 'pptx', '.ppsm': 'pptx',
    '.rtf': 'rtf', '.odt': 'odt',
}
SEARCH_EXT = TEXT_EXT | WORD_XML | WORD_BINARY | EXCEL_XML | PANDOC_READERS.keys() | {'.pdf'}
WINDOWS_HOME = '/mnt/c/Users/Alexey Legoshin'
DOCUMENT_TMP = '/mnt/d/FUJION/DocumentTemp'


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
        if ext in WORD_BINARY:
            with p.open('rb') as f:
                header = f.read(12)
            if header.startswith(b'PK\x03\x04'):
                ext = '.docx'
            elif header.lstrip().startswith(b'{\\rtf'):
                ext = '.rtf'
            else:
                return read_legacy_word(p)
        if ext in WORD_XML:
            with zipfile.ZipFile(p) as z:
                media = [n for n in z.namelist() if n.startswith('word/media/') and Path(n).suffix.lower() in IMAGE_EXT]
                if images:
                    if page < 1 or page > len(media):
                        raise ValueError(f'встроенное изображение недоступно (всего: {len(media)})')
                    item = media[page-1]
                    if z.getinfo(item).file_size > MAX_FILE:
                        raise ValueError('встроенное изображение больше 24 МБ')
                    cache = Path(os.environ.get('FUJION_DOCUMENT_TMP', DOCUMENT_TMP))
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
        if ext in EXCEL_XML:
            return read_spreadsheet(p)
        if ext in PANDOC_READERS:
            return read_with_pandoc(p, PANDOC_READERS[ext])
        if ext == '.pdf' or ext in IMAGE_EXT:
            return extract(p, page, ocr)
        if ext not in TEXT_EXT:
            raise ValueError(f'формат {ext or "без расширения"} не поддерживается')
        data = p.read_bytes()
        if data.startswith((b'\xff\xfe', b'\xfe\xff')):
            return data.decode('utf-16', errors='replace')[:2_000_000]
        try:
            return data.decode('utf-8-sig')[:2_000_000]
        except UnicodeDecodeError:
            return data.decode('cp1251', errors='replace')[:2_000_000]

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
                out, remaining = [], 16000
                for i in range(start - 1, min(len(lines), start - 1 + count)):
                    line = f'{i+1}: {lines[i]}'
                    if out and len(line) > remaining:
                        break
                    clipped = '… [строка обрезана]'
                    out.append(line if len(line) <= remaining else line[:remaining - len(clipped)] + clipped)
                    remaining -= len(out[-1]) + 1
                next_line = start + len(out)
                hint = f'; следующая: start={next_line}' if next_line <= len(lines) else '; конец'
                return '\n'.join(out) + f'\n[Всего строк: {len(lines)}{hint}]'
            if name == 'grep':
                # Literal matching avoids executing arbitrary expensive regexes from a model.
                query = str(a.get('pattern') or '').casefold()
                if not query:
                    return 'нужен непустой pattern (буквальная строка)'
                if p.is_file() and p.suffix.lower() not in SEARCH_EXT:
                    return 'Этот формат недоступен для поиска. Для изображения используй read_file.'
                hits, checked, deadline = [], 0, time.monotonic() + 15
                files = [p] if p.is_file() else p.rglob('*')
                for f in files:
                    if checked >= 300 or time.monotonic() > deadline:
                        break
                    if not f.is_file() or f.suffix.lower() not in SEARCH_EXT:
                        continue
                    try:
                        f = self.resolve(str(f.relative_to(self.root)))
                        checked += 1
                        for i, line in enumerate(self.text(f, ocr=False).splitlines(), 1):
                            if query in line.casefold():
                                hits.append(f'{f.relative_to(self.root)}:{i}: {line[:250]}')
                            if len(hits) >= 40:
                                return '\n'.join(hits)
                    except (OSError, ValueError, KeyError, IndexError, ImportError,
                            subprocess.SubprocessError, zipfile.BadZipFile, ET.ParseError):
                        continue
                return '\n'.join(hits) or f'не найдено (проверено файлов: {checked}, предел: 300)'
            return 'инструмент недоступен'
        except Exception as e:
            return f'ОШИБКА чтения: {e}'


def winpath(p):
    if os.name == 'nt':
        return str(p)
    return subprocess.check_output(['wslpath', '-w', str(p)], text=True).strip()


def run_text(args, env=None, timeout=90):
    result = subprocess.run(args, capture_output=True, timeout=timeout, env=env)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf-8', errors='replace')[-600:].strip() or
                         f'конвертер завершился с кодом {result.returncode}')
    return result.stdout.decode('utf-8', errors='replace')[:500_000]


def read_legacy_word(p):
    app = Path(os.environ.get('FUJION_ANTIWORD_HOME', '/mnt/d/FUJION/Antiword')) / 'usr'
    portable = app / 'bin/antiword'
    env = None
    if portable.is_file():
        program = str(portable)
        env = dict(os.environ, ANTIWORDHOME=str(app / 'share/antiword'))
    else:
        program = shutil.which('antiword')
    if not program:
        raise ValueError('конвертер DOC недоступен; сохрани документ как DOCX, PDF или TXT')
    return run_text([program, '-m', 'UTF-8.txt', '-w', '0', str(p)], env, timeout=30)


def check_office_size(archive):
    if sum(item.file_size for item in archive.infolist()) > MAX_OFFICE_XML:
        raise ValueError('слишком большой распакованный документ')


def read_spreadsheet(p):
    def text_runs(item):
        if item is None:
            return ''
        return ''.join(run.text or '' for run in item.findall('{*}t') + item.findall('{*}r/{*}t'))

    with zipfile.ZipFile(p) as z:
        check_office_size(z)

        def part(name):
            return ET.fromstring(z.read(name))

        relations = part('xl/_rels/workbook.xml.rels')
        targets = {r.attrib['Id']: posixpath.normpath(posixpath.join('xl', r.attrib['Target'])).lstrip('/')
                   for r in relations if r.get('TargetMode') != 'External'}
        strings_path = next((targets.get(r.get('Id')) for r in relations
                             if r.get('Type', '').endswith('/sharedStrings')), 'xl/sharedStrings.xml')
        shared = [text_runs(si) for si in part(strings_path)] if strings_path in z.namelist() else []
        lines, size = [], 0
        for sheet in part('xl/workbook.xml').findall('{*}sheets/{*}sheet'):
            ref = next((key for key in sheet.attrib if key.endswith('}id')), '')
            target = targets.get(sheet.get(ref))
            if not target:
                continue
            lines.append(f'[Лист: {sheet.get("name", "")}]')
            for row in part(target).findall('{*}sheetData/{*}row'):
                cells = []
                for cell in row.findall('{*}c'):
                    kind = cell.get('t')
                    value = cell.findtext('{*}v', '')
                    if kind == 'inlineStr':
                        value = text_runs(cell.find('{*}is'))
                    elif kind == 's' and value:
                        value = shared[int(value)]
                    elif kind == 'b' and value:
                        value = 'TRUE' if value == '1' else 'FALSE'
                    formula = cell.findtext('{*}f')
                    if not value and formula:
                        value = '=' + formula
                    if value:
                        escaped = value.replace('\r\n', '\n').replace('\n', '\\n')
                        cells.append(f'{cell.get("r", "")}: {escaped}')
                if cells:
                    line = '\t'.join(cells)
                    size += len(line) + 1
                    if size > 500_000:
                        return '\n'.join(lines) + '\n[Достигнут предел извлечённого текста]'
                    lines.append(line)
        return '\n'.join(lines)


def read_with_pandoc(p, reader):
    if reader != 'rtf':
        with zipfile.ZipFile(p) as z:
            check_office_size(z)
    args = ['--sandbox', '-f', reader, '-t', 'plain', '--wrap=none']
    if program := shutil.which('pandoc'):
        return run_text([program, *args, str(p)], timeout=30)
    home = Path(os.environ.get('FUJION_WINDOWS_HOME', WINDOWS_HOME))
    program = Path(os.environ.get('FUJION_PANDOC', str(home / 'scoop/apps/pandoc/current/pandoc.exe')))
    if not program.is_file():
        raise ValueError('конвертер Pandoc недоступен; сохрани документ как PDF или TXT')
    cache = Path(os.environ.get('FUJION_DOCUMENT_TMP', DOCUMENT_TMP))
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pandoc-', dir=cache) as tmp:
        src = Path(tmp) / ('input.' + reader)
        shutil.copyfile(p, src)
        return run_text([str(program), *args, winpath(src)], timeout=30)


def extract(p, page=1, ocr=True):
    """Existing Poppler/Tesseract binaries, CPU only. All temporary document copies on D:."""
    home = os.environ.get('FUJION_WINDOWS_HOME', WINDOWS_HOME)
    apps = Path(home) / 'scoop/apps'
    poppler = os.environ.get('FUJION_POPPLER', str(apps / 'poppler/current/bin'))
    tess = os.environ.get('FUJION_TESSERACT', str(apps / 'tesseract/current/tesseract.exe'))
    cache = Path(os.environ.get('FUJION_DOCUMENT_TMP', DOCUMENT_TMP))
    cache.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OMP_THREAD_LIMIT='2')
    env['WSLENV'] = env.get('WSLENV', '') + ':OMP_THREAD_LIMIT'

    with tempfile.TemporaryDirectory(prefix='read-', dir=cache) as tmp:
        src = Path(tmp) / ('input' + p.suffix.lower())
        shutil.copyfile(p, src)
        if p.suffix.lower() == '.pdf':
            # One page per call: bounded OCR and a stable model-visible page cursor.
            text = run_text([str(Path(poppler) / 'pdftotext.exe'), '-f', str(page), '-l', str(page), '-layout', winpath(src), '-'], env)
            if text.strip():
                return f'[PDF страница {page}; следующая: page={page+1}]\n{text}'
            if not ocr:
                return '[Скан PDF: для распознавания используй read_file с page]'
            prefix = Path(tmp) / 'scan'
            run_text([str(Path(poppler) / 'pdftoppm.exe'), '-f', str(page), '-l', str(page), '-scale-to', '2200', '-singlefile', '-png', winpath(src), winpath(prefix)], env)
            src = Path(str(prefix) + '.png')
        text = run_text([tess, winpath(src), 'stdout', '-l', 'rus+eng', '--psm', '3'], env)
        return f'[OCR CPU, русский+английский; возможны ошибки распознавания; страница {page}]\n{text}'
