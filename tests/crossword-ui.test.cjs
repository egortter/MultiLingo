// Node 24 + jsdom. Сетка из eng_games.crossword.make_layout с Random(0).
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const read = file => readFileSync(path.join(dir, file), "utf8");
const words = [
  ["garden", "A place to grow flowers.", "сад", 0, 6, "down"],
  ["train", "A line of vehicles that travels on rails.", "поезд", 1, 4, "across"],
  ["book", "A set of pages bound together.", "книга", 3, 3, "down"],
  ["door", "You open this to enter a room.", "дверь", 3, 6, "across"],
  ["room", "A space inside a building.", "комната", 3, 9, "down"],
  ["house", "A building where people live.", "дом", 4, 2, "across"],
  ["road", "A route for cars.", "дорога", 5, 1, "down"],
  ["work", "A job you do.", "работа", 6, 0, "across"],
].map(([word, definition, translation, row, col, direction], index) =>
  ({ word, definition, translation, row, col, direction, number: index + 1 }));
const round = { source: "personal", available: words.length, words };
const tick = () => new Promise(resolve => setImmediate(resolve));

async function page(t, ...responses) {
  const errors = [], calls = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(read("crossword.html"), {
    url: "https://multilingo.test/crossword.html", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window, doc = w.document;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
    for (const call of calls) assert.deepEqual(call, ["GET", "/api/games/crossword"]);
  });
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.eval(read("src/api.js"));
  w.api = async (url, { method = "GET" } = {}) => {
    calls.push([method, url]);
    const response = responses.shift() ?? round;
    if (response instanceof Error) throw response;
    return structuredClone(response);
  };
  assert.ok(doc.querySelector('script[src="src/crossword.js"]'));
  w.eval(read("src/crossword.js"));
  await tick();
  assert.equal(calls.length, 1);
  const $ = id => doc.getElementById(id);
  const all = selector => [...doc.querySelectorAll(selector)];
  const clue = number => all("#clues .clue")[number - 1];
  const cell = (row, col) => doc.querySelector(`.square[data-row="${row}"][data-col="${col}"]`);
  const key = (key, options = {}) => doc.dispatchEvent(new w.KeyboardEvent("keydown", { key, ...options }));
  const input = data => {
    $("entry").value = data;
    $("entry").dispatchEvent(new w.InputEvent("input", { data, inputType: "insertText", bubbles: true }));
  };
  return { $, all, calls, clue, cell, input, key };
}

test("Одна клетка на пересечении. Повторный клик меняет направление, кнопки меняют подсказку", async t => {
  const { $, all, clue, cell } = await page(t);
  assert.ok(!$("puzzle").hidden && $("demo-note").hidden);
  assert.equal(all(".square").length, 29);
  assert.equal(all("#clues .clue").length, 8);
  assert.equal(all("#answers li").length, 0);
  for (const { number, definition, row, col } of words) {
    assert.ok(clue(number).textContent.includes(definition));
    assert.equal(cell(row, col).querySelector("b").textContent, String(number));
  }
  assert.equal(clue(1).getAttribute("aria-pressed"), "true");
  assert.ok(cell(0, 6).hasAttribute("aria-current"));
  assert.equal(all(".square.selected").length, 6);
  cell(1, 6).click();
  assert.ok(cell(1, 6).hasAttribute("aria-current"));
  cell(1, 6).click();
  assert.equal(clue(2).getAttribute("aria-pressed"), "true");
  assert.equal(all(".square.selected").length, 5);
  $("next").click();
  assert.equal($("definition").textContent, words[2].definition);
  $("previous").click();
  assert.equal($("definition").textContent, words[1].definition);
});

test("Ошибка оставляет слово доступным, исправление открывает перевод и следующую подсказку", async t => {
  const { $, all, clue, cell, key } = await page(t);
  key("x", { metaKey: true });
  key("x", { ctrlKey: true });
  for (const letter of "gardex") key(letter);
  assert.ok($("position").classList.contains("miss"));
  assert.ok(!clue(1).disabled && !$("empty").hidden);
  assert.equal(all("#answers li").length, 0);
  cell(5, 6).click();
  key("N");
  assert.ok(clue(1).disabled && $("empty").hidden);
  assert.equal(all(".square.locked").length, 6);
  assert.equal(clue(2).getAttribute("aria-pressed"), "true");
  assert.match($("answers").textContent, /1\.\s*garden.*сад/i);
  // Вторая буква garden уже открыла A в train.
  for (const letter of "trin") key(letter);
  assert.ok(clue(2).disabled);
  assert.equal(all("#answers li").length, 2);
  assert.equal(all(".square.locked").length, 10);
});

test("Мобильный ввод вне очереди сохраняет номер определения и общую букву", async t => {
  const { $, all, clue, input, cell } = await page(t);
  clue(4).click();
  for (const letter of "Door") input(letter);
  assert.ok(clue(4).disabled);
  assert.match($("answers").textContent, /4\.\s*door.*дверь/i);
  assert.ok(cell(3, 9).classList.contains("locked"));
  clue(5).click();
  for (const letter of "oom") input(letter);
  assert.ok(clue(5).disabled);
  assert.equal(all("#answers li").length, 2);
  assert.equal(all(".square.locked").length, 7);
});

test("После решения поперечного слова Backspace не стирает известную букву", async t => {
  const { clue, cell, key, all } = await page(t);
  clue(5).click();
  cell(4, 9).click();
  for (const letter of "oom") key(letter);
  clue(4).click();
  cell(3, 9).click();
  key("r");
  assert.ok(clue(5).disabled && !clue(4).disabled);
  key("Backspace");
  assert.equal(cell(3, 9).querySelector("span").textContent, "r");
  assert.equal(all(".square.locked[aria-current]").length, 0);
});

test("Одна буква завершает два слова, у каждого свой номер и перевод", async t => {
  const { clue, cell, input, all } = await page(t);
  clue(5).click();
  cell(4, 9).click();
  input("oom");
  clue(4).click();
  input("DOOR");
  assert.ok(clue(4).disabled && clue(5).disabled);
  assert.equal(clue(6).getAttribute("aria-pressed"), "true");
  const answers = all("#answers li").map(item => item.textContent);
  assert.equal(answers.length, 2);
  assert.ok(answers.some(text => /4\.\s*door.*дверь/i.test(text)));
  assert.ok(answers.some(text => /5\.\s*room.*комната/i.test(text)));
});

for (const answer of ["bok", "book"]) {
  test(`Первая O в BOOK уже открыта. Засчитывается ввод ${answer}`, async t => {
    const { clue, key } = await page(t);
    clue(6).click();
    for (const letter of "house") key(letter);
    assert.ok(clue(6).disabled);
    clue(3).click();
    for (const letter of answer) key(letter);
    assert.ok(clue(3).disabled);
  });
}

test("Все восемь ответов появляются один раз, новая игра сбрасывает сетку и переводы", async t => {
  const { $, all, calls, clue, cell, key } = await page(t, round, { ...round, source: "demo", available: 2 });
  for (const { word, number, direction, row, col } of words) {
    clue(number).click();
    for (const [i, letter] of [...word].entries()) {
      const square = direction === "down" ? cell(row + i, col) : cell(row, col + i);
      if (!square.classList.contains("locked")) key(letter);
    }
    assert.ok(clue(number).disabled, word);
  }
  assert.ok($("puzzle").classList.contains("complete"));
  assert.equal(all(".square.locked").length, 29);
  key("Backspace");
  key("x");
  assert.equal(all("#answers li").length, words.length);
  for (const { number, word, translation } of words) {
    const solved = all("#answers li").filter(item => item.textContent.includes(translation));
    assert.equal(solved.length, 1);
    assert.match(solved[0].textContent, new RegExp(`${number}\\.\\s*${word}`, "i"));
  }
  assert.equal(calls.length, 1);
  $("restart").click();
  await tick();
  assert.equal(calls.length, 2);
  assert.ok(!$("puzzle").classList.contains("complete") && !$("demo-note").hidden);
  assert.equal(all(".square.locked, .clue:disabled, #answers li").length, 0);
  assert.equal(clue(1).getAttribute("aria-pressed"), "true");
});

test("После сбоя словаря работает повторная загрузка, разметка в определении остаётся текстом", async t => {
  const error = Object.assign(new Error("Please try again."), { status: 503 });
  const data = structuredClone(round);
  data.words[0].definition = "<img> A place to grow flowers.";
  const { $, calls, clue } = await page(t, error, data);
  assert.ok($("puzzle").hidden && !$("status").hidden && !$("restart").disabled);
  $("restart").click();
  await tick();
  assert.equal(calls.length, 2);
  assert.ok(!$("puzzle").hidden);
  assert.equal($("definition").textContent, data.words[0].definition);
  assert.equal(clue(1).querySelector("img"), null);
});

test("Быстрый ввод HARBOUR и TRAIN подряд с уже открытыми R и T", async t => {
  const layout = [
    ["destination", 0, 6, "down"], ["underground", 0, 11, "down"],
    ["luggage", 1, 0, "across"], ["passport", 1, 9, "down"],
    ["station", 5, 3, "down"], ["harbour", 6, 5, "across"],
    ["train", 8, 3, "across"], ["journey", 10, 2, "across"],
  ].map(([word, row, col, direction], i) => ({ ...words[i], word, row, col, direction }));
  const { clue, key, all } = await page(t, { ...round, words: layout });
  for (const { word, number } of layout) {
    for (const letter of word) key(letter);
    assert.ok(clue(number).disabled, word);
  }
  assert.equal(all("#answers li").length, 8);
});
