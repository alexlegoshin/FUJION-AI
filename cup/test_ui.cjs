// Run actual CUP rendering/state functions in an isolated DOM substitute, without browser automation.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const markdownit = require('./static/vendor/markdown-it-15.1.0.min.js');
const html = fs.readFileSync(path.join(__dirname, 'static/index.html'), 'utf8');
function between(start, end){
  const a = html.indexOf(start), b = html.indexOf(end, a);
  assert.ok(a > 0 && b > a, 'CUP function boundaries exist');
  return html.slice(a, b);
}
function context(extra = {}){
  const elements = {'c-mdl': {value: 'omni-q4'}, 'c-web': {checked: true, parentElement: {}},
    'c-think': {checked: false, parentElement: {}}, 'c-model-info': {},
    'c-msgs': {scrollHeight: 200, scrollTop: 0, clientHeight: 400, dataset: {}, addEventListener() {}, querySelectorAll: () => []},
    'm-gallery': {children: [], innerHTML: ''}};
  const ctx = vm.createContext({$: id => elements[id], elements, C: {id: 'own', msgs: []}, GSIG: '',
    esc: s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])),
    ago: () => 'now', rateBox: () => '', updateChatActions: () => {}, URL, markdownit, ...extra});
  return ctx;
}
test('offline model disables and clears the opt-in Internet switch', () => {
  const c = context({MODEL_CATALOG: new Map([['auto', {offline: true, ctx: 65536}]]),
    reasoningRequired: model => model === 'inkling-mini', store: {get: () => null}});
  vm.runInContext(between('function modelOptionLabel(', 'async function refreshChatModels('), c);
  vm.runInContext(between('function chatModelMode(){', '$("c-mdl").addEventListener("change", chatModelMode);'), c);
  for(const model of ['free-qwen', 'free-gemma', 'auto']){
    c.elements['c-mdl'].value = model; c.elements['c-web'].checked = true;
    c.chatModelMode();
    assert.equal(c.elements['c-web'].disabled, true);
    assert.equal(c.elements['c-web'].checked, false);
  }
  c.elements['c-mdl'].value = 'omni-q4'; c.chatModelMode();
  assert.equal(c.elements['c-web'].disabled, false);
  assert.equal(c.elements['c-web'].checked, false);
});
test('model picker presents measured specs and always-on Inkling reasoning', () => {
  const inkling = {name: 'Inkling 2 Mini · UD-IQ4_XS', ctx: 65536, weights_gib: 14.7, speed: '≈5–7', reasoning_required: true};
  const c = context({MODEL_CATALOG: new Map([['inkling-mini', inkling]]),
    reasoningRequired: model => model === 'inkling-mini', store: {get: () => null}});
  vm.runInContext(between('function modelOptionLabel(', 'async function refreshChatModels('), c);
  vm.runInContext(between('function chatModelMode(){', '$("c-mdl").addEventListener("change", chatModelMode);'), c);
  c.elements['c-mdl'].value = 'inkling-mini';
  c.chatModelMode();
  assert.match(c.modelOptionLabel(inkling), /≈5–7 ток\/с · всегда думает/);
  assert.match(c.elements['c-model-info'].textContent, /64K.*14,7 ГиБ.*medium/);
  assert.match(html, /id="c-think"> Думает<\/label>/);
  assert.equal(c.elements['c-think'].checked, true);
  assert.equal(c.elements['c-think'].disabled, true);
  c.elements['c-mdl'].value = 'omni-q4';
  c.chatModelMode();
  assert.equal(c.elements['c-think'].checked, false);
  assert.equal(c.elements['c-think'].disabled, false);
});
test('switching away from Inkling restores the previous reasoning preference', () => {
  const c = context({reasoningRequired: model => model === 'inkling-mini', AGENT_DEFAULTS: {model: 'omni-q4'}});
  vm.runInContext(between('function syncThinkingControl(', 'document.addEventListener("change", e => {\n  const row = e.target.closest?.(".pins");'), c);
  for(const previous of ['', '1']){
    const think = {value: previous, disabled: false, dataset: {}};
    c.syncThinkingControl({value: 'inkling-mini'}, think);
    assert.equal(think.disabled, true);
    assert.equal(think.value, '1');
    c.syncThinkingControl({value: 'omni-q4'}, think);
    assert.equal(think.disabled, false);
    assert.equal(think.value, previous);
  }
});
test('live agent phase advances while its pin controls are being edited', async () => {
  const input = {tagName: 'SELECT', value: 'inkling-mini'};
  const status = {dataset: {agentLive: 'agent1'}, hidden: true};
  const list = {innerHTML: 'unsaved editor', contains: el => el === input, querySelectorAll: () => [status]};
  let now = {model: 'inkling-mini', phase: 'думает', decoded: 21, age_s: 61};
  const c = context({document: {activeElement: input}, UI: {}, loadChoices: async () => {},
    j: async () => [{rid: 'agent1', live: {now}}]});
  c.elements['a-list'] = list;
  vm.runInContext(between('function agentLiveHtml(', 'document.addEventListener("click", async e => {\n  const t = e.target;\n  const rs'), c);
  await c.launches();
  assert.equal(list.innerHTML, 'unsaved editor');
  assert.equal(input.value, 'inkling-mini');
  assert.equal(status.hidden, false);
  assert.match(status.innerHTML, /думает · 21 ток. · 1:01/);
  now = null;
  await c.launches();
  assert.equal(status.hidden, true);
});
test('stopping an answer aborts its request and saves the received text', async () => {
  let signal;
  let waiting;
  const ready = new Promise(resolve => { waiting = resolve; });
  const saved = [], posts = [];
  const c = context({AbortController, TextDecoder, MODEL_CATALOG: new Map(), store: {get: () => null},
    SAY: {reset() {}}, chatsList() {}, renderConv() {},
    post: async (url, body) => { posts.push(url); if(body.messages) saved.push(JSON.parse(JSON.stringify(body.messages))); },
    fetch: async (_url, req) => {
      signal = req.signal;
      let first = true;
      return {ok: true, body: {getReader: () => ({read: async () => {
        if(first){
          first = false;
          const events = [
            {choices: [{delta: {content: 'before', reasoning_content: 'thought'}}]},
            {fujion_tool: {name: 'web_search', args: '{}', sources: [{url: 'https://example.com/'}]}},
            {choices: [{delta: {content: ' after'}}]}
          ];
          return {value: Buffer.from(events.map(event => `data: ${JSON.stringify(event)}\n\n`).join(''))};
        }
        waiting();
        return new Promise((_resolve, reject) => signal.addEventListener('abort', () => reject(signal.reason), {once:true}));
      }})}};
    }});
  Object.assign(c.elements, {'c-send': {}, 'c-stop': {}, 'c-compact': {}, 'c-text': {value: 'test'}, 'c-files': {}, 'c-tts': {value: 'off'}});
  vm.runInContext(between('const chatRuns = new Map();', 'const newConv ='), c);
  vm.runInContext(between('$("c-stop").onclick =', 'const chatBox ='), c);
  const sending = c.send();
  await ready;
  assert.equal(c.elements['c-stop'].hidden, false);
  c.elements['c-stop'].onclick();
  await sending;
  assert.equal(signal.aborted, true);
  assert.equal(c.elements['c-stop'].hidden, true);
  assert.equal(saved.at(-1)[1].content, 'before after');
  assert.deepEqual(saved.at(-1)[1].tools, [{name: 'web_search', args: '{}', sources: [{url: 'https://example.com/'}], at: 6, reasoningAt: 7}]);
  assert.match(saved.at(-1)[1].meta, /остановлено/);
  assert.equal(posts.some(url => url.endsWith('/autotitle')), false);
});
test('literal UI element references resolve to declared elements', () => {
  const ids = new Set([...html.matchAll(/\bid=["']([^"']+)["']/g)].map(m => m[1]));
  const used = [...html.matchAll(/\$\(["']([^"']+)["']\)/g)].map(m => m[1]);
  assert.deepEqual([...new Set(used.filter(id => !ids.has(id)))], []);
});
test('payload uses the latest checkpoint and the originating conversation', () => {
  const c = context();
  vm.runInContext(between('function payload(', 'async function compactNow('), c);
  const pending = {role:'assistant', content:''};
  const own = {msgs:[{role:'user',content:'completed old task'}, {role:'summary',content:'latest state'}, {role:'user',content:'NEW CORRECTION'}, pending]};
  const before = JSON.stringify(own);
  c.C = {msgs:[{role:'user',content:'OTHER CHAT'}]};
  const payload = JSON.parse(JSON.stringify(c.payload(pending, own)));
  assert.equal(payload.compacted, true);
  assert.equal(payload.messages[0].role, 'assistant');
  assert.equal(payload.messages[1].content, 'NEW CORRECTION');
  assert.equal(payload.messages.length, 2);
  assert.equal(JSON.stringify(own), before);
});
test('compaction markers stay at the action, with originals taken from each context boundary', () => {
  const c = context();
  vm.runInContext(between('function webUrl(', 'function renderConv('), c);
  vm.runInContext(between('function renderConv(', 'let estT, OFFN'), c);
  const messages = Array.from({length: 12}, (_, i) =>
    ({role: i % 2 ? 'assistant' : 'user', content: `Message ${i + 1}`, done: true}));
  const first = {role: 'summary', content: 'First summary', covers: 2};
  const second = {role: 'summary', content: 'Second summary', covers: 4, display_after: 11};
  const prior = [...messages.slice(0, 2), first, ...messages.slice(2, 4), second, ...messages.slice(4)];
  c.C.msgs = [...prior, {role: 'assistant', content: '', done: false}];
  c.C.compactionAfter = 12;
  assert.deepEqual(Array.from(c.chatTimeline(c.C).filter(e => e.pending || e.message.role === 'summary'),
    e => e.pending ? [12] : [e.after, e.originalStart, e.index]), [[8, 0, 2], [11, 3, 5], [12]]);
  c.renderConv();
  const pending = c.elements['c-msgs'].innerHTML;
  const positions = ['Message 8', 'First summary', 'Message 9', 'Message 11', 'Second summary', 'Message 12', '>Compaction<']
    .map(text => pending.indexOf(text));
  assert.ok(positions.every((p, i) => p > (positions[i - 1] ?? -1)), pending);
  assert.match(pending, /data-original-start="3" data-original-end="5"/);
  c.C.compactionAfter = null;
  c.C.msgs = [...prior.slice(0, 8), {role: 'summary', content: 'Newest summary', display_after: 12},
    ...prior.slice(8), {role: 'user', content: 'Next message', done: true}];
  c.renderConv();
  const saved = c.elements['c-msgs'].innerHTML;
  assert.doesNotMatch(saved, />Compaction</);
  assert.ok(saved.indexOf('Message 12') < saved.indexOf('Newest summary'));
  assert.ok(saved.indexOf('Newest summary') < saved.indexOf('Next message'));
});
test('sources are clickable HTTP(S) links with escaped URL/title and reply text', () => {
  const c = context();
  vm.runInContext(between('function webUrl(', 'function renderConv('), c);
  vm.runInContext(between('function renderConv(', 'let estT, OFFN'), c);
  c.C.msgs = [{role:'assistant',model:'omni-q4',content:'<script>bad</script>',done:true,tools:[{name:'web_search',args:'test',sources:[{url:'javascript:alert(1)',title:'BAD'}, {url:'https://example.com/?q="x"',title:'<img src=x>'}]}]}];
  c.renderConv(true);
  const output = c.elements['c-msgs'].innerHTML;
  assert.ok(output.includes('href="https://example.com/?q=&quot;x&quot;"'));
  assert.ok(output.includes('&lt;img src=x&gt;'));
  assert.ok(output.includes('&lt;script&gt;bad&lt;/script&gt;'));
  assert.ok(!output.includes('href="javascript:'));
});
test('old chats without event positions keep their links before the answer', () => {
  const c = context();
  vm.runInContext(between('function webUrl(', 'function renderConv('), c);
  const output = c.chatParts({content: 'Old answer', tools: [
    ...Array.from({length:22}, () => ({name:'web_search',sources:[{url:'https://example.com/',title:'Repeated'}]})),
    {name:'read_page',sources:[{url:'https://example.com/#verified',title:'Read page'}]}]}).join('');
  assert.equal((output.match(/<a /g) || []).length, 1);
  assert.ok(output.indexOf('Read page') < output.indexOf('Old answer'));
});
test('search blocks retain their positions as further reasoning and answer text stream in', () => {
  const c = context();
  vm.runInContext(between('function webUrl(', 'function renderConv('), c);
  const message = {content: 'Before.\n\nBetween.\n\n', reasoning: 'Thought A.Thought B.', tools: [
    {name: 'web_search', at: 9, reasoningAt: 10, args: '{"query":"first"}', sources: [{url:'https://first.example/'}]},
    {name: 'read_page', at: 19, reasoningAt: 20, args: '{"url":"https://second.example/a"}', sources: [{url:'https://second.example/a'}]}
  ]};
  const initial = [...c.chatParts(message)];
  message.content += 'After **both**.';
  message.reasoning += 'Final thought.';
  const next = [...c.chatParts(message)];
  assert.deepEqual(next.slice(0, initial.length), initial);
  const html = next.join('');
  const positions = ['Thought A.', 'Before.', 'first.example', 'Thought B.', 'Between.', 'second.example', 'Final thought.', 'After <strong>both</strong>'].map(s => html.indexOf(s));
  assert.ok(positions.every((p, i) => p > (positions[i - 1] ?? -1)), html);
});
test('Markdown supports common chat blocks and renders HTML and unsafe destinations as text', () => {
  const c = context();
  vm.runInContext(between('function webUrl(', 'function renderConv('), c);
  const html = c.chatTextHtml('# Heading\n\n- **bold** and *italic*\n\n```js\nx < 3\n```\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n[good](https://example.com/) [bad](java&#x73;cript:alert(1))\n\n<img onerror=alert(1)> ![alternate](https://example.com/pixel)');
  assert.match(html, /<h1>Heading<\/h1>/);
  assert.match(html, /<li><strong>bold<\/strong> and <em>italic<\/em><\/li>/);
  assert.match(html, /<pre><code class="language-js">x &lt; 3/);
  assert.match(html, /<table>/);
  assert.match(html, /href="https:\/\/example\.com\/" target="_blank" rel="noopener noreferrer"/);
  assert.match(html, /&lt;img onerror=alert\(1\)&gt; alternate/);
  assert.doesNotMatch(html, /<img|href="javascript:|https:\/\/example\.com\/pixel/);
});
test('gallery renders selection, individual recycling and video playback', async () => {
  const c = context({mediaTrash: () => {}, j: async () => [
    {path:'/mnt/f/Pictures/FUJION/x.png',name:'x.png',ts:1,size:10,video:false},
    {path:'/mnt/f/Videos/FUJION/x.mp4',name:'x.mp4',ts:1,size:10,video:true}]});
  vm.runInContext(between('async function gallery(){', 'async function deleteMedia('), c);
  await c.gallery();
  const output = c.elements['m-gallery'].innerHTML;
  assert.equal((output.match(/class="m-select"/g) || []).length, 2);
  assert.equal((output.match(/class="ghost m-del"/g) || []).length, 2);
  assert.ok(output.includes('<video'));
  assert.ok(output.includes('controls preload="metadata"'));
});
