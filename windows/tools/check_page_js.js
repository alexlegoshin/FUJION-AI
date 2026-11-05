// проверка синтаксиса inline-скриптов страницы: node check_page_js.js <файл.html>
const fs = require("fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const re = /<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g;
let m, n = 0, bad = 0;
while ((m = re.exec(html))) {
  n++;
  try { new Function(m[1].replace(/^\s*import .*$/gm, "")); } catch (e) {
    // top-level await в обычной функции не разрешён — оборачиваем в async
    try { new (Object.getPrototypeOf(async function () {}).constructor)(m[1]); } catch (e2) { bad++; console.log(`скрипт ${n}: ${e2.message}`); }
  }
}
console.log(`скриптов ${n}, с ошибками ${bad}`);
process.exit(bad ? 1 : 0);
