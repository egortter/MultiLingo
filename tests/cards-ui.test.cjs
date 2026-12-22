// Node 24 + jsdom. Все запросы остаются внутри теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync, existsSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(dir, "cards.html"), "utf8");
const source = readFileSync(path.join(dir, existsSync(path.join(dir, "src/cards.js")) ? "src/cards.js" : "cards.js"), "utf8");
const first = { word: "journey", meaning: "a trip", translation: "путешествие" };
const second = { word: "calm", meaning: "peaceful", translation: "спокойный" };
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t) {
  const virtualConsole = new VirtualConsole();
  const calls = [], errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/cards.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  const $ = id => w.document.getElementById(id);
  const rate = n => w.document.querySelector('[data-level="' + n + '"]').click();
  w.api = (url, { method = "GET", body } = {}) => new Promise((resolve, reject) => {
    calls.push({
      method, url, body: body && JSON.parse(JSON.stringify(body)),
      async ok(data) { resolve(data); await tick(); },
      async fail(status) { reject(Object.assign(new Error(), { status })); await tick(); },
    });
  });
  assert.ok(w.document.querySelector('script[src="src/cards.js"]'));
  runInContext(readFileSync(path.join(dir, "src/paging.js"), "utf8"), dom.getInternalVMContext(), { filename: "paging.js" });
  runInContext(source, dom.getInternalVMContext(), { filename: "cards.js" });
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/cards"]]);
  return { w, $, rate, calls };
}

test("Определение спереди, перевод и четыре оценки только на обороте", async t => {
  const { $, rate, calls, w } = page(t);
  await calls[0].ok({ cards: [first, second], total: 15 });
  assert.equal($("word").textContent, first.word);
  assert.equal($("meaning").textContent, first.meaning);
  assert.equal($("progress").max, 2);
  assert.ok($("translation").hidden && $("ratings").hidden);
  rate(2);
  assert.equal(calls.length, 1);
  $("flip").click();
  assert.ok(!$("ratings").hidden && $("meaning").hidden && !$("translation").hidden);
  assert.equal($("translation").textContent, first.translation);
  assert.equal($("ratings").querySelectorAll("button").length, 4);
  rate(1);
  rate(4);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].method, "POST");
  assert.equal(calls[1].url, "/api/cards/answer");
  assert.deepEqual(calls[1].body, { word: first.word, level: 1 });
  assert.equal($("progress").value, 0);
  assert.equal($("word").textContent, first.word);
  await calls[1].ok({ saved: true });
  assert.equal($("progress").value, 1);
  assert.equal($("word").textContent, second.word);
  assert.equal(w.document.activeElement, $("flip"));
  assert.ok($("ratings").hidden);
  $("flip").click();
  rate(4);
  assert.deepEqual(calls[2].body, { word: second.word, level: 4 });
  await calls[2].ok({ saved: true });
  assert.ok($("round").hidden && !$("summary").hidden);
  assert.match($("summary-text").textContent, /2/);
  assert.equal($("progress").value, 2);
});

test("Ошибка сервера и отсутствие saved не снимают карточку с очереди", async t => {
  const { $, calls, rate } = page(t);
  await calls[0].ok({ cards: [first], total: 3 });
  $("flip").click();
  rate(2);
  await calls[1].fail(503);
  assert.equal($("word").textContent, first.word);
  assert.ok(!$("ratings").disabled);
  assert.match($("status").textContent, /Couldn’t/);
  rate(3);
  await calls[2].ok({ saved: false });
  assert.equal($("progress").value, 0);
  rate(3);
  await calls[3].ok({ saved: true });
  assert.equal($("progress").value, 1);
});

test("409 обновляет список и не засчитывает ответ из другой вкладки", async t => {
  const { $, calls, rate } = page(t);
  await calls[0].ok({ cards: [first, second], total: 2 });
  $("flip").click();
  rate(1);
  await calls[1].fail(409);
  assert.equal(calls[2].method, "GET");
  assert.equal(calls[2].url, "/api/cards");
  rate(2);
  assert.equal(calls.length, 3);
  await calls[2].ok({ cards: [second], total: 2 });
  assert.equal($("progress").value, 0);
  assert.equal($("word").textContent, second.word);
  assert.ok($("ratings").hidden);
});

for (const total of [0, 7]) {
  test("В очереди нет карточек, в словаре " + total, async t => {
    const { $, calls } = page(t);
    await calls[0].ok({ total, cards: [] });
    assert.ok($("round").hidden && !$("summary").hidden);
    assert.equal($("next-step").getAttribute("href"), total ? "vocabulary.html" : "lesson.html");
    assert.ok($("progress").hidden);
  });
}

test("После сбоя загрузки можно повторить запрос, данные выводятся как текст", async t => {
  const { $, calls } = page(t);
  await calls[0].fail(500);
  assert.ok(!$("retry").hidden);
  $("retry").click();
  await calls[1].ok({ total: 1, cards: [{ ...first, meaning: "<b>text</b>" }] });
  assert.equal($("meaning").textContent, "<b>text</b>");
  assert.equal($("meaning").children.length, 0);
  assert.ok($("retry").hidden && !$("round").hidden);
});

test("Карточки перелистываются без оценки, сохраняется только выбранное слово", async t => {
  const { w, $, rate, calls } = page(t);
  await calls[0].ok({ cards: [first, second], total: 2 });
  assert.ok($("previous").disabled);
  $("flip").click();
  $("next").click();
  assert.ok($("ratings").hidden);
  assert.equal($("word").textContent, second.word);
  assert.ok($("next").disabled);
  $("previous").click();
  assert.equal($("word").textContent, first.word);
  $("flip").dispatchEvent(new w.KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
  assert.equal($("word").textContent, second.word);
  assert.equal(calls.length, 1);
  $("flip").click();
  rate(3);
  assert.deepEqual(calls[1].body, { word: second.word, level: 3 });
  $("previous").click();
  await calls[1].fail(503);
  assert.equal($("word").textContent, second.word);
  rate(2);
  await calls[2].ok({ saved: true });
  assert.equal($("word").textContent, first.word);
  assert.equal($("progress").value, 1);
  assert.ok($("browse").hidden);
});
