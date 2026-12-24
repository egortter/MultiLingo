// Node 24 + jsdom. Приложение выполняет обычные запросы, подменяем только HTTP.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const root = "/api/my-lessons";
const tick = () => new Promise(resolve => setImmediate(resolve));
const available = { can_generate: true, profile_level: "B1" };
const lesson = { id: 8, topic: "Nature", source: "generated", solved: 1, total: 3,
  level: "B1", grammar: "Past simple", words: [{ word: "river", translation: "река" }] };
const exercises = [
  { exercise_id: 1, title: "Match", section_label: "Vocabulary", kind: "text", question: "River?", solved: true },
  { exercise_id: 2, title: "Pick", section_label: "Grammar", kind: "single", question: "I ___ to the river.",
    choices: [{ id: "a", text: "goes" }, { id: "b", text: "went" }] },
  { exercise_id: 3, title: "Describe", section_label: "Writing", kind: "writing", question: "Write about a river.",
    min_words: 20, max_words: 40 },
];

function page(t, search = "") {
  const file = search ? "lesson.html" : "index.html";
  const errors = [], requests = [];
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source(file), {
    url: "https://multilingo.test/" + file + search, runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window;
  const $ = selector => w.document.querySelector(selector);
  // Управляем только пятисекундным опросом. Таймауты запросов работают как обычно.
  const schedule = w.setTimeout.bind(w);
  const cancel = w.clearTimeout.bind(w);
  let nextPoll = null;
  w.setTimeout = (fn, delay, ...args) => {
    if (delay !== 5000) return schedule(fn, delay, ...args);
    assert.equal(nextPoll, null);
    nextPoll = fn;
    return -1;
  };
  w.clearTimeout = id => {
    if (id === -1) nextPoll = null;
    else cancel(id);
  };
  function poll() {
    assert.ok(nextPoll);
    const check = nextPoll;
    nextPoll = null;
    check();
  }
  let hidden = false;
  Object.defineProperty(w.document, "hidden", { get: () => hidden });
  w.performance.now = () => 0;
  w.fetch = (url, options) => new Promise(resolve => {
    requests.push({ url, method: options.method, body: options.body && JSON.parse(options.body), resolve });
  });
  for (const script of ["src/api.js", search ? "src/lesson.js" : "src/personal.js"]) {
    assert.ok($('script[src="' + script + '"]'));
    runInContext(source(script), dom.getInternalVMContext(), { filename: script });
  }
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
    assert.deepEqual(requests.map(r => r.url), []);
  });
  async function reply(method, path, result, body, status = 200) {
    const req = requests.shift();
    const url = path.startsWith("/api/") ? path : root + path;
    assert.ok(req, method + " " + url);
    assert.deepEqual([req.method, req.url, req.body], [method, url, body]);
    req.resolve(Response.json(result, { status }));
    await tick();
  }
  function background(value) {
    hidden = value;
    w.document.dispatchEvent(new w.Event("visibilitychange"));
  }
  return { $, w, reply, background, poll, hasPoll: () => !!nextPoll };
}

test("Первый урок готовится автоматически. В фоне опрос останавливается, при возврате обновляется прогресс", async t => {
  const { $, w, reply, background, poll, hasPoll } = page(t);
  await reply("POST", "/ensure", { ...available, status: "generating", lessons: [] });
  assert.equal($("#personal").hidden, false);
  assert.match($("#personal").textContent, /\bB1\b/);
  assert.equal($("#personal-sample, #personal-history, #personal-create"), null);
  assert.equal($("#personal-retry").hidden, true);
  assert.equal($("#personal-open").hidden, true);
  poll();
  await reply("GET", "", { ...available, status: "generating", lessons: [] });
  assert.equal(hasPoll(), true);
  background(true);
  assert.equal(hasPoll(), false);
  background(false);
  await reply("POST", "/ensure", { ...available, status: "ready", lessons: [{ ...lesson, solved: 0 }] });
  assert.equal(hasPoll(), false);
  assert.match($("#personal-open").textContent, /Start lesson/);
  background(true);
  background(false);
  await reply("POST", "/ensure", { ...available, status: "ready", lessons: [lesson], next_status: "generating" });
  assert.equal($("#personal-topic").textContent, "Nature");
  assert.equal($("#personal-progress").value, 1);
  assert.equal($("#personal-open").hidden, false);
  assert.match($("#personal-open").textContent, /Continue/i);
  assert.equal($("#personal-open").search, "?personal=8");
  assert.equal($("#personal-words dd").textContent, "река");
  assert.match($("#personal-state").textContent, /next lesson/i);
  poll();
  await reply("GET", "", { ...available, status: "ready", lessons: [lesson], next_status: "ready" });
  assert.equal(hasPoll(), false);
  assert.match($("#personal-state").textContent, /ready/i);
  assert.equal($("#personal-open").search, "?personal=8");
  $("#personal-details").open = true;
  await new Promise(resolve => w.setTimeout(resolve, 0));
  await reply("GET", "/8", { ...lesson, exercises });
  assert.deepEqual(Array.from($("#personal-tasks").querySelectorAll("a"), link => link.search),
    ["?personal=8&id=1", "?personal=8&id=2", "?personal=8&id=3"]);
});

test("После завершения открывается новый урок, даже если на вкладке не шёл опрос", async t => {
  const { $, reply, background } = page(t);
  await reply("POST", "/ensure", { ...available, status: "ready", lessons: [lesson], next_status: "ready" });
  background(true);
  background(false);
  await reply("POST", "/ensure", { ...available, status: "ready", lessons: [{ ...lesson, id: 9, topic: "Travel", solved: 0 }] });
  assert.equal($("#personal-topic").textContent, "Travel");
  assert.equal($("#personal-open").search, "?personal=9");
  assert.equal($("#personal-progress").value, 0);
  assert.equal($("#personal-state").textContent, "");
});

test("Для незаполненного профиля доступна анкета, без ручного запуска", async t => {
  const { $, reply, hasPoll } = page(t);
  await reply("POST", "/ensure", { ...available, status: "empty", needs_profile: true, lessons: [] });
  assert.equal($("#personal-profile").getAttribute("href"), "start.html");
  assert.equal($("#personal-profile").hidden, false);
  assert.equal($("#personal button:not([hidden])"), null);
  assert.equal(hasPoll(), false);
});

test("Повторный запуск доступен после сбоя, включая фоновый, и не заменяет незавершённый урок", async t => {
  for (const active of [false, true]) {
    const { $, reply, hasPoll } = page(t);
    const failed = active ? { status: "ready", next_status: "failed", lessons: [lesson] }
      : { status: "failed", next_status: null, lessons: [] };
    await reply("POST", "/ensure", { ...available, ...failed });
    assert.equal($("#personal-retry").hidden, false);
    assert.equal($("#personal-open").hidden, !active);
    assert.equal(hasPoll(), false);
    $("#personal-retry").click();
    $("#personal-retry").click();
    const generating = active ? { status: "ready", next_status: "generating", lessons: [lesson] }
      : { status: "generating", next_status: null, lessons: [] };
    await reply("POST", "", { ...available, ...generating }, undefined, 202);
    assert.equal($("#personal-retry").hidden, true);
    assert.equal($("#personal-open").hidden, !active);
    assert.equal(hasPoll(), true);
  }
});

test("При повторении уже пройденного урока следующий не запрашивается", async t => {
  const { $, reply } = page(t, "?personal=8");
  await reply("GET", "/8", { ...lesson, exercises: exercises.map(task => ({ ...task, solved: true })) });
  assert.equal($("#personal-steps [aria-current]").search, "?personal=8&id=1");
});

test("Продолжение открывает нерешённое задание, даёт исправить ответ и сохраняет номер урока", async t => {
  const { $, reply } = page(t, "?personal=8");
  await reply("GET", "/8", { ...lesson, exercises });
  assert.equal($("#personal-steps [aria-current]").search, "?personal=8&id=2");
  assert.equal($("#skip").search, "?personal=8&id=3");
  assert.equal($(".back").hash, "#personal");
  assert.equal($("#exercise button").disabled, false);
  await reply("POST", "/8/start", {}, undefined, 503);
  for (const answer of ["a", "b"]) {
    $("#answers input[value=" + answer + "]").click();
    assert.equal($(".feedback").textContent, "");
    $("#exercise button").click();
    const feedback = answer === "a" ? "Use <b>went</b> for the past." : "Correct!";
    await reply("POST", "/8/attempts", { correct: answer === "b", feedback }, { exercise_id: 2, answer });
    assert.equal($(".feedback").textContent, feedback);
    assert.equal($(".feedback b"), null);
    assert.equal($("#next").hidden, answer === "a");
  }
  assert.equal($("#next").search, "?personal=8&id=3");
});

test("Личное задание на исправление предложения запрашивает разбор автоматически", async t => {
  const { $, reply } = page(t, "?personal=8&id=2");
  const task = { exercise_id: 2, title: "Correct the sentence", section_label: "Grammar", kind: "text",
    question: "Fix the mistake.", passage: "I have see the river." };
  await reply("GET", "/8", { ...lesson, exercises: [exercises[0], task, exercises[2]] });
  await reply("POST", "/8/start", {});
  const answer = "I have saw the river.";
  $("#answers input").value = answer;
  const ticket = "a".repeat(32);
  $("#exercise button").click();
  await reply("POST", "/8/attempts", { correct: false, feedback: "Try again.", explanation_ticket: ticket },
    { exercise_id: 2, answer });
  assert.equal($("#exercise button").disabled, false);
  assert.equal($("#exercise input[type=checkbox]"), null);
  const explanation = { mistake: "have saw", correction: "have seen", reason: "Use the past participle after have." };
  await reply("POST", "/api/grammar/feedback", { explanation }, { ticket });
  assert.equal($(".feedback").textContent, "have saw → have seen\n" + explanation.reason);
  assert.equal($("#answers input").value, answer);
  assert.equal($("#next").hidden, true);
});

test("Личный перевод сохраняет ответ при сбое, показывает подсказку и засчитывается после правки", async t => {
  const { $, w, reply } = page(t, "?personal=8&id=2");
  const task = { exercise_id: 2, title: "Translate a sentence", section_label: "Writing",
    kind: "text", translation: true, question: "Translate this sentence into English.",
    passage: "Я играю в видеоигры каждый вечер после школы." };
  await reply("GET", "/8", { ...lesson, exercises: [exercises[0], task, exercises[2]] });
  await reply("POST", "/8/start", {});
  assert.equal($("#passage").lang, "ru");
  assert.equal($("#passage").textContent, task.passage);
  assert.match($("#counter").textContent, /own words/);
  const input = $("#answers input");
  const button = $("#exercise button");
  const payload = { exercise_id: 2, answer: "I play video games every evening.", ai_check: true };
  input.value = payload.answer;
  button.click();
  button.click();
  assert.ok(button.disabled && $("fieldset").disabled);
  await reply("POST", "/8/attempts", { detail: "Try again shortly." }, payload, 503);
  assert.equal(input.value, payload.answer);
  assert.equal($(".feedback").textContent, "Try again shortly.");
  assert.equal($("#progress").textContent, "Completed 1 of 3");
  assert.ok(!button.disabled && !$("fieldset").disabled && $("#next").hidden);
  button.click();
  const feedback = "You left out 'after school'.";
  await reply("POST", "/8/attempts", { correct: false, feedback }, payload);
  assert.equal($(".feedback").textContent, feedback);
  assert.equal($("#next").hidden, true);
  input.value = "Every evening after school, I play video games.";
  input.dispatchEvent(new w.Event("input", { bubbles: true }));
  assert.equal($(".feedback").textContent, "");
  button.click();
  await reply("POST", "/8/attempts", { correct: true, feedback: "Correct!" }, { ...payload, answer: input.value });
  assert.equal($("#progress").textContent, "Completed 2 of 3");
  assert.equal($("#next").search, "?personal=8&id=3");
});

test("Личное письмо всегда отправляется на проверку, сбой не завершает урок", async t => {
  const { $, w, reply } = page(t, "?personal=8&id=3");
  await reply("GET", "/8", { ...lesson, exercises: exercises.map(task => ({ ...task, solved: task.exercise_id < 3 })) });
  await reply("POST", "/8/start", { ...available, status: "ready", lessons: [lesson], next_status: "generating" });
  const button = $("#exercise button[type=submit]");
  assert.equal($("#check-writing, #exercise input[type=checkbox]"), null);
  assert.equal(button.textContent.trim(), "Check answer");
  assert.doesNotMatch($("#exercise").textContent, /Check word count|GigaChat/i);
  function write(text) {
    $("textarea").value = text;
    $("textarea").dispatchEvent(new w.Event("input", { bubbles: true }));
    button.click();
  }
  for (const n of [19, 41]) {
    write("word ".repeat(n));
    assert.match($(".feedback").textContent, /20–40/);
    assert.equal($("#next").hidden, true);
  }
  const answer = "I often go to the river with my friends. We like to sit on the grass and watch the birds.";
  write(answer);
  assert.match($("#counter").textContent, /20 words/);
  const payload = { exercise_id: 3, answer, ai_check: true };
  await reply("POST", "/8/attempts", { detail: "Try again." }, payload, 503);
  assert.equal($("textarea").value, answer);
  assert.equal(button.disabled, false);
  assert.equal($("#next").hidden, true);
  assert.doesNotMatch($("#progress").textContent, /Lesson complete!/i);
  button.click();
  await reply("POST", "/8/attempts", { correct: false, feedback: "Revise your answer." }, payload);
  assert.equal($(".feedback").textContent, "Revise your answer.");
  assert.equal($("#next").hidden, true);
  const revised = answer + " " + answer;
  write(revised);
  assert.match($("#counter").textContent, /40 words/);
  await reply("POST", "/8/attempts", { correct: true, feedback: "Passed." }, { ...payload, answer: revised });
  assert.equal($("#next").getAttribute("href"), "index.html#personal");
  assert.match($("#progress").textContent, /complete/i);
});

test("Автономный режим и гостевой курс без маршрута скрывают весь блок", async t => {
  const offline = page(t);
  await offline.reply("POST", "/ensure", { status: "empty", lessons: [], can_generate: false, profile_level: "B1" });
  assert.equal(offline.$("#personal").hidden, true);
  const guest = page(t);
  await guest.reply("POST", "/ensure", {}, undefined, 404);
  assert.equal(guest.$("#personal").hidden, true);
});
