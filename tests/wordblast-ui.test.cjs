// Node 24 + jsdom. Все запросы остаются внутри теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(dir, "wordblast.html"), "utf8");
const script = readFileSync(path.join(dir, "src/wordblast.js"), "utf8");
const words = [
  ["apple", "яблоко", 2], ["paper", "бумага", 0], ["desk", "парта", 3],
  ["eat", "есть", 1], ["sun", "солнце", 2],
].map(([en, ru, idx]) => ({ en, ru, idx, letter: en[idx] }));
const round = { source: "personal", available: 5, win: 10, lose: 5, words };
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t) {
  const virtualConsole = new VirtualConsole();
  const calls = [], errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/wordblast.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  const $ = id => w.document.getElementById(id);
  const fx = { bursts: [], active: false };
  w.WordBlastFX = {
    play(row, points, finale) {
      const index = Array.from($("slots").children).indexOf(row);
      fx.bursts.push([index, points, finale]);
      fx.active = true;
    },
    clear() { fx.active = false; },
  };
  const key = (key, options = {}) => w.document.dispatchEvent(new w.KeyboardEvent("keydown", { key, ...options }));
  const level = id => w.document.querySelector('[data-level="' + id + '"]').click();
  runInContext(readFileSync(path.join(dir, "src/api.js"), "utf8"), dom.getInternalVMContext(), { filename: "api.js" });
  w.api = (url, { method = "GET", body } = {}) => new Promise((resolve, reject) => {
    calls.push({
      method, url, body: body && structuredClone(body),
      async ok(data = round) { resolve(structuredClone(data)); await tick(); },
      async fail(status) { reject(Object.assign(new Error(), { status })); await tick(); },
    });
  });
  assert.ok(w.document.querySelector('script[src="src/wordblast.js"]'));
  runInContext(script, dom.getInternalVMContext(), { filename: "wordblast.js" });
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/games/wordblast?level=1"]]);
  return { w, $, key, calls, level, fx, rows: $("slots").children, tiles: $("tiles").children };
}

test("Отправляем только завершённый набор, без игровых очков и времени скрытой вкладки", async t => {
  const { w, key, calls } = page(t);
  let now = 0, hidden = false;
  w.performance.now = () => now;
  Object.defineProperty(w.document, "hidden", { get: () => hidden });
  const round_id = "a".repeat(32);
  await calls[0].ok({ ...round, round_id });
  now += 4000;
  key("p");
  hidden = true;
  w.document.dispatchEvent(new w.Event("visibilitychange"));
  now += 50000;
  hidden = false;
  w.document.dispatchEvent(new w.Event("visibilitychange"));
  now += 9000;
  for (const letter of "pka") key(letter);
  assert.equal(calls.length, 1);
  key("n");
  key("n");
  assert.equal(calls.length, 2);
  assert.equal(calls[1].url, "/api/games/wordblast/check");
  assert.equal(calls[1].method, "POST");
  assert.deepEqual(calls[1].body, { round_id, letters: "ppkan", first_letters: "ppkan", duration_seconds: 13 });
  await calls[1].ok({ saved: true });
});

test("Первая попытка хранится по слову, независимо от порядка, исправлений и способа ввода", async t => {
  const { $, calls, rows, key, tile, drag } = pointerGame(t);
  await calls[0].ok({ ...round, round_id: "a".repeat(32) });
  drag(tile("P"), rows[4]);
  key("a");
  key("n");
  rows[2].click();
  tile("A").click();
  key("k");
  key("a");
  key("p");
  assert.equal(calls.length, 1);
  key("p");
  assert.equal(calls[1].body.first_letters, "ppaap");
  assert.equal(calls[1].body.letters, "ppkan");
  await calls[1].ok({ saved: true });
  $("next").click();
  const round_id = "b".repeat(32);
  await calls[2].ok({ ...round, round_id });
  for (const letter of "ppkan") key(letter);
  assert.equal(calls[3].body.round_id, round_id);
  assert.equal(calls[3].body.first_letters, "ppkan");
  assert.equal(calls.length, 4);
});

test("Повторная отправка сохраняет исходный ответ и время. Двойной клик не дублирует запрос", async t => {
  const { $, w, calls, key } = page(t);
  let now = 0;
  w.performance.now = () => now;
  Object.defineProperty(w.document, "hidden", { value: false });
  await calls[0].ok({ ...round, round_id: "a".repeat(32) });
  now += 9000;
  for (const letter of "kppkan") key(letter);
  const result = $("message").textContent;
  await calls[1].fail(503);
  const retry = $("message").querySelector("button");
  assert.match(retry.textContent, /Retry/);
  now += 25000;
  retry.click();
  retry.click();
  assert.equal(calls.length, 3);
  assert.equal(calls[1].body.first_letters, "kpkan");
  assert.equal(calls[1].body.duration_seconds, 9);
  assert.deepEqual(calls[2].body, calls[1].body);
  await calls[2].ok({ saved: true });
  assert.equal($("message").textContent, result);
  assert.equal($("message").querySelector("button"), null);
});

test("Поздние подтверждение и отказ не изменяют следующую партию. Истёкшую партию не повторяем", async t => {
  const { $, calls, key, level } = page(t);
  await calls[0].ok({ ...round, round_id: "a".repeat(32) });
  for (const letter of "ppkan") key(letter);
  level(2);
  await calls[2].ok({ ...round, round_id: "b".repeat(32) });
  for (const letter of "ppkan") key(letter);
  $("next").click();
  await calls[4].ok({ ...round, round_id: "c".repeat(32) });
  key("p");
  const playing = $("message").textContent;
  await calls[1].fail(503);
  assert.equal($("message").textContent, playing);
  await calls[3].ok({ saved: true });
  assert.equal($("message").textContent, playing);
  for (const letter of "pkan") key(letter);
  await calls[5].fail(410);
  assert.match($("message").textContent, /expired/);
  assert.equal($("message").querySelector("button"), null);
  assert.equal($("next").hidden, false);
});

test("Две P расходуются отдельно. За ошибку снимаются очки, буква доступна повторно", async t => {
  const { $, key, calls, rows, tiles, fx } = page(t);
  await calls[0].ok();
  assert.equal($("source").textContent, "My words");
  assert.ok($("demo-note").hidden);
  assert.equal(rows.length, 5);
  assert.equal(tiles.length, 5);
  assert.equal(rows[0].getAttribute("aria-pressed"), "true");
  assert.match(rows[0].textContent, /AP\?LEяблоко/);
  const [p, otherP] = [...tiles].filter(b => b.textContent === "P");
  p.click();
  p.click();
  assert.ok(p.disabled && !otherP.disabled);
  assert.deepEqual(fx.bursts, [[0, 10, false]]);
  assert.equal($("score").textContent, "10 pts");
  assert.equal(rows[1].getAttribute("aria-pressed"), "true");
  rows[2].click();
  otherP.click();
  assert.equal($("score").textContent, "5 pts");
  assert.ok(!otherP.disabled && !rows[2].disabled);
  assert.equal($("meter").value, 1);
  assert.match($("message").textContent, /Try/);
  assert.equal(fx.bursts.length, 1);
  key("k");
  key("A");
  key("n");
  key("p");
  assert.equal($("score").textContent, "45 pts");
  assert.deepEqual(fx.bursts, [
    [0, 10, false], [2, 10, false], [3, 10, false], [4, 10, false], [1, 10, true],
  ]);
  assert.equal($("meter").value, 5);
  assert.ok([...tiles, ...rows].every(b => b.disabled));
  assert.ok(!$("next").hidden && $("tiles").hidden);
  key("ArrowDown");
  assert.equal(calls.length, 1);
  assert.ok(fx.active);
  $("next").click();
  assert.ok(!fx.active);
  await calls[1].ok();
  assert.equal($("score").textContent, "0 pts");
  assert.ok([...tiles, ...rows].every(b => !b.disabled));
  assert.ok($("next").hidden && !$("tiles").hidden);
});

test("Стрелки выбирают незаполненные слова по кругу, сочетания клавиш не отвечают", async t => {
  const { $, key, calls, rows } = page(t);
  await calls[0].ok();
  key("ArrowUp");
  assert.equal(rows[4].getAttribute("aria-pressed"), "true");
  key("n", { metaKey: true });
  key("n", { ctrlKey: true });
  key("n", { repeat: true });
  assert.equal($("meter").value, 0);
  key("n");
  assert.equal(rows[0].getAttribute("aria-pressed"), "true");
  key("ArrowUp");
  assert.equal(rows[3].getAttribute("aria-pressed"), "true");
  key("ArrowDown");
  assert.equal(rows[0].getAttribute("aria-pressed"), "true");
});

test("Смена уровня игнорирует запоздалый ответ. Для пробных слов видна ссылка в словарь", async t => {
  const { $, calls, level, key, fx } = page(t);
  level(2);
  level(3);
  assert.equal(calls[1].url, "/api/games/wordblast?level=2");
  assert.equal(calls[2].url, "/api/games/wordblast?level=3");
  await calls[2].ok({ ...round, source: "demo", available: 4, win: 40, lose: 13 });
  await calls[0].ok();
  await calls[1].fail(503);
  assert.ok(!$("round").hidden && $("loading").hidden);
  assert.equal($("source").textContent, "Demo round");
  assert.ok(!$("demo-note").hidden);
  assert.equal($("demo-note").querySelector("a").getAttribute("href"), "vocabulary.html");
  key("p");
  key("n");
  assert.equal($("score").textContent, "27 pts");
  assert.deepEqual(fx.bursts, [[0, 40, false]]);
  level(1);
  assert.ok(!fx.active);
});

test("При ошибке словаря можно повторить загрузку, подсказки остаются текстом", async t => {
  const { $, calls, rows } = page(t);
  await calls[0].fail(503);
  assert.ok(!$("retry").hidden && $("round").hidden);
  $("retry").click();
  assert.equal(calls[1].url, calls[0].url);
  await calls[1].ok({ ...round, words: words.map(x => ({ ...x, ru: "<img>" })) });
  assert.equal(rows[0].querySelector(".blast-clue").textContent, "<img>");
  assert.equal(rows[0].querySelector("img"), null);
});

function pointerGame(t, pointerType = "mouse") {
  const ui = page(t);
  const { $, tiles } = ui;
  const doc = $("slots").ownerDocument;
  const w = doc.defaultView;
  const tile = letter => [...tiles].find(b => b.textContent === letter && !b.disabled);
  const ghost = () => doc.querySelector(".blast-ghost");
  let source;
  function pointer(type, target, x = 70, y = 100, id = 1) {
    doc.elementFromPoint = (px, py) => px === x && py === y ? target : null;
    source.dispatchEvent(new w.PointerEvent(type, {
      bubbles: true, clientX: x, clientY: y, pointerId: id, isPrimary: true, pointerType,
    }));
  }
  function down(button) {
    source = button;
    pointer("pointerdown", button, 20, 350);
  }
  function up(target) {
    pointer("pointerup", target);
    source.dispatchEvent(new w.MouseEvent("click", { bubbles: true, detail: 1 }));
    assert.equal(ghost(), null);
    assert.equal(doc.querySelector(".in-flight, .drop-target, .dragging"), null);
  }
  function drag(button, target) {
    down(button);
    pointer("pointermove", target);
    up(target);
  }
  return { ...ui, w, tile, ghost, pointer, down, up, drag };
}

test("Мышью можно бросить любую плитку на перевод, номер или слово. Промах штрафует ровно один раз", async t => {
  const { $, calls, rows, tile, down, up, pointer, ghost, drag, fx } = pointerGame(t);
  await calls[0].ok();
  const k = tile("K");
  down(k);
  pointer("pointermove", rows[1]);
  assert.equal(ghost().textContent, "K");
  assert.ok(rows[1].classList.contains("drop-target"));
  const clue = rows[2].querySelector(".blast-clue");
  pointer("pointermove", clue);
  assert.ok(rows[2].classList.contains("drop-target"));
  assert.ok(!rows[1].classList.contains("drop-target"));
  up(clue);
  assert.ok(rows[2].disabled && k.disabled);
  assert.equal(rows[2].querySelector(".blast-word").textContent, "DESK");
  assert.equal(rows[2].querySelectorAll(".blast-word > span").length, 4);
  assert.equal($("score").textContent, "10 pts");
  const p = tile("P");
  drag(p, rows[4].querySelector(".blast-number"));
  assert.equal($("score").textContent, "5 pts");
  assert.ok(!p.disabled && !rows[4].disabled);
  assert.equal(rows[4].getAttribute("aria-pressed"), "true");
  drag(p, rows[2]);
  assert.equal($("score").textContent, "5 pts");
  drag(p, rows[1].querySelector(".glyph"));
  assert.ok(rows[1].disabled && p.disabled);
  assert.equal($("score").textContent, "15 pts");
  assert.deepEqual(fx.bursts, [[2, 10, false], [1, 10, false]]);
});

test("Пальцем можно пройти раунд в обратном порядке, в том числе две одинаковые буквы подряд", async t => {
  const { $, calls, rows, tile, drag, fx } = pointerGame(t, "touch");
  await calls[0].ok();
  for (const index of [4, 3, 2, 1, 0]) {
    const source = tile(words[index].letter.toUpperCase());
    drag(source, rows[index].querySelector(".gap"));
    assert.ok(source.disabled && rows[index].disabled);
    assert.equal(fx.bursts.length, 5 - index);
    assert.deepEqual(fx.bursts.at(-1), [index, 10, index === 0]);
  }
  assert.equal($("score").textContent, "50 pts");
  assert.equal($("meter").value, 5);
  assert.ok($("tiles").hidden && !$("next").hidden);
  assert.equal(calls.length, 1);
  $("next").click();
  await calls[1].ok();
  assert.ok([...rows].every(row => !row.disabled));
});

test("Отмена, потеря фокуса и отпускание вне слова не расходуют букву", async t => {
  const { $, calls, rows, w, tile, down, up, pointer, ghost, key, level, fx } = pointerGame(t);
  await calls[0].ok();
  const p = tile("P");
  for (const cancel of [
    () => pointer("pointercancel", rows[0]),
    () => pointer("lostpointercapture", rows[0]),
    () => w.dispatchEvent(new w.Event("blur")),
    () => key("Escape"),
    () => pointer("pointermove", null),
  ]) {
    down(p);
    pointer("pointermove", rows[0]);
    assert.ok(ghost());
    cancel();
    up(null);
    assert.ok(!p.disabled && !rows[0].disabled);
    assert.equal($("meter").value, 0);
  }
  down(p);
  pointer("pointermove", rows[0]);
  level(2);
  assert.equal(ghost(), null);
  await calls[1].ok();
  up(rows[0]);
  assert.equal($("meter").value, 0);
  assert.deepEqual(fx.bursts, []);
});

test("Лёгкое движение при касании остаётся обычным нажатием, второй указатель игнорируется", async t => {
  const { $, calls, rows, tile, down, pointer, ghost, w } = pointerGame(t, "touch");
  await calls[0].ok();
  const p = tile("P");
  down(p);
  pointer("pointermove", rows[4], 20, 60, 2);
  assert.equal(ghost(), null);
  pointer("pointermove", p, 21, 351);
  pointer("pointerup", p, 21, 351);
  p.dispatchEvent(new w.MouseEvent("click", { bubbles: true, detail: 1 }));
  assert.ok(rows[0].disabled);
  assert.equal($("score").textContent, "10 pts");
});
