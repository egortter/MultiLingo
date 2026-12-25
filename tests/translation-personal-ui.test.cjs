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

const lesson = { id: 8, topic: "Nature", source: "generated", solved: 1, total: 3,
  level: "B1", grammar: "Past simple", words: [{ word: "river", translation: "река" }] };
const exercises = [
  { exercise_id: 1, title: "Match", section_label: "Vocabulary", kind: "text", question: "River?", solved: true },
  { exercise_id: 2, title: "Pick", section_label: "Grammar", kind: "single", question: "I ___ to the river.",
    choices: [{ id: "a", text: "goes" }, { id: "b", text: "went" }] },
  { exercise_id: 3, title: "Describe", section_label: "Writing", kind: "writing", question: "Write about a river.",
    min_words: 20, max_words: 40 },
];

function page(t, search) {
  const requests = [], errors = [];
  const dom = new JSDOM(source("lesson.html"), {
    url: "https://multilingo.test/lesson.html" + search, runScripts: "outside-only",
    virtualConsole: new VirtualConsole().on("jsdomError", error => errors.push(error.message)),
  });
  const w = dom.window;
  const $ = selector => w.document.querySelector(selector);
  w.performance.now = () => 0;
  w.fetch = (url, opts) => new Promise(resolve => requests.push({
    url, method: opts.method, body: opts.body && JSON.parse(opts.body), resolve,
  }));
  for (const script of w.document.querySelectorAll("script[src]")) {
    const file = new URL(script.src).pathname.slice(1);
    if (["src/api.js", "src/lesson.js", "src/personal-picker.js", "src/practice-picker.js"].includes(file))
      runInContext(source(file), dom.getInternalVMContext(), { filename: file });
  }
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
    assert.deepEqual(requests.map(r => r.url), []);
  });
  async function reply(method, path, result, body, status = 200) {
    const req = requests.shift();
    assert.ok(req, method + " " + path);
    assert.deepEqual([req.method, req.url, req.body], [method, root + path, body]);
    req.resolve(Response.json(result, { status }));
    await tick();
  }
  return { $, w, reply };
}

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
