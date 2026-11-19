// Run actual CUP rendering/state functions in an isolated DOM substitute, without browser automation.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, 'static/index.html'), 'utf8');
function between(start, end){
  const a = html.indexOf(start), b = html.indexOf(end, a);
  assert.ok(a > 0 && b > a, 'CUP function boundaries exist');
  return html.slice(a, b);
}
function context(extra = {}){
  const elements = {'c-mdl': {value: 'omni-q4'}, 'c-web': {checked: true}, 'c-msgs': {scrollHeight: 200, scrollTop: 0, clientHeight: 400}, 'm-gallery': {children: [], innerHTML: ''}};
  const ctx = vm.createContext({$: id => elements[id], elements, C: {id: 'own', msgs: []}, GSIG: '',
    esc: s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])),
    ago: () => 'now', rateBox: () => '', ...extra});
  return ctx;
}
test('offline model disables and clears the opt-in Internet switch', () => {
  const c = context();
  vm.runInContext(between('function chatWebMode(){', '$("c-mdl").addEventListener("change", chatWebMode);'), c);
  for(const model of ['free-qwen', 'free-gemma']){
    c.elements['c-mdl'].value = model; c.elements['c-web'].checked = true;
    c.chatWebMode();
    assert.equal(c.elements['c-web'].disabled, true);
    assert.equal(c.elements['c-web'].checked, false);
  }
  c.elements['c-mdl'].value = 'omni-q4'; c.chatWebMode();
  assert.equal(c.elements['c-web'].disabled, false);
  assert.equal(c.elements['c-web'].checked, false);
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
test('sources are clickable HTTP(S) links with escaped URL/title and reply text', () => {
  const c = context();
  vm.runInContext(between('function sourceLinks(', 'function renderConv('), c);
  vm.runInContext(between('function renderConv(', 'let estT, OFFN'), c);
  c.C.msgs = [{role:'assistant',model:'omni-q4',content:'<script>bad</script>',done:true,tools:[{name:'web_search',args:'test',sources:[{url:'javascript:alert(1)',title:'BAD'}, {url:'https://example.com/?q="x"',title:'<img src=x>'}]}]}];
  c.renderConv(true);
  const output = c.elements['c-msgs'].innerHTML;
  assert.ok(output.includes('href="https://example.com/?q=&quot;x&quot;"'));
  assert.ok(output.includes('&lt;img src=x&gt;'));
  assert.ok(output.includes('&lt;script&gt;bad&lt;/script&gt;'));
  assert.ok(!output.includes('href="javascript:'));
});
test('source footer deduplicates repeated searches and prioritizes read pages', () => {
  const c = context();
  vm.runInContext(between('function sourceLinks(', 'function renderConv('), c);
  const output = c.sourceLinks([
    ...Array.from({length:22}, () => ({name:'web_search',sources:[{url:'https://example.com/',title:'Repeated'}]})),
    {name:'read_page',sources:[{url:'https://example.com/#verified',title:'Read page'}]}]);
  assert.equal((output.match(/<a /g) || []).length, 1);
  assert.ok(output.includes('Read page'));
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
