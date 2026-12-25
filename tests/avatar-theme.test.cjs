// Test the same session-to-theme path on every page, without live accounts.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readdirSync, readFileSync } = require("node:fs");
const path = require("node:path");
const { runInContext } = require("node:vm");
const { JSDOM } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");

function page(name) {
  const dom = new JSDOM(source(name), { runScripts: "outside-only", url: "https://multilingo.test/" + name });
  const w = dom.window;
  const d = w.document;
  assert.ok(d.querySelector('link[rel="icon"][href="assets/logo.svg"]'), name);
  assert.ok(d.querySelector('link[href="src/style.css"]'), name);
  for (const link of d.querySelectorAll('link[rel="stylesheet"]')) {
    const style = d.createElement("style");
    style.textContent = source(new URL(link.href).pathname.slice(1));
    link.replaceWith(style);
  }
  const run = script => runInContext(source("src/" + script + ".js"), dom.getInternalVMContext());
  run("api");
  return { w, d, run };
}

test("У каждого героя своя палитра, неизвестное имя возвращает Mochi", () => {
  const { w, d } = page("index.html");
  try {
    const colors = new Set();
    for (const id of w.eval("Object.keys(avatarLevels)")) {
      w.showProfileAvatar(id);
      assert.equal(d.documentElement.dataset.avatar, id);
      assert.equal(d.querySelector(".personal-art").getAttribute("src"), "assets/avatars/" + id + ".webp");
      const color = w.getComputedStyle(d.documentElement).getPropertyValue("--buddy").trim();
      assert.match(color, /^#[0-9a-f]{6}$/i);
      assert.ok(!colors.has(color), id);
      colors.add(color);
    }
    for (const id of [null, "unknown", "constructor", ["misty"]]) {
      w.showProfileAvatar(id);
      assert.equal(d.documentElement.dataset.avatar, "mochi");
      assert.match(d.querySelector(".personal-art").src, /mochi\.webp$/);
    }
  } finally { w.close(); }
});

test("Фон активного раздела и обложки меняется вместе с персонажем", async () => {
  for (const [name, cover] of [
    ["index.html", ".personal-cover"], ["lesson.html", ".lesson-band"],
    ["start.html", ".profile-banner"], ["stats.html", null],
  ]) {
    const { w, d, run } = page(name);
    try {
      w.fetch = async () => Response.json({ authenticated: true, avatar: "misty" });
      run("header");
      await new Promise(resolve => setImmediate(resolve));
      const current = d.querySelector("#site-header [aria-current=page]");
      assert.ok(current, name);
      if (name === "index.html") {
        assert.equal(w.getComputedStyle(d.querySelector(cover)).backgroundColor, "rgb(198, 230, 255)");
      }
      const expected = d.createElement("span").style;
      for (const id of w.eval("Object.keys(avatarLevels)")) {
        w.previewAvatarTheme(id);
        expected.backgroundColor = w.getComputedStyle(d.documentElement).getPropertyValue("--buddy").trim();
        assert.equal(w.getComputedStyle(current).backgroundColor, expected.backgroundColor, name + " " + id);
        if (cover) assert.equal(w.getComputedStyle(d.querySelector(cover)).backgroundColor,
          expected.backgroundColor, cover + " " + id);
      }
    } finally { w.close(); }
  }
});

test("На главной учебник использует светлый оттенок того же персонажа, что и личный урок", () => {
  const { w, d } = page("index.html");
  try {
    // В отдельной ветке темы нет разметки учебника из серверной сборки.
    if (!d.querySelector("#textbooks")) {
      d.querySelector(".home").insertAdjacentHTML("beforeend",
        '<div class="lesson-cards"><section id="textbooks"></section></div>');
    }
    const book = d.querySelector("#textbooks");
    const lesson = d.querySelector(".personal-cover");
    const expected = d.createElement("span").style;
    for (const id of w.eval("Object.keys(avatarLevels)")) {
      w.showProfileAvatar(id);
      expected.backgroundColor = w.getComputedStyle(d.documentElement).getPropertyValue("--buddy-soft").trim();
      const shade = w.getComputedStyle(book).backgroundColor;
      assert.equal(shade, expected.backgroundColor, id);
      assert.notEqual(shade, w.getComputedStyle(lesson).backgroundColor, id);
    }
  } finally { w.close(); }
});

test("Шапка и упражнение используют аватар сеанса без повторного запроса профиля", async () => {
  for (const name of readdirSync(dir).filter(name => name.endsWith(".html"))) {
    const { w, d, run } = page(name);
    try {
      if (name === "auth.html" || name === "start.html") continue;
      const calls = [];
      w.fetch = async path => {
        calls.push(path);
        return Response.json({ authenticated: true, avatar: "sprout" });
      };
      run("header");
      await new Promise(resolve => setImmediate(resolve));
      assert.deepEqual(calls, ["/api/auth/session"], name);
      assert.equal(d.documentElement.dataset.avatar, "sprout", name);
      assert.match(d.querySelector(".profile img").src, /sprout\.webp$/, name);
      if (name === "index.html" || name === "lesson.html") {
        assert.match(d.querySelector(".personal-art").src, /sprout\.webp$/, name);
      }
    } finally { w.close(); }
  }
});
