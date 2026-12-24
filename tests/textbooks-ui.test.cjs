// Run with node --test and jsdom. Does not connect to the live site.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const assets = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const script = readFileSync(path.join(assets, "src/textbooks.js"), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
const task = {
  id: "b1-01", topic: "Present perfect", question: "I haven’t arrived ___.",
  choices: ["yet", "already", "yesterday"], rule: "Правило", example: "Example — перевод",
  source: "Workbook <i>§1</i>", attempt: "test-attempt"
};
const preview = {
  level: "B1", profile_level: "B1", total: 3, completed: 0, mistakes: 0,
  assigned: false, task, result: null, review: false
};

async function setup(t, replies, hash = "") {
  const dom = new JSDOM(
    '<header>My course</header><main><section id="personal">Personal lesson</section>' +
    '<section id="textbooks" hidden></section><details id="extra-practice"></details></main>',
    { url: "https://multilingo.test/index.html" + hash, runScripts: "outside-only" }
  );
  const w = dom.window;
  t.after(() => dom.window.close());
  const calls = [];
  w.api = async (endpoint, options = {}) => {
    calls.push(JSON.parse(JSON.stringify({ endpoint, ...options })));
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    return reply;
  };
  w.eval(script);
  await tick();
  const q = key => w.document.querySelector(key);
  const click = async key => { q(key).click(); await tick(); };
  return { w, q, calls, click };
}

test("Preview, help and a single submission with a server-issued attempt id", async t => {
  const result = { correct: false, answer: 0, why: "Объяснение" };
  const { w, q, calls, click } = await setup(t, [
    preview, { ...preview, assigned: true }, { ...preview, result, completed: 1, mistakes: 1 },
    { ...preview, completed: 1, task: { ...task, id: "b1-02", topic: "Next topic" } }
  ]);
  assert.deepEqual(calls, [{ endpoint: "/api/textbooks" }]);
  assert.equal(q("#tb-level").value, "B1");
  assert.equal(q("#tb-level").options.length, 6);
  await click("#tb-start");
  assert.equal(w.location.hash, "#textbooks");
  assert.deepEqual(calls[1], { endpoint: "/api/textbooks/next", method: "POST",
    body: { level: "B1", review: false } });
  assert.equal(q("#tb-check").disabled, true);
  assert.equal(q("#tb-source i"), null);
  await click("#tb-exercise input[value='1']");
  await click("#tb-exercise summary");
  assert.equal(q("#tb-exercise details").open, true);
  assert.equal(q("#tb-example").textContent, task.example);
  assert.equal(q("#tb-exercise input:checked").value, "1");
  q("#tb-check").click();
  q("#tb-check").click();
  await tick();
  assert.equal(calls.length, 3);
  assert.deepEqual(calls[2], { endpoint: "/api/textbooks/answer", method: "POST",
    body: { id: task.id, attempt: task.attempt, choice: 1, level: "B1" } });
  assert.equal(q(".tb-feedback p").textContent, result.why);
  assert.equal(q(".tb-right span").textContent, "yet");
  assert.equal(q(".tb-wrong span").textContent, "already");
  await click("#tb-next");
  assert.equal(calls[3].body.review, false);
  assert.equal(q("#tb-topic").textContent, "Next topic");
  assert.equal(q("#tb-exercise input:checked"), null);
  assert.equal(q("#tb-exercise details").open, false);
  assert.equal(q("header").textContent, "My course");
  assert.equal(q("#personal").textContent, "Personal lesson");
  assert.equal(q("#extra-practice").open, false);
});

test("A completed level never forces a repeat, review requires a click", async t => {
  const done = { ...preview, total: 17, completed: 17, task: null, mistakes: 1 };
  const review = { ...done, review: true, task, assigned: true };
  const { q, calls, click } = await setup(t, [
    done, review, { ...review, mistakes: 0, result: { correct: true, answer: 0, why: "Верно" } },
    { ...done, mistakes: 0 }
  ], "#textbooks");
  assert.equal(calls.length, 1);
  assert.equal(q("#tb-start").hidden, true);
  assert.equal(q("#tb-review").hidden, false);
  assert.equal(q("#textbooks progress").value, 17);
  await click("#tb-review");
  assert.equal(calls[1].body.review, true);
  await click("#tb-exercise input[value='0']");
  await click("#tb-check");
  assert.equal(q("#tb-next").textContent, "Finish review");
  await click("#tb-next");
  assert.equal(q("#tb-review").hidden, true);
  assert.equal(q("#tb-exercise").hidden, true);
  assert.match(q("#tb-topic").textContent, /complete/i);
});

test("Finish all unseen questions before offering review", async t => {
  const last = { ...preview, completed: 2, mistakes: 1 };
  const result = { correct: true, answer: 0, why: "Верно" };
  const { q, click, calls } = await setup(t, [
    last, last, { ...last, completed: 3, result }, { ...last, completed: 3, task: null }
  ]);
  assert.equal(q("#tb-review").hidden, true);
  await click("#tb-start");
  await click("#tb-exercise input");
  await click("#tb-check");
  assert.equal(q("#tb-next").textContent, "Finish practice");
  await click("#tb-next");
  assert.equal(q("#tb-review").hidden, false);
  assert.equal(calls.length, 4);
  assert.equal(calls.filter(c => c.body?.review).length, 0);
});

test("A direct link resumes the assigned question and a stale tab can recover", async t => {
  const resumed = { ...preview, assigned: true };
  const { w, q, calls, click } = await setup(t, [
    resumed, resumed, Object.assign(new Error("Stale attempt"), { status: 409 }),
    resumed, resumed, resumed, { ...preview, level: "C2" }
  ], "#textbooks");
  assert.equal(q("#tb-exercise").hidden, false);
  await click("#tb-exercise input");
  await click("#tb-check");
  assert.equal(q(".tb-error").hidden, false);
  await click(".tb-error button");
  assert.equal(calls.filter(c => c.endpoint.endsWith("/answer")).length, 1);
  assert.equal(q(".tb-error").hidden, true);
  await click("#tb-back");
  assert.equal(w.location.hash, "");
  assert.equal(q("#tb-start").textContent, "Continue practice");
  q("#tb-level").value = "C2";
  q("#tb-level").dispatchEvent(new w.Event("change"));
  await tick();
  assert.equal(calls.at(-1).endpoint, "/api/textbooks?level=C2");
  assert.equal(q("#tb-level").value, "C2");
  assert.equal(q("#tb-exercise").hidden, true);
});

test("Errors can be retried without touching the rest of the course", async t => {
  const { q, click } = await setup(t, [new Error("Unavailable"), preview]);
  assert.equal(q(".tb-error").hidden, false);
  await click(".tb-error button");
  assert.equal(q(".tb-error").hidden, true);
  assert.equal(q("#tb-topic").textContent, task.topic);
  assert.equal(q("#personal").hidden, false);
});
