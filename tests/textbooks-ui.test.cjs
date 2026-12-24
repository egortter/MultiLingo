// Run with node --test and jsdom. No live accounts or network requests.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const assets = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const read = file => readFileSync(path.join(assets, file), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const task = {
  id: "b1-01", topic: "Present perfect", question: "I haven’t arrived ___.",
  choices: ["yet", "already", "yesterday"], rule: "Правило", example: "Example — перевод",
  source: "Workbook <i>§1</i>"
};
const preview = {
  level: "B1", profile_level: "B1", total: 3, completed: 0, mistakes: 0,
  assigned: false, task, result: null, review: false
};
const opened = { ...preview, assigned: true, task: { ...task, attempt: "test-attempt" } };
const graded = { ...opened, completed: 1, mistakes: 1,
  result: { correct: false, answer: 0, why: "Объяснение" } };

async function setup(t, replies, page = "textbook.html") {
  const { window: w } = new JSDOM(read(page.split("?")[0]), {
    url: "https://multilingo.test/" + page, runScripts: "outside-only"
  });
  t.after(() => w.close());
  const q = key => w.document.querySelector(key);
  assert.ok(q('script[src="src/textbooks.js"]'));
  const header = q("header").outerHTML;
  const calls = [];
  w.api = async (endpoint, options = {}) => {
    calls.push(JSON.parse(JSON.stringify({ endpoint, ...options })));
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    return reply;
  };
  // Stand in for the shared timer. A retry must reuse the first measured duration.
  let running = false, seconds = 0;
  w.createStudyTimer = () => ({
    start() { running = true; },
    reset() { seconds = 0; running = false; },
    pause() { running = false; return seconds; }
  });
  const advance = n => { if (running) seconds += n; };
  w.eval(read("src/textbooks.js"));
  await tick();
  assert.equal(q("header").outerHTML, header);
  const click = async key => { q(key).click(); await tick(); };
  return { w, q, calls, click, advance };
}

test("Course cards stay side by side in the markup and never assign a task on preview", async t => {
  const { q, calls } = await setup(t, [preview], "index.html");
  assert.ok(q(".lesson-cards > #personal + #textbooks, .lesson-cards > .hero + #textbooks"));
  assert.equal(q("#textbooks form, #textbooks select"), null);
  assert.equal(q("#tb-start").getAttribute("href"), "textbook.html");
  assert.match(q("#tb-start").textContent, /Start lesson/);
  assert.equal(q("#tb-badge").textContent, "B1");
  assert.equal(q("#tb-topic").textContent, task.topic);
  assert.deepEqual(calls, [{ endpoint: "/api/textbooks" }]);
  if (q("#personal")) {
    assert.ok(q("#personal-open"));
    assert.ok(q("#personal-details"));
    assert.equal(q("#extra-practice").open, false);
  }
});

test("Card reload recovers from a preview error and resumes pending work", async t => {
  const { q, calls, click } = await setup(t, [new Error("Unavailable"), opened], "index.html");
  assert.equal(q(".tb-error").hidden, false);
  await click(".tb-error button");
  assert.equal(q(".tb-error").hidden, true);
  assert.match(q("#tb-start").textContent, /Continue lesson/);
  assert.equal(calls.some(c => c.method === "POST"), false);
});

test("The lesson grades a single timed submission, reveals the rule and resets the next question", async t => {
  const second = { ...opened, completed: 1, task: { ...task, id: "b1-02", topic: "Next topic", attempt: "next" } };
  const { q, calls, click, advance } = await setup(t, [preview, opened, graded, second]);
  assert.equal(q("#tb-back").getAttribute("href"), "index.html");
  assert.equal(q("#tb-stats").getAttribute("href"), "stats.html?source=textbook");
  assert.equal(q("#tb-level").value, "B1");
  assert.equal(q("#tb-level").options.length, 6);
  assert.deepEqual(calls[1], { endpoint: "/api/textbooks/next", method: "POST",
    body: { level: "B1", review: false } });
  assert.equal(q("#tb-check").disabled, true);
  assert.equal(q("#tb-source i"), null);
  await click("#tb-exercise input[value='1']");
  await click("#tb-exercise summary");
  assert.equal(q("#tb-exercise details").open, true);
  assert.equal(q("#tb-rule").textContent, task.rule);
  assert.equal(q("#tb-example").textContent, task.example);
  assert.equal(q("#tb-exercise input:checked").value, "1");
  advance(17);
  q("#tb-check").click();
  q("#tb-check").click();
  await tick();
  assert.equal(calls.length, 3);
  assert.deepEqual(calls[2], { endpoint: "/api/textbooks/answer", method: "POST",
    body: { id: task.id, attempt: opened.task.attempt, choice: 1, level: "B1", duration_seconds: 17 } });
  assert.equal(q(".tb-feedback p").textContent, graded.result.why);
  assert.equal(q(".tb-right span").textContent, "yet");
  assert.equal(q(".tb-wrong span").textContent, "already");
  await click("#tb-next");
  assert.equal(calls[3].body.review, false);
  assert.equal(q("#tb-topic").textContent, "Next topic");
  assert.equal(q("#tb-exercise input:checked"), null);
  assert.equal(q("#tb-exercise details").open, false);
});

test("Finishing a level never forces a repeat, even if the learner made mistakes", async t => {
  const last = { ...opened, completed: 2, mistakes: 1 };
  const result = { correct: true, answer: 0, why: "Верно" };
  const done = { ...last, completed: 3, task: null, assigned: false };
  const review = { ...last, completed: 3, review: true };
  const { q, calls, click } = await setup(t, [last, last, { ...last, completed: 3, result },
    done, review, { ...review, mistakes: 0, result }, { ...done, mistakes: 0 }]);
  await click("#tb-exercise input");
  await click("#tb-check");
  await click("#tb-next");
  assert.equal(calls.filter(c => c.body?.review).length, 0);
  assert.equal(q("#tb-review").hidden, false);
  assert.equal(q("#textbooks progress").value, 3);
  await click("#tb-review");
  assert.equal(calls.at(-1).body.review, true);
  await click("#tb-exercise input");
  await click("#tb-check");
  assert.equal(q("#tb-next").textContent, "Finish review");
  await click("#tb-next");
  assert.equal(q("#tb-review").hidden, true);
  assert.equal(q("#tb-exercise").hidden, true);
  assert.match(q("#tb-topic").textContent, /complete/i);
});

test("A timeout retries the same answer and study time", async t => {
  const { calls, click, advance } = await setup(t, [preview, opened, new Error("Timeout"), graded]);
  advance(8);
  await click("#tb-exercise input[value='1']");
  await click("#tb-check");
  advance(20);
  await click(".tb-error button");
  assert.equal(calls[2].body.duration_seconds, 8);
  assert.deepEqual(calls[3], calls[2]);
});

test("Progress deep links open the requested level, stale submissions refresh, and switching levels clears choices", async t => {
  const advanced = { ...opened, level: "C2", task: { ...task, id: "c2-01", attempt: "advanced" } };
  const stale = Object.assign(new Error("Stale attempt"), { status: 409 });
  const { w, q, calls, click } = await setup(t, [
    advanced, advanced, stale, advanced, advanced, preview, opened
  ], "textbook.html?level=C2");
  assert.equal(calls[0].endpoint, "/api/textbooks?level=C2");
  assert.equal(calls[1].body.level, "C2");
  await click("#tb-exercise input");
  await click("#tb-check");
  assert.equal(q(".tb-error").hidden, false);
  await click(".tb-error button");
  assert.equal(calls.filter(c => c.endpoint.endsWith("/answer")).length, 1);
  assert.equal(q(".tb-error").hidden, true);
  await click("#tb-exercise input");
  q("#tb-level").value = "B1";
  q("#tb-level").dispatchEvent(new w.Event("change"));
  await tick();
  assert.equal(calls.at(-1).body.level, "B1");
  assert.equal(q("#tb-level").value, "B1");
  assert.equal(q("#tb-exercise input:checked"), null);
  assert.equal(q("#tb-check").disabled, true);
});
