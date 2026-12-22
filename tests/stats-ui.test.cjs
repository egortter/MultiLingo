// Node + jsdom. Все данные тестовые, сетевых запросов нет.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(dir, "stats.html"), "utf8");
const script = readFileSync(path.join(dir, "src/stats.js"), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

const stats = {
  today: "2027-01-03", last_activity_at: "2027-01-03T02:05:04+00:00",
  current_streak_days: 1, best_streak_days: 12, week_seconds: 90, month_seconds: 120, total_seconds: 3920,
  level: { cefr_estimate: "B2", level_score: 72.3, avg_mastery: 80, avg_accuracy: 75, coverage: 49, goals_count: 7 },
  activities: {
    "lesson:101": { count: 4, total_seconds: 3920, avg_score_percent: 75 },
    "unscored": { count: 1, total_seconds: 0, avg_score_percent: null },
  },
  activity_labels: { "lesson:101": "A <b>story</b>" },
};
const rows = [
  ["2026-12-04", "outside", 200, 30, 0, 0],
  ["2026-12-05", "lesson:101", 30, 1, 0, 1],
  ["2026-12-28", "unscored", 0, 1, 0, 0],
  ["2027-01-03", "lesson:101", 80, 3, 300, 3],
  ["2027-01-03", "lesson:102", 10, 1, 0, 1],
  ["2027-01-04", "outside", 100, 20, 2000, 20],
].map(([day, activity_type, total_seconds, attempts_count, score_sum, score_max_count]) =>
  ({ day, activity_type, total_seconds, attempts_count, score_sum, score_max_count }));

function page(t, summary = stats, daily = rows) {
  const virtualConsole = new VirtualConsole();
  const calls = [], errors = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/stats.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  w.api = async url => {
    calls.push(url);
    if (url === "/api/v1/stats") return summary;
    if (url === "/api/v1/stats/daily?days=30") return typeof daily === "function" ? daily() : daily;
    throw new Error("Unexpected route");
  };
  runInContext(script, dom.getInternalVMContext());
  const $ = sel => w.document.querySelector(sel);
  const key = name => w.document.activeElement.dispatchEvent(new w.KeyboardEvent("keydown", { key: name, bubbles: true }));
  return { $, calls, key };
}

test("all-time summary, time windows, CEFR and plain-text labels", async t => {
  const { $, calls } = page(t);
  assert.equal($("#report").hidden, true);
  await tick();
  assert.deepEqual(calls, ["/api/v1/stats", "/api/v1/stats/daily?days=30"]);
  assert.equal($("#report").hidden, false);
  assert.equal($("#first-step").hidden, true);
  assert.match($("#last-practice").textContent, /3 Jan 2027.*02:05 UTC/);
  for (const [id, value] of Object.entries({
    "current-streak": "1 day", "best-streak": "12 days", "week-time": "1m 30s",
    "month-time": "2m", "all-time": "1h 5m", estimate: "B2", "level-score": "72.3 / 100",
    mastery: "80%", accuracy: "75%", coverage: "49%", goals: "7",
  })) assert.equal($("#" + id).textContent, value, id);
  assert.equal($("#activities th").textContent, "A <b>story</b>");
  assert.equal($("#activities b"), null);
  assert.deepEqual(Array.from($("#activities tr").cells, c => c.textContent), ["A <b>story</b>", "4", "1h 5m", "75%"]);
  assert.deepEqual(Array.from($("#activities tr:last-child").cells, c => c.textContent), ["unscored", "1", "—", "—"]);
  assert.equal($("#activities td:last-child").dataset.label, "Accuracy");
});

test("UTC range includes today, combines scored attempts and distinguishes zero from missing", async t => {
  const { $ } = page(t);
  await tick();
  assert.equal($("#chart").childElementCount, 7);
  assert.equal($("#chart button").dataset.day, "2026-12-28");
  assert.equal($('[data-metric="attempts"] b').textContent, "5");
  assert.equal($('[data-metric="accuracy"] b').textContent, "75%");
  assert.equal($('[data-metric="time"] b').textContent, "1m 30s");
  $('[data-metric="accuracy"]').click();
  assert.equal($("#chart button:last-child span").style.height, "75%");
  $("#chart button").click();
  assert.match($("#day-detail").textContent, /1 attempt · Time — · Accuracy —/);
  $('[data-period="30"]').click();
  assert.equal($("#chart").childElementCount, 30);
  assert.equal($("#chart button").dataset.day, "2026-12-05");
  assert.equal($("#chart button:last-child").dataset.day, "2027-01-03");
  assert.equal($('[data-metric="attempts"] b').textContent, "6");
  assert.equal($('[data-metric="accuracy"] b').textContent, "60%");
  assert.equal($('#chart [aria-pressed="true"]').dataset.day, "2026-12-28");
  $("#chart button").click();
  assert.match($("#day-detail").textContent, /Accuracy 0%/);
  $('[data-period="7"]').click();
  assert.equal($('#chart [aria-pressed="true"]').dataset.day, "2027-01-03");
});

test("date buttons navigate by arrow keys, Home and End with a single tab stop", async t => {
  const { $, key } = page(t);
  await tick();
  assert.equal($("#next-day").disabled, true);
  $("#previous-day").click();
  assert.equal($('#chart [aria-pressed="true"]').dataset.day, "2027-01-02");
  $("#next-day").click();
  $("#chart button:last-child").focus();
  key("ArrowLeft");
  assert.equal($(":focus").dataset.day, "2027-01-02");
  assert.match($("#day-detail").textContent, /No attempts/);
  key("ArrowRight");
  assert.equal($(":focus").dataset.day, "2027-01-03");
  key("Home");
  assert.equal($("#previous-day").disabled, true);
  key("ArrowLeft");
  assert.equal($(":focus").dataset.day, "2026-12-28");
  key("End");
  assert.equal($(":focus").dataset.day, "2027-01-03");
  assert.equal($("#chart").querySelectorAll('[tabindex="0"]').length, 1);
});

test("new learner has no fake A1, mastery or accuracy", async t => {
  const { $ } = page(t, {
    ...stats, activities: {}, last_activity_at: null, current_streak_days: 0, best_streak_days: 0,
    week_seconds: 0, month_seconds: 0, total_seconds: 0,
    level: { cefr_estimate: "A1", level_score: 0, avg_mastery: 0, avg_accuracy: 0, coverage: 0, goals_count: 0 },
  }, []);
  await tick();
  assert.equal($("#first-step").hidden, false);
  assert.equal($("#empty-activities").hidden, false);
  assert.equal($("#estimate").textContent, "—");
  assert.equal($("#accuracy").textContent, "—");
  assert.equal($("#mastery").textContent, "—");
  assert.equal($('[data-metric="attempts"] b').textContent, "0");
  assert.equal($('[data-metric="accuracy"] b').textContent, "—");
  assert.equal($("#last-practice").textContent, "");
});

test("failed daily request can be retried without showing partial data", async t => {
  let failed = false;
  const { $, calls } = page(t, stats, () => {
    if (failed) return rows;
    failed = true;
    throw new Error("offline");
  });
  await tick();
  assert.equal($("#report").hidden, true);
  assert.equal($("#load-error").hidden, false);
  $("#retry").click();
  await tick();
  assert.equal($("#load-error").hidden, true);
  assert.equal($("#report").hidden, false);
  assert.equal(calls.length, 4);
});
