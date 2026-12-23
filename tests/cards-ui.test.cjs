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
const journey = { ...first, example: { en: "Our journey took a week.", ru: "Наше путешествие заняло неделю." } };
const calm = { ...second, example: { en: "The sea was calm.", ru: "Море было спокойным." } };
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t) {
  const virtualConsole = new VirtualConsole();
  const calls = [], details = [], errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/cards.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  const $ = id => w.document.getElementById(id);
  const rate = n => w.document.querySelector('[data-level="' + n + '"]').click();
  runInContext(readFileSync(path.join(dir, "src/api.js"), "utf8"), dom.getInternalVMContext(), { filename: "api.js" });
  w.api = (url, { method = "GET", body } = {}) => new Promise((resolve, reject) => {
    const requests = url === "/api/vocabulary/details" ? details : calls;
    requests.push({
      method, url, body: body && JSON.parse(JSON.stringify(body)),
      async ok(data) { resolve(structuredClone(data)); await tick(); },
      async fail(status) { reject(Object.assign(new Error(), { status })); await tick(); },
    });
  });
  assert.ok(w.document.querySelector('script[src="src/cards.js"]'));
  runInContext(readFileSync(path.join(dir, "src/paging.js"), "utf8"), dom.getInternalVMContext(), { filename: "paging.js" });
  runInContext(source, dom.getInternalVMContext(), { filename: "cards.js" });
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/cards"]]);
  assert.equal(details.length, 0);
  return { w, $, rate, calls, details };
}

function checkRequest(request, card) {
  assert.equal(request.method, "POST");
  assert.deepEqual(request.body, { word: card.word, include_example: true });
}

function checkFront($, card) {
  assert.equal($("word").textContent, card.word);
  assert.ok(!$("word").hidden && !$("sentence").hidden);
  assert.equal($("sentence").lang, "en");
  assert.equal($("sentence").textContent, card.example.en);
  assert.ok($("meaning").hidden && $("translation").hidden && $("ratings").hidden);
  assert.ok($("sentence-retry").hidden);
}

function checkBack($, card) {
  assert.equal($("word").textContent, card.word);
  assert.ok($("word").hidden && !$("sentence").hidden);
  assert.ok(!$("translation").hidden && $("meaning").hidden && !$("ratings").hidden);
  if (card.example) {
    assert.equal($("sentence").textContent, card.example.ru);
    assert.equal($("sentence").lang, "ru");
    assert.ok($("sentence-retry").hidden);
  }
  assert.equal($("translation").textContent, card.translation);
  assert.equal($("meaning").textContent, card.meaning);
}

test("Спереди слово и английский пример, на обороте два перевода и четыре оценки", async t => {
  const { $, rate, calls, w, details } = page(t);
  await calls[0].ok({ cards: [first, second], total: 15 });
  assert.equal(details.length, 1);
  checkRequest(details[0], first);
  assert.ok($("translation").hidden && $("meaning").hidden && $("sentence-retry").hidden);
  await details[0].ok(journey);
  checkFront($, journey);
  assert.equal($("progress").max, 2);
  rate(2);
  assert.equal(calls.length, 1);
  $("flip").click();
  checkBack($, journey);
  assert.equal($("ratings").querySelectorAll("button").length, 4);
  rate(1);
  rate(4);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].method, "POST");
  assert.equal(calls[1].url, "/api/cards/answer");
  assert.deepEqual(calls[1].body, { word: first.word, level: 1, duration_seconds: 0 });
  assert.equal($("progress").value, 0);
  assert.equal($("word").textContent, first.word);
  await calls[1].ok({ saved: true });
  assert.equal($("progress").value, 1);
  assert.equal($("word").textContent, second.word);
  assert.equal(w.document.activeElement, $("flip"));
  assert.ok($("ratings").hidden);
  assert.notEqual($("sentence").textContent, journey.example.en);
  checkRequest(details[1], second);
  // Слово можно оценить, пока предложение для него ещё загружается.
  $("flip").click();
  checkBack($, second);
  rate(4);
  assert.deepEqual(calls[2].body, { word: second.word, level: 4, duration_seconds: 0 });
  await calls[2].ok({ saved: true });
  await details[1].ok(calm);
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
    const { $, calls, details } = page(t);
    await calls[0].ok({ total, cards: [] });
    assert.equal(details.length, 0);
    assert.ok($("round").hidden && !$("summary").hidden);
    assert.equal($("next-step").getAttribute("href"), total ? "vocabulary.html" : "lesson.html");
    assert.ok($("progress").hidden);
  });
}

test("После сбоя загрузки можно повторить запрос, данные выводятся как текст", async t => {
  const { $, calls, details } = page(t);
  await calls[0].fail(500);
  assert.ok(!$("retry").hidden);
  $("retry").click();
  await calls[1].ok({ total: 1, cards: [{ ...first, meaning: "<b>text</b>" }] });
  await details[0].ok({ ...journey, meaning: "<b>text</b>", example: { en: "<b>journey</b>", ru: "<b>Путешествие</b>" } });
  assert.equal($("sentence").textContent, "<b>journey</b>");
  assert.equal($("sentence").querySelector("b"), null);
  assert.equal($("sentence").querySelector("strong").textContent, "journey");
  $("flip").click();
  assert.equal($("sentence").textContent, "<b>Путешествие</b>");
  assert.equal($("sentence").children.length, 0);
  $("translation").click();
  assert.ok(!$("meaning").hidden);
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
  assert.deepEqual(calls[1].body, { word: second.word, level: 3, duration_seconds: 0 });
  $("previous").click();
  await calls[1].fail(503);
  assert.equal($("word").textContent, second.word);
  rate(2);
  await calls[2].ok({ saved: true });
  assert.equal($("word").textContent, first.word);
  assert.equal($("progress").value, 1);
  assert.ok($("browse").hidden);
});

test("При возврате на карточку используется текущий запрос, затем готовый пример", async t => {
  const { $, calls, details } = page(t);
  await calls[0].ok({ cards: [first, second], total: 2 });
  $("next").click();
  $("previous").click();
  await tick();
  assert.equal(details.length, 2);
  checkRequest(details[0], first);
  checkRequest(details[1], second);
  await details[0].ok(journey);
  checkFront($, journey);
  // Ответ про calm приходит, когда на экране уже снова journey.
  await details[1].ok(calm);
  checkFront($, journey);
  $("next").click();
  await tick();
  checkFront($, calm);
  $("previous").click();
  await tick();
  checkFront($, journey);
  assert.equal(details.length, 2);
  assert.equal(calls.length, 1);
});

test("Ответ после переворота не открывает лицевую сторону и не мешает оценке", async t => {
  const { $, calls, details, rate } = page(t);
  await calls[0].ok({ cards: [first], total: 1 });
  $("flip").click();
  checkBack($, first);
  assert.equal($("sentence").getAttribute("aria-busy"), "true");
  await details[0].ok(journey);
  checkBack($, journey);
  $("flip").click();
  await tick();
  checkFront($, journey);
  assert.equal(details.length, 1);
  $("flip").click();
  rate(3);
  assert.deepEqual(calls[1].body, { word: first.word, level: 3, duration_seconds: 0 });
  await calls[1].ok({ saved: true });
  assert.ok(!$("summary").hidden);
});

test("При сбое примера повторяется только запрос предложения, карточка остаётся доступна", async t => {
  const { $, calls, details } = page(t);
  await calls[0].ok({ cards: [first], total: 1 });
  await details[0].fail(503);
  assert.equal($("word").textContent, first.word);
  assert.ok(!$("sentence-retry").hidden && $("retry").hidden);
  assert.ok($("translation").hidden && $("meaning").hidden);
  $("sentence-retry").click();
  await tick();
  assert.equal(details.length, 2);
  checkRequest(details[1], first);
  await details[1].ok(journey);
  checkFront($, journey);
  assert.equal(calls.length, 1);
  $("flip").click();
  checkBack($, journey);
});

test("Опоздавшая ошибка предыдущего слова не портит новый пример", async t => {
  const { $, calls, details } = page(t);
  await calls[0].ok({ cards: [first, second], total: 2 });
  $("next").click();
  await tick();
  checkRequest(details[1], second);
  await details[1].ok(calm);
  checkFront($, calm);
  await details[0].fail(503);
  checkFront($, calm);
});

test("При быстром листании запрашивается видимая карточка, а пропущенные не занимают очередь", async t => {
  const { $, calls, details } = page(t);
  const last = { word: "map", translation: "карта", meaning: "a drawing of an area" };
  await calls[0].ok({ cards: [first, second, { word: "trip" }, last], total: 4 });
  $("next").click();
  $("next").click();
  $("next").click();
  assert.equal(details.length, 2);
  assert.equal($("word").textContent, "map");
  await details[0].ok(journey);
  checkRequest(details[2], last);
  await details[1].ok(calm);
  assert.equal(details.length, 3);
  const result = { ...last, example: { en: "The map is on the wall." } };
  await details[2].ok(result);
  checkFront($, result);
});

test("Пустое предложение и ответ для другого слова не попадают на карточку", async t => {
  const { $, calls, details } = page(t);
  await calls[0].ok({ cards: [first], total: 1 });
  await details[0].ok({ ...first, example: { en: "  " } });
  assert.ok(!$("sentence-retry").hidden);
  $("sentence-retry").click();
  await details[1].ok(calm);
  assert.ok(!$("sentence-retry").hidden);
  assert.equal($("word").textContent, first.word);
  assert.ok(!$("sentence").textContent.includes(calm.example.en));
  $("flip").click();
  checkBack($, first);
});

function arrow(w, key, target = w.document, opts = {}) {
  const event = new w.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...opts });
  target.dispatchEvent(event);
  return event.defaultPrevented;
}

test("После последней оценки все слова доступны без повторного выставления оценок", async t => {
  const { w, $, rate, calls, details } = page(t);
  await calls[0].ok({ cards: [first], total: 2 });
  await details[0].ok(journey);
  $("flip").click();
  rate(3);
  assert.ok($("all").disabled);
  await calls[1].ok({ saved: true });
  assert.equal(calls[2].method, "GET");
  assert.equal(calls[2].url, "/api/vocabulary");
  await calls[2].ok({ cards: [first, second], relatives: [{ word: "map" }] });
  assert.ok(!$("round").hidden && $("summary").hidden && $("progress").hidden);
  assert.equal($("due-count").textContent, "0");
  assert.equal($("all-count").textContent, "2");
  assert.equal($("all").getAttribute("aria-pressed"), "true");
  assert.match($("position").textContent, /Review complete/);
  assert.ok($("due").disabled && !$("previous").disabled && !$("next").disabled);
  checkFront($, journey);
  $("flip").click();
  assert.equal($("translation").textContent, journey.translation);
  assert.equal($("meaning").textContent, journey.meaning);
  assert.ok(!$("translation").hidden && $("meaning").hidden && $("ratings").hidden);
  assert.ok($("word").hidden);
  assert.equal($("sentence").textContent, journey.example.ru);
  rate(1);
  $("flip").click();
  checkFront($, journey);
  $("previous").click();
  assert.equal($("word").textContent, second.word);
  await details[1].ok(calm);
  checkFront($, calm);
  $("next").click();
  assert.equal(w.document.activeElement, $("flip"));
  checkFront($, journey);
  assert.equal(calls.length, 3);
  assert.equal(details.length, 2);
});

test("Повторное открытие пустой очереди показывает весь словарь. Стрелки работают без фокуса", async t => {
  const { $, w, calls } = page(t);
  await calls[0].ok({ cards: [], total: 3 });
  assert.equal(calls[1].url, "/api/vocabulary");
  await calls[1].ok({ cards: [first, second, { word: "map" }] });
  assert.equal(w.document.activeElement, w.document.body);
  assert.equal($("word").textContent, first.word);
  assert.ok(arrow(w, "ArrowLeft"));
  assert.equal($("word").textContent, "map");
  assert.ok(arrow(w, "ArrowRight", $("flip")));
  assert.equal($("word").textContent, first.word);
  assert.ok(arrow(w, "ArrowRight", $("next")));
  assert.equal($("word").textContent, second.word);
  const input = w.document.createElement("input");
  w.document.body.append(input);
  assert.ok(!arrow(w, "ArrowLeft", input));
  assert.ok(!arrow(w, "ArrowLeft", w.document.body, { altKey: true }));
  assert.equal($("word").textContent, second.word);
  assert.equal(calls.length, 2);
});

test("Смена режима сохраняет позицию в очереди и не засчитывает свободную практику", async t => {
  const { $, w, rate, calls } = page(t);
  await calls[0].ok({ cards: [first, second], total: 3 });
  arrow(w, "ArrowRight");
  assert.equal($("word").textContent, second.word);
  $("all").click();
  assert.equal(calls[1].url, "/api/vocabulary");
  assert.ok(!arrow(w, "ArrowLeft"));
  await calls[1].ok({ cards: [first, second, { word: "map" }] });
  $("previous").click();
  assert.equal($("word").textContent, "map");
  $("flip").click();
  rate(2);
  assert.equal(calls.length, 2);
  $("due").click();
  assert.equal($("word").textContent, second.word);
  assert.equal($("progress").value, 0);
  assert.ok(!$("progress").hidden && $("ratings").hidden);
  $("flip").click();
  rate(4);
  assert.equal(calls[2].url, "/api/cards/answer");
  assert.deepEqual(calls[2].body, { word: second.word, level: 4, duration_seconds: 0 });
  await calls[2].ok({ saved: true });
  $("all").click();
  assert.equal($("word").textContent, "map");
  assert.equal($("due-count").textContent, "1");
  assert.equal(calls.length, 3);
});

test("Время считается для каждой карточки отдельно, без скрытой вкладки и ожидания оценки", async t => {
  const { w, $, rate, calls } = page(t);
  let now = 0, hidden = false;
  w.performance.now = () => now;
  Object.defineProperty(w.document, "hidden", { get: () => hidden });
  await calls[0].ok({ cards: [first, second], total: 2 });
  now += 3000;
  $("next").click();
  now += 8000;
  $("previous").click();
  hidden = true;
  w.document.dispatchEvent(new w.Event("visibilitychange"));
  now += 50000;
  hidden = false;
  w.document.dispatchEvent(new w.Event("visibilitychange"));
  now += 2000;
  $("flip").click();
  rate(2);
  assert.equal(calls[1].body.duration_seconds, 5);
  now += 60000;
  await calls[1].ok({ saved: true });
  now += 4000;
  $("flip").click();
  rate(3);
  assert.equal(calls[2].body.duration_seconds, 12);
});

test("После сбоя загрузки всех слов можно повторить. Единственная карточка переворачивается без навигации", async t => {
  const { $, w, calls } = page(t);
  await calls[0].ok({ cards: [], total: 1 });
  await calls[1].fail(503);
  assert.match($("status").textContent, /All words/);
  assert.ok(!$("all").disabled);
  $("all").click();
  await calls[2].ok({ cards: [first] });
  assert.ok(!$("round").hidden && $("browse").hidden);
  $("flip").click();
  assert.ok(!arrow(w, "ArrowRight"));
  assert.ok(!$("translation").hidden && $("ratings").hidden);
  assert.equal(calls.length, 3);
});

test("Свайп в свободной практике сбрасывает звук и показывает лицевую сторону", async t => {
  const { $, w, calls, details } = page(t);
  let paused = false;
  w.Audio = class {
    play() {}
    pause() { paused = true; }
  };
  await calls[0].ok({ cards: [], total: 2 });
  await calls[1].ok({ cards: [first, second] });
  $("listen").click();
  $("flip").click();
  assert.equal($("listen").getAttribute("aria-pressed"), "true");
  const swipe = (type, touches, changedTouches) => {
    const event = new w.Event(type, { bubbles: true, cancelable: true });
    Object.assign(event, { touches, changedTouches });
    $("flip").dispatchEvent(event);
  };
  swipe("touchstart", [{ clientX: 220, clientY: 40 }], []);
  swipe("touchend", [], [{ clientX: 60, clientY: 45 }]);
  await details[1].ok(calm);
  assert.ok(paused);
  assert.equal($("listen").getAttribute("aria-pressed"), "false");
  checkFront($, calm);
});

test("Определение по наведению, Tab и касанию не переворачивает карточку и не ставит оценку", async t => {
  const { w, $, calls, details } = page(t);
  await calls[0].ok({ cards: [first, second], total: 2 });
  await details[0].ok(journey);
  const term = $("term");
  assert.equal(term.closest(".flashcard").querySelector("button button"), null);
  const pointer = (node, type, pointerType) => {
    node.dispatchEvent(new w.PointerEvent(type, { pointerType }));
  };
  pointer(term, "pointerenter", "mouse");
  assert.equal($("meaning").textContent, first.meaning);
  assert.ok(!$("meaning").hidden && $("translation").hidden);
  assert.equal(term.getAttribute("aria-expanded"), "true");
  pointer(term.parentElement, "pointerleave", "mouse");
  checkFront($, journey);
  term.focus();
  assert.ok(!$("meaning").hidden);
  arrow(w, "Escape", term);
  checkFront($, journey);
  term.blur();
  pointer(term, "pointerenter", "touch");
  $("word").click();
  pointer(term.parentElement, "pointerleave", "touch");
  assert.ok(!$("meaning").hidden && $("ratings").hidden);
  $("word").click();
  checkFront($, journey);
  $("sentence").click();
  checkBack($, journey);
  $("translation").click();
  assert.ok(!$("meaning").hidden);
  assert.equal($("meaning").textContent, first.meaning);
  $("next").click();
  await details[1].ok(calm);
  checkFront($, calm);
  assert.equal(calls.length, 1);
  assert.equal(details.length, 2);
});

test("Нет перевода примера — открываем новый оригинал без смешивания пар", async t => {
  const { $, calls, details } = page(t);
  await calls[0].ok({ cards: [first], total: 1 });
  const incomplete = { ...first, example: { en: "A long journey.", ru: "  " } };
  await details[0].ok(incomplete);
  checkFront($, incomplete);
  $("flip").click();
  assert.ok(!$("sentence-retry").hidden && $("meaning").hidden);
  assert.equal($("translation").textContent, first.translation);
  assert.match($("sentence").textContent, /No translation/);
  $("sentence-retry").click();
  assert.ok($("translation").hidden && $("ratings").hidden);
  await details[1].ok(journey);
  checkFront($, journey);
  $("flip").click();
  checkBack($, journey);
  assert.equal(details.length, 2);
  assert.equal(calls.length, 1);
});

test("Запоздалый перевод не меняет оборот другой карточки", async t => {
  const { $, calls, details } = page(t);
  await calls[0].ok({ cards: [first, second], total: 2 });
  $("next").click();
  $("flip").click();
  await details[1].ok(calm);
  await details[0].ok(journey);
  checkBack($, calm);
  $("previous").click();
  checkFront($, journey);
  $("flip").click();
  checkBack($, journey);
  assert.equal(details.length, 2);
});
