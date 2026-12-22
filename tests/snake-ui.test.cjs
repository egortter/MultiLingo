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

function round(id = "round-1") {
  return {
    round_id: id.padEnd(32, "0"), source: "personal", available: 5,
    words: [..."abcde"].map(word => ({
      word, definition: "Clue " + word, bank: [word, "x", "y", "z"],
      cells: [[5, 4], [2, 1], [8, 8], [14, 11]],
    })),
  };
}

async function page(t, data = round()) {
  const calls = [], errors = [], timers = new Map();
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source("snake.html"), {
    url: "https://multilingo.test/snake.html", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  let timer = 0;
  w.setInterval = fn => { timers.set(++timer, fn); return timer; };
  w.clearInterval = id => timers.delete(id);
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
  function collect() {
    $("action").click();
    move();
    key("ArrowUp");
    move(2);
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
    assert.deepEqual(request.body, { round_id: id.padEnd(32, "0"), moves });
    return request;
  }
  return { $, calls, key, state, move, collect, pending };
}

test("Все пять слов требуют подтверждения, сервер получает выполненные ходы с начала партии", async t => {
  const { $, calls, state, collect, pending } = await page(t);
  for (let i = 1; i <= 5; i++) {
    collect();
    assert.equal(calls.length, i + 1);
    const request = pending("ruu".repeat(i));
    assert.doesNotMatch($("message").textContent, /you win/i);
    const status = i === 5 ? "won" : "word";
    await request.ok({ status, reason: null, score: i });
    assert.equal(state(), status);
    if (i < 5) $("action").click();
  }
  assert.match($("score").textContent, /\b5\b/);
  $("action").click();
  assert.equal(calls.at(-1).method, "GET");
  await calls.at(-1).ok(round("another"));
  collect();
  pending("ruu", "another");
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
