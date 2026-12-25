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
  title: "Waiting for a friend", activity: "grammar",
  source: "Workbook <i>§1</i>",
  link: { kind: "page", label: "Workshop", url: "https://example.org/text.pdf#page=5" }
};
const preview = {
  level: "B1", profile_level: "B1", total: 3, completed: 0, mistakes: 0,
  assigned: false, task, result: null, review: false,
  exercises: [task, { ...task, id: "b1-02", title: "Lunch", topic: "Some or any" },
    { ...task, id: "b1-03", title: "Tickets", topic: "Tickets", activity: "vocabulary" }].map(
    ({ id, title, source, topic, activity }) => ({ id, title, source, topic, activity, done: false }))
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
  assert.ok(q('script[src^="src/textbooks.js"]'));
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
  w.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  w.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new w.Event("close")); };
  w.eval(read("src/practice-picker.js"));
  w.eval(read("src/textbooks.js"));
  await tick();
  assert.equal(q("header").outerHTML, header);
  const click = async key => { q(key).click(); await tick(); };
  return { w, q, calls, click, advance };
}

// Only the hosted course shell includes both home cards.
const courseTest = read("index.html").includes('id="textbooks"') ? test : test.skip;

courseTest("Course cards stay side by side in the markup and never assign a task on preview", async t => {
  const { q, calls } = await setup(t, [preview], "index.html");
  assert.ok(q(".lesson-cards > #personal + #textbooks, .lesson-cards > .hero + #textbooks"));
  assert.equal(q("#textbooks form, #textbooks select"), null);
  assert.equal(q("#tb-start").getAttribute("href"), "textbook.html");
  assert.match(q("#tb-start").textContent, /Start lesson/);
  assert.equal(q("#tb-badge").textContent, "B1");
  assert.equal(q("#tb-topic").textContent, "Up next · " + task.title);
  assert.deepEqual(calls, [{ endpoint: "/api/textbooks" }]);
  if (q("#personal")) {
    assert.ok(q("#personal-open"));
    assert.ok(q("#personal-details"));
    assert.equal(q("#extra-practice"), null);
  }
});

courseTest("Card reload recovers from a preview error and resumes pending work", async t => {
  const { q, calls, click } = await setup(t, [new Error("Unavailable"), opened], "index.html");
  assert.equal(q(".tb-error").hidden, false);
  await click(".tb-error button");
  assert.equal(q(".tb-error").hidden, true);
  assert.match(q("#tb-start").textContent, /Continue lesson/);
  assert.equal(calls.some(c => c.method === "POST"), false);
});

test("The lesson grades a single timed submission, reveals the rule and resets the next question", async t => {
  const second = { ...opened, completed: 1, task: { ...task, id: "b1-02", title: "Next topic", attempt: "next" } };
  const { q, calls, click, advance } = await setup(t, [preview, opened, graded, second]);
  assert.equal(q("#tb-back").getAttribute("href"), "index.html");
  assert.equal(q("#tb-stats").getAttribute("href"), "stats.html?source=textbook");
  assert.equal(q("#tb-level [aria-pressed=true]").textContent, "B1");
  assert.equal(q("#tb-level").children.length, 6);
  assert.equal(q("#tb-level select"), null);
  assert.equal(calls.length, 2);
  assert.equal(q("#tb-before, #tb-intro, #tb-begin"), null);
  assert.equal(q("#tb-exercise").hidden, false);
  assert.equal(q("#tb-exercise details").open, false);
  assert.equal(q("#tb-source").href, task.link.url);
  assert.equal(q("#tb-source").textContent, "Workshop");
  assert.equal(q("#tb-source").target, "_blank");
  assert.equal(q('#tb-reading, a[href*="workbook-"], input[type="file"]'), null);
  assert.ok(q(".tb-level-row #tb-level + #practice-picker #browse"));
  assert.equal(q(".tb-meta #lesson-completion").textContent, "0 of 3 completed");
  await click("#tb-level-toggle");
  assert.equal(q("#tb-level-toggle").getAttribute("aria-expanded"), "true");
  await click("#tb-level [aria-pressed=true]");
  assert.equal(q("#tb-level-toggle").getAttribute("aria-expanded"), "false");
  assert.deepEqual(calls[1], { endpoint: "/api/textbooks/next", method: "POST",
    body: { level: "B1", id: task.id } });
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
  assert.equal(calls[3].endpoint, "/api/textbooks?level=B1");
  assert.equal(q("#tb-topic").textContent, "Next topic");
  assert.equal(q("#tb-exercise input:checked"), null);
  assert.equal(q("#tb-exercise details").open, false);
});

test("Finishing a level never forces a repeat, even if the learner made mistakes", async t => {
  const last = { ...opened, completed: 2, mistakes: 1 };
  const result = { correct: true, answer: 0, why: "Верно" };
  const done = { ...last, completed: 3, task: null, assigned: false };
  const review = { ...last, completed: 3, review: true };
  const { q, calls, click } = await setup(t, [last, { ...last, completed: 3, result },
    done, review, { ...review, mistakes: 0, result }, { ...done, mistakes: 0 }]);
  await click("#tb-exercise input");
  await click("#tb-check");
  await click("#tb-next");
  assert.equal(calls.filter(c => c.body?.review).length, 0);
  assert.equal(q("#tb-review").hidden, false);
  assert.equal(q("#tb-finish").hidden, false);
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
    advanced, stale, advanced, preview, opened
  ], "textbook.html?level=C2");
  assert.equal(calls[0].endpoint, "/api/textbooks?level=C2");
  assert.equal(calls.length, 1);
  await click("#tb-exercise input");
  await click("#tb-check");
  assert.equal(q(".tb-error").hidden, false);
  await click(".tb-error button");
  assert.equal(calls.filter(c => c.endpoint.endsWith("/answer")).length, 1);
  assert.equal(q(".tb-error").hidden, true);
  await click("#tb-exercise input");
  await click("#tb-level button:nth-child(3)");
  assert.equal(calls.at(-2).endpoint, "/api/textbooks?level=B1");
  assert.equal(q("#tb-level [aria-pressed=true]").textContent, "B1");
  assert.equal(q("#tb-exercise input:checked"), null);
  assert.equal(q("#tb-check").disabled, true);
});

test("Type buttons combine with search and completion without selecting an answer", async t => {
  const exercises = opened.exercises.map((item, index) => ({ ...item, done: index === 1 }));
  const { w, q, click, calls } = await setup(t, [{ ...opened, exercises, completed: 1 }, graded]);
  const counts = () => [...q("#practice-filters").querySelectorAll("span")].map(s => Number(s.textContent));
  const rows = () => [...q("#practice-list").children].map(b => b.dataset.id);
  await click("#browse");
  assert.equal(q("#practice-library select"), null);
  const types = q('#practice-types[role="radiogroup"]');
  assert.equal(types.hidden, false);
  assert.deepEqual([...types.querySelectorAll("label")].map(label => label.textContent),
    ["All types", "Grammar", "Vocabulary"]);
  assert.equal(q("#practice-types input:checked").value, "");
  await click('#practice-types input[value="Grammar"]');
  assert.deepEqual(counts(), [2, 1, 1]);
  await click('#practice-filters [data-filter="done"]');
  assert.deepEqual(rows(), ["b1-02"]);
  await click('#practice-types input[value="Vocabulary"]');
  assert.deepEqual(counts(), [1, 1, 0]);
  assert.equal(q("#practice-empty").hidden, false);
  await click('#practice-filters [data-filter="todo"]');
  assert.deepEqual(rows(), ["b1-03"]);
  const search = q("#practice-search");
  search.value = "lunch";
  search.dispatchEvent(new w.Event("input"));
  assert.deepEqual(counts(), [0, 0, 0]);
  await click('#practice-types input[value="Grammar"]');
  assert.deepEqual(counts(), [1, 0, 1]);
  assert.equal(search.value, "lunch");
  await click("#practice-close");
  assert.equal(q("#tb-check").disabled, true);
  await click("#lesson-completion");
  assert.equal(search.value, "");
  assert.equal(q("#practice-types input:checked").value, "");
  assert.deepEqual(counts(), [3, 2, 1]);
  assert.deepEqual(rows(), ["b1-02"]);
  await click('#practice-types input[value="Grammar"]');
  await click("#practice-close");
  assert.equal(calls.length, 1);
  await click("#tb-exercise input[value='2']");
  await click("#tb-check");
  assert.equal(calls[1].body.choice, 2);
});

test("Single-type levels keep the full search field and hide the type controls", async t => {
  const exercises = opened.exercises.filter(item => item.activity === "grammar");
  const { q, click } = await setup(t, [{ ...opened, exercises, total: exercises.length }]);
  await click("#browse");
  assert.equal(q("#practice-types").hidden, true);
  assert.equal(q("#practice-types input, #practice-library select"), null);
  assert.equal(q("#practice-list").children.length, 2);
  assert.equal(q("#practice-search").placeholder, "Search by topic or number");
});

test("Selecting a question links the header to the original exercise at the correct PDF page", async t => {
  const spotlight = { ...task, id: "b1-02", title: "Lunch", source: "Spotlight 9 · p. 148, ex. 2",
    link: { kind: "page", label: "Spotlight 9 · p. 148",
      url: "https://edu.tatar.ru/upload/storage/org6297/files/Spotlight_9_SB_compressed.pdf#page=146" } };
  const second = { ...preview, replace_attempt: "test-attempt", task: spotlight };
  const { w, q, calls, click } = await setup(t, [opened, second, {
    ...second, assigned: true, task: { ...spotlight, attempt: "second" }
  }]);
  await click("#browse");
  assert.equal(q("#practice-list").children.length, 3);
  assert.equal(q("#practice-library").open, true);
  q("#practice-search").value = "some or any";
  q("#practice-search").dispatchEvent(new w.Event("input"));
  assert.equal(q("#practice-list").children.length, 1);
  await click("#practice-list button");
  assert.equal(calls[1].endpoint, "/api/textbooks?level=B1&exercise=b1-02");
  assert.equal(q(".tb-meta #tb-source").href, spotlight.link.url);
  assert.equal(q("#tb-source").textContent, "Spotlight 9 · p. 148");
  assert.equal(q('input[type="file"], a[href*="workbook-"]'), null);
  assert.equal(calls.filter(c => c.method).length, 1);
  assert.deepEqual(calls[2].body, { id: "b1-02", level: "B1", replace_attempt: "test-attempt" });
});

test("An original question clears the reference from the previous exam task", async t => {
  const exam = { ...task, link: { ...task.link, label: "Cambridge C1 · Part 2", format: true } };
  const original = { ...task, id: "b1-02", source: "MultiLingo", link: null };
  const { q, click } = await setup(t, [
    { ...opened, task: exam }, { ...opened, task: original }
  ]);
  assert.equal(q("#tb-source").textContent, "Cambridge C1 · Part 2");
  await click("#shuffle");
  assert.equal(q("#tb-source").hidden, true);
  assert.equal(q("#tb-source").getAttribute("href"), null);
  assert.equal(q("#tb-source").textContent, "");
  assert.equal(q('#textbooks a[href*="workbook-"]'), null);
  assert.equal(q("#tb-exercise").hidden, false);
});

test("Random avoids completed items and the history view never submits an answer", async t => {
  const exercises = preview.exercises.map((item, i) => ({ ...item, done: i === 2 }));
  const partial = { ...opened, exercises, completed: 1 };
  const { q, calls, click } = await setup(t, [partial,
    { ...partial, task: { ...task, id: "b1-02" } },
    { ...partial, task: { ...task, id: "b1-03" }, choice: 1, result: graded.result }
  ]);
  await click("#shuffle");
  assert.match(calls[1].endpoint, /exercise=b1-02/);
  await click("#lesson-completion");
  assert.equal(q("#practice-list").children.length, 1);
  await click("#practice-list button");
  assert.equal(q("#tb-exercise input:checked").value, "1");
  assert.equal(q("#tb-exercise fieldset").disabled, true);
  assert.equal(q("#tb-check").hidden, true);
  assert.equal(q("#tb-next").textContent, "Continue lesson");
  assert.equal(calls.some(c => c.method === "POST"), false);
});

test("A PDF title opens the exact exercise and does not keep a stale ID in the address", async t => {
  const { calls, w, q } = await setup(t, [preview, opened], "textbook.html?level=B1&exercise=b1-01");
  assert.equal(calls[0].endpoint, "/api/textbooks?level=B1&exercise=b1-01");
  assert.equal(q("#tb-topic").textContent, task.title);
  assert.equal(w.location.search, "");
  assert.equal(q("#tb-exercise legend").textContent, task.question);
});

test("A numbered book link opens the exact exercise and accepts the sixth option", async t => {
  const link = { ...task.link, sheet: 5, title: "Reader", author: "A. Writer",
    label: "Reader · p. 3 · Ex. 2", original_choices: true,
    notice: "See the book", license: "CC BY 4.0", license_url: "https://creativecommons.org/licenses/by/4.0/" };
  const page = { ...opened, task: { ...opened.task, link, id: "reader-5-2",
    instruction: "Pick the past form.", choices: ["a", "b", "c", "d", "e", "f"] } };
  const { q, calls, click } = await setup(t, [page, { ...page,
    result: { correct: true, answer: 5, why: "OK" } }], "textbook.html?level=B1&exercise=reader-5-2");
  assert.equal(calls[0].endpoint, "/api/textbooks?level=B1&exercise=reader-5-2");
  assert.equal(q("#tb-source").href, link.url);
  assert.equal(q("#tb-source").textContent, link.label);
  assert.equal(q("#tb-instruction").textContent, page.task.instruction);
  assert.match(q("#tb-origin").textContent, /options from the book/);
  assert.match(q("#tb-author").textContent, /A. Writer/);
  assert.equal(q("#tb-license").href, link.license_url);
  assert.equal(q("#tb-notice").textContent, link.notice);
  await click("#tb-exercise input[value='5']");
  await click("#tb-check");
  assert.equal(calls[1].body.choice, 5);
});

test("An old direct link discloses the change of bank and added options", async t => {
  const { q } = await setup(t, [{ ...preview, retired: true }, opened], "textbook.html?level=B1&exercise=b1-01");
  assert.equal(q(".tb-retired").hidden, false);
  assert.match(q("#tb-origin").textContent, /by MultiLingo/);
  assert.equal(q("#tb-license").hidden, true);
});
