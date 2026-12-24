const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t, name) {
  const errors = [];
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source(name + ".html"), {
    runScripts: "outside-only", url: "https://multilingo.test/" + name + ".html", virtualConsole,
  });
  const w = dom.window;
  t.after(() => { w.close(); assert.deepEqual(errors, []); });
  w.scrollTo = w.HTMLElement.prototype.scrollIntoView = () => {};
  w.HTMLMediaElement.prototype.load = w.HTMLMediaElement.prototype.pause = () => {};
  let now = 0, hidden = false;
  w.performance.now = () => now;
  Object.defineProperty(w.document, "hidden", { get: () => hidden });
  function advance(seconds, background = false) {
    if (hidden !== background) {
      hidden = background;
      w.document.dispatchEvent(new w.Event("visibilitychange"));
    }
    now += seconds * 1000;
  }
  async function start() {
    for (const script of ["api", "practice-picker", name, "selection"]) {
      runInContext(source("src/" + script + ".js"), dom.getInternalVMContext());
    }
    await tick();
  }
  return { w, get: id => w.document.getElementById(id), advance, start };
}

test("Listening считает только время текущего набора до проверки, повтор начинает с нуля", async t => {
  const { w, get, advance, start } = page(t, "listening");
  // Таймер должен начать отсчёт на первом наборе независимо от случайного выбора.
  w.history.replaceState(null, "", "#1-1");
  const attempts = [];
  const sets = ["1-1", "1-2"].map(id => ({
    id, block: "1", number: id, questions: [], statements: Array(7).fill("An answer."),
  }));
  w.fetch = async (url, options) => {
    if (url === "/api/practice/history") return Response.json({ listening: {}, speaking: {} });
    if (url === "/api/listening") return Response.json(sets);
    const request = Promise.withResolvers();
    attempts.push({ ...request, url, ...JSON.parse(options.body) });
    return request.promise;
  };
  await start();
  const open = id => {
    w.history.replaceState(null, "", "#" + id);
    w.dispatchEvent(new w.Event("hashchange"));
  };
  const fill = () => {
    for (let i = 0; i < 6; i++) get("rows").querySelectorAll(".match")[i].click();
  };
  advance(90);
  get("track").dispatchEvent(new w.Event("timeupdate"));
  advance(60);
  open("1-2");
  advance(30);
  open("1-1");
  advance(240, true);
  advance(7);
  fill();
  get("check").click();
  get("check").click();
  assert.equal(attempts.length, 1);
  assert.equal(attempts[0].url, "/api/listening/1-1/check");
  assert.equal(attempts[0].duration_seconds, 157);
  advance(21);
  const dialog = get("practice-library");
  dialog.showModal ??= () => { dialog.open = true; };
  dialog.close ??= () => { dialog.open = false; dialog.dispatchEvent(new w.Event("close")); };
  get("browse").click();
  assert.ok(dialog.open);
  attempts[0].reject(new Error("offline"));
  await tick();
  // Сбой проверки, пока открыт каталог, не должен перезапускать таймер.
  advance(40);
  get("practice-close").click();
  await tick();
  advance(2);
  get("check").click();
  assert.equal(attempts[1].duration_seconds, 159);
  attempts[1].resolve(Response.json({ score: 6, total: 6, correct: attempts[1].answers }));
  await tick();
  advance(20);
  get("retry").click();
  advance(4);
  fill();
  get("check").click();
  assert.equal(attempts[2].duration_seconds, 4);
  attempts[2].resolve(Response.json({ score: 6, total: 6, correct: attempts[2].answers }));
  await tick();
});

async function interview(t, reply = url => url === "/api/speaking/feedback"
  ? Response.json({ feedback: "80/100" }) : Response.json({ text: "My answer", ticket: "ticket" })) {
  const { w, get, advance, start } = page(t, "speaking");
  const uploads = [];
  w.fetch = async (url, options) => {
    if (url === "/api/practice/history") return Response.json({ listening: {}, speaking: {} });
    if (url === "/api/speaking/interviews") {
      return Response.json([{ id: 101, title: "Test", questions: ["What?", "Why?"] }]);
    }
    if (options.method !== "POST") return new Response(null, {status: 503});
    uploads.push(new URL(url, w.location.href));
    return reply(url, options);
  };
  w.URL.createObjectURL = () => "blob:test";
  w.URL.revokeObjectURL = () => {};
  w.navigator.mediaDevices = { getUserMedia: async () => ({ getTracks: () => [] }) };
  w.MediaRecorder = class {
    constructor(stream) { this.stream = stream; }
    start() { this.state = "recording"; }
    stop() {
      advance(8);
      this.ondataavailable({ data: new w.Blob(["speech"], { type: "audio/webm" }) });
      this.onstop();
    }
  };
  await start();
  return { w, get, advance, uploads };
}

test("Speaking передаёт вопрос и время записи до Stop без ожидания файла", async t => {
  const { get, advance, uploads } = await interview(t);
  get("next").click();
  advance(3);
  get("record").click();
  await tick();
  advance(12);
  get("record").click();
  await tick();
  assert.equal(uploads.length, 2);
  assert.equal(uploads[0].pathname, "/api/speaking/transcribe");
  assert.deepEqual(Object.fromEntries(uploads[0].searchParams), {
    variant_id: "101", number: "2", duration_seconds: "12", ai_check: "true",
  });
  assert.equal(uploads[1].pathname, "/api/speaking/feedback");
  assert.equal(get("transcript-feedback").textContent, "80/100");
});

test("Speaking проверяет каждую расшифровку без подписи сервиса, включая повторную запись", async t => {
  const response = Promise.withResolvers();
  const tickets = [];
  const { get, uploads } = await interview(t, (url, options) => {
    if (url === "/api/speaking/feedback") {
      tickets.push(JSON.parse(options.body));
      return tickets.length === 1 ? response.promise.then(data => Response.json(data))
        : Response.json({ feedback: "90/100" });
    }
    return Response.json({ text: "Here is my answer.", ticket: "ticket" + tickets.length });
  });
  assert.equal(get("check-transcript"), null);
  assert.doesNotMatch(get("speaking").textContent, /GigaChat/i);
  get("record").click();
  await tick();
  get("record").click();
  await tick();
  assert.equal(uploads[0].searchParams.get("ai_check"), "true");
  assert.equal(get("heard").textContent, "Here is my answer.");
  assert.equal(get("notice").textContent, "Checking your answer…");
  get("summary").click();
  const feedback = "82/100 · <b>Good answer</b>";
  response.resolve({ feedback });
  await tick();
  const first = get("answers").firstElementChild;
  assert.ok(first.textContent.includes(feedback));
  assert.equal(first.querySelector("b"), null);
  first.querySelector("button").click();
  assert.equal(get("transcript-feedback").textContent, feedback);
  assert.equal(get("transcript-feedback").hidden, false);
  assert.equal(get("heard").textContent, "Here is my answer.");
  get("record").click();
  await tick();
  get("record").click();
  await tick();
  assert.equal(uploads.length, 4);
  assert.equal(uploads[2].searchParams.get("ai_check"), "true");
  assert.deepEqual(tickets, [{ ticket: "ticket0" }, { ticket: "ticket1" }]);
  assert.equal(get("heard").textContent, "Here is my answer.");
  assert.equal(get("transcript-feedback").textContent, "90/100");
});

function dictionaryMenu(w) {
  const menu = w.document.querySelector(".selection-menu");
  w.Range.prototype.getBoundingClientRect = () => new w.DOMRect(80, 120, 55, 20);
  function select(element, text, end = element) {
    const range = w.document.createRange();
    const index = element.textContent.indexOf(text);
    assert.ok(index >= 0);
    range.setStart(element.firstChild, index);
    range.setEnd(end.firstChild, end === element ? index + text.length : 1);
    w.getSelection().removeAllRanges();
    w.getSelection().addRange(range);
    w.document.dispatchEvent(new w.Event("selectionchange"));
  }
  const action = name => menu.querySelector('[data-action="' + name + '"]');
  return { menu, select, action };
}

test("Speaking сохраняет Plural из разбора, переводит фразу и озвучивает только выбранное слово", async t => {
  const review = Promise.withResolvers();
  const calls = [];
  const { w, get } = await interview(t, (url, options) => {
    if (url.startsWith("/api/speaking/transcribe?")) return Response.json({ text: "My favorite sport is basketball.", ticket: "1" });
    if (url === "/api/speaking/feedback") return review.promise;
    calls.push([url, JSON.parse(options.body)]);
    if (url === "/api/vocabulary") return Response.json({ added: true, card: { word: "plural" } });
    if (url === "/api/selection/translate") return Response.json({ translation: "подлежащее во множественном числе" });
    return new Response(null);
  });
  w.HTMLMediaElement.prototype.play = async () => {};
  const { menu, select, action } = dictionaryMenu(w);
  get("record").click();
  await tick();
  get("record").click();
  await tick();
  select(get("heard"), "basketball");
  assert.equal(menu.hidden, false);
  review.resolve(Response.json({ feedback: "Score 65/100\n• Plural subject needs a plural verb." }));
  await tick();
  assert.equal(w.getSelection().toString(), "basketball");
  assert.equal(calls.length, 0);
  action("audio").click();
  await tick();
  select(get("transcript-feedback"), "Plural subject");
  assert.equal(action("save").hidden, true);
  action("translate").click();
  await tick();
  assert.match(menu.textContent, /подлежащее/);
  select(get("transcript-feedback"), "Plural");
  assert.equal(action("save").hidden, false);
  assert.equal(calls.length, 2);
  action("save").click();
  await tick();
  assert.match(menu.textContent, /Word saved/);
  assert.deepEqual(calls, [
    ["/api/selection/audio", { text: "basketball" }],
    ["/api/selection/translate", { text: "Plural subject" }],
    ["/api/vocabulary", { text: "Plural" }],
  ]);
  select(get("caption"), "heard");
  assert.equal(menu.hidden, true);
  select(get("heard"), "basketball", get("transcript-feedback"));
  assert.equal(menu.hidden, true);
  get("result").setAttribute("data-private", "");
  select(get("heard"), "basketball");
  assert.equal(menu.hidden, true);
});

test("My answers позволяет выделять слова ещё до оценки и не открывает запись при выделении", async t => {
  const transcription = Promise.withResolvers();
  const review = Promise.withResolvers();
  const { w, get, uploads } = await interview(t, url =>
    url.startsWith("/api/speaking/transcribe?") ? transcription.promise : review.promise);
  const { menu, select, action } = dictionaryMenu(w);
  get("record").click();
  await tick();
  get("record").click();
  await tick();
  get("summary").click();
  const item = get("answers").firstElementChild;
  transcription.resolve(Response.json({ text: "I like sports.", ticket: "1" }));
  await tick();
  const text = item.querySelector(".transcript span");
  assert.equal(text.closest("button"), null);
  select(text, "sports");
  assert.equal(menu.hidden, false);
  review.resolve(Response.json({ feedback: "• Plural subject" }));
  await tick();
  assert.equal(w.getSelection().toString(), "sports");
  const feedback = item.querySelector(".transcript small");
  select(feedback, "• Plural");
  assert.equal(menu.hidden, false);
  assert.equal(action("save").hidden, false);
  feedback.click();
  assert.equal(get("review").hidden, false);
  assert.equal(uploads.length, 2);
  item.querySelector("button").click();
  assert.equal(get("review").hidden, true);
  assert.equal(get("heard").textContent, "I like sports.");
});

test("Ожидание первой оценки не блокирует вторую запись и не меняет чужой ответ", async t => {
  const first = Promise.withResolvers();
  const { get, uploads } = await interview(t, (url, options) => {
    if (url === "/api/speaking/feedback") {
      return JSON.parse(options.body).ticket === "1" ? first.promise : Response.json({}, { status: 503 });
    }
    const number = new URL(url, "https://multilingo.test").searchParams.get("number");
    return Response.json({ text: "Answer " + number, ticket: number });
  });
  for (const number of [1, 2]) {
    if (number === 2) get("next").click();
    get("record").click();
    await tick();
    get("record").click();
    await tick();
    assert.equal(get("heard").textContent, "Answer " + number);
  }
  assert.equal(uploads.length, 4);
  first.resolve(Response.json({ feedback: "First score" }));
  await tick();
  assert.equal(get("heard").textContent, "Answer 2");
  assert.match(get("transcript-feedback").textContent, /Couldn’t load/);
  get("steps").firstElementChild.click();
  assert.equal(get("transcript-feedback").textContent, "First score");
});

test("На старой странице с галочкой запись заблокирована до обновления", async t => {
  const { get, uploads } = await interview(t);
  const oldOption = get("record").ownerDocument.createElement("input");
  oldOption.id = "check-transcript";
  oldOption.type = "checkbox";
  get("record").before(oldOption);
  get("record").click();
  await tick();
  assert.match(get("notice").textContent, /Reload/);
  assert.equal(uploads.length, 0);
  assert.equal(get("transcript-feedback").hidden, true);
});
