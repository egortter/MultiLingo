// Node 24 + jsdom. Прогоняем страницу с управляемыми часами и ответами API.
const test = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const path = require("node:path");
const {runInContext} = require("node:vm");
const {JSDOM, VirtualConsole} = require("jsdom");

const dir = path.join(__dirname, "../web_demo/static");
const read = file => readFileSync(path.join(dir, file), "utf8");
const deck = {
  source: "demo", available: 0,
  words: ["apple", "house", "water", "chair", "bread"].map(word =>
    ({word, definition: "Перевод", bank: Array.from(word + "xyz")})),
};

function page(t) {
  const errors = [], calls = [], routes = [];
  const console = new VirtualConsole();
  console.on("jsdomError", err => errors.push(err.message));
  const dom = new JSDOM(read("snake.html"), {
    url: "https://multilingo.test/snake.html", runScripts: "outside-only", virtualConsole: console,
  });
  const w = dom.window;
  const $ = id => w.document.getElementById(id);
  let interval;
  w.setInterval = fn => {
    assert.equal(interval, undefined, "Можно запустить только один таймер");
    interval = fn;
    return 1;
  };
  w.clearInterval = () => { interval = undefined; };
  w.fetch = (url, opts) => new Promise(resolve => {
    assert.equal(opts.credentials, "same-origin");
    calls.push({url, async reply(status, body) {
      resolve(Response.json(body, {status}));
      await new Promise(done => setImmediate(done));
    }});
  });
  for (const file of ["src/api.js", "src/snake-engine.js", "src/snake.js"]) {
    assert.ok(w.document.querySelector('script[src="' + file + '"]'));
    runInContext(read(file), dom.getInternalVMContext(), {filename: file});
    if (file === "src/api.js") w.goToPage = url => routes.push(url);
  }
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  const key = code => w.document.dispatchEvent(new w.KeyboardEvent("keydown", {
    key: code === "Space" ? " " : code, code, cancelable: true, bubbles: true,
  }));
  const tick = () => interval?.();
  const state = () => w.document.querySelector(".arena").dataset.state;
  return {w, $, calls, routes, key, tick, state};
}

test("Из каталога можно перейти в Змейку, у Vocbuster пока нет ссылки", () => {
  const catalog = new JSDOM(read("games.html")).window.document;
  assert.equal(catalog.querySelector("a.game-card").getAttribute("href"), "snake.html");
  assert.equal(catalog.querySelectorAll("a.game-card").length, 1);
  assert.match(catalog.querySelector("section.game-card").textContent, /В разработке/);
  assert.match(read("snake.html"), /href="games.html"/);
});

test("Самостоятельное движение, поворот с клавиатуры, экранная стрелка, пауза и проигрыш", async t => {
  const {w, $, calls, key, tick, state} = page(t);
  assert.equal(calls[0].url, "/api/games/snake");
  await calls[0].reply(200, deck);
  assert.equal(state(), "ready");
  assert.equal($("apples").childElementCount, 8);
  $("hint").click();
  assert.equal($("spelling").textContent, "A");
  const pos = () => $("head").getAttribute("transform");
  const start = pos();
  $("apples").firstChild.dispatchEvent(new w.Event("click", {bubbles:true}));
  tick();
  assert.equal(pos(), start);
  assert.equal(key("ArrowUp"), false);
  tick();
  assert.match(pos(), /180 220/);
  w.document.querySelector('[data-dir="right"]').click();
  tick();
  assert.match(pos(), /220 220/);
  const previous = pos();
  key("Space");
  tick();
  assert.equal(pos(), previous);
  key("Space");
  tick();
  assert.notEqual(pos(), previous);
  w.dispatchEvent(new w.Event("blur"));
  assert.equal(state(), "paused");
  $("action").click();
  for (let i=0; i<20; i++) tick();
  assert.equal(state(), "lost");
  assert.match($("message").textContent, /стену/);
  $("action").click();
  assert.equal(state(), "ready");
  assert.equal(pos(), start);
  assert.equal(calls.length, 1);
});

test("Пять слов, результат, новый раунд без передачи номера ученика", async t => {
  const {w, $, calls, key, tick, state} = page(t);
  // Первое яблоко прямо над змейкой справа. Берём пять слов из одной буквы.
  w.Math.random = () => 6 / 20;
  const words = Array.from("abcde", word => ({word, definition: "<b>буква</b>", bank:[word,"x","y","z"]}));
  await calls[0].reply(200, {source:"personal", available:5, words});
  assert.equal($("source").textContent, "Мои слова");
  assert.equal($("meaning").children.length, 0);
  for (let i=0; i<5; i++) {
    key("ArrowRight");
    tick();
    key("ArrowUp");
    tick();
    tick();
    assert.equal($("score").textContent, "Счёт " + (i + 1));
    assert.equal($("apples").childElementCount, 3);
    assert.equal(state(), i===4 ? "won" : "word");
    $("action").click();
  }
  assert.deepEqual(calls.map(c => c.url), ["/api/games/snake", "/api/games/snake"]);
  await calls[1].reply(200, deck);
  assert.equal(state(), "ready");
});

test("Сбой словаря допускает явный пробный раунд, а без входа нужен сеанс", async t => {
  const {calls, routes, $} = page(t);
  await calls[0].reply(503, {});
  assert.equal($("recovery").hidden, false);
  $("demo").click();
  assert.equal(calls[1].url, "/api/games/snake?demo=true");
  await calls[1].reply(401, {});
  assert.deepEqual(routes, ["auth.html#login"]);
  assert.equal($("match").hidden, true);
});
