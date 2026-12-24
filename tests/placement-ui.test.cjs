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

async function openTest(t, { saved, level = "A2", fromProgress = false } = {}) {
  const virtualConsole = new VirtualConsole();
  const errors = [], calls = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source("start.html"), {
    url: "https://multilingo.test/start.html" + (fromProgress ? "#level-test" : ""),
    runScripts: "outside-only", virtualConsole,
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
  await calls[0].reply(200, { english_level: level, interests: ["music"] });
  $('[name="display_name"]').value = "Robin";
  if (!fromProgress) $("#take-test").click();
  assert.ok(dialog.open);
  assert.equal(calls[1].method, "GET");
  assert.equal(calls[1].url, route);
  function answer(value) {
    $(`input[name="choice"][value="${value}"]`).click();
    $("#test-next").click();
  }
  return { $, dialog, calls, answer };
}

for (const level of ["A1", "B1", "C2"]) {
  for (const fromProgress of [false, true]) {
    const entry = fromProgress ? "Progress" : "анкета";
    test(`${entry} · выход без ответов сохраняет прежний выбор ${level} без записи на сервер`, async t => {
      const { $, dialog, calls } = await openTest(t, { level, fromProgress });
      await calls[1].reply(200, quiz);
      assert.equal($("#test-progress").value, 0);
      assert.ok($("#test-next").disabled);
      $("#test-close").click();
      await settle();
      assert.ok(!dialog.open);
      assert.ok($("#test-result").hidden);
      assert.equal($('[name="english_level"]:checked').value, level);
      assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/me"], ["GET", route]]);
    });
  }
}

test("Закрытие до загрузки вопросов не меняет уровень и не открывает тест повторно", async t => {
  const { $, dialog, calls } = await openTest(t, { fromProgress: true });
  $("#test-close").click();
  await calls[1].reply(200, quiz);
  assert.ok(!dialog.open);
  assert.equal($('[name="english_level"]:checked').value, "A2");
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/me"], ["GET", route]]);
});

test("Тест сохраняет черновик, принимает исправления и подставляет результат сервера в анкету", async t => {
  const { $, dialog, calls, answer } = await openTest(t);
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
  assert.equal($("#test-breakdown").querySelectorAll("li").length, 5);
  $("#test-done").click();
  await settle();
  assert.ok(!dialog.open);
  assert.equal($('[name="english_level"]:checked').value, "B1");
  $('#questions button[type="submit"]').click();
  assert.equal(calls[3].method, "PUT");
  assert.equal(calls[3].body.english_level, "B1");
  assert.equal(calls[3].body.display_name, "Robin");
  assert.deepEqual(calls[3].body.interests, ["music"]);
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
  const { $, dialog, calls } = await openTest(t, { saved: { version: quiz.version, index: 1, answers: values } });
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
  const { $, calls, answer } = await openTest(t, { saved: { version: "older", index: 9, answers: Array(40).fill("C") } });
  await calls[1].reply(200, quiz);
  assert.match($("#test-question").textContent, /Item 1 /);
  assert.ok($("#test-next").disabled);
  for (let i = 0; i < 40; i++) answer("B");
  await calls[2].reply(409, {});
  assert.equal($('[name="english_level"]:checked').value, "A2");
  assert.ok(!$("#test-retry").hidden);
  assert.ok($("#test-result").hidden);
});
