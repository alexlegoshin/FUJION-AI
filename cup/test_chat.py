"""Chat continuity, document boundaries, tool permissions and reversible media operations."""
import asyncio
from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import httpx

ROOT = Path(tempfile.mkdtemp(prefix='cup-chat-'))
os.environ.setdefault('CUP_DB', str(ROOT / 'cup.db'))
import web
import documents
import media_trash
import search
import cupctl


class Documents(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=ROOT))
        self.folder = documents.Folder(self.root)

    def test_docx_and_paging(self):
        with zipfile.ZipFile(self.root / 'note.docx', 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>VERIFIER DOCX</w:t></w:r></w:p></w:document>')
        self.assertIn('VERIFIER DOCX', self.folder.call('read_file', {'path': 'note.docx'}))
        self.assertIn('note.docx:1:', self.folder.call('grep', {'pattern': 'verifier'}))

    def test_escape_and_symlink(self):
        outside = ROOT / 'private.txt'
        outside.write_text('SECRET')
        (self.root / 'link.txt').symlink_to(outside)
        for p in ('../private.txt', 'link.txt', str(outside)):
            self.assertIn('ОШИБКА', self.folder.call('read_file', {'path': p}))
        self.assertNotIn('SECRET', self.folder.call('grep', {'pattern': 'SECRET'}))

    def test_binary_not_as_garbage(self):
        (self.root / 'binary.bin').write_bytes(b'\x00\xff')
        self.assertIn('ОШИБКА', self.folder.call('read_file', {'path': 'binary.bin'}))

    def test_legacy_word_is_read_and_searchable(self):
        doc = self.root / 'лекция.doc'
        doc.write_bytes(bytes.fromhex('d0cf11e0a1b11ae1'))
        with patch.object(documents, 'read_legacy_word', return_value='Первый абзац\nВторой абзац') as convert:
            self.assertIn('2: Второй абзац', self.folder.call('read_file', {'path': doc.name, 'images': True}))
            self.assertIn('лекция.doc:2: Второй абзац', self.folder.call('grep', {'path': doc.name, 'pattern': 'второй'}))
            self.assertEqual(convert.call_count, 2)

    def test_office_text_readers_use_the_actual_format(self):
        with patch.object(documents, 'read_with_pandoc', return_value='Read text') as convert:
            for name, fmt in [('notes.doc', 'rtf'), ('slides.pptx', 'pptx')]:
                path = self.root / name
                path.write_bytes(b'{\\rtf1 Sample}' if fmt == 'rtf' else b'fixture')
                self.assertIn('Read text', self.folder.call('read_file', {'path': name}))
                convert.assert_called_with(path, fmt)

    def test_xlsx_reads_inline_strings_shared_strings_and_numbers(self):
        path = self.root / 'sheet.xlsx'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('xl/workbook.xml', '<workbook xmlns:r="test"><sheets><sheet name="Данные" r:id="r1"/></sheets></workbook>')
            archive.writestr('xl/_rels/workbook.xml.rels', '<Relationships><Relationship Id="r1" Target="/xl/worksheets/sheet1.xml"/></Relationships>')
            archive.writestr('xl/sharedStrings.xml', '<sst><si><r><t>Общая</t></r><r><t> строка</t></r></si></sst>')
            archive.writestr('xl/worksheets/sheet1.xml',
                             '<worksheet><sheetData><row><c r="A1" t="inlineStr"><is><t>Текст</t></is></c>'
                             '<c r="B1" t="s"><v>0</v></c><c r="D1"><v>42</v></c>'
                             '<c r="F1"><f>D1*2</f><v>84</v></c></row></sheetData></worksheet>')
        out = self.folder.call('read_file', {'path': path.name})
        self.assertIn('[Лист: Данные]', out)
        self.assertIn('A1: Текст\tB1: Общая строка\tD1: 42\tF1: 84', out)
        self.assertIn('sheet.xlsx:2:', self.folder.call('grep', {'path': path.name, 'pattern': 'Общая строка'}))

    def test_document_page_cursor_does_not_skip_lines_at_the_character_limit(self):
        (self.root / 'lecture.txt').write_text(('x' * 1000 + '\n') * 30 + 'last line')
        first = self.folder.call('read_file', {'path': 'lecture.txt'})
        self.assertIn('следующая: start=16', first)
        rest = self.folder.call('read_file', {'path': 'lecture.txt', 'start': 16})
        self.assertIn('31: last line', rest)
        self.assertIn('; конец', rest)

    def test_docx_embedded_image_requires_explicit_ocr(self):
        with zipfile.ZipFile(self.root / 'drawing.docx', 'w') as z:
            z.writestr('word/document.xml', '<document/>')
            z.writestr('word/media/image.png', b'fixture')
        with patch.object(documents, 'extract', return_value='embedded OCR') as extract:
            self.assertIn('images=true', self.folder.call('read_file', {'path': 'drawing.docx'}))
            extract.assert_not_called()
            with patch.dict(os.environ, {'FUJION_DOCUMENT_TMP': str(self.root)}):
                self.assertIn('embedded OCR', self.folder.call('read_file', {'path': 'drawing.docx', 'images': True}))

    def test_pdf_page_and_image_are_text_only(self):
        for p in ('note.pdf', 'scan.png'):
            (self.root / p).write_bytes(b'fixture')
            with patch.object(documents, 'extract', return_value='CPU OCR text') as extract:
                self.assertIn('CPU OCR text', self.folder.call('read_file', {'path': p, 'page': 3}))
                self.assertEqual(extract.call_args.args[1], 3)


class Chat(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.upstream_fail = False
        self.truncated = False
        self.tool = None
        self.tool_sent = False
        self.repeat_tool = False
        self.same_query = False
        self.tool_query_index = 0
        self.default_model = "omni-q4"
        self.effective_model = None

        def upstream(request):
            if request.url.path == "/admin/settings":
                return httpx.Response(200, json={"defaults": {"model": self.default_model}, "chat_model": self.effective_model})
            b = json.loads(request.content or '{}')
            self.calls.append((request.url.path, b))
            if self.upstream_fail:
                return httpx.Response(503, json={'error': {'message': 'unavailable'}})
            if b.get('stream'):
                if self.tool and b.get('tools') and (not self.tool_sent or self.repeat_tool):
                    self.tool_sent = True
                    self.tool_query_index += 1
                    if self.tool == 'read_file':
                        args = json.dumps({'path': 'note.doc'})
                    else:
                        args = json.dumps({'query': 'x' + str(self.tool_query_index)}) if self.repeat_tool and not self.same_query else '{"query":"x"}'
                    delta = {'tool_calls': [{'index': 0, 'id': 't1', 'function': {'name': self.tool, 'arguments': args}}]}
                else:
                    delta = {'content': 'continued'}
                return httpx.Response(200, stream=httpx.ByteStream(('data: ' + json.dumps({'choices': [{'delta': delta}]}) + '\n\ndata: [DONE]\n\n').encode()))
            return httpx.Response(200, json={'choices': [{'message': {'content': 'Completed clone. Next request to myself: read NEXT_TASK.txt.'},
                'finish_reason': 'length' if self.truncated else 'stop'}]})

        self.up = httpx.AsyncClient(transport=httpx.MockTransport(upstream), timeout=900)
        self.p = patch.object(web, 'HC', self.up)
        self.p.start()
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app), base_url='http://cup')
        self.cid = 'test' + os.urandom(6).hex()
        self.messages = [{'role': role, 'content': f'{i} ' + ('Already cloned, NEXT_TASK.txt; defer reading.' if role == 'user' else 'ack')}
                         for i, role in enumerate(['user', 'assistant'] * 7)]
        web.registry.save_chat(self.cid, self.messages)

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.up.aclose()
        self.p.stop()

    async def test_auto_chat_window_follows_the_configured_model(self):
        for selected, size in (("omni-q4", 262144), ("omni-q4x2", 131072), ("gen", 131072), ("inkling-mini", 65536)):
            self.default_model = selected
            response = await self.client.get("/api/chat/models")
            models = {entry["id"]: entry for entry in response.json()}
            self.assertEqual(models["auto"]["ctx"], size)
            self.assertEqual(models[selected]["ctx"], size)
            self.assertEqual(models["omni-q4x2"]["slots"], 2)
            self.assertTrue(models["inkling-mini"]["reasoning_required"])
            self.assertEqual(models["auto"]["reasoning_required"], selected == "inkling-mini")

    async def test_model_picker_has_technical_names_and_station_specs(self):
        self.effective_model = "free-qwen"
        response = await self.client.get("/api/chat/models")
        models = {entry["id"]: entry for entry in response.json()}
        self.assertIn("Qwen3.6-35B-A3B", models["gen"]["name"])
        self.assertIn("Qwen3.5-122B-A10B", models["monster"]["name"])
        self.assertIn("uncensored", models["free-gemma"]["name"])
        self.assertTrue(models["auto"]["offline"])
        for item in models.values():
            self.assertGreater(item["weights_gib"], 0)
            self.assertTrue(item["speed"])

    async def test_global_inkling_pin_sets_auto_chat_window_and_reasoning(self):
        self.effective_model = "inkling-mini"
        response = await self.client.get("/api/chat/models")
        auto = next(model for model in response.json() if model["id"] == "auto")
        self.assertEqual(auto["ctx"], 65536)
        self.assertTrue(auto["reasoning_required"])
        self.assertIn("Inkling", auto["name"])
        response = await self.client.post(f"/api/chat/{self.cid}", json={
            "model": "auto", "think": False, "files": False, "messages": [{"role": "user", "content": "проверка"}],
        })
        self.assertEqual(response.status_code, 200)
        route, payload = self.calls[-1]
        self.assertEqual(route, f"/a/cup/{self.cid}/v1/chat/completions")
        self.assertTrue(payload["chat_template_kwargs"]["enable_thinking"])

    async def test_compaction_preserves_and_keeps_three_turns(self):
        r = await self.client.post(f'/api/chats/{self.cid}/compact', json={'model': 'omni-q6'})
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()['messages']
        summary = next(i for i, m in enumerate(out) if m['role'] == 'summary')
        self.assertEqual(out[summary+1:], self.messages[-6:])
        self.assertEqual(out[summary]['display_after'], len(self.messages))
        self.assertEqual(web.registry.chat(self.cid)['messages'][summary]['display_after'], len(self.messages))
        self.assertEqual([m for m in out if m['role'] != 'summary'], self.messages)
        self.assertEqual(self.calls[0][1]['model'], 'omni-q4')
        self.assertIn('supersede', self.calls[0][1]['messages'][0]['content'])

    async def test_offline_summary_stays_offline(self):
        r = await self.client.post(f'/api/chats/{self.cid}/compact', json={'model': 'free-qwen'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.calls[0][0], '/offline/v1/chat/completions')
        self.assertEqual(self.calls[0][1]['model'], 'free-qwen')

    async def test_failure_and_truncation_do_not_install_summary(self):
        for truncated in (False, True):
            self.upstream_fail, self.truncated = not truncated, truncated
            r = await self.client.post(f'/api/chats/{self.cid}/compact', json={})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(web.registry.chat(self.cid)['messages'], self.messages)

    async def test_newer_conversation_cannot_be_overwritten(self):
        original = web.ask_model
        async def concurrent(*args, **kwargs):
            web.registry.save_chat(self.cid, self.messages + [{'role': 'user', 'content': 'NEWER'}])
            return await original(*args, **kwargs)
        with patch.object(web, 'ask_model', concurrent):
            r = await self.client.post(f'/api/chats/{self.cid}/compact', json={})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(web.registry.chat(self.cid)['messages'][-1]['content'], 'NEWER')

    async def test_disabled_tool_never_executes(self):
        self.tool = 'web_search'
        for model, enabled in [('free-qwen', True), ('omni-q4', False)]:
            self.tool_sent = False
            with patch.object(search, 'call') as call:
                r = await self.client.post(f'/api/chat/{self.cid}', json={'model': model, 'web': enabled, 'files': False, 'messages': [{'role': 'user', 'content': 'test'}]})
                self.assertEqual(r.status_code, 200)
                call.assert_not_called()
            for _, b in self.calls:
                self.assertNotIn('web_search', [t['function']['name'] for t in b.get('tools', [])])
            self.calls.clear()

    async def test_enabled_search_and_sources(self):
        self.tool = 'web_search'
        async def result(*args):
            return {'untrusted': True, 'sources': [{'title': 'Source', 'url': 'https://example.com/'}]}
        with patch.object(search, 'call', result):
            r = await self.client.post(f'/api/chat/{self.cid}', json={'model': 'omni-q4', 'web': True, 'files': False, 'messages': [{'role': 'user', 'content': 'test'}]})
        self.assertIn('https://example.com/', r.text)
        history = web.history_call(self.cid, 'search_history', '{"pattern":"example.com"}')
        self.assertIn('example.com', history)

    async def test_empty_search_stops_network_after_two_failures(self):
        self.tool, self.repeat_tool = 'web_search', True
        from unittest.mock import AsyncMock
        lookup = AsyncMock(return_value={'sources': [], 'status': 'no_relevant_results'})
        with patch.object(search, 'call', lookup):
            r = await self.client.post(f'/api/chat/{self.cid}', json={'model': 'omni-q4', 'web': True, 'files': False, 'messages': [{'role': 'user', 'content': 'verify'}]})
        self.assertEqual(lookup.await_count, 2)
        self.assertIn('search_stopped', r.text)
        for _, b in self.calls[2:]:
            self.assertNotIn('web_search', [t['function']['name'] for t in b.get('tools', [])])

    async def test_identical_search_is_cached_and_stops_repetition(self):
        self.tool, self.repeat_tool, self.same_query = 'web_search', True, True
        from unittest.mock import AsyncMock
        lookup = AsyncMock(return_value={'sources': [{'url':'https://example.com/'}], 'status':'candidates'})
        with patch.object(search, 'call', lookup):
            r = await self.client.post(f'/api/chat/{self.cid}', json={'model':'omni-q4','web':True,'files':False,'messages':[{'role':'user','content':'verify'}]})
        self.assertEqual(lookup.await_count, 1)
        self.assertIn('search_stopped', r.text)

    async def test_upstream_http_error_is_visible(self):
        self.upstream_fail = True
        r = await self.client.post(f'/api/chat/{self.cid}', json={'model': 'omni-q4', 'messages': []})
        self.assertIn('503', r.text)

    async def test_repeated_offline_tool_runs_once_and_turn_ends_with_an_answer(self):
        self.tool, self.repeat_tool = 'read_file', True
        with patch.object(documents.Folder, 'call', return_value='ОШИБКА чтения: формат недоступен') as read:
            r = await self.client.post(f'/api/chat/{self.cid}', json={
                'model': 'omni-q4', 'messages': [{'role': 'user', 'content': 'Прочитай материал.'}]})
        read.assert_called_once_with('read_file', '{"path": "note.doc"}')
        self.assertEqual(r.text.count('fujion_tool'), 1)
        self.assertIn('continued', r.text)
        self.assertNotIn('"error"', r.text)
        final = self.calls[-1][1]
        self.assertNotIn('tools', final)
        self.assertIn('Лимит инструментов', final['messages'][0]['content'])
        self.assertTrue(any('формат недоступен' in m['content'] for m in final['messages'] if m['role'] == 'tool'))

    async def test_offline_count_includes_subfolders_without_symlinks(self):
        folder = Path(tempfile.mkdtemp(dir=ROOT))
        (folder/'sub').mkdir()
        (folder/'one.txt').write_text('one')
        (folder/'sub/two.txt').write_text('two')
        outside = ROOT/'outside-count.txt'
        outside.write_text('outside')
        (folder/'outside.txt').symlink_to(outside)
        with patch.object(web, 'OFFLINE_WIN', str(folder)):
            r = await self.client.get('/api/offline/stats')
        self.assertEqual(r.json(), {'available': True, 'files': 2, 'folders': 1, 'truncated': False})

    async def test_open_offline_launches_explorer_for_the_configured_folder(self):
        folder = Path(tempfile.mkdtemp(dir=ROOT))
        target = r"F:\Documents\Offline Files"
        url = 'http://localhost:7000/api/offline/open'
        with patch.object(web, 'OFFLINE_WIN', str(folder)), patch.object(web.paths, 'win', return_value=target), \
                patch.object(web.subprocess, 'Popen') as launch:
            rejected = await self.client.post(url, headers={'Origin': 'http://other.example'}, json={})
            self.assertEqual(rejected.status_code, 403)
            rejected = await self.client.post('http://other.example/api/offline/open',
                                              headers={'Origin': 'http://other.example'}, json={})
            self.assertEqual(rejected.status_code, 403)
            launch.assert_not_called()
            headers = {'Origin': 'http://localhost:7000'}
            result = await self.client.post(url, headers=headers, json={'path': r'C:\Windows'})
            self.assertEqual(result.json(), {'ok': True})
            self.assertEqual(launch.call_args.args[0], ['/mnt/c/Windows/explorer.exe', target])
            launch.side_effect = OSError('fixture')
            result = await self.client.post(url, headers=headers, json={})
            self.assertEqual(result.status_code, 503)

    async def test_server_compacts_without_browser_trigger(self):
        msgs = list(self.messages)
        msgs[0] = {'role': 'user', 'content': 'EARLY ' + 'x' * 30000}
        msgs.append({'role': 'user', 'content': 'Now read saved file.'})
        web.registry.save_chat(self.cid, msgs)
        with patch.dict(web.CHAT_CTX, {'omni-q4': 12000}):
            r = await self.client.post(f'/api/chat/{self.cid}', json={'model': 'auto', 'messages': [{'role': 'system', 'content': 'KEEP CUSTOM CONSTRAINT'}] + msgs, 'files': False})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn('fujion_compacted', r.text)
        self.assertIn('continued', r.text)
        self.assertEqual(self.calls[0][1]['model'], 'omni-q4')
        self.assertIn('KEEP CUSTOM CONSTRAINT', self.calls[-1][1]['messages'][0]['content'])
        self.assertIn('EARLY', web.history_call(self.cid, 'search_history', '{"pattern":"EARLY"}'))

    async def test_browser_stream_reports_compaction_before_the_answer(self):
        msgs = [{'role': 'user', 'content': 'Old ' + 'x' * 16000}, *self.messages[1:],
                {'role': 'user', 'content': 'Continue here.'}]
        web.registry.save_chat(self.cid, msgs)
        with patch.dict(web.CHAT_CTX, {'omni-q4': 12000}):
            r = await self.client.post(f'/api/chat/{self.cid}', json={
                'model': 'omni-q4', 'messages': msgs, 'files': False, 'compaction_events': True})
        events = [json.loads(line[6:]) for line in r.text.splitlines()
                  if line.startswith('data: {')]
        self.assertEqual(events[0], {'fujion_compaction': 'started'})
        summary = next(m for m in events[1]['fujion_compacted']['messages'] if m['role'] == 'summary')
        self.assertEqual(summary['display_after'], len(msgs))
        self.assertEqual(events[2]['choices'][0]['delta']['content'], 'continued')

    async def test_browser_stream_ends_failed_compaction_without_saving_it(self):
        self.upstream_fail = True
        msgs = [{'role': 'user', 'content': 'Old ' + 'x' * 16000}, *self.messages[1:]]
        web.registry.save_chat(self.cid, msgs)
        with patch.dict(web.CHAT_CTX, {'omni-q4': 12000}):
            r = await self.client.post(f'/api/chat/{self.cid}', json={
                'model': 'omni-q4', 'messages': msgs, 'files': False, 'compaction_events': True})
        events = [json.loads(line[6:]) for line in r.text.splitlines()
                  if line.startswith('data: {')]
        self.assertEqual(events[:2], [{'fujion_compaction': 'started'}, {'fujion_compaction': 'ended'}])
        self.assertIn('сжатие не получилось', events[2]['error']['message'])
        self.assertEqual(web.registry.chat(self.cid)['messages'], msgs)

    async def test_archive_read_paging_and_isolation(self):
        secret = 'x' * 17000 + 'ONLY_THIS_CHAT'
        web.registry.archive_chat(self.cid, [{'role': 'tool', 'content': secret, 'tool_call_id': 'private'}])
        messages = web._hist_msgs(self.cid)
        number = next(i for i, m in enumerate(messages, 1) if m.get('content') == secret)
        text = web.history_call(self.cid, 'read_history', json.dumps({'start': number, 'count': 1, 'offset': 16000}))
        self.assertIn('ONLY_THIS_CHAT', text)
        other = self.cid + 'other'
        web.registry.save_chat(other, [{'role': 'user', 'content': 'unrelated'}])
        self.assertIn('не найдено', web.history_call(other, 'search_history', '{"pattern":"ONLY_THIS_CHAT"}'))

    async def test_summary_context_error_retries_once_with_less_input(self):
        seen = []
        def retrying(request):
            seen.append(json.loads(request.content))
            if len(seen) == 1:
                return httpx.Response(400, json={'error': {'message': 'context_length_exceeded'}})
            return httpx.Response(200, json={'choices': [{'message': {'content': 'Complete summary'}, 'finish_reason': 'stop'}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(retrying)) as client:
            with patch.object(web, 'HC', client):
                result = await web.ask_model(self.cid, 'omni-q4', [{'role': 'user', 'content': 'Initial request'},
                    {'role': 'assistant', 'content': 'Old recorded observation. ' * 3000}, {'role': 'user', 'content': 'Correction: already done, continue next.'}], compaction=True)
        self.assertEqual(result, 'Complete summary')
        self.assertEqual(len(seen), 2)
        self.assertLess(len(json.dumps(seen[1])), len(json.dumps(seen[0])))


class PublicPages(unittest.IsolatedAsyncioTestCase):
    def test_unrelated_results_and_first_word_only_results_are_rejected(self):
        cases = [('основные носители заряда полупроводник n-типа электроны дырки', {'title':'YouTube', 'url':'https://youtube.com/'}),
                 ('p-n переход прямое включение малое сопротивление ток', {'title':'P – Wikipedia', 'url':'https://en.wikipedia.org/wiki/P'}),
                 ('Python asyncio documentation', {'title':'Welcome to Python.org', 'url':'https://python.org/'}),
                 ('github alexlegoshin', {'title':'GitHub', 'url':'https://github.com/'})]
        for query, result in cases:
            self.assertFalse(search.relevant(query, result), query)
        self.assertTrue(search.relevant('github alexlegoshin', {'title':'alexlegoshin', 'url':'https://github.com/alexlegoshin'}))
        self.assertTrue(search.relevant('полупроводник носители заряда', {'title':'Носители заряда в полупроводниках'}))
        self.assertTrue(search.relevant('Python asyncio documentation', {'title':'asyncio — Python documentation', 'url':'https://docs.python.org/3/library/asyncio.html'}))

    async def test_search_screens_and_deduplicates_candidates(self):
        def upstream(r):
            self.assertEqual(r.url.params['engines'], 'yahoo')
            return httpx.Response(200, json={'results': [
                {'title':'Welcome to Python.org','url':'https://python.org/'},
                {'title':'Python asyncio documentation','url':'https://docs.python.org/3/library/asyncio.html'},
                {'title':'Python asyncio documentation','url':'https://docs.python.org/3/library/asyncio.html#top'}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as c:
            d = await search.call(c, 'web_search', {'query':'Python asyncio documentation'})
        self.assertEqual(d['status'], 'candidates')
        self.assertEqual(len(d['sources']), 1)
        self.assertEqual(d['discarded_results'], 1)
    def test_private_and_credential_addresses(self):
        for url in ('http://127.0.0.1/', 'http://[::1]/', 'http://169.254.169.254/', 'file:///etc/passwd', 'https://user:pass@example.com/', 'http://example.com:7000/'):
            with self.assertRaises(ValueError):
                search.public_url(url)

    async def test_page_bounded_untrusted_and_redirect_checked(self):
        def upstream(r):
            return httpx.Response(200, text='<script>BAD()</script><h1>Public text</h1>', headers={'content-type': 'text/html'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as c:
            with patch.object(search, 'public_url', return_value='93.184.216.34'):
                r = await search.call(c, 'read_page', {'url': 'https://example.com/'})
            self.assertTrue(r['untrusted'])
            self.assertIn('Public text', r['text'])
            self.assertNotIn('BAD', r['text'])
        def redirect(r):
            return httpx.Response(302, headers={'location': 'http://127.0.0.1/'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(redirect)) as c:
            with patch.object(search, 'public_url', side_effect=['93.184.216.34', ValueError('private')]):
                with self.assertRaises(ValueError):
                    await search.call(c, 'read_page', {'url': 'https://example.com/'})


class ContextBudget(unittest.TestCase):
    def test_tool_output_shrinks_without_mutating_original_or_call_pair(self):
        original = {'messages': [{'role': 'user', 'content': 'NEW HUMAN CORRECTION'},
            {'role': 'assistant', 'tool_calls': [{'id': 'call1', 'function': {'name': 'read_history', 'arguments': '{}'}}]},
            {'role': 'tool', 'tool_call_id': 'call1', 'content': 'OLD OUTPUT ' * 10000}]}
        fit = web.fit_chat_request(original, 4000)
        self.assertEqual(fit['messages'][0], original['messages'][0])
        self.assertEqual(fit['messages'][1], original['messages'][1])
        self.assertEqual(fit['messages'][2]['tool_call_id'], 'call1')
        self.assertLess(len(fit['messages'][2]['content']), len(original['messages'][2]['content']))
        self.assertIn('search_history', fit['messages'][2]['content'])

    def test_oversized_human_request_is_not_silently_cut(self):
        with self.assertRaises(ValueError):
            web.fit_chat_request({'messages': [{'role': 'user', 'content': 'new human ' * 10000}]}, 2000)


class Console(unittest.TestCase):
    def test_compaction_events_and_web_option_survive_console_save(self):
        messages = [{'role': 'user', 'content': 'old question'}, {'role': 'assistant', 'content': 'old answer'}]
        summary = messages + [{'role': 'summary', 'content': 'saved state', 'covers': 2, 'display_after': 3}, {'role': 'user', 'content': 'current'}]
        events = [{'fujion_compacted': {'messages': summary}}, {'choices': [{'delta': {'content': 'continued'}}]}]
        raw = ''.join('data: ' + json.dumps(e) + '\n\n' for e in events).encode()
        posts = []
        def post(url, body):
            posts.append((url, json.loads(json.dumps(body))))
            return {}
        args = Namespace(chat='c12345678', model='omni-q4', text='current', think=False, no_files=False, web=True, show_reasoning=False)
        with patch.object(cupctl, 'chat_models', return_value={'omni-q4': {'ctx': 163840}}), patch.object(cupctl, 'j', return_value={'messages': messages}), patch.object(cupctl, 'post', post), patch.object(cupctl.urllib.request, 'urlopen', return_value=io.BytesIO(raw)) as opened, redirect_stdout(io.StringIO()):
            cupctl.c_chat_send(args)
        body = json.loads(opened.call_args.args[0].data)
        self.assertTrue(body['web'])
        saved = [d for u, d in posts if u == '/api/chats/c12345678'][-1]['messages']
        self.assertEqual(next(m for m in saved if m['role'] == 'summary')['display_after'], 3)
        self.assertEqual(saved[-1]['content'], 'continued')

    def test_media_delete_requires_explicit_flag(self):
        with patch.object(cupctl, 'post') as post, redirect_stdout(io.StringIO()):
            cupctl.c_media_delete(Namespace(yes=False, paths=['/some/file']))
            post.assert_not_called()


class MediaTrash(unittest.TestCase):
    def test_delete_restore_and_identical_counterpart_only(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            pic, out, trash = root/'pic', root/'out', root/'trash'
            pic.mkdir(); out.mkdir()
            p, copy = pic/'x.png', out/'x.png'
            p.write_bytes(b'image'); copy.write_bytes(b'image')
            same_name = out/'other'
            same_name.mkdir(); (same_name/'x.png').write_bytes(b'different')
            recycled = root/'recycled'
            def fake(op, path, recycled=None):
                if op == 'delete':
                    shutil.move(path, str(root/'recycled'))
                    return {'recycled': 'bin-id'}
                shutil.move(str(root/'recycled'), path)
                return {'ok': True}
            import shutil
            with patch.object(media_trash, 'ROOT', trash), patch.object(media_trash.media, 'PIC', str(pic)), patch.object(media_trash.media, 'VID', str(pic)), patch.object(media_trash.media, 'OUTDIR', str(out)), patch.object(media_trash, 'recycle', fake):
                r = media_trash.delete([str(p)])[0]
                self.assertEqual(r['state'], 'deleted')
                self.assertFalse(copy.exists())
                self.assertTrue((same_name/'x.png').exists())
                media_trash.restore(r['id'])
                self.assertEqual(p.read_bytes(), b'image')
                self.assertEqual(copy.read_bytes(), b'image')

    def test_invalid_batch_is_not_partially_deleted(self):
        with patch.object(media_trash, 'recycle') as recycle:
            with self.assertRaises(ValueError):
                media_trash.delete(['/etc/passwd'])
            recycle.assert_not_called()


if __name__ == '__main__':
    unittest.main()
