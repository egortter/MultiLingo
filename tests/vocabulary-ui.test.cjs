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
const details = word => ({
  ...card(word),
  example: { en: "I know <em>" + word + "</em>.", ru: "Я знаю слово " + word + "." },
});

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
      if (loading++) errors.push("Параллельная загрузка примеров");
      await Promise.resolve();
      loading--;
      if (failed.delete(body.word)) throw new Error("Сбой загрузки примера");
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
  runInContext(source, dom.getInternalVMContext(), { filename: "vocabulary.js" });
  await tick();
  assert.deepEqual(calls[0], { method: "GET", endpoint: url, body: undefined });
  return { $, calls, rows, row };
}

function checkCells(row, word) {
  const cells = row.querySelectorAll("td");
  assert.equal(cells.length, 4);
  const { translation, meaning, example } = details(word);
  for (const [i, text] of [word, translation, meaning, example.en, example.ru].entries()) {
    assert.ok(cells[Math.min(i, 3)].textContent.includes(text), text);
  }
  assert.equal(cells[3].querySelector("em"), null);
}

test("У своих слов и кандидатов есть перевод, определение и двуязычный пример без HTML", async t => {
  const { row, calls } = await page(t, ["calm"], ["journey"]);
  checkCells(row("words", "calm"), "calm");
  checkCells(row("relatives", "journey"), "journey");
  assert.deepEqual(calls.slice(1).sort((a, b) => a.body.word.localeCompare(b.body.word)),
    ["calm", "journey"].map(word => ({ method: "POST", endpoint: url + "/details", body: { word } })));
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

test("Сбой одного примера сохраняет слова и позволяет повторить запрос", async t => {
  const { row, rows, calls } = await page(t, ["calm"], ["journey"], ["calm"]);
  assert.deepEqual(rows("words"), ["calm"]);
  assert.deepEqual(rows("relatives"), ["journey"]);
  assert.ok(row("words", "calm").textContent.includes(card("calm").translation));
  checkCells(row("relatives", "journey"), "journey");
  calls.length = 0;
  row("words", "calm").querySelector("button[data-retry]").click();
  await tick();
  assert.deepEqual(calls, [{ method: "POST", endpoint: url + "/details", body: { word: "calm" } }]);
  checkCells(row("words", "calm"), "calm");
});

test("Страницы переключаются независимо, запрашиваются примеры только видимых строк", async t => {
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
  visible(5, 3, [...firstWords, ...firstCandidates]);
  $("#words-next").click();
  await tick();
  const secondWords = rows("words");
  visible(2, 3, secondWords);
  assert.deepEqual([...firstWords, ...secondWords].sort(), saved);
  assert.deepEqual(rows("relatives"), firstCandidates);
  $("#relatives-next").click();
  await tick();
  visible(2, 2, rows("relatives"));
  assert.deepEqual([...firstCandidates, ...rows("relatives")].sort(), candidates);
  assert.deepEqual(rows("words"), secondWords);
});
