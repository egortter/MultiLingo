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
const speaking = [
  { id: 101, title: "Музыка" }, { id: 202, title: "School trips" }, { id: 303, title: "Films" },
].map(item => ({ ...item, questions: Array.from({ length: 5 }, (_, i) => item.id + " question " + (i + 1)) }));
const complete = [1, 2, 3, 4, 5];
const history = { listening: { "1-101": { score: 5, total: 6 } },
  speaking: { 101: complete, 202: [1, 2] } };

async function page(t, name, { hash = "", previous = history, random = 0, submit, storage = {} } = {}) {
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
    if (url === "/api/listening") return Response.json(listening);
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
    assert.deepEqual(get("progress").textContent.match(/\d+/g)?.map(Number), [n, 3]);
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
