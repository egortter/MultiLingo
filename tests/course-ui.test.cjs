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
  { exercise_id: 105, section: "Грамматика", title: "Correct the sentence", kind: "text",
    question: "Fix the mistake.", passage: "We was waiting for the bus." },
  { exercise_id: 109, section: "Чтение", title: "Текст", kind: "multiple", question: "Кто у меня живёт?",
    passage: "I have a dog and a cat.", choices },
  { exercise_id: 110, section: "Письмо", title: "Translate a sentence", kind: "text", translation: true,
    question: "Translate this sentence into English.", passage: "Наш пункт назначения — Лондон." },
  { exercise_id: 111, section: "Письмо", title: "Рассказ", kind: "writing", question: "Расскажи о хобби.",
    min_words: 20, max_words: 40 },
];

async function page(t, id) {
  const errors = [], attempts = [], reviews = [];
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
    if (!["/api/attempts", "/api/grammar/feedback"].includes(route) || options.method !== "POST") throw Error(route);
    const request = Promise.withResolvers();
    const queue = route === "/api/attempts" ? attempts : reviews;
    queue.push({ ...request, body: JSON.parse(options.body) });
    return request.promise;
  };
  for (const script of ["src/api.js", id ? "src/lesson.js" : "src/home.js"]) {
    assert.ok(get('script[src="' + script + '"]'));
    runInContext(source(script), dom.getInternalVMContext(), { filename: script });
  }
  // В приложении это меню подключает шапка страницы.
  if (id) runInContext(source("src/selection.js"), dom.getInternalVMContext(), { filename: "src/selection.js" });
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
    assert.deepEqual(request.body, { exercise_id: id, answer, ...([110, 111].includes(id) && { ai_check: true }),
      ...(seconds && { duration_seconds: seconds }) });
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
  return { get, fill, submit, advance, attempts, reviews, w };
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
  assert.equal(get("#counter").hidden, true);
  fill(input, "cat");
  await submit("cat", null);
  assert.equal(input.value, "cat");
  await submit("cat");
});

test("Перевод допускает свои формулировки и короткие ответы без счётчика слов", async t => {
  const { get, fill, submit, attempts, w } = await page(t, 110);
  const input = get("input[name=answer]");
  const hint = get("#" + input.getAttribute("aria-describedby"));
  assert.equal(hint.hidden, false);
  assert.match(hint.textContent, /own words.*meaning/);
  assert.doesNotMatch(get("#exercise").textContent, /20–40|Target|GigaChat/);
  const timers = [];
  const schedule = w.setTimeout;
  w.setTimeout = (fn, delay) => { timers.push(delay); return schedule(fn, delay); };
  const answer = "We're heading to London.";
  fill(input, answer);
  await submit(answer, null);
  assert.ok(timers.includes(90000));
  assert.equal(input.value, answer);
  await submit(answer);
  assert.deepEqual(attempts[1].body, attempts[0].body);
  assert.equal(get("#next").search, "?id=111");
});

const explanation = { mistake: "were wait", correction: "were waiting", reason: "Use the -ing form after were." };
async function grammarPage(t) {
  const { get, fill, w, attempts, reviews, submit } = await page(t, 105);
  const input = get("input[name=answer]");
  const answer = "We were wait for the bus.";
  fill(input, answer);
  async function check() {
    const ticket = String(attempts.length + 1).padStart(32, "0");
    get("#exercise button").click();
    const attempt = attempts.at(-1);
    assert.deepEqual(attempt.body, { exercise_id: 105, answer });
    attempt.resolve(Response.json({ correct: false, feedback: "Try again.", explanation_ticket: ticket }));
    await tick();
    assert.equal(reviews.length, attempts.length);
    assert.deepEqual(reviews.at(-1).body, { ticket });
    assert.ok(!get("fieldset").disabled && !get("#exercise button").disabled && !get("#skip").hidden);
    assert.match(get(".feedback").textContent, /Try again\..*explanation/);
    assert.ok(!get("#response").textContent.includes(ticket));
    return reviews.at(-1);
  }
  return { check, get, fill, input, w, submit };
}

test("Разбор приходит отдельно, исправление и правило доступны для выделения", async t => {
  const { check, get, input, w } = await grammarPage(t);
  const timers = [];
  const schedule = w.setTimeout;
  w.setTimeout = (fn, delay) => { timers.push(delay); return schedule(fn, delay); };
  const review = await check();
  assert.ok(timers.includes(90000));
  const reason = "Use the <b>-ing</b> form after were.";
  review.resolve(Response.json({ explanation: { ...explanation, reason } }));
  await tick();
  assert.equal(get(".feedback").textContent, "were wait → were waiting\n" + reason);
  assert.equal(get(".feedback b"), null);
  assert.equal(input.value, "We were wait for the bus.");
  w.Range.prototype.getBoundingClientRect = () => new w.DOMRect(80, 120, 55, 20);
  for (const [selector, word] of [["strong", "wait"], [".grammar-correction", "waiting"], [".grammar-reason", "form"]]) {
    const node = get(".feedback " + selector).firstChild;
    const start = node.data.indexOf(word);
    w.getSelection().setBaseAndExtent(node, start, node, start + word.length);
    w.document.dispatchEvent(new w.Event("selectionchange"));
    assert.equal(get(".selection-menu").hidden, false);
    assert.equal(get('.selection-menu [data-action="save"]').hidden, false);
  }
});

test("При сбое или пустом разборе остаётся обычная подсказка", async t => {
  const { check, get } = await grammarPage(t);
  for (const response of [Response.json({}, { status: 503 }), Response.json({ explanation: null })]) {
    const review = await check();
    review.resolve(response);
    await tick();
    assert.equal(get(".feedback").textContent, "Try again.");
  }
});

test("Запоздалый разбор не возвращается после правки и не заменяет результат повтора", async t => {
  const { check, get, input, fill, submit } = await grammarPage(t);
  const first = await check();
  fill(input, "We were waiting");
  first.resolve(Response.json({ explanation }));
  await tick();
  assert.equal(get(".feedback").textContent, "");
  fill(input, "We were wait for the bus.");
  const second = await check();
  const third = await check();
  third.resolve(Response.json({ explanation }));
  await tick();
  second.resolve(Response.json({ explanation: { ...explanation, reason: "Older hint" } }));
  await tick();
  assert.equal(get(".grammar-reason").textContent, explanation.reason);
  const fourth = await check();
  fill(input, "We were waiting for the bus.");
  await submit(input.value);
  fourth.resolve(Response.json({ explanation }));
  await tick();
  assert.equal(get(".feedback").textContent, "Принято");
});

test("Текст для чтения виден, на проверку уходят все отмеченные варианты", async t => {
  const { get, submit } = await page(t, 109);
  assert.match(get("main").textContent, /I have a dog and a cat/);
  get("input[type=checkbox][value=a]").click();
  get("input[type=checkbox][value=b]").click();
  await submit(["a", "b"]);
});

test("Под рассказом остаются счётчик слов и одна кнопка проверки без подписи сервиса", async t => {
  const { get, fill, submit } = await page(t, 111);
  assert.equal(get("#check-writing, #exercise input[type=checkbox]"), null);
  const form = get("#exercise");
  assert.deepEqual(Array.from(form.querySelectorAll("button"), b => b.textContent.trim()), ["Check answer"]);
  assert.equal(get("#writing-hint"), null);
  assert.equal(get("textarea").getAttribute("aria-describedby"), "counter");
  assert.doesNotMatch(form.textContent, /GigaChat|Check word count/i);
  const text = "I love playing the piano. My brother taught me to play my first song when we were both at primary school.";
  fill(get("textarea"), text);
  assert.match(get("#counter").textContent, /\b21\b/);
  await submit(text);
});

test("Проверка принимает 20 и 40 слов, отклоняет 19 и 41 до отправки и даёт исправить ответ", async t => {
  const { get, fill, attempts, submit } = await page(t, 111);
  for (const n of [19, 41]) {
    fill(get("textarea"), "word ".repeat(n));
    get("#exercise button[type=submit]").click();
    assert.match(get(".feedback").textContent, /20–40/);
    assert.equal(attempts.length, 0);
    assert.equal(get("#next").hidden, true);
  }
  const short = "word ".repeat(20);
  fill(get("textarea"), short);
  await submit(short, false);
  assert.equal(get("textarea").value, short);
  const long = "word ".repeat(40);
  fill(get("textarea"), long);
  await submit(long);
});

test("После сбоя GigaChat можно повторить проверку того же текста без обхода оценки", async t => {
  const { get, fill, attempts, w } = await page(t, 111);
  const button = get("#exercise button[type=submit]");
  const answer = "word ".repeat(20);
  fill(get("textarea"), answer);
  const timers = [];
  const schedule = w.setTimeout;
  w.setTimeout = (fn, delay) => { timers.push(delay); return schedule(fn, delay); };
  button.click();
  assert.ok(timers.includes(90000));
  assert.equal(button.disabled, true);
  assert.deepEqual(attempts[0].body, { exercise_id: 111, answer, ai_check: true });
  attempts[0].resolve(Response.json({ detail: "Please try again." }, { status: 503 }));
  await tick();
  assert.equal(get(".feedback").textContent, "Please try again.");
  assert.equal(get("textarea").value, answer);
  assert.equal(get("fieldset").disabled, false);
  assert.equal(get("#next").hidden, true);
  assert.equal(button.disabled, false);
  assert.equal(button.textContent.trim(), "Check answer");
  assert.equal(get("#check-writing"), null);
  assert.equal(attempts.length, 1);
  button.click();
  assert.equal(attempts.length, 2);
  assert.deepEqual(attempts[1].body, attempts[0].body);
  const feedback = "75/100 · <b>Good work!</b>";
  attempts[1].resolve(Response.json({ correct: true, feedback }));
  await tick();
  assert.equal(get(".feedback").textContent, feedback);
  assert.equal(get(".feedback b"), null);
  assert.equal(get("#next").hidden, false);
});
