// Движок эффекта и жизненный цикл слоя. Графический контекст подменён.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");

function scene(t) {
  const dom = new JSDOM(source("wordblast.html"), { runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window, d = w.document;
  t.after(() => w.close());
  const scripts = [...d.scripts].map(script => script.getAttribute("src"));
  assert.deepEqual(scripts.slice(-2), ["src/wordblast-fx.js", "src/wordblast.js"]);
  const style = d.createElement("style");
  style.textContent = source("src/wordblast.css");
  d.head.append(style);
  const preference = new w.EventTarget();
  w.matchMedia = query => {
    assert.equal(query, "(prefers-reduced-motion: reduce)");
    return preference;
  };
  let callback;
  w.requestAnimationFrame = fn => { callback = fn; return 1; };
  w.cancelAnimationFrame = () => { callback = null; };
  const labels = [];
  const ctx = { fillText: text => labels.push(text) };
  for (const name of ["beginPath", "arc", "rect", "roundRect", "stroke", "lineTo", "moveTo", "closePath",
    "clearRect", "save", "restore", "scale", "translate", "rotate", "strokeText", "fill"]) ctx[name] = () => {};
  w.HTMLCanvasElement.prototype.getContext = () => ctx;
  w.innerWidth = 390;
  w.innerHeight = 740;
  w.devicePixelRatio = 3;
  const row = d.createElement("button");
  const word = d.createElement("span");
  word.className = "blast-word";
  word.textContent = "DESK";
  word.getBoundingClientRect = () => ({ left: 32, top: 100, width: 90, height: 24 });
  row.append(word);
  runInContext(source("src/wordblast-fx.js"), dom.getInternalVMContext());
  return {
    w, d, labels, preference, layer: () => d.querySelector("canvas.blast-fx"),
    play: final => w.WordBlastFX.play(row, 20, final),
    draw: elapsed => callback(w.performance.now() + elapsed),
    idle: () => assert.ok(!callback),
  };
}

test("Взрыв показывает очки и буквы, пропускает ввод и сам исчезает", t => {
  const { w, labels, layer, play, draw, idle } = scene(t);
  play(false);
  assert.equal(layer().getAttribute("aria-hidden"), "true");
  assert.equal(w.getComputedStyle(layer()).pointerEvents, "none");
  assert.ok(layer().width * layer().height <= 2000000);
  draw(260);
  assert.deepEqual(labels.sort(), ["+20", "D", "E", "K", "S"]);
  draw(1020);
  assert.equal(layer(), null);
  idle();
});

test("Пятый взрыв длится дольше. Быстрые ответы не копят слои", t => {
  const { w, d, layer, play, draw, idle } = scene(t);
  play(false);
  const first = layer();
  play(true);
  assert.ok(!first.isConnected);
  assert.equal(d.querySelectorAll("canvas").length, 1);
  draw(1020);
  assert.ok(layer());
  w.dispatchEvent(new w.Event("pagehide"));
  assert.equal(layer(), null);
  idle();
});

test("Уменьшение движения прекращает текущий взрыв и отключает следующие", t => {
  const { w, preference, play, layer, idle } = scene(t);
  play(true);
  preference.matches = true;
  preference.dispatchEvent(new w.Event("change"));
  assert.equal(layer(), null);
  play(false);
  assert.equal(layer(), null);
  idle();
});
