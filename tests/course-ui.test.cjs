// Node 24 + jsdom. Страницы и клиент API настоящие, сервер заменён ответами теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const choices = [{ id: "a", text: "кот" }, { id: "b", text: "пёс" }, { id: "c", text: "лис" }];
const course = [
  { exercise_id: 101, section: "Слова", title: "Перевод", kind: "single", question: "Dog?", choices },
  { exercise_id: 103, section: "Слова", title: "Пары", kind: "pairs", question: "Подбери пары.",
    words: ["fox", "cat", "dog"], choices },
  { exercise_id: 104, section: "Слова", title: "Слово", kind: "text", question: "Как перевести «кот»?" },
  { exercise_id: 109, section: "Чтение", title: "Текст", kind: "multiple", question: "Кто у меня живёт?",
    passage: "I have a dog and a cat.", choices },
  { exercise_id: 111, section: "Письмо", title: "Рассказ", kind: "writing", question: "Расскажи о хобби.",
    min_words: 20, max_words: 40 },
];

async function page(t, id) {
  const errors = [], attempts = [];
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const file = id ? "lesson.html" : "index.html";
  const url = "https://multilingo.test/" + file + (id ? "?id=" + id : "");
  const dom = new JSDOM(source(file), { url, runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  let now = 0, hidden = false;
  w.performance.now = () => now;
  Object.defineProperty(w.document, "hidden", { get: () => hidden });
  function advance(seconds, background = false) {
    hidden = background;
    w.document.dispatchEvent(new w.Event("visibilitychange"));
    now += seconds * 1000;
  }
  const get = selector => w.document.querySelector(selector);
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  w.fetch = async (route, options) => {
    if (route === "/api/course" && options.method === "GET") {
      return Response.json(course.map(task => ({ ...task, solved: !id && task.exercise_id === 101 })));
    }
    if (route !== "/api/attempts" || options.method !== "POST") throw Error(route);
    const request = Promise.withResolvers();
    attempts.push({ ...request, body: JSON.parse(options.body) });
    return request.promise;
  };
  for (const script of ["src/api.js", id ? "src/lesson.js" : "src/home.js"]) {
    assert.ok(get('script[src="' + script + '"]'));
    runInContext(source(script), dom.getInternalVMContext(), { filename: script });
  }
  await tick();
  function fill(node, value) {
    node.value = value;
    for (const event of ["input", "change"]) node.dispatchEvent(new w.Event(event, { bubbles: true }));
  }
  async function submit(answer, correct = true, seconds = 0) {
    const count = attempts.length;
    const button = get("#exercise button[type=submit]");
    button.click();
    button.click();
    assert.equal(attempts.length, count + 1);
    const request = attempts[count];
    assert.deepEqual(request.body, { exercise_id: id, answer, ...(seconds && { duration_seconds: seconds }) });
    now += 9000; // имитация ожидания API
    if (correct === null) request.reject(new TypeError("offline"));
    else request.resolve(Response.json({
      correct, feedback: correct ? "Принято" : "Попробуй ещё",
      progress: { attempts: count + 1, correct: +correct, solved: +correct },
    }));
    await tick();
    assert.ok(get(".feedback").textContent.trim());
    if (!correct) assert.equal(button.disabled, false);
    assert.equal(get("#next").hidden, !correct);
  }
  return { get, fill, submit, advance };
}

test("Таймер исключает скрытую вкладку и сеть, ограничивает простой и сбрасывается после ответа", async t => {
  const { get, submit, advance } = await page(t, 101);
  get('input[type=radio][value=a]').click();
  advance(6);
  advance(180, true);
  advance(3);
  await submit("a", false, 9);
  advance(900);
  await submit("a", false, 120);
  advance(4);
  await submit("a", true, 4);
});

test("Оглавление открывает каждое задание, продолжение ведёт к первому нерешённому", async t => {
  const { get } = await page(t);
  assert.equal(get("#start").closest("a").search, "?id=103");
  const links = Array.from(get("#outline").querySelectorAll("a"), link => link.pathname + link.search);
  assert.deepEqual(links, course.map(task => "/lesson.html?id=" + task.exercise_id));
});

test("После ошибки можно сменить ответ, после успеха перейти к следующему заданию", async t => {
  const { get, submit } = await page(t, 101);
  get('input[type=radio][value=a]').click();
  await submit("a", false);
  get('input[type=radio][value=b]').click();
  await submit("b");
  assert.equal(get("#next").search, "?id=103");
});

test("Переводы отправляются по порядку исходных слов", async t => {
  const { get, fill, submit } = await page(t, 103);
  const fields = get("#exercise").querySelectorAll("select");
  assert.equal(fields.length, 3);
  const answer = ["c", "a", "b"];
  fields.forEach((field, i) => fill(field, answer[i]));
  await submit(answer);
});

test("После сбоя сети введённый текст остаётся в форме для повтора", async t => {
  const { get, fill, submit } = await page(t, 104);
  const input = get("input[name=answer]");
  fill(input, "cat");
  await submit("cat", null);
  assert.equal(input.value, "cat");
  await submit("cat");
});

test("Текст для чтения виден, на проверку уходят все отмеченные варианты", async t => {
  const { get, submit } = await page(t, 109);
  assert.match(get("main").textContent, /I have a dog and a cat/);
  get("input[type=checkbox][value=a]").click();
  get("input[type=checkbox][value=b]").click();
  await submit(["a", "b"]);
});

test("Счётчик слов обновляется при вводе рассказа, текст передаётся целиком", async t => {
  const { get, fill, submit } = await page(t, 111);
  const text = "I love playing the piano. My brother taught me to play my first song when we were both at primary school.";
  fill(get("textarea"), text);
  assert.match(get("#counter").textContent, /\b21\b/);
  await submit(text);
});
