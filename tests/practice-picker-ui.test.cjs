// Node 24 + jsdom. Все аудиозаписи и ответы сервера подставляются в памяти.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

const listening = ["1-101", "1-202", "2-303"].map(id => {
  const [block, number] = id.split("-");
  return { id, number, block, instruction: "Listen.", questions: [],
    statements: Array.from({ length: 7 }, (_, i) => "Statement " + number + "/" + i) };
});
const listeningSets = [
  ["1-4912", "2-4920", "3-9-4910"],
  ["1-4915", "2-4930", "3-9-4916"],
  ["1-4922", "2-4946", "3-9-4921"],
  ["1-4957", "2-4958", "3-9-4939"],
  ["1-4960", "2-4961", "3-9-4956"],
  ["1-4963", "2-8884", "3-9-4962"],
  ["1-4983", "2-15936", "3-9-6133"],
  ["1-28064", "2-28065", "3-9-32700"],
  ["1-40806", "2-89973", "3-9-90046"],
];
// Сервер может отдавать задания в произвольном порядке.
const bank = listeningSets.flat().reverse().map(id => {
  const block = id.slice(0, id.lastIndexOf("-")), number = id.slice(id.lastIndexOf("-") + 1);
  return {
    id, block, number, instruction: "Listen to " + id,
    statements: block === "3-9" ? [] : Array.from({ length: 7 }, (_, i) => "Statement " + (i + 1)),
    questions: block !== "3-9" ? [] : Array.from({ length: 7 }, (_, i) => ({
      text: "Question " + (i + 3), options: ["First", "Second", "Third"],
    })),
  };
});
const speaking = [
  { id: 101, title: "Музыка" }, { id: 202, title: "School trips" }, { id: 303, title: "Films" },
].map(item => ({ ...item, questions: Array.from({ length: 5 }, (_, i) => item.id + " question " + (i + 1)) }));
const complete = [1, 2, 3, 4, 5];
const history = { listening: { "1-101": { score: 5, total: 6 } },
  speaking: { 101: complete, 202: [1, 2] } };

async function page(t, name, { hash = "", previous = history, random = 0, submit, storage = {}, sets = listening } = {}) {
  const errors = [], calls = [];
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source(name + ".html"), {
    runScripts: "outside-only", url: "https://multilingo.test/" + name + ".html" + hash, virtualConsole,
  });
  const w = dom.window, doc = w.document;
  const get = id => doc.getElementById(id);
  w.HTMLDialogElement.prototype.showModal ??= function () { this.open = true; };
  w.HTMLDialogElement.prototype.close ??= function () {
    this.open = false;
    this.dispatchEvent(new w.Event("close"));
  };
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
    assert.deepEqual(calls.filter(call => call[1] === "/api/practice/history"), [["GET", "/api/practice/history"]]);
  });
  for (const [key, value] of Object.entries(storage)) w.sessionStorage.setItem(key, value);
  w.Math.random = () => random;
  w.scrollTo = w.HTMLElement.prototype.scrollIntoView = () => {};
  w.HTMLMediaElement.prototype.load = w.HTMLMediaElement.prototype.pause = () => {};
  w.URL.createObjectURL = () => "blob:test";
  w.URL.revokeObjectURL = () => {};
  w.navigator.mediaDevices = { getUserMedia: async () => ({ getTracks: () => [] }) };
  w.MediaRecorder = class {
    constructor(stream) { this.stream = stream; }
    start() { this.state = "recording"; }
    stop() {
      this.ondataavailable({ data: new w.Blob(["speech"], { type: "audio/webm" }) });
      this.onstop();
    }
  };
  w.fetch = async (url, options = {}) => {
    const method = options.method ?? "GET";
    const call = [method, url];
    if (method === "POST") call.push(url.includes("/transcribe?")
      ? options.headers?.["X-Practice-Draft"] : JSON.parse(options.body).draft_key);
    calls.push(call);
    if (url === "/api/practice/history") return previous
      ? Response.json(previous) : Response.json({}, { status: 503 });
    if (url === "/api/listening") return Response.json(sets);
    if (url === "/api/speaking/interviews") return Response.json(speaking);
    if (url.includes("/audio/")) return new Response(null, { status: 503 });
    if (method === "POST") {
      if (submit) return submit(url, options);
      if (url.startsWith("/api/speaking/transcribe?")) return Response.json({ text: "My answer", ticket: "ticket" });
      if (url === "/api/speaking/feedback") return Response.json({ feedback: "80/100" });
    }
    errors.push("Unexpected request " + method + " " + url);
    return new Response(null, { status: 500 });
  };
  const scripts = [...doc.querySelectorAll("script[src]")].map(node => node.getAttribute("src"));
  assert.ok(scripts.indexOf("src/practice-picker.js") >= 0);
  assert.ok(scripts.indexOf("src/practice-picker.js") < scripts.indexOf("src/" + name + ".js"));
  for (const script of ["api", "practice-picker", name, "selection"]) {
    runInContext(source("src/" + script + ".js"), dom.getInternalVMContext(), { filename: script + ".js" });
  }
  await tick();
  assert.equal(get(name === "listening" ? "workbook" : "speaking").hidden, false);
  const dialog = get("practice-library");
  assert.ok(dialog instanceof w.HTMLDialogElement);
  const rows = () => [...get("practice-list").querySelectorAll("button[data-id]")].filter(b => !b.closest("[hidden]"));
  const ids = () => rows().map(b => b.dataset.id).sort();
  const current = () => rows().filter(b => b.getAttribute("aria-current") === "true").map(b => b.dataset.id);
  const open = () => {
    get("browse").click();
    assert.equal(dialog.open, true);
  };
  const filter = value => {
    const button = doc.querySelector('button[data-filter="' + value + '"]');
    button.click();
    assert.equal(button.getAttribute("aria-pressed"), "true");
  };
  const search = text => {
    get("practice-search").value = text;
    get("practice-search").dispatchEvent(new w.Event("input", { bubbles: true }));
  };
  function progress(n) {
    const total = name === "listening" ? sets.length : speaking.length;
    assert.deepEqual(get("progress").textContent.match(/\d+/g)?.map(Number), [n, total]);
  }
  async function switchTo(button) {
    button.click();
    // В Listening выбор меняет хеш. Событие hashchange приходит следующим тактом.
    await new Promise(resolve => w.setTimeout(resolve, 0));
  }
  return { w, get, dialog, calls, rows, ids, current, open, search, filter, progress, switchTo };
}

for (const name of ["listening", "speaking"]) {
  const listen = name === "listening";
  const [first, second, third] = (listen ? listening : speaking).map(item => String(item.id));
  const active = ui => listen ? ui.w.location.hash.slice(1) : ui.get("question").textContent.split(" ")[0];

  test(name + " выбирает из незавершённых, случайная смена не повторяет текущий вариант", async t => {
    const a = await page(t, name, { random: 0 });
    const b = await page(t, name, { random: 0.999 });
    assert.deepEqual([active(a), active(b)].sort(), [second, third]);
    for (const ui of [a, b]) {
      ui.progress(1);
      const before = active(ui);
      await ui.switchTo(ui.get("shuffle"));
      assert.notEqual(active(ui), before);
      assert.equal(active(ui), before === second ? third : second);
    }
  });

  test(name + " показывает текущий вариант, ищет по номеру, фильтрует историю и открывает выбранное", async t => {
    const ui = await page(t, name);
    ui.open();
    assert.deepEqual(ui.ids(), [first, second, third]);
    assert.deepEqual(ui.current(), [active(ui)]);
    assert.equal(ui.get("practice-warning").hidden, true);
    ui.filter("done");
    assert.deepEqual(ui.ids(), [first]);
    ui.filter("todo");
    assert.deepEqual(ui.ids(), [second, third]);
    ui.search("101");
    assert.deepEqual(ui.ids(), []);
    assert.equal(ui.get("practice-empty").hidden, false);
    ui.filter("all");
    assert.deepEqual(ui.ids(), [first]);
    assert.equal(ui.get("practice-empty").hidden, true);
    if (!listen) {
      ui.search("sChOoL");
      assert.deepEqual(ui.ids(), [second]);
      ui.search("Music");
      assert.deepEqual(ui.ids(), [first]);
    }
    await ui.switchTo(ui.rows()[0]);
    assert.equal(ui.dialog.open, false);
    assert.equal(active(ui), first);
    if (!listen) assert.equal(ui.get("question").textContent, "101 question 1");
    assert.match(ui.get("practice-title").textContent, listen ? /Matching|Who said what/i : /Music/i);
    assert.equal(ui.calls.filter(([method]) => method === "POST").length, 0);
  });

  test(name + " открывает пройденные задания по счётчику и сбрасывает поиск при новом открытии", async t => {
    const ui = await page(t, name);
    ui.get("progress").click();
    assert.ok(ui.dialog.open);
    assert.deepEqual(ui.ids(), [first]);
    assert.equal(ui.dialog.querySelector('[data-filter="done"]').getAttribute("aria-pressed"), "true");
    ui.search("nonexistent");
    assert.deepEqual(ui.ids(), []);
    ui.get("practice-close").click();
    assert.ok(!ui.dialog.open);
    ui.open();
    assert.equal(ui.get("practice-search").value, "");
    assert.deepEqual(ui.ids(), [first, second, third]);
  });

  test(name + " при ошибке истории сохраняет доступ к каждому варианту", async t => {
    const ui = await page(t, name, { previous: null });
    assert.equal(ui.get("practice-warning").hidden, false);
    ui.open();
    assert.deepEqual(ui.ids(), [first, second, third]);
    const other = ui.rows().find(row => row.dataset.id !== active(ui));
    await ui.switchTo(other);
    assert.equal(active(ui), other.dataset.id);
  });

  test(name + " оставляет доступными все варианты, когда всё пройдено", async t => {
    const previous = {
      listening: { ...history.listening, "1-202": { score: 0, total: 6 }, "2-303": { score: 7, total: 7 } },
      speaking: { 101: complete, 202: complete, 303: complete },
    };
    const ui = await page(t, name, { previous });
    ui.progress(3);
    const before = active(ui);
    await ui.switchTo(ui.get("shuffle"));
    assert.notEqual(active(ui), before);
    ui.open();
    ui.filter("done");
    assert.deepEqual(ui.ids(), [first, second, third]);
    ui.filter("todo");
    assert.deepEqual(ui.ids(), []);
  });
}

const parts = ui => [...ui.get("blocks").querySelectorAll("button[data-id]")];

function selectText(ui, node, text, pointerType = "mouse", detail = 1) {
  const { w } = ui;
  assert.ok(node && !node.closest("button"), "Текст можно выделять вне кнопки ответа");
  w.Range.prototype.getBoundingClientRect = () => new w.DOMRect(80, 120, 55, 20);
  const start = node.textContent.indexOf(text);
  assert.notEqual(start, -1);
  const pointer = type => node.dispatchEvent(new w.PointerEvent(type, { bubbles: true, pointerType, detail }));
  pointer("pointerdown");
  const range = w.document.createRange();
  range.setStart(node.firstChild, start);
  range.setEnd(node.firstChild, start + text.length);
  w.getSelection().removeAllRanges();
  w.getSelection().addRange(range);
  w.document.dispatchEvent(new w.Event("selectionchange"));
  pointer("pointerup");
  pointer("click");
  const menu = w.document.querySelector(".selection-menu");
  assert.ok(!menu.hidden);
  return action => menu.querySelector('[data-action="' + action + '"]');
}

test("Listening · слово из отмеченного ответа можно озвучить, перевести и сохранить, не меняя говорящего", async t => {
  const sets = structuredClone(bank);
  sets.find(item => item.id === "1-4957").statements[3] = "A wise attitude to basic earth supplies.";
  const requests = [];
  const ui = await page(t, "listening", { sets, hash: "#1-4957", submit(url, options) {
    requests.push([url, JSON.parse(options.body).text]);
    if (url === "/api/selection/audio") return new Response(new Uint8Array(0));
    if (url === "/api/selection/translate") return Response.json({ translation: "отношение" });
    if (url === "/api/vocabulary") return Response.json({ added: true, card: { word: "attitude" } });
    throw new Error(url);
  } });
  const { w, get } = ui;
  const row = () => get("rows").children[3];
  const played = [], paused = [];
  w.HTMLMediaElement.prototype.play = async function () { played.push(this); };
  w.HTMLMediaElement.prototype.pause = function () { paused.push(this); };
  row().querySelector(".match").click();
  assert.equal(get("filled").textContent, "Speaker B");
  row().querySelector(".read").click();
  const action = selectText(ui, row().querySelector(".answer-text"), "attitude");
  assert.deepEqual(requests, []);
  action("audio").click();
  await tick();
  assert.ok(paused.includes(played[0]) && paused.includes(get("track")));
  assert.equal(played.length, 2);
  action("translate").click();
  await tick();
  assert.equal(w.document.querySelector(".selection-translation").textContent, "отношение");
  action("save").click();
  await tick();
  assert.deepEqual(requests, [
    ["/api/selection/audio", "attitude"], ["/api/selection/translate", "attitude"], ["/api/vocabulary", "attitude"],
  ]);
  assert.equal(row().querySelector(".speaker").textContent, "A");
  assert.equal(get("filled").textContent, "Speaker B");
  assert.equal(get("check").textContent, "Check · 1 of 6");
});

test("Listening · двойной щелчок выделяет слово, одиночный выбирает ответ", async t => {
  const ui = await page(t, "listening", { sets: bank, hash: "#1-4957" });
  const { w, get } = ui;
  const label = get("rows").querySelector(".answer-text");
  const click = () => label.dispatchEvent(new w.MouseEvent("click", { bubbles: true, detail: 1 }));
  click();
  selectText(ui, label, "Statement", "mouse", 2);
  await new Promise(resolve => w.setTimeout(resolve, 400));
  assert.equal(get("filled").textContent, "Speaker A");
  w.getSelection().collapse(label.firstChild, 0);
  click();
  await new Promise(resolve => w.setTimeout(resolve, 400));
  assert.equal(get("filled").textContent, "Speaker B");
});

test("Listening · выделение в диалоге, вопросах и вариантах после проверки", async t => {
  const ui = await page(t, "listening", { sets: bank, hash: "#2-4958", submit(url, options) {
    const { answers } = JSON.parse(options.body);
    return Response.json({ score: 7, total: 7, correct: answers });
  } });
  const { get } = ui;
  const rows = get("rows");
  const phrase = selectText(ui, rows.querySelectorAll(".answer-text")[2], "Not stated", "touch");
  assert.ok(phrase("save").hidden && !phrase("translate").hidden && !phrase("audio").hidden);
  assert.equal(get("filled").textContent, "Answered 0 of 7");
  await ui.switchTo(parts(ui)[2]);
  assertPart(ui, 4, 2);
  selectText(ui, rows.querySelector(".line span"), "Question");
  selectText(ui, rows.querySelector(".answer-text"), "First", "touch");
  assert.equal(get("filled").textContent, "Answered 0 of 7");
  for (let i = 0; i < 7; i++) rows.children[i].querySelector(".choice").click();
  get("check").click();
  await tick();
  assert.equal(rows.querySelectorAll(".choice.good:disabled").length, 7);
  assert.ok(!selectText(ui, rows.querySelector(".answer-text"), "First")("save").hidden);
  assert.equal(get("filled").textContent, "Correct answers · 7 of 7");
});

function assertPart(ui, setNumber, index) {
  const ids = listeningSets[setNumber - 1], id = ids[index];
  assert.equal(ui.get("blocks").hidden, false);
  assert.deepEqual(parts(ui).map(b => b.dataset.id), ids);
  assert.deepEqual(parts(ui).filter(b => b.getAttribute("aria-current") === "true").map(b => b.dataset.id), [id]);
  assert.match(ui.get("practice-info").textContent, new RegExp("^Set " + setNumber + "\\b"));
  assert.equal(ui.w.location.hash, "#" + id);
  assert.equal(ui.get("track").src, "https://multilingo.test/api/listening/" + id + "/recording");
  assert.equal(ui.get("instruction").textContent, "Listen to " + id);
}

test("Listening сохраняет все девять троек независимо от порядка ответа сервера", async t => {
  const previous = { listening: { "3-9-4910": { score: 4, total: 7 } } };
  const ui = await page(t, "listening", { sets: bank, hash: "#3-9-4910", previous, random: 0.999 });
  assertPart(ui, 1, 2);
  ui.progress(1);
  ui.open();
  assert.deepEqual(ui.current(), ["3-9-4910"]);
  const entries = ui.get("practice-list").querySelectorAll(".practice-section, button[data-id]");
  assert.deepEqual([...entries].map(node => node.dataset.id || node.firstChild.textContent.trim()),
    listeningSets.flatMap((ids, i) => ["Set " + (i + 1), ...ids]));
  ui.filter("done");
  assert.deepEqual(ui.ids(), ["3-9-4910"]);
  assert.match(ui.rows()[0].textContent, /4\/7/);
  ui.filter("todo");
  assert.equal(ui.rows().length, 26);
  ui.search("Set 1");
  assert.deepEqual(ui.ids(), ["1-4912", "2-4920"]);
  ui.dialog.close();
  for (const [i, ids] of listeningSets.entries()) {
    ui.open();
    await ui.switchTo(ui.rows().find(b => b.dataset.id === ids[1]));
    assert.equal(ui.dialog.open, false);
    assertPart(ui, i + 1, 1);
  }
  ui.progress(1);
});

test("Listening начинает новый вариант с Task 1 и меняет весь вариант при случайном выборе", async t => {
  const ui = await page(t, "listening", { sets: bank, previous: { listening: {} }, random: 0.999 });
  assertPart(ui, 9, 0);
  await ui.switchTo(parts(ui)[2]);
  assertPart(ui, 9, 2);
  await ui.switchTo(ui.get("shuffle"));
  assertPart(ui, 8, 0);
  ui.progress(0);
});

test("Listening при старте и случайной смене находит первую непройденную часть варианта", async t => {
  const done = Object.fromEntries(bank.map(item => [item.id, { score: 0, total: item.block === "1" ? 6 : 7 }]));
  delete done["3-9-4939"];
  delete done["2-15936"];
  delete done["3-9-6133"];
  const ui = await page(t, "listening", { sets: bank, previous: { listening: done } });
  ui.progress(24);
  assertPart(ui, 4, 2);
  await ui.switchTo(ui.get("shuffle"));
  assertPart(ui, 7, 1);
  ui.open();
  ui.filter("todo");
  assert.deepEqual(ui.ids(), ["2-15936", "3-9-4939", "3-9-6133"]);
});

test("Listening хранит отдельные черновики для частей варианта при переключении и перезагрузке", async t => {
  const previous = { listening: {}, draft_key: "a".repeat(64) };
  const ui = await page(t, "listening", { sets: bank, previous });
  const selected = page => [...page.get("rows").querySelectorAll(".match, .choice")]
    .map((b, i) => b.getAttribute("aria-pressed") === "true" ? i : -1).filter(i => i !== -1);
  ui.get("rows").querySelectorAll(".match")[3].click();
  await ui.switchTo(parts(ui)[1]);
  ui.get("rows").querySelectorAll(".choice")[2].click();
  await ui.switchTo(parts(ui)[2]);
  assert.deepEqual(selected(ui), []);
  ui.get("rows").querySelector(".choice").click();
  await ui.switchTo(parts(ui)[0]);
  assertPart(ui, 1, 0);
  assert.deepEqual(selected(ui), [3]);
  const reload = await page(t, "listening", { sets: bank, previous, hash: "#2-4920", storage: { ...ui.w.sessionStorage } });
  assertPart(reload, 1, 1);
  assert.deepEqual(selected(reload), [2]);
  await reload.switchTo(parts(reload)[2]);
  assert.deepEqual(selected(reload), [0]);
  reload.progress(0);
  assert.ok([...ui.calls, ...reload.calls].every(([method]) => method === "GET"));
});

test("Listening проверяет три части по отдельности и после последней открывает следующий вариант", async t => {
  const checks = [];
  const ui = await page(t, "listening", { sets: bank, previous: { listening: {} }, submit(url, options) {
    const { answers } = JSON.parse(options.body);
    checks.push([url, answers]);
    return Response.json({ score: answers.length, total: answers.length, correct: answers });
  } });
  for (const [index, id] of listeningSets[0].entries()) {
    assertPart(ui, 1, index);
    const answers = index === 0 ? [1, 2, 3, 4, 5, 6] : Array(7).fill(index);
    for (const [i, value] of answers.entries()) {
      const row = ui.get("rows").querySelectorAll(".row")[i];
      (index === 0 ? row.querySelector(".match") : row.querySelectorAll(".choice")[value - 1]).click();
    }
    ui.get("check").click();
    await tick();
    assert.equal(checks.length, index + 1);
    assert.deepEqual(checks[index], ["/api/listening/" + id + "/check", answers]);
    ui.progress(index + 1);
    assert.equal(ui.get("retry").hidden, false);
    assert.match(parts(ui)[index].textContent, index === 0 ? /6\/6/ : /7\/7/);
    await ui.switchTo(ui.get("check"));
  }
  assertPart(ui, 2, 0);
  assert.equal(checks.length, 3);
  ui.get("progress").click();
  assert.deepEqual(ui.ids(), listeningSets[0]);
  await ui.switchTo(ui.rows()[0]);
  assertPart(ui, 1, 0);
  assert.equal(ui.get("retry").hidden, false);
  assert.equal(ui.get("rows").querySelectorAll(".match.good").length, 6);
  ui.progress(3);
});

test("Listening открывает пройденное задание по прямой ссылке, сохраняя результаты в списке", async t => {
  const ui = await page(t, "listening", { hash: "#1-101", random: 0.999 });
  assert.equal(ui.w.location.hash, "#1-101");
  assert.match(ui.get("track").src, /\/1-101\/recording$/);
  ui.open();
  assert.deepEqual(ui.current(), ["1-101"]);
  assert.match(ui.rows().find(row => row.dataset.id === "1-101").textContent, /5\s*\/\s*6/);
});

test("Listening засчитывает только проверенный набор, повтор не удваивает счётчик", async t => {
  let checks = 0;
  const ui = await page(t, "listening", { hash: "#1-202", submit(url) {
    if (url !== "/api/listening/1-202/check") throw new Error(url);
    if (++checks === 1) return Response.json({}, { status: 503 });
    return Response.json({ score: 5, total: 6, correct: [1, 2, 3, 4, 5, 7] });
  } });
  const fill = () => {
    for (let i = 0; i < 6; i++) ui.get("rows").querySelectorAll(".match")[i].click();
  };
  fill();
  ui.get("check").click();
  await tick();
  ui.progress(1);
  ui.get("check").click();
  await tick();
  ui.progress(2);
  ui.open();
  ui.filter("done");
  assert.deepEqual(ui.ids(), ["1-101", "1-202"]);
  ui.dialog.close();
  ui.get("retry").click();
  fill();
  ui.get("check").click();
  await tick();
  assert.equal(checks, 3);
  ui.progress(2);
});

async function answer(ui, index) {
  ui.get("steps").children[index].click();
  ui.get("record").click();
  await tick();
  ui.get("record").click();
  await tick();
}

test("Speaking объединяет уже пройденные вопросы с новыми без повторного зачёта", async t => {
  const ui = await page(t, "speaking", { previous: { listening: {}, speaking: { 101: complete, 202: [1, 2], 303: complete } } });
  assert.match(ui.get("practice-title").textContent, /School trips/i);
  assert.equal(ui.get("question").textContent, "202 question 3");
  ui.progress(2);
  for (const index of [0, 2, 2, 3]) {
    await answer(ui, index);
    ui.progress(2);
  }
  ui.open();
  ui.filter("todo");
  assert.deepEqual(ui.ids(), ["202"]);
  ui.dialog.close();
  await answer(ui, 4);
  ui.progress(3);
  ui.open();
  ui.filter("done");
  assert.deepEqual(ui.ids(), ["101", "202", "303"]);
});

test("Speaking блокирует выбор во время записи и спрашивает перед удалением записей", async t => {
  const ui = await page(t, "speaking");
  const { w, get, dialog } = ui;
  let confirmations = 0, agree = false;
  w.confirm = () => { confirmations++; return agree; };
  const question = get("question").textContent;
  get("record").click();
  await tick();
  for (const id of ["shuffle", "browse", "progress", "another"]) {
    assert.equal(get(id).disabled, true, id);
    get(id).click();
  }
  assert.equal(dialog.open, false);
  assert.equal(get("question").textContent, question);
  get("record").click();
  await tick();
  assert.equal(get("heard").textContent, "My answer");
  get("shuffle").click();
  assert.equal(confirmations, 1);
  assert.equal(get("question").textContent, question);
  assert.equal(get("heard").textContent, "My answer");
  ui.open();
  ui.rows().find(row => row.dataset.id === "101").click();
  assert.equal(confirmations, 2);
  assert.equal(get("question").textContent, question);
  assert.equal(get("heard").textContent, "My answer");
  agree = true;
  if (!dialog.open) ui.open();
  ui.rows().find(row => row.dataset.id === "101").click();
  assert.equal(confirmations, 3);
  assert.equal(dialog.open, false);
  assert.match(get("question").textContent, /^101 question/);
  assert.equal(get("result").hidden, true);
  assert.equal(get("heard").textContent, "");
});

test("Listening сохраняет черновик только для той же сессии", async t => {
  const hash = "#1-202";
  const previous = { ...history, draft_key: "a".repeat(64) };
  const pageA = await page(t, "listening", { hash, previous });
  pageA.get("rows").querySelectorAll(".match")[3].click();
  const choice = ui => ui.get("rows").querySelectorAll(".match")[3].getAttribute("aria-pressed");
  assert.equal(choice(pageA), "true");
  const storage = { ...pageA.w.sessionStorage };
  const reload = await page(t, "listening", { hash, previous, storage });
  assert.equal(choice(reload), "true");
  const other = await page(t, "listening", { hash, previous: { ...history, draft_key: "b".repeat(64) }, storage });
  assert.equal(choice(other), "false");
  const guest = await page(t, "listening", { hash, storage });
  assert.equal(choice(guest), "false");
});

test("Listening без ключа держит набранные ответы в памяти до перезагрузки", async t => {
  const hash = "#1-202";
  const ui = await page(t, "listening", { hash });
  ui.get("rows").querySelector(".match").click();
  await ui.switchTo(ui.get("shuffle"));
  assert.notEqual(ui.w.location.hash, hash);
  ui.open();
  await ui.switchTo(ui.rows().find(row => row.dataset.id === "1-202"));
  assert.equal(ui.get("rows").querySelector(".match").getAttribute("aria-pressed"), "true");
  assert.equal(ui.w.sessionStorage.length, 0);
  ui.progress(1);
});

test("Listening сочетает фильтр типа задания с поиском и завершённостью", async t => {
  const ui = await page(t, "listening");
  ui.open();
  const group = ui.get("practice-group");
  assert.equal(group.hidden, false);
  assert.equal(group.options.length, 3);
  group.selectedIndex = 1;
  group.dispatchEvent(new ui.w.Event("change"));
  assert.deepEqual(ui.ids(), ["1-101", "1-202"]);
  ui.filter("todo");
  assert.deepEqual(ui.ids(), ["1-202"]);
  ui.search("303");
  assert.deepEqual(ui.ids(), []);
  group.selectedIndex = 2;
  group.dispatchEvent(new ui.w.Event("change"));
  assert.deepEqual(ui.ids(), ["2-303"]);
});

test("Speaking не засчитывает нераспознанную запись, но засчитывает расшифровку при сбое оценки", async t => {
  let retry = false;
  const previous = { listening: {}, speaking: { 101: complete, 202: [1, 2, 4, 5], 303: complete } };
  const ui = await page(t, "speaking", { previous, submit(url) {
    if (url === "/api/speaking/feedback") return Response.json({}, { status: 503 });
    return retry ? Response.json({ text: "My answer", ticket: "ticket" }) : Response.json({}, { status: 422 });
  } });
  assert.equal(ui.get("question").textContent, "202 question 3");
  await answer(ui, 2);
  ui.progress(2);
  retry = true;
  await answer(ui, 2);
  assert.equal(ui.get("heard").textContent, "My answer");
  ui.progress(3);
});

test("Обе страницы передают маркер открытого сеанса только при отправке ответа", async t => {
  const previous = { ...history, draft_key: "c".repeat(64) };
  const submit = () => Response.json({}, { status: 409 });
  const a = await page(t, "listening", { previous, submit, hash: "#1-202" });
  for (let i = 0; i < 6; i++) a.get("rows").querySelectorAll(".match")[i].click();
  a.get("check").click();
  await tick();
  const b = await page(t, "speaking", { previous, submit });
  await answer(b, 2);
  assert.match(a.get("error").textContent, /Reload/);
  assert.match(b.get("caption").textContent, /recording/i);
  assert.match(b.get("notice").textContent, /Reload/);
  for (const { calls } of [a, b]) {
    const post = calls.find(([method]) => method === "POST");
    assert.equal(post[2], previous.draft_key);
    assert.ok(calls.every(([, url]) => !url.includes(previous.draft_key)));
  }
});

test("Listening возвращает каждую запись к своей позиции при смене задания", async t => {
  const ui = await page(t, "listening", { sets: bank, hash: "#1-4912" });
  const player = ui.get("track");
  Object.defineProperties(player, { readyState: { value: 1 }, duration: { value: 180 } });
  player.load = () => { player.currentTime = 0; };
  for (const [part, time, expected] of [[1, 21, 0], [2, 46, 0], [0, 9, 21], [1, 25, 46], [2, 52, 9]]) {
    player.currentTime = time;
    await ui.switchTo(parts(ui)[part]);
    player.dispatchEvent(new ui.w.Event("loadedmetadata"));
    assert.equal(player.currentTime, expected);
  }
  ui.progress(0);
});
