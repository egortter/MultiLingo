// Node 24 + jsdom. Управляем ответами словаря вручную, без сетевых запросов.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const script = process.env.MULTILINGO_SELECTION_JS || path.join(dir, "src/selection.js");
const source = readFileSync(script, "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t) {
  const console = new VirtualConsole();
  const calls = [], cards = [], errors = [];
  console.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM("<main><p>London</p><p>journey</p><p>london.</p><p>Big Ben</p></main>", {
    url: "https://multilingo.test/lesson.html", runScripts: "outside-only", virtualConsole: console,
  });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  w.Range.prototype.getBoundingClientRect = () => new w.DOMRect(80, 120, 55, 20);
  w.api = (url, { method, body }) => new Promise((resolve, reject) => {
    calls.push({ url, method, text: body.text, resolve, reject });
  });
  w.addEventListener("vocabularychange", event => cards.push(event.detail));
  runInContext(source, dom.getInternalVMContext(), { filename: "selection.js" });
  const menu = w.document.querySelector(".selection-menu");
  const save = menu.querySelector('[data-action="save"]');
  const translate = menu.querySelector('[data-action="translate"]');
  const message = () => menu.querySelector('[role="status"]').textContent.trim();
  function select(index) {
    const p = w.document.querySelectorAll("main p")[index];
    p.dispatchEvent(new w.Event("pointerdown", { bubbles: true }));
    const range = w.document.createRange();
    range.selectNodeContents(p.firstChild);
    w.getSelection().removeAllRanges();
    w.getSelection().addRange(range);
    w.document.dispatchEvent(new w.Event("selectionchange"));
    assert.equal(menu.hidden, false);
  }
  select(0);
  return { w, select, save, translate, message, calls, cards };
}

test("Повторный клик и повторное выделение London не дублируют добавление", async t => {
  const { calls, cards, save, translate, message, select } = page(t);
  save.click();
  save.click();
  select(1);
  assert.match(message(), /Saving.*London/);
  assert.ok(save.disabled && translate.disabled);
  save.click();
  select(2);
  assert.ok(save.disabled);
  save.click();
  assert.equal(calls.length, 1);
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].url, "/api/vocabulary");
  assert.equal(calls[0].text, "London");
  const card = { word: "london" };
  calls[0].resolve({ added: true, card });
  await tick();
  assert.match(message(), /Word saved/);
  assert.deepEqual(cards, [card]);
  assert.ok(save.disabled && !translate.disabled);
  select(1);
  assert.equal(message(), "");
  assert.equal(save.disabled, false);
});

test("Ответ для London обновляет словарь, не подменяя выделенное journey", async t => {
  const { calls, cards, save, message, select } = page(t);
  save.click();
  select(1);
  calls[0].resolve({ added: false, card: { word: "london" } });
  await tick();
  assert.equal(message(), "");
  assert.equal(save.disabled, false);
  assert.equal(cards.length, 1);
  select(0);
  assert.match(message(), /Already in your dictionary/);
  assert.ok(save.disabled);
});

test("Перевод и добавление не перекрываются, перевод остаётся на экране", async t => {
  const { calls, translate, save, message } = page(t);
  translate.click();
  translate.click();
  save.click();
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/selection/translate");
  calls[0].resolve({ translation: "Лондон" });
  await tick();
  assert.match(message(), /Лондон/);
  save.click();
  assert.equal(calls[1].url, "/api/vocabulary");
  calls[1].resolve({ added: true, card: { word: "london" } });
  await tick();
  assert.match(message(), /Лондон/);
  assert.match(message(), /Word saved/);
});

test("При 429 показываем подсказку и ждём ручного повтора", async t => {
  const { calls, cards, save, message } = page(t);
  save.click();
  calls[0].reject(Object.assign(new Error("busy"), { status: 429 }));
  await tick();
  assert.match(message(), /Please wait/);
  assert.equal(calls.length, 1);
  assert.equal(cards.length, 0);
  assert.equal(save.disabled, false);
  save.click();
  calls[1].resolve({ added: false, card: { word: "london" } });
  await tick();
  assert.match(message(), /Already in your dictionary/);
});

test("Запоздалый перевод не попадает в другое выделение, фразу нельзя добавить", async t => {
  const { calls, translate, save, select, message } = page(t);
  translate.click();
  select(3);
  assert.ok(save.hidden);
  calls[0].resolve({ translation: "Лондон" });
  await tick();
  assert.equal(message(), "");
  save.click();
  assert.equal(calls.length, 1);
  assert.equal(translate.disabled, false);
});

test("После ухода со страницы поздний ответ не обновляет словарь", async t => {
  const { w, calls, save, cards } = page(t);
  save.click();
  w.dispatchEvent(new w.Event("pagehide"));
  calls[0].resolve({ added: true, card: { word: "london" } });
  await tick();
  assert.equal(cards.length, 0);
});
