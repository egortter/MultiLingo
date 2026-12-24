// Run against the assembled server files, including the personal lesson module.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_PERSONAL_STATIC;
const read = file => readFileSync(path.join(dir, file), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const ready = { status: "ready", lessons: [{
  id: 8, topic: "Nature", grammar: "Past simple", solved: 1, total: 3,
  words: [{ word: "river", translation: "река" }]
}] };

async function home(t, states, hash = "") {
  const calls = [], errors = [];
  const virtualConsole = new VirtualConsole().on("jsdomError", err => errors.push(err.message));
  const { window: w } = new JSDOM(read("index.html"), {
    url: "https://multilingo.test/index.html" + hash, runScripts: "outside-only", virtualConsole
  });
  const q = key => w.document.querySelector(key);
  w.fetch = async (endpoint, opts) => {
    calls.push(endpoint);
    if (endpoint === "/api/auth/session") return Response.json({ authenticated: true, avatar: "sprout" });
    if (endpoint === "/api/textbooks") {
      return Response.json({ level: "B1", completed: 2, total: 59, task: { title: "City parks" } });
    }
    if (endpoint === "/api/my-lessons/ensure" && opts.method === "POST") {
      const result = states.shift();
      if (typeof result === "number") return Response.json({}, { status: result });
      if (result) return Response.json({ can_generate: true, profile_level: "B1", lessons: [], ...result });
    }
    if (endpoint === "/api/my-lessons/8") {
      return Response.json({ exercises: [{ exercise_id: 1, title: "Complete", solved: true }] });
    }
    errors.push(endpoint);
    return Response.json({}, { status: 500 });
  };
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
    assert.deepEqual(states, []);
    assert.ok(!calls.includes("/api/course"));
  });
  assert.equal(q('#extra-practice, #outline-title, #outline, .syllabus, script[src^="src/home.js"]'), null);
  const links = [...w.document.querySelectorAll("#site-header nav a")];
  assert.ok(links.some(link => link.getAttribute("href") === "listening.html"));
  for (const script of [...w.document.querySelectorAll("script[src]")]) {
    w.eval(read(script.getAttribute("src").split("?")[0]));
  }
  await tick();
  assert.ok(links.every(link => link.isConnected));
  assert.equal(q(".progress-link").hidden, false);
  assert.equal(q(".profile").getAttribute("href"), "start.html");
  assert.equal(q("#textbooks").hidden, false);
  assert.equal(q("#tb-start").getAttribute("href"), "textbook.html");
  assert.equal(q("#tb-count").textContent, "2 of 59 complete");
  assert.equal(q("main").textContent.includes("Extra practice"), false);
  return { w, q };
}

if (dir) {
  test("My course keeps both lesson cards and the personal activity list on an old bookmark", async t => {
    const { w, q } = await home(t, [ready], "#outline-title");
    assert.equal(q("#personal").hidden, false);
    assert.equal(q("#personal-open").getAttribute("href"), "lesson.html?personal=8");
    assert.equal(q("#personal-progress").value, 1);
    q("#personal-details").open = true;
    await new Promise(resolve => w.setTimeout(resolve, 0));
    await tick();
    assert.equal(q("#personal-tasks a").getAttribute("href"), "lesson.html?personal=8&id=1");
  });

  test("Textbook practice stays available while a lesson is preparing", async t => {
    const { q } = await home(t, [{ status: "generating" }]);
    assert.equal(q("#personal-topic").textContent, "Preparing your lesson");
    assert.equal(q("#personal-open").hidden, true);
  });

  test("A failed lesson request can be retried without loading the old course", async t => {
    const { q } = await home(t, [503, ready]);
    assert.equal(q("#personal-refresh").hidden, false);
    q("#personal-refresh").click();
    await tick();
    assert.equal(q("#personal-open").getAttribute("href"), "lesson.html?personal=8");
    assert.equal(q("#personal-error").hidden, true);
  });

  test("An unavailable lesson service leaves the textbook card accessible", async t => {
    for (const state of [404, { can_generate: false }]) {
      const { q } = await home(t, [state]);
      assert.equal(q("#personal").hidden, true);
      assert.equal(q("#tb-start").hidden, false);
    }
  });
}
