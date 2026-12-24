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

const rows = [
  ["2026-12-05", "writing", 30, 1, 0, 1],
  ["2026-12-28", "speaking", 0, 1, 0, 0],
  ["2027-01-03", "listening", 80, 3, 300, 3],
  ["2027-01-03", "writing", 10, 1, 0, 1],
].map(([day, activity_type, total_seconds, attempts_count, score_sum, score_max_count]) =>
  ({ day, activity_type, total_seconds, attempts_count, score_sum, score_max_count }));
const empty = {
  count: 0, total_seconds: 0, avg_score_percent: null, scored_count: 0, last_day: null,
  active_days: 0, current_streak_days: 0, best_streak_days: 0,
};
const stats = {
  today: "2027-01-03", daily: rows, profile_level: "B2",
  overall: { count: 20, total_seconds: 3920, avg_score_percent: 75, scored_count: 16,
    active_days: 15, current_streak_days: 1, best_streak_days: 12, last_day: "2027-01-03" },
  activities: {
    listening: { ...empty, count: 3, total_seconds: 80, scored_count: 3, avg_score_percent: 100,
      active_days: 1, current_streak_days: 1, best_streak_days: 1, last_day: "2027-01-03" },
    writing: { ...empty, count: 13, total_seconds: 3840, scored_count: 13, avg_score_percent: 69.23,
      active_days: 13, current_streak_days: 1, best_streak_days: 11, last_day: "2027-01-03" },
    speaking: { ...empty, count: 4, active_days: 4, best_streak_days: 2, last_day: "2026-12-28" },
  },
  activity_labels: { listening: "Listening", speaking: "Speaking", writing: "Writing", grammar: "Grammar" },
  achievements: [
    { code: "first_attempt", unlocked: true, progress: { current: 1, target: 1 } },
    { code: "time_10h", unlocked: false, progress: { current: 3920, target: 36000 } },
    { code: "speaker_10", unlocked: false, progress: { current: 4, target: 10 } },
    { code: "attempts_100", unlocked: false, progress: { current: 20, target: 100 } },
    { code: "extra", title: "<b>new</b>", description: "A new badge", unlocked: false,
      progress: { current: 0, target: 1 } },
  ],
};

function page(t, summary = stats) {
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
    if (url === "/api/v1/stats") return typeof summary === "function" ? summary() : summary;
    throw new Error("Unexpected route");
  };
  runInContext(script, dom.getInternalVMContext());
  const $ = sel => w.document.querySelector(sel);
  const key = name => w.document.activeElement.dispatchEvent(new w.KeyboardEvent("keydown", { key: name, bubbles: true }));
  return { $, calls, key };
}

test("all-time summary and chart come from one snapshot", async t => {
  const { $, calls } = page(t);
  assert.equal($("#report").hidden, true);
  await tick();
  assert.deepEqual(calls, ["/api/v1/stats"]);
  assert.equal($("#report").hidden, false);
  assert.equal($("#first-step").hidden, true);
  assert.match($("#last-practice").textContent, /3 Jan 2027/);
  for (const [id, value] of Object.entries({
    "current-streak": "1 day", "best-streak": "12 days", "week-time": "1m 30s",
    "month-time": "2m", "all-time": "1h 5m", "all-attempts": "20", "all-accuracy": "75%",
    "active-days": "15", "scored-count": "16", "profile-level": "B2",
  })) assert.equal($("#" + id).textContent, value, id);
  assert.deepEqual(Array.from($("#activities tr").cells, c => c.textContent), ["Writing", "13", "1h 4m", "69.2%"]);
  assert.deepEqual(Array.from($("#activities tr:last-child").cells, c => c.textContent), ["Speaking", "4", "—", "—"]);
  assert.equal($("#activities td:last-child").dataset.label, "Accuracy");
  assert.ok($('a[href="start.html#level-test"]'));
});

test("type picker, table and buttons keep the date, period, metric and global awards", async t => {
  const { $, calls } = page(t);
  await tick();
  $('[data-period="30"]').click();
  $('[data-metric="accuracy"]').click();
  $("#chart button").click();
  $("#activities button").click();
  assert.equal($("#type-select").value, "writing");
  assert.equal($('#types [aria-pressed="true"]').textContent, "Writing");
  assert.equal($("#breakdown").hidden, true);
  assert.equal($("#all-time").textContent, "1h 4m");
  assert.equal($("#week-time").textContent, "10s");
  assert.equal($("#month-time").textContent, "40s");
  assert.equal($("#best-streak").textContent, "11 days");
  assert.equal($("#chart").dataset.period, "30");
  assert.equal($("#chart").dataset.metric, "accuracy");
  assert.equal($('[data-metric="accuracy"] b').textContent, "0%");
  assert.match($("#day-detail").textContent, /1 attempt · Time 30s · Accuracy 0%/);
  $('[data-type="listening"]').click();
  assert.equal($("#all-accuracy").textContent, "100%");
  assert.equal($("#all-attempts").textContent, "3");
  assert.equal($("#all-time").textContent, "1m 20s");
  assert.match($("#day-detail").textContent, /No attempts/);
  const picker = $("#type-select");
  picker.value = "speaking";
  picker.dispatchEvent(new picker.ownerDocument.defaultView.Event("change"));
  assert.equal($("#all-accuracy").textContent, "—");
  assert.match($("#last-practice").textContent, /28 Dec 2026/);
  assert.doesNotMatch($("#practice-rule").textContent, /GigaChat/i);
  assert.match($("#practice-rule").textContent, /grammar and meaning/);
  assert.equal($("#current-streak").textContent, "0 days");
  assert.equal($('[data-metric="attempts"] b').textContent, "1");
  assert.equal($('[data-metric="accuracy"] b').textContent, "—");
  $('[data-type="grammar"]').click();
  assert.equal($("#all-attempts").textContent, "0");
  assert.equal($("#last-practice").textContent, "");
  assert.match($("#summary-note").textContent, /No attempts/);
  assert.equal($("#earned").textContent, "1 of 5 earned");
  $('[data-type="all"]').click();
  assert.equal($("#breakdown").hidden, false);
  assert.equal($("#all-attempts").textContent, "20");
  assert.equal(calls.length, 1);
});

test("achievements follow the report, display progress and expand without interpreting HTML", async t => {
  const { $ } = page(t);
  await tick();
  assert.equal($("#breakdown").nextElementSibling, $("#awards"));
  assert.equal($("#achievements .unlocked span").textContent, "Earned");
  assert.equal($("#achievements progress").value, 4);
  assert.equal($("#achievements progress").max, 10);
  assert.match($("#achievements").textContent, /1h 5m \/ 10h/);
  assert.equal($("#achievements li:last-child").hidden, true);
  $("#more-awards").click();
  assert.equal($("#achievements li:last-child").hidden, false);
  assert.equal($("#achievements li:last-child h3").textContent, "<b>new</b>");
  assert.equal($("#achievements b"), null);
  $("#more-awards").click();
  assert.equal($("#achievements li:last-child").hidden, true);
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

test("new learner sees an empty state and can select any type", async t => {
  const { $ } = page(t, { ...stats, activities: {}, overall: empty, daily: [], achievements: [] });
  await tick();
  assert.equal($("#first-step").hidden, false);
  assert.equal($("#empty-activities").hidden, false);
  assert.equal($("#all-accuracy").textContent, "—");
  assert.equal($('[data-metric="attempts"] b').textContent, "0");
  assert.equal($('[data-metric="accuracy"] b').textContent, "—");
  assert.equal($("#last-practice").textContent, "");
  $('[data-type="writing"]').click();
  assert.equal($("#summary-title").textContent, "Writing · All time");
  assert.equal($("#all-time").textContent, "—");
});

test("failed stats request can be retried without showing partial data", async t => {
  let failed = false;
  const { $, calls } = page(t, () => {
    if (failed) return stats;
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
  assert.equal(calls.length, 2);
});
