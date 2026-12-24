// Run with node --test and jsdom. MULTILINGO_PERSONAL_STATIC adds the patched lesson page.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const assets = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const page = process.env.MULTILINGO_PERSONAL_STATIC;
const read = (file, root = assets) => readFileSync(path.join(root, file), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

function setup(t, html = '<main><h1>Adverbs</h1><div id="practice-picker" hidden></div><p id="progress"></p></main>') {
  const { window } = new JSDOM(html, {
    url: "https://multilingo.test/lesson.html?personal=17&id=5", runScripts: "outside-only"
  });
  t.after(() => window.close());
  const dialog = window.HTMLDialogElement.prototype;
  dialog.showModal = function () { this.open = true; };
  dialog.close = function () { this.open = false; this.dispatchEvent(new window.Event("close")); };
  window.eval(read("src/practice-picker.js"));
  window.eval(read("src/personal-picker.js"));
  const tasks = [
    { exercise_id: 3, section_label: "Vocabulary", title: "Find a pair", solved: true },
    { exercise_id: 5, section_label: "Grammar", title: "Adverbs", solved: false, question: "Choose an adverb." },
    { exercise_id: 7, section_label: "Writing", title: "Write <i>a letter</i>", solved: false }
  ];
  const q = key => window.document.querySelector(key);
  const clicks = [];
  const timer = { start() { clicks.push("start"); }, pause() { clicks.push("pause"); return 8; }, reset() { clicks.push("reset"); } };
  return { window, tasks, q, clicks, timer };
}

test("Personal menu searches the current lesson and can reopen a completed item", t => {
  const { window, tasks, q, clicks, timer } = setup(t);
  const selected = [];
  window.createPersonalPicker({
    tasks, lesson: tasks[1], timer, select: task => selected.push(task), canResume: () => true
  });
  assert.equal(q("#practice-picker").hidden, false);
  assert.equal(q("#progress").textContent, "");
  q("#browse").click();
  assert.equal(q("#practice-library").open, true);
  assert.match(q("#practice-heading").textContent, /Personal lesson/);
  assert.equal(q("#practice-list [aria-current]").dataset.id, "5");
  assert.equal(q("#practice-list i"), null);
  const search = q("#practice-search");
  search.value = "letter";
  search.dispatchEvent(new window.Event("input"));
  assert.equal(q("#practice-list button").dataset.id, "7");
  q("#practice-close").click();
  assert.deepEqual(clicks, ["pause", "start"]);
  q("#lesson-completion").click();
  assert.equal(q("#practice-list").querySelectorAll("button").length, 1);
  q("#practice-list button").click();
  assert.deepEqual(selected, [tasks[0]]);
});

test("Random prioritises remaining exercises and the menu pauses during a submission", t => {
  const { window, tasks, q, clicks, timer } = setup(t);
  const selected = [];
  const picker = window.createPersonalPicker({
    tasks, lesson: tasks[1], timer, select: task => selected.push(task), canResume: () => false
  });
  q("#shuffle").click();
  assert.deepEqual(selected, [tasks[2]]);
  picker.lock(true);
  for (const key of ["#shuffle", "#browse", "#lesson-completion"]) assert.equal(q(key).disabled, true);
  tasks[2].solved = true;
  picker.update();
  picker.lock(false);
  assert.equal(q("#shuffle").disabled, true);
  assert.match(q("#lesson-completion").textContent, /2 of 3/);
  tasks[1].solved = true;
  picker.update();
  picker.lock(false);
  assert.match(q("#lesson-completion").textContent, /3 of 3/);
  assert.equal(q("#shuffle").disabled, false);
  q("#browse").click();
  q("#practice-close").click();
  assert.deepEqual(clicks, ["pause"]);
});

if (page) test("The hosted personal lesson keeps its ID, grading path and study timer", async t => {
  const { window, tasks, q, clicks, timer } = setup(t, read("lesson.html", page));
  let submit;
  window.createStudyTimer = () => timer;
  window.api = async (endpoint, options) => {
    if (endpoint === "/api/my-lessons/17") return { topic: "Travel", level: "B1", exercises: tasks };
    if (endpoint === "/api/my-lessons/17/start") return {};
    assert.equal(endpoint, "/api/my-lessons/17/attempts");
    assert.deepEqual(JSON.parse(JSON.stringify(options.body)), { exercise_id: 5, answer: "often", duration_seconds: 8 });
    return new Promise(resolve => { submit = resolve; });
  };
  window.eval(read("src/lesson.js", page));
  await tick();
  assert.equal(q("h1").textContent, "Adverbs");
  assert.equal(q("#skip").getAttribute("href"), "lesson.html?personal=17&id=7");
  q("#answers input").value = "often";
  q("#browse").click();
  q("#practice-close").click();
  assert.equal(q("#answers input").value, "often");
  q("#exercise button").click();
  assert.equal(q("#browse").disabled, true);
  assert.deepEqual(clicks, ["start", "pause", "start", "pause"]);
  submit({ correct: true, feedback: "Correct!" });
  await tick();
  assert.equal(q("#browse").disabled, false);
  assert.match(q("#lesson-completion").textContent, /2 of 3/);
  assert.equal(q("#next").getAttribute("href"), "lesson.html?personal=17&id=7");
  assert.equal(clicks.at(-1), "reset");
});

if (page) test("A failed answer unlocks navigation, retains input and resumes timing", async t => {
  const { window, tasks, q, clicks, timer } = setup(t, read("lesson.html", page));
  window.createStudyTimer = () => timer;
  window.api = async endpoint => {
    if (endpoint === "/api/my-lessons/17") return { topic: "Travel", level: "B1", exercises: tasks };
    if (endpoint === "/api/my-lessons/17/start") return {};
    throw new Error("Try again");
  };
  window.eval(read("src/lesson.js", page));
  await tick();
  q("#answers input").value = "often";
  q("#exercise button").click();
  await tick();
  assert.equal(q(".feedback").textContent, "Try again");
  assert.equal(q("#browse").disabled, false);
  assert.equal(q("#shuffle").disabled, false);
  assert.equal(q("#answers input").value, "often");
  assert.equal(q("#skip").hidden, false);
  assert.deepEqual(clicks, ["start", "pause", "start"]);
});

if (page) test("An old exercise link opens the original task and returns to My course", async t => {
  const { window, tasks, q, timer } = setup(t, read("lesson.html", page));
  window.history.replaceState(null, "", "lesson.html?id=5");
  window.createStudyTimer = () => timer;
  window.api = async endpoint => {
    assert.equal(endpoint, "/api/course");
    return tasks;
  };
  window.eval(read("src/lesson.js", page));
  await tick();
  assert.equal(q(".back").getAttribute("href"), "index.html");
  assert.equal(q(".back").textContent.trim(), "My course");
  assert.equal(q("#practice-picker").hidden, true);
  assert.equal(q("#browse"), null);
  assert.equal(q("#skip").getAttribute("href"), "lesson.html?id=7");
  assert.equal(q(".trace").hidden, false);
  assert.equal(q("#exercise button").disabled, false);
});
