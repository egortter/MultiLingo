// node --test tests/navigation-ui.test.cjs · jsdom, без сети и реальных сеансов
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const { pages, render } = require("../ops/render-navigation.cjs");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => fs.readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

for (const page of pages) {
  const html = source(page + ".html");
  test(page + " · меню и профиль доступны сразу, даже без JavaScript", () => {
    assert.equal(html, render(page), "Обнови меню командой node ops/render-navigation.cjs");
    const doc = new JSDOM(html).window.document;
    const nav = doc.querySelector("#site-header nav");
    assert.ok(nav);
    const targets = Array.from(nav.querySelectorAll("a"), link => link.getAttribute("href"));
    assert.deepEqual(targets, doc.documentElement.lang === "en" || fs.existsSync(path.join(dir, "listening.html"))
      ? ["index.html", "listening.html", "speaking.html", "vocabulary.html", "cards.html", "games.html"]
      : ["index.html", "speaking.html", "vocabulary.html", "games.html"]);
    assert.equal(doc.querySelectorAll("#site-header .profile[href='start.html']").length, 1);
    assert.ok(doc.querySelector("#logout").hidden);
    for (const link of doc.querySelectorAll("#site-header [href], #site-header img, script[src]")) {
      const file = link.getAttribute("href") || link.getAttribute("src");
      assert.ok(fs.existsSync(path.join(dir, file)), file);
    }
    const scripts = Array.from(doc.scripts);
    assert.ok(scripts.every(script => script.defer));
    assert.deepEqual(scripts.slice(0, 2).map(script => script.getAttribute("src")), ["src/api.js", "src/header.js"]);
    doc.defaultView.close();
  });

  for (const status of [200, 401, 503]) {
    test(page + " · отложенный ответ о сеансе " + status, async t => {
      const dom = new JSDOM(html, { url: "https://multilingo.test/" + page + ".html", runScripts: "outside-only" });
      const { window } = dom;
      t.after(() => window.close());
      const find = selector => window.document.querySelector(selector);
      const profile = find("#site-header .profile");
      profile.focus();
      const calls = [], routes = [];
      let release;
      const wait = new Promise(resolve => { release = resolve; });
      window.fetch = async (url, opts) => {
        calls.push([url, opts.method]);
        await wait;
        if (url === "/api/auth/logout") return new Response(null, { status: 204 });
        return Response.json({ authenticated: status === 200 }, { status });
      };
      const run = name => vm.runInContext(source("src/" + name + ".js"), dom.getInternalVMContext());
      run("api");
      window.goToPage = url => routes.push(url);
      run("header");
      await tick();
      assert.equal(find("#site-header .profile"), profile);
      assert.equal(window.document.activeElement, profile);
      assert.ok(find("#site-header nav"));
      assert.deepEqual(calls, [["/api/auth/session", "GET"]]);
      release();
      await tick();
      assert.equal(find("#site-header .profile"), profile);
      assert.equal(window.document.querySelectorAll("#site-header nav").length, 1);
      assert.deepEqual(routes, status === 401 && page === "index" ? ["auth.html#login"] : []);
      assert.equal(find("#logout").hidden, status !== 200);
      assert.equal(find("#signin").hidden, status === 200);
      if (find(".progress-link")) assert.equal(find(".progress-link").hidden, status !== 200);
      if (status === 200) {
        find("#logout").click();
        await tick();
        assert.deepEqual(calls[1], ["/api/auth/logout", "POST"]);
        assert.deepEqual(routes, ["auth.html#login"]);
      }
    });
  }
}
