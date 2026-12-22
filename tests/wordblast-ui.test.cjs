// Node 24 + jsdom. Все запросы остаются внутри теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(dir, "wordblast.html"), "utf8");
const script = readFileSync(path.join(dir, "src/wordblast.js"), "utf8");
const words = [
  ["apple", "яблоко", 2], ["paper", "бумага", 0], ["desk", "парта", 3],
  ["eat", "есть", 1], ["sun", "солнце", 2],
].map(([en, ru, idx]) => ({ en, ru, idx, letter: en[idx] }));
const round = { source: "personal", available: 5, win: 10, lose: 5, words };
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t) {
  const virtualConsole = new VirtualConsole();
  const calls = [], errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/wordblast.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  const $ = id => w.document.getElementById(id);
  const key = (key, options = {}) => w.document.dispatchEvent(new w.KeyboardEvent("keydown", { key, ...options }));
  const level = id => w.document.querySelector('[data-level="' + id + '"]').click();
  w.api = (url, { method = "GET" } = {}) => new Promise((resolve, reject) => {
    calls.push({
      method, url,
      async ok(data = round) { resolve(structuredClone(data)); await tick(); },
      async fail(status) { reject(Object.assign(new Error(), { status })); await tick(); },
    });
  });
  assert.ok(w.document.querySelector('script[src="src/wordblast.js"]'));
  runInContext(script, dom.getInternalVMContext(), { filename: "wordblast.js" });
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/games/wordblast?level=1"]]);
  return { $, key, calls, level, rows: $("slots").children, tiles: $("tiles").children };
}

test("Две P расходуются отдельно. За ошибку снимаются очки, буква доступна повторно", async t => {
  const { $, key, calls, rows, tiles } = page(t);
  await calls[0].ok();
  assert.equal($("source").textContent, "My words");
  assert.ok($("demo-note").hidden);
  assert.equal(rows.length, 5);
  assert.equal(tiles.length, 5);
  assert.equal(rows[0].getAttribute("aria-pressed"), "true");
  assert.match(rows[0].textContent, /AP\?LEяблоко/);
  const [p, otherP] = [...tiles].filter(b => b.textContent === "P");
  p.click();
  p.click();
  assert.ok(p.disabled && !otherP.disabled);
  assert.equal($("score").textContent, "10 pts");
  assert.equal(rows[1].getAttribute("aria-pressed"), "true");
  rows[2].click();
  otherP.click();
  assert.equal($("score").textContent, "5 pts");
  assert.ok(!otherP.disabled && !rows[2].disabled);
  assert.equal($("meter").value, 1);
  assert.match($("message").textContent, /Try/);
  key("k");
  key("A");
  key("n");
  key("p");
  assert.equal($("score").textContent, "45 pts");
  assert.equal($("meter").value, 5);
  assert.ok([...tiles, ...rows].every(b => b.disabled));
  assert.ok(!$("next").hidden && $("tiles").hidden);
  key("ArrowDown");
  assert.equal(calls.length, 1);
  $("next").click();
  await calls[1].ok();
  assert.equal($("score").textContent, "0 pts");
  assert.ok([...tiles, ...rows].every(b => !b.disabled));
  assert.ok($("next").hidden && !$("tiles").hidden);
});

test("Стрелки выбирают незаполненные слова по кругу, сочетания клавиш не отвечают", async t => {
  const { $, key, calls, rows } = page(t);
  await calls[0].ok();
  key("ArrowUp");
  assert.equal(rows[4].getAttribute("aria-pressed"), "true");
  key("n", { metaKey: true });
  key("n", { ctrlKey: true });
  key("n", { repeat: true });
  assert.equal($("meter").value, 0);
  key("n");
  assert.equal(rows[0].getAttribute("aria-pressed"), "true");
  key("ArrowUp");
  assert.equal(rows[3].getAttribute("aria-pressed"), "true");
  key("ArrowDown");
  assert.equal(rows[0].getAttribute("aria-pressed"), "true");
});

test("Смена уровня игнорирует запоздалый ответ. Для пробных слов видна ссылка в словарь", async t => {
  const { $, calls, level, key } = page(t);
  level(2);
  level(3);
  assert.equal(calls[1].url, "/api/games/wordblast?level=2");
  assert.equal(calls[2].url, "/api/games/wordblast?level=3");
  await calls[2].ok({ ...round, source: "demo", available: 4, win: 40, lose: 13 });
  await calls[0].ok();
  await calls[1].fail(503);
  assert.ok(!$("round").hidden && $("loading").hidden);
  assert.equal($("source").textContent, "Demo round");
  assert.ok(!$("demo-note").hidden);
  assert.equal($("demo-note").querySelector("a").getAttribute("href"), "vocabulary.html");
  key("p");
  key("n");
  assert.equal($("score").textContent, "27 pts");
});

test("При ошибке словаря можно повторить загрузку, подсказки остаются текстом", async t => {
  const { $, calls, rows } = page(t);
  await calls[0].fail(503);
  assert.ok(!$("retry").hidden && $("round").hidden);
  $("retry").click();
  assert.equal(calls[1].url, calls[0].url);
  await calls[1].ok({ ...round, words: words.map(x => ({ ...x, ru: "<img>" })) });
  assert.equal(rows[0].querySelector(".blast-clue").textContent, "<img>");
  assert.equal(rows[0].querySelector("img"), null);
});
