// Node 24 + jsdom. Все запросы остаются внутри теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync, existsSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(dir, "vocabulary.html"), "utf8");
const source = readFileSync(path.join(dir, existsSync(path.join(dir, "src/vocabulary.js")) ? "src/vocabulary.js" : "vocabulary.js"), "utf8");
const url = "/api/vocabulary";
const tick = () => new Promise(resolve => setImmediate(resolve));
const card = word => ({ word, meaning: "Meaning of " + word, translation: "Перевод " + word });
const details = word => card(word);

async function page(t, saved, candidates, failOnce = []) {
  const virtualConsole = new VirtualConsole();
  const calls = [], errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/vocabulary.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  delete w.IntersectionObserver;
  const $ = selector => w.document.querySelector(selector);
  const rows = id => Array.from(w.document.querySelectorAll("#" + id + " tr[data-word]"), row => row.dataset.word);
  const row = (id, word) => $("#" + id + ' tr[data-word="' + word + '"]');
  const failed = new Set(failOnce);
  const cards = saved.map(card);
  let relatives = candidates.map((word, i) => ({ word, frequency_rank: 100 - i }));
  let loading = 0;
  w.api = async (endpoint, { method = "GET", body } = {}) => {
    calls.push({ method, endpoint, body: body && JSON.parse(JSON.stringify(body)) });
    if (method === "GET" && endpoint === url) {
      return structuredClone({ cards, relatives });
    }
    if (method === "POST" && endpoint === url + "/details") {
      if (loading++) errors.push("Параллельная загрузка переводов");
      await Promise.resolve();
      loading--;
      if (failed.delete(body.word)) throw new Error("Сбой загрузки перевода");
      return details(body.word);
    }
    if (method === "POST" && endpoint === url) {
      const added = card(body.text);
      cards.push(added);
      relatives = relatives.filter(item => item.word !== added.word);
      return { added: true, card: added };
    }
    errors.push(method + " " + endpoint);
    throw new Error("Неизвестный запрос");
  };
  assert.ok($('script[src="src/vocabulary.js"]'));
  runInContext(readFileSync(path.join(dir, "src/paging.js"), "utf8"), dom.getInternalVMContext(), { filename: "paging.js" });
  runInContext(source, dom.getInternalVMContext(), { filename: "vocabulary.js" });
  await tick();
  assert.deepEqual(calls[0], { method: "GET", endpoint: url, body: undefined });
  return { $, calls, rows, row, w };
}

function checkCells(row, word) {
  const cells = row.querySelectorAll("td");
  assert.equal(cells.length, 3);
  assert.equal(cells[0].querySelector(".entry-word span").textContent, word);
  assert.equal(cells[1].querySelector(".translation").textContent, card(word).translation);
  assert.equal(cells[2].querySelector(".meaning").textContent, card(word).meaning);
}

test("Только три колонки. Сохранённые слова не обращаются к модели", async t => {
  const { row, calls, $ } = await page(t, ["calm"], ["journey"]);
  checkCells(row("words", "calm"), "calm");
  checkCells(row("relatives", "journey"), "journey");
  for (const id of ["vocabulary", "suggestions"]) {
    assert.equal($("#" + id + " thead tr").cells.length, 3);
  }
  assert.equal($(".example, .example-ru"), null);
  assert.deepEqual(calls.slice(1), [
    { method: "POST", endpoint: url + "/details", body: { word: "journey", include_example: false } },
  ]);
});

test("Добавление кандидата обновляет обе таблицы с сервера", async t => {
  const { row, rows, calls } = await page(t, [], ["journey", "time"]);
  assert.deepEqual(rows("words"), []);
  calls.length = 0;
  row("relatives", "journey").querySelector("button[data-add]").click();
  await tick();
  assert.deepEqual(calls.slice(0, 2), [
    { method: "POST", endpoint: url, body: { text: "journey", relative: true } },
    { method: "GET", endpoint: url, body: undefined },
  ]);
  assert.deepEqual(rows("words"), ["journey"]);
  assert.deepEqual(rows("relatives"), ["time"]);
  checkCells(row("words", "journey"), "journey");
});

test("После сбоя можно повторно запросить данные рекомендации", async t => {
  const { row, calls } = await page(t, ["calm"], ["journey"], ["journey"]);
  checkCells(row("words", "calm"), "calm");
  calls.length = 0;
  row("relatives", "journey").querySelector("button[data-retry]").click();
  await tick();
  assert.deepEqual(calls, [
    { method: "POST", endpoint: url + "/details", body: { word: "journey", include_example: false } },
  ]);
  checkCells(row("relatives", "journey"), "journey");
});

test("Страницы обеих таблиц переключаются независимо в обе стороны", async t => {
  const saved = ["apple", "banana", "cat", "dog", "earth", "flower", "garden"];
  const candidates = ["hand", "ice", "journey", "kite", "leaf"];
  const { $, rows, calls } = await page(t, saved, candidates);
  function visible(wordCount, candidateCount, fresh) {
    const words = rows("words"), relatives = rows("relatives");
    assert.equal(words.length, wordCount);
    assert.equal(relatives.length, candidateCount);
    const requested = calls.filter(c => c.endpoint === url + "/details").map(c => c.body.word);
    assert.equal(requested.length, new Set(requested).size);
    assert.ok(requested.every(word => words.includes(word) || relatives.includes(word)));
    assert.ok(fresh.every(word => requested.includes(word)));
    calls.length = 0;
  }
  const firstWords = rows("words"), firstCandidates = rows("relatives");
  visible(5, 3, firstCandidates);
  $("#words-next").click();
  await tick();
  const secondWords = rows("words");
  visible(2, 3, []);
  assert.deepEqual([...firstWords, ...secondWords].sort(), saved);
  assert.deepEqual(rows("relatives"), firstCandidates);
  $("#relatives-next").click();
  await tick();
  visible(2, 2, rows("relatives"));
  assert.deepEqual([...firstCandidates, ...rows("relatives")].sort(), candidates);
  assert.deepEqual(rows("words"), secondWords);

  $("#words-prev").click();
  $("#relatives-prev").click();
  await tick();
  assert.deepEqual(rows("words"), firstWords);
  assert.deepEqual(rows("relatives"), firstCandidates);
  assert.ok($("#words-prev").disabled && $("#relatives-prev").disabled);
  assert.deepEqual(calls, []);
});

test("Листаем таблицу во время обновления словаря после добавления", async t => {
  const { $, w, rows } = await page(t, ["a", "b", "c", "d", "e"], []);
  const update = Promise.withResolvers();
  w.api = () => update.promise;
  w.dispatchEvent(new w.CustomEvent("vocabularychange", { detail: card("f") }));
  $("#words-next").click();
  assert.deepEqual(rows("words"), ["a"]);
  update.resolve({ cards: ["a", "b", "c", "d", "e", "f"].map(card), relatives: [] });
  await tick();
  assert.deepEqual(rows("words"), ["a"]);
  assert.equal($("#words-pages span").textContent, "2 of 2");
  assert.ok($("#words-next").disabled);
});

test("Горизонтальный свайп листает подсказки, вертикальный не меняет страницу", async t => {
  const { $, w, rows } = await page(t, [], ["a", "b", "c", "d"]);
  const swipe = (x, y) => {
    const table = $("#suggestions");
    table.dispatchEvent(Object.assign(new w.Event("touchstart"), {
      touches: [{ clientX: 100, clientY: 100 }],
    }));
    table.dispatchEvent(Object.assign(new w.Event("touchend"), {
      touches: [], changedTouches: [{ clientX: x, clientY: y }],
    }));
  };
  swipe(0, 110);
  assert.deepEqual(rows("relatives"), ["d"]);
  swipe(180, 230);
  assert.deepEqual(rows("relatives"), ["d"]);
  swipe(180, 90);
  assert.deepEqual(rows("relatives"), ["a", "b", "c"]);
});
