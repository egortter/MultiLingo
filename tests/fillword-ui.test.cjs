// Node 24 + jsdom. Игра получает только карточки вымышленного ученика.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const read = file => readFileSync(path.join(dir, file), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

const entries = [
  ["pear", "груша", 1, 1, "across"],
  ["rain", "дождь", 1, 4, "down"],
  ["lamp", "лампа", 2, 3, "across"],
].map(([word, translation, row, col, direction]) => ({ word, translation, row, col, direction }));
const cards = entries.map(({ word, translation }) => ({ word, translation, meaning: "" }));
const dictionary = { cards, relatives: [{ word: "magpie", translation: "сорока" }] };

function puzzle(saved, size) {
  const grid = Array.from({ length: size }, () => Array(size).fill("X"));
  const words = saved.map(({ word, translation }) => {
    const item = entries.find(entry => entry.word === word);
    const { row, col, direction } = item;
    [...word.toUpperCase()].forEach((letter, i) => {
      if (direction === "across") grid[row][col + i] = letter;
      else grid[row + i][col] = letter;
    });
    return { ...item, translation };
  });
  // Случайный PEAR по диагонали тоже читается, но не является ответом.
  [..."PEAR"].forEach((letter, i) => { grid[4 + i][i] = letter; });
  return { size, rows: grid.map(row => row.join("")), words, available: saved.length, limit: { 8: 6, 10: 10, 12: 14 }[size] };
}

async function page(t, ...responses) {
  const errors = [], calls = [], builds = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(read("fillword.html"), {
    url: "https://multilingo.test/fillword.html", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window, doc = w.document;
  const $ = id => doc.getElementById(id);
  const all = selector => [...doc.querySelectorAll(selector)];
  const cells = () => all("#grid > button[data-index]");
  const answers = () => all("#answers li").map(item => item.textContent);
  const size = n => doc.querySelector('button[data-size="' + n + '"]');
  const cell = (r, c) => doc.querySelector('#grid > button[data-index="' + (builds.at(-1).size * r + c) + '"]');
  function count(n, total = 3) {
    assert.equal($("count").textContent.replace(/\s/g, ""), n + "/" + total);
    assert.equal($("meter").max, total);
    assert.equal($("meter").value, n);
  }
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
    for (const call of calls) assert.deepEqual(call, ["GET", "/api/vocabulary"]);
  });
  const scripts = all("script[src]").map(node => node.getAttribute("src"));
  assert.deepEqual(scripts.filter(src => ["src/api.js", "src/fillword-engine.js", "src/fillword.js"].includes(src)),
    ["src/api.js", "src/fillword-engine.js", "src/fillword.js"]);
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.HTMLElement.prototype.setPointerCapture = w.HTMLElement.prototype.releasePointerCapture = () => {};
  w.eval(read("src/api.js"));
  w.api = async (url, { method = "GET" } = {}) => {
    calls.push([method, url]);
    const response = responses.shift() ?? dictionary;
    if (response instanceof Error) throw response;
    return structuredClone(response);
  };
  w.FillwordEngine = { build(saved, size) {
    builds.push({ saved: structuredClone(saved), size });
    return puzzle(saved, size);
  } };
  w.eval(read("src/fillword.js"));
  await tick();
  assert.equal(calls.length, 1);

  function gesture(first, last, pointerType = "touch", cancel = false) {
    const pointer = (type, over) => {
      const index = Number(over.dataset.index), side = builds.at(-1).size;
      const x = 20 + 40 * (index % side), y = 20 + 40 * Math.floor(index / side);
      doc.elementFromPoint = (px, py) => px === x && py === y ? over : null;
      first.dispatchEvent(new w.PointerEvent(type, {
        pointerType, pointerId: 7, isPrimary: true, clientX: x, clientY: y, button: 0,
        buttons: type === "pointerup" ? 0 : 1, bubbles: true, cancelable: true,
      }));
    };
    pointer("pointerdown", first);
    if (first !== last) pointer("pointermove", last);
    pointer(cancel ? "pointercancel" : "pointerup", last);
    // Совместимый click после pointerup не должен выбирать первую клетку заново.
    if (!cancel) first.dispatchEvent(new w.MouseEvent("click", { bubbles: true, detail: 1 }));
  }
  return { $, all, cells, answers, cell, count, size, gesture, calls, builds, doc };
}

test("В начале 10 × 10, только сохранённые карточки, ответов в разметке нет", async t => {
  const { cells, cell, doc, answers, count, builds } = await page(t);
  assert.deepEqual(builds, [{ size: 10, saved: cards }]);
  assert.equal(cells().length, 100);
  assert.equal(cell(1, 1).textContent.toUpperCase(), "P");
  assert.doesNotMatch(doc.body.innerHTML, /\b(pear|rain|lamp|magpie)\b|груша|дождь|лампа|сорока/i);
  assert.deepEqual(answers(), []);
  count(0);
});

test("Два нажатия открывают перевод. Через найденную клетку можно искать пересечение", async t => {
  const { cell, count, answers, all, calls } = await page(t);
  const pear = () => { cell(1, 1).click(); cell(1, 4).click(); };
  pear();
  assert.match(answers()[0], /pear.*груша/i);
  count(1);
  assert.equal(all("#grid .found").length, 4);
  pear();
  assert.equal(answers().length, 1);
  cell(1, 4).click();
  cell(4, 4).click();
  assert.ok(answers().some(answer => /rain.*дождь/i.test(answer)));
  assert.equal(all("#grid .found").length, 7);
  cell(2, 3).click();
  cell(2, 6).click();
  count(3);
  assert.equal(answers().length, 3);
  assert.equal(all("#game.complete").length, 1);
  assert.equal(all("#grid .found").length, 10);
  assert.equal(calls.length, 1);
});

test("Диагональ, обратное направление и неполное слово не засчитываются", async t => {
  const { cell, all, count, answers, gesture } = await page(t);
  for (const [r1, c1, r2, c2] of [[4, 0, 7, 3], [1, 4, 1, 1], [4, 4, 1, 4], [1, 1, 1, 3]]) {
    gesture(cell(r1, c1), cell(r2, c2));
    count(0);
    assert.deepEqual(answers(), []);
    assert.equal(all("#grid .found").length, 0);
  }
  gesture(cell(1, 1), cell(1, 4));
  count(1);
});

for (const kind of ["touch", "mouse"]) {
  test("Выделение и отмена перетаскивания, " + kind, async t => {
    const { cell, gesture, count, answers } = await page(t);
    gesture(cell(1, 4), cell(4, 4), kind, true);
    count(0);
    gesture(cell(1, 4), cell(4, 4), kind);
    count(1);
    assert.match(answers()[0], /rain.*дождь/i);
    gesture(cell(1, 1), cell(1, 4), kind);
    count(2);
  });
}

test("Два касания без перетаскивания выбирают начало и конец", async t => {
  const { cell, gesture, count } = await page(t);
  gesture(cell(2, 3), cell(2, 3));
  count(0);
  gesture(cell(2, 6), cell(2, 6));
  count(1);
});

test("Клавиатура выделяет слово с помощью стрелок и Enter", async t => {
  const { doc, cell, count, answers } = await page(t);
  const key = value => {
    const target = doc.activeElement;
    const event = new doc.defaultView.KeyboardEvent("keydown", {
      key: value, bubbles: true, cancelable: true,
    });
    if (target.dispatchEvent(event) && value === "Enter") target.click();
  };
  cell(1, 1).focus();
  key("Enter");
  for (let i = 0; i < 3; i++) key("ArrowRight");
  assert.equal(doc.activeElement, cell(1, 4));
  key("Enter");
  count(1);
  assert.match(answers()[0], /pear.*груша/i);
});

test("Смена размера использует тот же словарь, новая игра запрашивает его заново", async t => {
  const updated = [{ ...cards[0], translation: "<img> груша" }];
  const { $, cell, cells, all, calls, count, size, builds, answers } = await page(t, dictionary, { cards: updated });
  for (const n of [8, 12, 10]) {
    cell(1, 1).click();
    cell(1, 4).click();
    count(1);
    size(n).click();
    await tick();
    assert.equal(cells().length, n * n);
    assert.deepEqual(all("#sizes [aria-pressed=true]"), [size(n)]);
    assert.equal(all("#grid .found, #answers li").length, 0);
    assert.deepEqual(builds.at(-1), { size: n, saved: cards });
    count(0);
  }
  assert.equal(calls.length, 1);
  $("restart").click();
  await tick();
  assert.equal(calls.length, 2);
  assert.deepEqual(builds.at(-1).saved, updated);
  count(0, 1);
  cell(1, 1).click();
  cell(1, 4).click();
  assert.ok(answers()[0].includes("<img> груша"));
  assert.equal(all("#answers img").length, 0);
});

test("Пустой словарь не заменяется подсказанными словами", async t => {
  const { $, cells, answers } = await page(t, { ...dictionary, cards: [] });
  assert.equal($("empty").hidden, false);
  assert.equal(cells().length, 0);
  assert.deepEqual(answers(), []);
});

test("После сбоя загрузки можно повторить запрос", async t => {
  const error = Object.assign(new Error("Service unavailable"), { status: 503 });
  const { $, calls, cells, count } = await page(t, error, dictionary);
  assert.equal($("retry").hidden, false);
  assert.equal(cells().length, 0);
  $("retry").click();
  await tick();
  assert.equal(calls.length, 2);
  assert.equal(cells().length, 100);
  count(0);
});
