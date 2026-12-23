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

test("Уровень берётся из профиля. Урок запускается по нажатию и открывается после возврата на вкладку", async t => {
  const { $, w, reply, background } = page(t);
  await reply("GET", "", { ...available, status: "empty", lessons: [] });
  assert.equal($("#personal").hidden, false);
  assert.match($("#personal").textContent, /\bB1\b/);
  assert.equal($("#personal-sample, #personal-history, #personal-switch"), null);
  assert.equal($("#personal-create").hidden, false);
  assert.match($("#personal-create").textContent, /Create my lesson/i);
  $("#personal-create").click();
  $("#personal-create").click();
  await reply("POST", "", { ...available, status: "generating", lessons: [] }, undefined, 202);
  assert.ok($("#personal-create").hidden || $("#personal-create").disabled);
  assert.doesNotMatch($("#personal").textContent, /sample|lesson history/i);
  background(true);
  background(false);
  await reply("GET", "", { ...available, status: "ready", lessons: [lesson] });
  assert.equal($("#personal-topic").textContent, "Nature");
  assert.equal($("#personal-progress").value, 1);
  assert.equal($("#personal-open").hidden, false);
  assert.match($("#personal-open").textContent, /Continue/i);
  assert.equal($("#personal-open").search, "?personal=8");
  assert.equal($("#personal-words dd").textContent, "река");
  assert.equal($("#personal-sample, #personal-history, #personal-switch"), null);
  $("#personal-details").open = true;
  await new Promise(resolve => w.setTimeout(resolve, 0));
  await reply("GET", "/8", { ...lesson, exercises });
  assert.deepEqual(Array.from($("#personal-tasks").querySelectorAll("a"), link => link.search),
    ["?personal=8&id=1", "?personal=8&id=2", "?personal=8&id=3"]);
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

test("Автономный режим и гостевой курс без маршрута скрывают весь блок", async t => {
  const offline = page(t);
  await offline.reply("GET", "", { status: "empty", lessons: [], can_generate: false, profile_level: "B1" });
  assert.equal(offline.$("#personal").hidden, true);
  const guest = page(t);
  await guest.reply("GET", "", {}, undefined, 404);
  assert.equal(guest.$("#personal").hidden, true);
});
