// Node 24, jsdom. MULTILINGO_STATIC указывает на каталог static собранного сайта.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const route = "/api/my-lessons/history";
const lesson = {
  id: 21, topic: "Winter sports", level: "B1", grammar: "Modal verbs",
  last_attempt_at: "2026-12-25T09:15:00Z", ready_at: "2026-12-22T09:15:00Z",
  solved: 2, total: 4, correct: 2, attempts: 4, duration_seconds: 132,
  words: [{ word: "skate", translation: "кататься на коньках" }],
  exercises: [
    { exercise_id: 1, title: "Fill in the gap", question: "Which verb?", section_label: "Vocabulary",
      attempts: 1, correct: 1, solved: true, corrected: false, duration_seconds: 30 },
    { exercise_id: 3, title: "Choose a title", question: "Which title?", section_label: "Reading",
      attempts: 2, correct: 1, solved: true, corrected: true, duration_seconds: 60 },
    { exercise_id: 4, title: "Modal verbs", question: "Which sentence?", section_label: "Grammar",
      attempts: 1, correct: 0, solved: false, corrected: false, duration_seconds: 42 },
    { exercise_id: 5, title: "Short writing", question: "Describe skiing.", section_label: "Writing",
      attempts: 0, correct: 0, solved: false, corrected: false, duration_seconds: 0 },
  ],
};

async function open(t, ...responses) {
  const dom = new JSDOM(source("index.html"), {
    url: "https://multilingo.test/", runScripts: "outside-only", pretendToBeVisual: true,
  });
  const w = dom.window;
  t.after(() => w.close());
  const get = selector => w.document.querySelector(selector);
  const calls = [];
  w.fetch = async (url, opts) => {
    calls.push([url, opts.method, opts.cache]);
    return responses.shift();
  };
  assert.ok(get(".lesson-cards + #lesson-history"));
  assert.ok(get('link[href^="src/lesson-history.css"]'));
  assert.ok(get('script[src^="src/lesson-history.js"]'));
  for (const script of ["src/api.js", "src/lesson-history.js"]) w.eval(source(script));
  await tick();
  return { get, calls, more: get("#history-more"), root: get("#lesson-history"),
    refresh: () => w.document.dispatchEvent(new w.Event("visibilitychange")) };
}

test("Shows results, words and links by exercise id even when ids are not contiguous", async t => {
  const { get, root, calls, more } = await open(t, Response.json({ lessons: [lesson], next_before: null }));
  assert.deepEqual(calls, [[route, "GET", "no-store"]]);
  assert.equal(root.hidden, false);
  assert.equal(more.hidden, true);
  const summary = get("#history-list summary");
  assert.match(summary.textContent, /Winter sports.*B1.*Modal verbs/);
  assert.match(summary.textContent, /2 of 4 solved.*50% correct.*4 attempts · 2m 12s/);
  assert.equal(summary.querySelector("time").dateTime, "2026-12-25T09:15:00.000Z");
  assert.equal(summary.querySelector("progress").value, 2);
  assert.equal(summary.querySelector("progress").max, 4);
  summary.click();
  assert.ok(get("#history-list details").open);
  assert.equal(get("#history-list dt").textContent, "skate");
  assert.equal(get("#history-list dd").textContent, "кататься на коньках");
  const links = Array.from(root.querySelectorAll("ol a"));
  assert.deepEqual(links.map(a => a.search), ["?personal=21&id=1", "?personal=21&id=3",
    "?personal=21&id=4", "?personal=21&id=5"]);
  assert.deepEqual(links.map(a => a.querySelector("b").textContent),
    ["Solved", "Corrected", "To review", "Not started"]);
  assert.match(links[1].textContent, /2 attempts · 1 mistake · 1m/);
  assert.match(links[2].textContent, /1 attempt · 1 mistake · 42s/);
});

test("An empty history offers guidance and an expired or unavailable session clears all rows", async t => {
  const { root, refresh, get } = await open(t,
    Response.json({ lessons: [], next_before: null }),
    Response.json({ lessons: [lesson], next_before: null }),
    Response.json({}, { status: 403 }));
  assert.match(get("#history-status").textContent, /first answer/);
  refresh();
  await tick();
  assert.ok(get("#history-list details"));
  refresh();
  await tick();
  assert.equal(root.hidden, true);
  assert.equal(get("#history-list").childElementCount, 0);
});

test("Retries the same cursor without dropping previous results and renders server strings as text", async t => {
  const older = { ...lesson, id: 17, topic: "<img src=x>", grammar: "<script>", last_attempt_at: null };
  const { get, more, calls } = await open(t,
    Response.json({ lessons: [lesson], next_before: 21 }),
    Response.json({}, { status: 503 }),
    Response.json({ lessons: [older], next_before: null }));
  more.click();
  more.click();
  await tick();
  assert.equal(more.textContent, "Try again");
  assert.equal(get("#history-list").childElementCount, 1);
  more.click();
  await tick();
  assert.deepEqual(calls.map(c => c[0]), [route, route + "?before=21", route + "?before=21"]);
  assert.equal(get("#history-list").childElementCount, 2);
  assert.equal(get("#history-list img, #history-list script"), null);
  const last = get("#history-list details:last-child");
  assert.match(last.textContent, /<img src=x>/);
  assert.equal(last.querySelector("time").dateTime, "2026-12-22T09:15:00.000Z");
  assert.equal(more.hidden, true);
});

test("Late API responses cannot overwrite refreshed results", async t => {
  const pending = Promise.withResolvers();
  const { root, refresh } = await open(t, pending.promise,
    Response.json({ lessons: [{ ...lesson, topic: "Learning English" }], next_before: null }));
  refresh();
  await tick();
  pending.resolve(Response.json({ lessons: [lesson], next_before: null }));
  await tick();
  assert.match(root.textContent, /Learning English/);
  assert.doesNotMatch(root.textContent, /Winter sports/);
});
