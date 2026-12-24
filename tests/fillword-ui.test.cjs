// Node 24 + jsdom. Игра получает только карточки вымышленного ученика.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const read = file => readFileSync(path.join(dir, file), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const issue = "/api/games/fillword";
const check = issue + "/check";
const token = "f".repeat(32);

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

function page(t, ...responses) {
  return play(t, url => url === issue ? { round_id: token } : { saved: true }, ...responses);
}

async function play(t, post, ...responses) {
  const errors = [], calls = [], posts = [], builds = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(read("fillword.html"), {
    url: "https://multilingo.test/fillword.html", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window, doc = w.document;
  let now = 0, hidden = false;
  w.performance.now = () => now;
  Object.defineProperty(doc, "hidden", { get: () => hidden });
  const advance = ms => { now += ms; };
  function hide(value) {
    hidden = value;
    doc.dispatchEvent(new w.Event("visibilitychange"));
  }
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
    for (const { url } of posts) assert.ok(url === issue || url === check);
  });
  const scripts = all("script[src]").map(node => node.getAttribute("src"));
  assert.deepEqual(scripts.filter(src => ["src/api.js", "src/fillword-engine.js", "src/fillword.js"].includes(src)),
    ["src/api.js", "src/fillword-engine.js", "src/fillword.js"]);
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.HTMLElement.prototype.setPointerCapture = w.HTMLElement.prototype.releasePointerCapture = () => {};
  w.eval(read("src/api.js"));
  w.api = async (url, { method = "GET", body } = {}) => {
    if (method === "POST") {
      posts.push({ url, body: structuredClone(body) });
      return post(url);
    }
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
  return { $, all, cells, answers, cell, count, size, gesture, calls, posts, builds, doc, advance, hide };
}

test("В начале 10 × 10, только сохранённые карточки, ответов в разметке нет", async t => {
  const { cells, cell, doc, answers, count, builds, posts } = await page(t);
  assert.deepEqual(builds, [{ size: 10, saved: cards }]);
  assert.deepEqual(posts, [{ url: issue, body: {
    rows: puzzle(cards, 10).rows,
    words: entries.map(({ row, col, direction }) => ({ row, col, direction, length: 4 })),
  } }]);
  assert.equal(cells().length, 100);
  assert.equal(cell(1, 1).textContent.toUpperCase(), "P");
  assert.doesNotMatch(doc.body.innerHTML, /\b(pear|rain|lamp|magpie)\b|груша|дождь|лампа|сорока/i);
  assert.deepEqual(answers(), []);
  count(0);
});

test("Два нажатия открывают перевод. Через найденную клетку можно искать пересечение", async t => {
  const { cell, count, answers, all, calls, posts, advance, hide } = await page(t);
  const pear = () => { cell(1, 1).click(); cell(1, 4).click(); };
  advance(4000);
  pear();
  hide(true);
  advance(24000);
  hide(false);
  advance(2000);
  assert.match(answers()[0], /pear.*груша/i);
  count(1);
  assert.equal(all("#grid .found").length, 4);
  pear();
  assert.equal(answers().length, 1);
  cell(1, 4).click();
  cell(4, 4).click();
  assert.ok(answers().some(answer => /rain.*дождь/i.test(answer)));
  assert.equal(all("#grid .found").length, 7);
  await tick();
  assert.equal(posts.length, 1);
  cell(0, 0).click();
  cell(1, 1).click();
  cell(2, 3).click();
  cell(2, 6).click();
  count(3);
  assert.equal(answers().length, 3);
  assert.equal(all("#game.complete").length, 1);
  assert.equal(all("#grid .found").length, 10);
  assert.equal(calls.length, 1);
  pear();
  await tick();
  assert.deepEqual(posts.slice(1), [{ url: check, body: {
    round_id: token, paths: [[11, 14], [14, 44], [23, 26]], duration_seconds: 6,
  } }]);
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
  const { $, cell, cells, all, calls, posts, count, size, builds, answers } = await page(t, dictionary, { cards: updated });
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
  assert.deepEqual(posts.map(p => [p.url, p.body.rows.length]),
    [10, 8, 12, 10, 10].map(n => [issue, n]));
  assert.deepEqual(builds.at(-1).saved, updated);
  count(0, 1);
  cell(1, 1).click();
  cell(1, 4).click();
  assert.ok(answers()[0].includes("<img> груша"));
  assert.equal(all("#answers img").length, 0);
  await tick();
  assert.equal(posts.at(-1).url, check);
});

test("Пустой словарь не заменяется подсказанными словами", async t => {
  const { $, cells, answers, posts } = await page(t, { ...dictionary, cards: [] });
  assert.deepEqual(posts, []);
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

test("Ответ для решённого поля приходит после смены размера и не меняет новую игру", async t => {
  const first = Promise.withResolvers();
  let board = 0;
  const { $, cell, size, posts, advance, count } = await play(t, url => {
    if (url === issue) return board++ ? { round_id: token } : first.promise;
    throw new Error("Offline");
  }, { cards: cards.slice(0, 1) });
  advance(3000);
  cell(1, 1).click();
  cell(1, 4).click();
  count(1, 1);
  size(8).click();
  advance(6000);
  const prompt = $("message").textContent;
  const old = "a".repeat(32);
  first.resolve({ round_id: old });
  await tick();
  assert.deepEqual(posts[2], { url: check, body: {
    round_id: old, duration_seconds: 3, paths: [[11, 14]],
  } });
  count(0, 1);
  assert.equal($("message").textContent, prompt);
  cell(1, 1).click();
  cell(1, 4).click();
  await tick();
  assert.deepEqual(posts[3], { url: check, body: {
    round_id: token, duration_seconds: 6, paths: [[9, 12]],
  } });
});

for (const failed of [issue, check]) {
  test("Повтор после сбоя " + failed + " сохраняет время и не дублирует попытку", async t => {
    let fail = true;
    const { $, cell, posts, advance } = await play(t, url => {
      if (url === failed && fail) {
        fail = false;
        throw new Error("Offline");
      }
      return url === issue ? { round_id: token } : { saved: true };
    }, { cards: cards.slice(0, 1) });
    advance(5000);
    cell(1, 1).click();
    cell(1, 4).click();
    await tick();
    const retry = $("message").querySelector("button");
    assert.ok(retry);
    advance(30000);
    retry.click();
    retry.click();
    await tick();
    assert.deepEqual(posts.map(p => p.url), [issue, failed, check]);
    const retried = posts.filter(p => p.url === failed);
    assert.deepEqual(retried[0], retried[1]);
    assert.deepEqual(posts[2].body, { round_id: token, duration_seconds: 5, paths: [[11, 14]] });
    assert.equal($("message").querySelector("button"), null);
    assert.match($("message").textContent, /all words found/i);
  });
}

test("Истёкшее поле нельзя отправить повторно", async t => {
  const { $, cell } = await play(t, url => {
    if (url === issue) return { round_id: token };
    throw Object.assign(new Error("Expired"), { status: 410 });
  }, { cards: cards.slice(0, 1) });
  cell(1, 1).click();
  cell(1, 4).click();
  await tick();
  assert.match($("message").textContent, /expired/);
  assert.equal($("message").querySelector("button"), null);
});
