// Node 24 + jsdom. Все запросы и переходы обрабатываются внутри теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const login = "violet_42";
const password = "  Space between words  ";

async function page(t, { url = "auth.html#login", initial = 401, after = 200,
                         profile = {}, profileStatus, post = 200, sessionBody = { authenticated: true } } = {}) {
  const virtualConsole = new VirtualConsole();
  const errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source(url.split("#")[0]), {
    url: "https://multilingo.test/" + url, runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window;
  const $ = id => w.document.getElementById(id);
  const calls = [], routes = [];
  let session = initial;
  t.after(() => {
    assert.equal(w.localStorage.length, 0);
    assert.equal(w.sessionStorage.length, 0);
    assert.deepEqual(errors, []);
    w.close();
  });

  w.fetch = async (input, options = {}) => {
    const target = new URL(input, w.location.href);
    const request = (options.method || "GET") + " " + target.pathname;
    calls.push({ request, body: options.body });
    if (target.origin !== w.location.origin || target.search) errors.push("Неверный адрес запроса");
    function reply(status, data = {}) {
      return new Response(status === 204 ? null : JSON.stringify(data), {
        status, headers: { "Content-Type": "application/json" },
      });
    }
    switch (request) {
      case "GET /api/auth/session": return reply(session, session === 200 ? sessionBody : {});
      case "GET /api/me": return reply(profileStatus ?? session, profile);
      case "POST /api/auth/register":
      case "POST /api/auth/login":
        if (post >= 400) return reply(post, { detail: "private-server-error" });
        session = after;
        return reply(post, { authenticated: true });
      case "POST /api/auth/logout":
        session = 401;
        return reply(204);
      default:
        errors.push(request);
        return reply(500);
    }
  };

  function script(name) {
    runInContext(source("src/" + name + ".js"), dom.getInternalVMContext(), { filename: name + ".js" });
  }
  script("api");
  w.goToPage = target => routes.push(target.replace(/^\//, ""));
  script(url.startsWith("auth") ? "auth" : "header");
  await tick();

  async function submit(confirm = password) {
    $("login").value = login;
    $("password").value = password;
    if (w.location.hash === "#register") $("confirm-password").value = confirm;
    $("submit-auth").click();
    await tick();
  }
  return { w, $, calls, routes, submit, posts: () => calls.filter(c => c.request.startsWith("POST ")) };
}

for (const initial of [404, 405, 503]) {
  test("Без доступного входа форма не отправляет пароль, статус " + initial, async t => {
    const { w, $, posts } = await page(t, { initial });
    assert.ok($("login").matches(":disabled"));
    assert.ok($("password").matches(":disabled"));
    $("auth-form").dispatchEvent(new w.Event("submit", { bubbles: true, cancelable: true }));
    await tick();
    assert.equal(posts().length, 0);
  });
}

test("Пароль можно показать и снова скрыть", async t => {
  const { $ } = await page(t);
  $("password").value = password;
  for (const type of ["text", "password"]) {
    $("toggle-password").click();
    assert.equal($("password").type, type);
    assert.equal($("toggle-password").getAttribute("aria-label"), type === "text" ? "Hide password" : "Show password");
    assert.equal($("password").value, password);
  }
});

for (const [mode, profile, next] of [
  ["register", {}, "start.html"], ["login", {}, "start.html"], ["login", { goal: "study" }, "index.html"],
]) {
  test(mode + " → " + next, async t => {
    const { submit, posts, calls, routes } = await page(t, {
      url: "auth.html#" + mode, profile, post: mode === "register" ? 201 : 200,
    });
    await submit();
    assert.equal(posts().length, 1);
    assert.equal(posts()[0].request, "POST /api/auth/" + mode);
    assert.deepEqual(JSON.parse(posts()[0].body), { login, password });
    const after = calls.slice(calls.indexOf(posts()[0]) + 1);
    assert.ok(after.some(c => c.request === "GET /api/auth/session"));
    if (mode === "login") assert.ok(after.some(c => c.request === "GET /api/me"));
    assert.deepEqual(routes, [next]);
  });
}

test("Несовпадение паролей и занятый логин позволяют повторить ввод", async t => {
  const { $, submit, posts, routes } = await page(t, { url: "auth.html#register", post: 409 });
  await submit("Different password");
  assert.match($("auth-message").textContent, /passwords don’t match/);
  assert.equal(posts().length, 0);
  await submit();
  assert.equal(posts().length, 1);
  assert.ok($("auth-message").textContent.trim());
  assert.doesNotMatch($("auth-message").textContent, /private-server-error/);
  assert.match($("auth-message").textContent, /username is taken/);
  assert.ok(!$("submit-auth").matches(":disabled"));
  assert.deepEqual(routes, []);
});

test("Без подтверждения сеанса не переходим к курсу", async t => {
  const { $, submit, posts, routes } = await page(t, { after: 401 });
  await submit();
  assert.equal(posts().length, 1);
  assert.ok($("auth-message").textContent.trim());
  assert.deepEqual(routes, []);
});

test("Один аватар не заменяет анкету при входе", async t => {
  const { submit, routes } = await page(t, { profile: { avatar: "maple" } });
  await submit();
  assert.deepEqual(routes, ["start.html"]);
});

test("После входа один аватар в шапке и уроке, без отдельного приветствия", async t => {
  const { w, $, routes, posts } = await page(t, {
    url: "index.html", initial: 200, sessionBody: { authenticated: true, avatar: "misty" },
  });
  assert.equal($("greeting"), null);
  const portrait = w.document.querySelector("#personal .personal-art");
  assert.match(portrait.src, /\/misty\.webp$/);
  assert.equal(portrait.closest("a").getAttribute("href"), "start.html#avatars");
  assert.match(w.document.querySelector(".profile img").src, /\/misty\.webp$/);
  assert.equal(w.document.querySelector(".profile span").textContent, "Profile");
  assert.equal($("signin").hidden, true);
  assert.equal($("logout").hidden, false);
  $("logout").click();
  await tick();
  assert.deepEqual(posts().map(c => c.request), ["POST /api/auth/logout"]);
  assert.match(routes[0], /^auth\.html(?:#login)?$/);
});

test("У гостя и в карточке, и в меню отображается аватар из профиля", async t => {
  const { w } = await page(t, { url: "index.html", initial: 404, profileStatus: 200, profile: { avatar: "glow" } });
  for (const selector of [".profile img", "#personal .personal-art"]) {
    assert.match(w.document.querySelector(selector).src, /\/glow\.webp$/);
  }
});

test("Одного логина или строкового флага недостаточно для подтверждения входа", async t => {
  for (const sessionBody of [{ login }, { authenticated: "true" }, { authenticated: false }]) {
    const { $, routes, calls } = await page(t, { initial: 200, sessionBody });
    assert.equal($("retry-auth").hidden, false);
    assert.deepEqual(routes, []);
    assert.deepEqual(calls.map(c => c.request), ["GET /api/auth/session"]);
  }
});

test("Истёкший сеанс при обращении к анкете ведёт ко входу", async t => {
  const { w, routes } = await page(t, { url: "index.html", initial: 200, profileStatus: 401 });
  assert.deepEqual(routes, []);
  await assert.rejects(w.api("/api/me"));
  assert.deepEqual(routes, ["auth.html#login"]);
});

test("Гость переключается между анкетой и курсом без ввода данных", async t => {
  const { w, $, posts } = await page(t, { initial: 404 });
  assert.equal($("guest-link").hidden, false);
  assert.equal($("guest-link").getAttribute("href"), "index.html");
  w.document.querySelector('[href="#register"]').click();
  assert.equal($("guest-link").getAttribute("href"), "start.html");
  assert.equal($("confirmation").hidden, false);
  assert.equal($("confirm-password").disabled, true);
  assert.equal($("submit-auth").hidden, true);
  assert.equal(posts().length, 0);
});

test("Ошибка проверки не превращается в гостевой режим", async t => {
  const { $, posts } = await page(t, { initial: 503 });
  assert.equal($("guest-link").hidden, true);
  assert.equal($("retry-auth").hidden, false);
  assert.equal(posts().length, 0);
});

test("Вкладки входа и регистрации принимают нажатия вне отправки формы", async t => {
  const { w, $, submit, posts } = await page(t, { post: 409 });
  // Программный click() игнорирует pointer-events, поэтому проверяем и стили страницы.
  for (const link of w.document.querySelectorAll('link[rel="stylesheet"]')) {
    const style = w.document.createElement("style");
    style.textContent = source(link.getAttribute("href"));
    link.replaceWith(style);
  }
  const loginTab = w.document.querySelector('.modes a[href="#login"]');
  const registerTab = w.document.querySelector('.modes a[href="#register"]');
  function checkTabs(expected) {
    for (const tab of [loginTab, registerTab]) {
      assert.equal(w.getComputedStyle(tab).pointerEvents, expected, tab.textContent);
    }
  }

  assert.equal(w.document.documentElement.lang, "en");
  assert.equal(loginTab.textContent, "Sign in");
  assert.equal(registerTab.textContent, "Sign up");
  assert.equal($("password").placeholder, "Enter your password");
  checkTabs("auto");
  registerTab.click();
  assert.equal($("password").placeholder, "Create a password");
  assert.match($("auth-message").textContent, /at least 10 characters/);
  assert.equal($("confirm-password").required, true);
  assert.equal($("submit-auth").disabled, false);
  const pending = submit();
  checkTabs("none");
  await pending;
  assert.deepEqual(posts().map(call => call.request), ["POST /api/auth/register"]);
  checkTabs("auto");
  loginTab.click();
  assert.equal($("confirmation").hidden, true);
});

test("Смена формы очищает пароль и меняет подсказку менеджеру паролей", async t => {
  const { w, $ } = await page(t);
  $("password").value = password;
  $("toggle-password").click();
  w.document.querySelector('[href="#register"]').click();
  assert.equal($("password").value, "");
  assert.equal($("password").type, "password");
  assert.equal($("password").autocomplete, "new-password");
  assert.equal($("confirm-password").required, true);
  w.document.querySelector('[href="#login"]').click();
  assert.equal($("confirm-password").disabled, true);
  assert.equal($("password").autocomplete, "current-password");
});

test("Неверный пароль не оставляет секрет в форме", async t => {
  const { $, submit, routes } = await page(t, { post: 401 });
  await submit();
  assert.match($("auth-message").textContent, /Incorrect username or password/);
  assert.equal($("password").value, "");
  assert.equal($("submit-auth").disabled, false);
  assert.deepEqual(routes, []);
});

test("Проверка активного сеанса пропускает ненужную форму", async t => {
  const { posts, routes } = await page(t, { initial: 200, profile: { goal: "travel" } });
  assert.deepEqual(routes, ["index.html"]);
  assert.equal(posts().length, 0);
});

test("Регистрация не просит почту и проверяет длину пароля до отправки", async t => {
  const { $, posts } = await page(t, { url: "auth.html#register" });
  $("login").value = "test@example.invalid";
  $("password").value = $("confirm-password").value = password;
  $("submit-auth").click();
  assert.equal($("login").getAttribute("aria-invalid"), "true");
  $("login").value = login;
  $("password").value = $("confirm-password").value = "short";
  $("submit-auth").click();
  assert.equal($("password").getAttribute("aria-invalid"), "true");
  assert.equal(posts().length, 0);
});

test("Ошибка выдачи сеанса не ведёт к анкете и не повторяет регистрацию", async t => {
  const { $, submit, posts, routes } = await page(t, { url: "auth.html#register", post: 503 });
  await submit();
  assert.equal(posts().length, 1);
  assert.match($("auth-message").textContent, /Your account may have been created/);
  assert.equal($("password").value, "");
  assert.equal($("confirm-password").value, "");
  assert.deepEqual(routes, []);
});

test("Долгое ожидание включено только для записи и перевода слова", async () => {
  const limits = [];
  const vm = require("node:vm");
  const context = vm.createContext({
    window: { addEventListener() {} }, AbortController, setTimeout: (_, delay) => limits.push(delay), clearTimeout() {},
    fetch: async () => Response.json({saved: true}),
  });
  runInContext(source("src/api.js"), context);
  for (const [path, method] of [["/api/vocabulary", "POST"], ["/api/selection/translate", "POST"],
                                ["/api/vocabulary", "GET"], ["/api/me", "PUT"]]) {
    await context.api(path, {method});
  }
  assert.deepEqual(limits, [90000, 90000, 15000, 15000]);
});
