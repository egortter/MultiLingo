// Node 24 + jsdom. Прогоняем анкету вместе с тестом, подменяем только HTTP.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const route = "/api/me/placement";
const quiz = {
  version: "a".repeat(64),
  questions: Array.from({ length: 40 }, (_, i) => ({
    id: i + 1, question: `Item ${i + 1} ___ here.`, options: { A: "is", B: "are", C: "am" },
  })),
};
const score = {
  level: "B1", by_level: {
    A1: { correct: 7, total: 8 }, A2: { correct: 6, total: 8 }, B1: { correct: 6, total: 10 },
    B2: { correct: 3, total: 9 }, C1: { correct: 2, total: 5 },
  },
};
const settle = () => new Promise(resolve => setImmediate(resolve));

async function openTest(t, saved = null) {
  const virtualConsole = new VirtualConsole();
  const errors = [], calls = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source("start.html"), {
    url: "https://multilingo.test/start.html", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window;
  const $ = selector => w.document.querySelector(selector);
  const dialog = $("#placement");
  if (saved) w.sessionStorage.setItem("multilingo.placement", JSON.stringify(saved));
  dialog.showModal ??= () => { dialog.open = true; };
  dialog.close ??= () => {
    dialog.open = false;
    dialog.dispatchEvent(new w.Event("close"));
  };
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  w.fetch = (url, options) => new Promise(resolve => {
    calls.push({
      method: options.method, url, body: options.body && JSON.parse(options.body),
      async reply(status, body) {
        resolve(Response.json(body, { status }));
        await settle();
      },
    });
  });
  for (const file of ["src/api.js", "src/start.js", "src/placement.js"]) {
    assert.ok($(`script[src="${file}"]`));
    runInContext(source(file), dom.getInternalVMContext(), { filename: file });
  }
  assert.ok($("#take-test").disabled);
  assert.equal(calls[0].url, "/api/me");
  await calls[0].reply(200, { english_level: "A2", interests: ["music"] });
  $('[name="display_name"]').value = "Robin";
  $("#take-test").click();
  assert.ok(dialog.open);
  assert.equal(calls[1].method, "GET");
  assert.equal(calls[1].url, route);
  function answer(value) {
    $(`input[name="choice"][value="${value}"]`).click();
    $("#test-next").click();
  }
  return { $, dialog, calls, answer };
}

test("Тест сохраняет черновик, принимает исправления и подставляет результат сервера в анкету", async t => {
  const { $, dialog, calls, answer } = await openTest(t);
  const misty = $('[name="avatar"][value="misty"]');
  assert.ok(misty.disabled);
  await calls[1].reply(200, quiz);
  assert.ok($("#test-next").disabled);
  answer("C");
  $("#test-close").click();
  await settle();
  assert.ok(!dialog.open);
  $("#take-test").click();
  assert.match($("#test-question").textContent, /Item 2 /);
  $("#test-back").click();
  assert.equal($('[name="choice"]:checked').value, "C");
  answer("B");
  answer("skip");
  for (let i = 2; i < 40; i++) answer("A");
  $("#test-next").click();
  assert.equal(calls.length, 3);
  assert.equal(calls[2].url, route);
  assert.equal(calls[2].method, "POST");
  assert.deepEqual(calls[2].body, {
    version: quiz.version,
    answers: quiz.questions.map(({ id }) => ({ id, answer: id === 1 ? "B" : id === 2 ? null : "A" })),
  });
  await calls[2].reply(200, score);
  assert.equal($("#test-level").textContent.trim(), "B1");
  assert.ok(!$("#test-unlock").hidden);
  assert.match($("#test-unlock").textContent, /Misty/);
  assert.equal($("#test-breakdown").querySelectorAll("li").length, 5);
  $("#test-done").click();
  await settle();
  assert.ok(!dialog.open);
  assert.equal($('[name="english_level"]:checked').value, "B1");
  assert.ok(!misty.disabled);
  misty.click();
  $('#questions button[type="submit"]').click();
  assert.equal(calls[3].method, "PUT");
  assert.equal(calls[3].body.avatar, "misty");
  assert.equal(calls[3].body.english_level, "B1");
  assert.equal(calls[3].body.display_name, "Robin");
  assert.deepEqual(calls[3].body.interests, ["music"]);
});

test("Разбор показывает слова вместо номеров, объясняет пропуски и очищается при повторе", async t => {
  const { $, dialog, calls, answer } = await openTest(t);
  const questions = [
    { id: 9, question: "Yesterday I ___ to the cinema.", options: { A: "go", B: "went", C: "gone" } },
    { id: 10, question: "Look! The baby ___ .", options: { A: "sleeps", B: "slept", C: "is sleeping" } },
  ];
  await calls[1].reply(200, { ...quiz, questions });
  answer("A");
  answer("skip");
  assert.ok($("#test-review").hidden);
  assert.equal($("#test-mistakes").children.length, 0);
  const mistakes = [
    { ...questions[0], level: "A2", selected: "go", correct: "went", explanation: "Use the past form of <go>." },
    { ...questions[1], level: "A2", selected: null, correct: "is sleeping", explanation: "This is happening now." },
  ];
  await calls[2].reply(200, { level: "A1", by_level: { A2: { correct: 0, total: 2 } }, mistakes });
  assert.equal($("#test-review-count").textContent, "2");
  assert.equal($("#test-review").hidden, false);
  $("#test-review summary").click();
  assert.ok($("#test-review").open);
  const [first, second] = $("#test-mistakes").children;
  assert.match(first.textContent, /Question 9 · A2/);
  assert.equal(first.querySelector("mark").textContent, "went");
  assert.equal(first.querySelector(".test-choice").textContent, "Your answer · go");
  assert.match(first.textContent, /past form of <go>/);
  assert.equal(first.querySelector("go"), null);
  assert.equal(second.querySelector(".test-answer").textContent, "Look! The baby is sleeping.");
  assert.match(second.textContent, /I don’t know/);
  assert.match(second.textContent, /happening now/);
  assert.equal(calls.length, 3);
  assert.equal(dialog.ownerDocument.defaultView.sessionStorage.getItem("multilingo.placement"), null);
  $("#test-done").click();
  await settle();
  assert.equal($("#test-mistakes").children.length, 0);
  $("#take-test").click();
  await calls[3].reply(200, { ...quiz, questions });
  answer("B");
  answer("C");
  await calls[4].reply(200, { level: "A2", by_level: { A2: { correct: 2, total: 2 } }, mistakes: [] });
  assert.ok($("#test-review").hidden);
  assert.equal($("#test-mistakes").children.length, 0);
});

test("Повтор загрузки и отправки после сбоя, новое прохождение с первого вопроса", async t => {
  const { $, calls, answer } = await openTest(t);
  await calls[1].reply(503, {});
  $("#test-retry").click();
  await calls[2].reply(200, quiz);
  for (let i = 0; i < 40; i++) answer("C");
  await calls[3].reply(503, {});
  assert.equal($('[name="english_level"]:checked').value, "A2");
  $("#test-next").click();
  assert.deepEqual(calls[4].body, calls[3].body);
  await calls[4].reply(200, score);
  $("#test-done").click();
  await settle();
  $("#take-test").click();
  assert.equal(calls[5].url, route);
  assert.equal(calls[5].method, "GET");
  await calls[5].reply(200, quiz);
  assert.match($("#test-question").textContent, /Item 1 /);
  assert.equal($('[name="choice"]:checked'), null);
});

test("Черновик этой вкладки, клавиши 1–4, Enter и порядок после возврата", async t => {
  const values = Array(40).fill(null);
  values[0] = "A";
  const { $, dialog, calls } = await openTest(t, { version: quiz.version, index: 1, answers: values });
  await calls[1].reply(200, quiz);
  const w = dialog.ownerDocument.defaultView;
  const press = key => dialog.dispatchEvent(new w.KeyboardEvent("keydown", { key }));
  assert.match($("#test-question").textContent, /Item 2 /);
  const order = () => [...dialog.querySelectorAll("input")].map(radio => radio.value);
  const original = order();
  press("1");
  assert.equal($("input[name=choice]:checked").value, original[0]);
  press("Enter");
  press("4");
  assert.equal($("input[name=choice]:checked").value, "skip");
  $("#test-back").click();
  assert.deepEqual(order(), original);
  assert.equal($("#test-progress").value, 3);
  assert.equal(calls.length, 2);
});

test("Чужой черновик не подставляется, смена сеанса не меняет уровень", async t => {
  const { $, calls, answer } = await openTest(t, { version: "older", index: 9, answers: Array(40).fill("C") });
  await calls[1].reply(200, quiz);
  assert.match($("#test-question").textContent, /Item 1 /);
  assert.ok($("#test-next").disabled);
  for (let i = 0; i < 40; i++) answer("B");
  await calls[2].reply(409, {});
  assert.equal($('[name="english_level"]:checked').value, "A2");
  assert.ok(!$("#test-retry").hidden);
  assert.ok($("#test-result").hidden);
});
