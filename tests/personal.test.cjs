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
const sample = { id: 3, topic: "Video games", grammar: "Past simple", source: "sample",
  level: "A2", words: [{ word: "play", translation: "играть" }], solved: 0, total: 3 };
const lesson = { ...sample, id: 8, topic: "Nature", source: "generated", solved: 1,
  words: [{ word: "river", translation: "река" }] };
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
    assert.ok(req, method + " " + root + path);
    assert.deepEqual([req.method, req.url, req.body], [method, root + path, body]);
    req.resolve(Response.json(result, { status }));
    await tick();
  }
  function background(value) {
    hidden = value;
    w.document.dispatchEvent(new w.Event("visibilitychange"));
  }
  return { $, w, reply, background };
}

test("Урок создаётся только по нажатию. Во время подготовки доступен пример, затем история и задания", async t => {
  const { $, w, reply, background } = page(t);
  await reply("GET", "", { status: "empty", lessons: [], can_generate: true });
  assert.equal($("#personal").hidden, false);
  assert.equal($("#personal-create").hidden, false);
  $("#personal-create").click();
  $("#personal-create").click();
  await reply("POST", "", { status: "generating", lessons: [] }, undefined, 202);
  assert.equal($("#personal-create").hidden, true);
  assert.equal($("#personal-sample").hidden, false);
  $("#personal-sample").click();
  await reply("POST", "/sample", { status: "generating", lessons: [sample] });
  assert.match($("#personal-label").textContent, /Sample/);
  background(true);
  background(false);
  await reply("GET", "", { status: "ready", lessons: [lesson, sample] });
  assert.equal($("#personal-topic").textContent, "Nature");
  assert.equal($("#personal-progress").value, 1);
  assert.equal($("#personal-open").search, "?personal=8");
  assert.equal($("#personal-words dd").textContent, "река");
  $("#personal-details").open = true;
  await new Promise(resolve => w.setTimeout(resolve, 0));
  await reply("GET", "/8", { ...lesson, exercises });
  assert.equal($("#personal-tasks a").search, "?personal=8&id=1");
  const history = $("#personal-history");
  history.value = "3";
  history.dispatchEvent(new w.Event("change"));
  await reply("GET", "/3", { ...sample, exercises });
  assert.equal($("#personal-topic").textContent, sample.topic);
  assert.equal($("#personal-tasks a").search, "?personal=3&id=1");
});

test("Продолжение открывает нерешённое задание, даёт исправить ответ и сохраняет номер урока", async t => {
  const { $, reply } = page(t, "?personal=8");
  await reply("GET", "/8", { ...lesson, exercises });
  assert.equal($("#personal-steps [aria-current]").search, "?personal=8&id=2");
  assert.equal($("#skip").search, "?personal=8&id=3");
  assert.equal($(".back").hash, "#personal");
  for (const answer of ["a", "b"]) {
    $("#answers input[value=" + answer + "]").click();
    $("#exercise button").click();
    await reply("POST", "/8/attempts", { correct: answer === "b", feedback: "Checked" }, { exercise_id: 2, answer });
    assert.equal($("#next").hidden, answer === "a");
  }
  assert.equal($("#next").search, "?personal=8&id=3");
});

test("Письмо проверяет число слов, после последнего ответа доступен возврат к личным урокам", async t => {
  const { $, w, reply } = page(t, "?personal=8&id=3");
  await reply("GET", "/8", { ...lesson, exercises: exercises.map(task => ({ ...task, solved: task.exercise_id < 3 })) });
  const answer = "I often go to the river with my friends. We like to sit on the grass and watch the birds.";
  $("textarea").value = answer;
  $("textarea").dispatchEvent(new w.Event("input"));
  assert.match($("#counter").textContent, /20 words/);
  $("#exercise button").click();
  await reply("POST", "/8/attempts", { correct: true, feedback: "Checked" }, { exercise_id: 3, answer });
  assert.equal($("#next").getAttribute("href"), "index.html#personal");
  assert.match($("#progress").textContent, /complete/i);
});

test("В автономном режиме есть только пример, гостевой курс без маршрута скрывает весь блок", async t => {
  const offline = page(t);
  await offline.reply("GET", "", { status: "empty", lessons: [], can_generate: false });
  assert.equal(offline.$("#personal-create").hidden, true);
  assert.equal(offline.$("#personal-sample").hidden, false);
  const guest = page(t);
  await guest.reply("GET", "", {}, undefined, 404);
  assert.equal(guest.$("#personal").hidden, true);
});
