// Node 24 + jsdom. Используем настоящую форму и API-клиент, ответы задаём в тестах.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");

function page(t) {
  const virtualConsole = new VirtualConsole();
  const errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  // jsdom поддерживает переход внутри документа. При переходе к курсу исчезнет #start.
  const dom = new JSDOM(source("start.html"), {
    url: "https://multilingo.test/index.html#start", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window;
  const form = w.document.querySelector("#questions");
  const save = form.querySelector("button[type=submit]");
  const status = form.querySelector("#status");
  const field = name => form.elements.namedItem(name);
  const selected = () => Array.from(new w.FormData(form).getAll("interests"));
  const calls = [], routes = [];
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  w.fetch = (url, options) => new Promise(resolve => {
    calls.push({
      method: options.method, url, body: options.body && JSON.parse(options.body),
      async reply(code, body) {
        resolve(Response.json(body, { status: code }));
        await new Promise(done => setImmediate(done));
      },
    });
  });
  for (const file of ["src/api.js", "src/start.js"]) {
    assert.ok(w.document.querySelector('script[src="' + file + '"]'));
    runInContext(source(file), dom.getInternalVMContext(), { filename: file });
    if (file === "src/api.js") w.goToPage = target => routes.push(target);
  }
  assert.equal(save.disabled, true);
  assert.deepEqual(calls.map(c => [c.method, c.url]), [["GET", "/api/me"]]);
  return { w, form, save, status, field, selected, calls, routes };
}

test("Новая анкета начинает с A1 и не отправляет незаполненные переключатели", async t => {
  const { w, form, save, field, calls } = page(t);
  form.dispatchEvent(new w.Event("submit", { cancelable: true }));
  assert.equal(calls.length, 1);
  await calls[0].reply(200, {});
  assert.equal(w.document.documentElement.lang, "en");
  assert.equal(field("english_level").value, "A1");
  assert.deepEqual(Array.from(form.querySelectorAll('[name="study_frequency"]'),
    input => [input.value, input.nextElementSibling.textContent]), [
    ["Каждый день", "Every day"], ["3 раза в неделю", "Three times a week"],
    ["Раз в неделю", "Once a week"], ["По настроению", "Whenever I feel like it"],
  ]);
  assert.equal(field("display_name").value, "");
  assert.equal(save.disabled, false);
  assert.match(save.textContent, /save.*course/i);
  save.click();
  assert.deepEqual(calls[1].body, {
    display_name: "Learner", native_language: "", english_level: "A1", interests: [],
  });
  await calls[1].reply(200, { saved: true });
  assert.equal(w.location.hash, "");
});

test("Анкета загружает все ответы и сохраняет правки одним запросом", async t => {
  const { w, form, field, selected, save, calls } = page(t);
  const profile = {
    display_name: "Лис", native_language: "русский", goal: "study",
    english_level: "B2", study_frequency: "3 раза в неделю", interests: ["film", "sport"],
  };
  await calls[0].reply(200, profile);
  for (const name of ["display_name", "native_language", "goal", "english_level", "study_frequency"]) {
    assert.equal(field(name).value, profile[name]);
  }
  assert.deepEqual(selected(), ["film", "sport"]);
  assert.match(save.textContent, /save.*course/i);
  field("display_name").value = "  Сова  ";
  field("native_language").value = "  английский ";
  field("english_level").value = "C1";
  field("study_frequency").value = "Каждый день";
  field("goal").value = "travel";
  form.querySelector('[value="film"]').click();
  form.querySelector('[value="music"]').click();
  save.click();
  assert.equal(save.disabled, true);
  form.dispatchEvent(new w.Event("submit", { cancelable: true }));
  assert.equal(calls.length, 2);
  assert.equal(calls[1].method, "PUT");
  assert.equal(calls[1].url, "/api/me");
  assert.deepEqual(calls[1].body, {
    display_name: "Сова", native_language: "английский", goal: "travel",
    english_level: "C1", study_frequency: "Каждый день", interests: ["music", "sport"],
  });
  assert.equal(w.location.hash, "#start");
  await calls[1].reply(200, { saved: true });
  assert.equal(w.location.href, "https://multilingo.test/index.html");
});

test("При ошибке загрузки нельзя затереть анкету пустыми ответами", async t => {
  const { save, calls, status } = page(t);
  await calls[0].reply(503, { detail: "Не удалось загрузить анкету" });
  assert.match(status.textContent, /load your profile/);
  assert.equal(save.disabled, true);
  save.click();
  assert.equal(calls.length, 1);
});

test("При ошибке записи ответы остаются в форме и их можно отправить снова", async t => {
  const { w, save, field, calls, status } = page(t);
  await calls[0].reply(200, { display_name: "Learner", interests: ["music"] });
  assert.equal(field("display_name").value, "");
  field("display_name").value = "Кот";
  save.click();
  await calls[1].reply(422, { detail: "Проверь ответы" });
  assert.equal(w.location.hash, "#start");
  assert.equal(save.disabled, false);
  assert.equal(field("display_name").value, "Кот");
  assert.match(status.textContent, /Check your answers/);
  save.click();
  assert.deepEqual(calls[2].body, calls[1].body);
  await calls[2].reply(200, { saved: true });
  assert.equal(w.location.hash, "");
});

test("Истёкший сеанс при сохранении направляет ко входу", async t => {
  const { w, save, calls, routes } = page(t);
  await calls[0].reply(200, {});
  save.click();
  await calls[1].reply(401, {});
  assert.deepEqual(routes, ["auth.html#login"]);
  assert.equal(w.location.hash, "#start");
});
