// Node 24 + jsdom. Настоящие страницы и движок, ручной таймер и ответы API.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const endpoint = "/api/games/snake";
const tick = () => new Promise(resolve => setImmediate(resolve));

// Путь без телепортации. Пятую букву едим на ходу вниз, десятую — влево.
const targets = [[5, 4], [5, 1], [8, 1], [11, 1], [11, 4], [11, 8],
                 [11, 11], [8, 11], [5, 11], [2, 11], [2, 8], [5, 8]];
const paths = ["ruu", "uuu", "rrr", "rrr", "ddd", "dddd", "ddd", "lll", "lll", "lll", "uuu"];
const historyThrough = count => paths.slice(Math.floor((count - 1) / 5) * 5, count).join("");
const cells = index => [targets[index], [14, 1], [8, 8], [14, 11]];
const wordDone = score => ({ status: "word", reason: null, score, next_cells: cells(score) });

function snake($) {
  return {
    body: $("body").getAttribute("points").split(" "),
    head: $("head").getAttribute("transform"),
  };
}

function checkApples($, index) {
  const occupied = new Set(snake($).body);
  const apples = Array.from($("apples").children, g => g.getAttribute("transform"));
  const expected = cells(index).map(([x, y]) => {
    const point = [40 * x + 20, 40 * y + 20];
    assert.ok(!occupied.has(point.join(",")), "Яблоко на змейке");
    return "translate(" + point.join(" ") + ")";
  });
  assert.deepEqual(apples, expected);
}

test("На предельной длине тело не укорачивается и очки продолжают расти", () => {
  const engine = require(path.join(dir, "src/snake-engine.js"));
  const body = [];
  for (let y = 0; y < 12; y++) {
    for (let x = 0; x < 17; x++) body.unshift({ x: y % 2 ? 16 - x : x, y });
  }
  for (let x = 0; x < 4; x++) body.unshift({ x, y: 12 });
  const letters = Array.from({ length: 13 }, (_, i) => [4 + i, 12]);
  const game = engine.create([{ word: "abcdefghij", bank: [..."abcdefghijxyz"], cells: letters }]);
  game.body = body;
  game.score = body.length - 3;
  for (let step = 0; step < 10; step++) {
    engine.tick(game);
    assert.equal(game.body.length, 208);
    assert.equal(game.score, 206 + step);
  }
  assert.equal(game.status, "won");
});

function round(id = "round-1", offset = 0) {
  return {
    round_id: id.padEnd(32, "0"), source: "personal", available: 5,
    words: [..."abcde"].map(word => ({
      word, definition: "Clue " + word, bank: [word, "x", "y", "z"],
      cells: cells(offset), // Координаты остальных слов уточняет сервер после проверки.
    })),
  };
}

async function page(t, data = round()) {
  const calls = [], errors = [], timers = new Map();
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source("snake.html"), {
    url: "https://multilingo.test/snake.html", runScripts: "outside-only", pretendToBeVisual: true, virtualConsole,
  });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  let timer = 0;
  w.setInterval = fn => { timers.set(++timer, fn); return timer; };
  w.clearInterval = id => timers.delete(id);
  const delays = new Map();
  w.setTimeout = fn => { delays.set(++timer, fn); return timer; };
  w.clearTimeout = id => delays.delete(id);
  const blur = () => w.dispatchEvent(new w.Event("blur"));
  function advance() {
    assert.equal(timers.size, 0);
    assert.equal(delays.size, 1);
    const [id, fn] = delays.entries().next().value;
    delays.delete(id);
    fn();
  }
  const idle = () => assert.equal(timers.size + delays.size, 0);
  const $ = id => w.document.getElementById(id);
  const state = () => w.document.querySelector(".arena").dataset.state;
  const key = code => w.document.dispatchEvent(new w.KeyboardEvent("keydown", {
    key: code === "Space" ? " " : code, code, cancelable: true,
  }));
  function move(count = 1) {
    for (let i = 0; i < count; i++) {
      assert.equal(timers.size, 1);
      timers.values().next().value();
    }
  }
  function collect(index = 0) {
    if (state() === "ready") $("action").click();
    const arrows = { u: "ArrowUp", d: "ArrowDown", l: "ArrowLeft", r: "ArrowRight" };
    let previous = index ? paths[index - 1].at(-1) : "r";
    for (const direction of paths[index]) {
      if (direction !== previous) key(arrows[direction]);
      move();
      previous = direction;
    }
  }
  w.api = (url, { method = "GET", body } = {}) => new Promise((resolve, reject) => {
    calls.push({
      method, url, body: structuredClone(body),
      async ok(value) { resolve(structuredClone(value)); await tick(); },
      async fail(status) { reject(Object.assign(new Error(), { status })); await tick(); },
    });
  });
  for (const script of ["src/snake-engine.js", "src/snake.js"]) {
    assert.ok(w.document.querySelector('script[src="' + script + '"]'));
    runInContext(source(script), dom.getInternalVMContext(), { filename: script });
  }
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", endpoint]]);
  await calls[0].ok(data);
  assert.equal(state(), "ready");
  function pending(moves, id = data.round_id) {
    assert.equal(state(), "checking");
    assert.equal(timers.size, 0);
    assert.ok($("action").disabled);
    const count = calls.length;
    key("Space");
    $("action").click();
    assert.equal(state(), "checking");
    assert.equal(calls.length, count);
    const request = calls.at(-1);
    assert.equal(request.method, "POST");
    assert.equal(request.url, endpoint + "/check");
    assert.deepEqual(request.body, { round_id: id.padEnd(32, "0"), moves, endless: true });
    return request;
  }
  return { $, calls, key, state, move, collect, pending, advance, blur, idle };
}

test("Переходы между словами и пятёрками сохраняют всю змейку, направление и счёт", async t => {
  const { $, calls, state, collect, pending, advance, move } = await page(t);
  const initial = snake($);
  for (let i = 1; i <= 11; i++) {
    assert.equal($("progress").textContent, "Word " + i);
    collect(i - 1);
    const before = snake($);
    assert.equal(before.body.length, 3 + i);
    assert.equal(calls.length, i + 1);
    const batch = Math.ceil(i / 5);
    const request = pending(historyThrough(i), "round-" + batch);
    if (i % 5 === 0) {
      await request.ok({ status: "won", reason: null, score: i, next_round: round("round-" + (batch + 1), i) });
    } else {
      await request.ok(wordDone(i));
    }
    assert.equal(state(), "word");
    assert.doesNotMatch($("message").textContent, /you win/i);
    assert.equal($("action").textContent, "Pause");
    advance();
    assert.equal(state(), "playing");
    assert.deepEqual(snake($), before);
    checkApples($, i);
    assert.equal($("score").textContent, "Score " + i);
  }
  move(9); // От (2, 8) к верхней стене, без дополнительного нажатия.
  await pending(historyThrough(11) + "u".repeat(9), "round-3").ok({ status: "lost", reason: "wall", score: 11 });
  assert.equal(state(), "lost");
  $("action").click();
  assert.equal(calls.at(-1).method, "GET");
  await calls.at(-1).ok(round("another"));
  assert.deepEqual(snake($), initial);
  assert.equal($("score").textContent, "Score 0");
  assert.equal($("progress").textContent, "Word 1");
  collect();
  pending("ruu", "another");
});

test("Смена вкладки во время проверки или перехода ставит следующее слово на паузу", async t => {
  const { $, state, collect, pending, blur, key, idle } = await page(t);
  collect();
  const first = pending("ruu");
  const afterFirst = snake($);
  blur();
  await first.ok(wordDone(1));
  assert.equal(state(), "paused");
  assert.deepEqual(snake($), afterFirst);
  assert.equal($("progress").textContent, "Word 2");
  idle();
  key("Space");
  collect(1);
  await pending(historyThrough(2)).ok(wordDone(2));
  assert.equal(state(), "word");
  const afterSecond = snake($);
  blur();
  assert.equal(state(), "paused");
  assert.deepEqual(snake($), afterSecond);
  assert.equal($("progress").textContent, "Word 3");
  idle();
});

test("После сбоя на пятом слове повтор проверки сохраняет змейку и счёт", async t => {
  const { $, state, collect, pending, advance, key, idle } = await page(t);
  for (let i = 1; i <= 4; i++) {
    collect(i - 1);
    await pending(historyThrough(i)).ok(wordDone(i));
    advance();
  }
  collect(4);
  const history = historyThrough(5);
  const before = snake($);
  await pending(history).fail(503);
  assert.equal(state(), "retry");
  idle();
  $("action").click();
  await pending(history).ok({ status: "won", reason: null, score: 5, next_round: round("more", 5) });
  key("Space");
  idle();
  assert.equal(state(), "paused");
  assert.deepEqual(snake($), before);
  assert.equal($("progress").textContent, "Word 6");
  assert.equal($("score").textContent, "Score 5");
  key("Space");
  collect(5);
  await pending(paths[5], "more").ok(wordDone(6));
  advance();
  assert.equal($("progress").textContent, "Word 7");
});

test("После смены слова можно врезаться в тело, выросшее на предыдущих словах", async t => {
  const { $, state, collect, pending, advance, key, move } = await page(t);
  collect();
  await pending("ruu").ok(wordDone(1));
  advance();
  collect(1);
  await pending(historyThrough(2)).ok(wordDone(2));
  // Поворачиваем ещё до старта третьего слова. Голова на (5, 1), тело на (5, 2).
  key("ArrowRight");
  advance();
  move();
  key("ArrowDown");
  move();
  key("ArrowLeft");
  move();
  await pending(historyThrough(2) + "rdl").ok({ status: "lost", reason: "self", score: 2 });
  assert.equal(state(), "lost");
  assert.equal(snake($).body.length, 5);
  assert.match($("message").textContent, /tail/i);
});

test("Ошибка на яблоке отправляет последний шаг, при сбое связи проверка повторяется", async t => {
  const data = round();
  data.words[0].bank = ["x", "a", "y", "z"];
  const { $, state, collect, pending } = await page(t, data);
  collect();
  const first = pending("ruu");
  await first.fail();
  assert.equal(state(), "retry");
  $("action").click();
  const second = pending("ruu");
  assert.notEqual(first, second);
  await second.ok({ status: "lost", reason: "letter", score: 0 });
  assert.equal(state(), "lost");
  assert.match($("message").textContent, /picked up X/i);
});

test("Стена до первой буквы, пауза и недопустимый разворот не добавляют ходов", async t => {
  const { $, calls, key, state, move, pending } = await page(t);
  key("Space");
  move(3);
  key("Space");
  assert.equal(state(), "paused");
  key("Space");
  key("ArrowLeft");
  move(9);
  assert.equal(calls.length, 1);
  move();
  await pending("r".repeat(13)).ok({ status: "lost", reason: "wall", score: 0 });
  assert.equal(state(), "lost");
  assert.match($("message").textContent, /wall/i);
});

test("После трёх букв столкновение с собой сохраняет очки и порядок двух быстрых поворотов", async t => {
  const data = round();
  data.words[0] = {
    word: "bird", definition: "птица", bank: [..."birdxyz"],
    cells: [[5, 4], [8, 4], [11, 4], [14, 4], [2, 1], [8, 8], [14, 11]],
  };
  const { $, calls, key, state, move, collect, pending } = await page(t, data);
  collect();
  key("ArrowRight");
  move(6);
  assert.equal(calls.length, 1);
  key("ArrowDown");
  key("ArrowLeft");
  move(2);
  key("ArrowUp");
  move();
  await pending("ruu" + "r".repeat(6) + "dlu").ok({ status: "lost", reason: "self", score: 3 });
  assert.equal(state(), "lost");
  assert.match($("score").textContent, /\b3\b/);
});

for (const [label, result] of [
  ["Раунд истёк", null],
  ["Сервер вернул другой исход", { status: "won", reason: null, score: 1 }],
  ["При том же исходе сервер вернул другой счёт", { status: "word", reason: null, score: 82 }],
]) {
  test(label + " — игра запрашивает новые слова", async t => {
    const { $, calls, state, collect, pending } = await page(t);
    collect();
    const request = pending("ruu");
    if (result) await request.ok(result);
    else await request.fail(410);
    assert.doesNotMatch($("score").textContent, /82/);
    assert.equal(state(), "expired");
    assert.doesNotMatch($("message").textContent, /you win/i);
    $("action").click();
    assert.deepEqual(calls.map(c => c.method), ["GET", "POST", "GET"]);
    assert.equal(calls[2].url, endpoint);
    await calls[2].ok(round("fresh"));
    assert.equal(state(), "ready");
  });
}
