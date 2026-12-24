// Run with node --test and jsdom. All account data is synthetic.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const assets = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(assets, "stats.html"), "utf8");
const script = readFileSync(path.join(assets, "src/stats.js"), "utf8");
const today = "2026-03-07";

function summary(count, total_seconds, avg_score_percent) {
  return { count, total_seconds, avg_score_percent, scored_count: count,
    active_days: 1, current_streak_days: 1, best_streak_days: 1, last_day: today };
}

function report(overall, activities) {
  return { overall, activities, daily: Object.entries(activities).map(([activity_type, row]) => ({
    day: today, activity_type, total_seconds: row.total_seconds, attempts_count: row.count,
    score_sum: row.avg_score_percent * row.scored_count, score_max_count: row.scored_count
  })) };
}

const grammar = summary(2, 20, 50);
const vocab = summary(1, 25, 100);
const personal = summary(1, 5, 0);
const sources = {
  textbook: {
    ...report(summary(3, 45, 66.67), { grammar, vocabulary: vocab }),
    levels: [{ level: "A1", completed: 2, total: 18, mistakes: 0 },
      { level: "B1", completed: 3, total: 23, mistakes: 1 }],
    legacy_completed: 3
  },
  personal: report(personal, { grammar: personal })
};
const stats = {
  ...report(summary(4, 50, 50), { grammar: summary(3, 25, 100 / 3), vocabulary: vocab }),
  today, profile_level: "B1", activity_labels: {
    grammar: "Grammar", vocabulary: "Vocabulary", reading: "Reading", listening: "Listening"
  },
  achievements: [{ code: "first_attempt", unlocked: true, progress: { current: 1, target: 1 } }]
};

async function setup(t, query = "", response = { ...stats, sources }) {
  const { window } = new JSDOM(html,
    { url: "https://multilingo.test/stats.html" + query, runScripts: "outside-only" });
  t.after(() => window.close());
  const calls = [];
  window.api = async url => { calls.push(url); return response; };
  window.eval(script);
  await new Promise(resolve => setImmediate(resolve));
  const q = key => window.document.querySelector(key);
  assert.deepEqual(calls, ["/api/v1/stats"]);
  assert.equal(q("#report").hidden, false);
  return { window, q };
}

test("Textbook deep link separates dated attempts, coverage and global awards", async t => {
  const { q } = await setup(t, "?source=textbook");
  assert.equal(q("#sources [aria-pressed=true]").dataset.source, "textbook");
  assert.equal(q("#all-attempts").textContent, "3");
  assert.equal(q("#all-time").textContent, "45s");
  assert.equal(q("#all-accuracy").textContent, "66.7%");
  assert.equal(q("#textbook-levels").hidden, false);
  assert.match(q("#textbook-count").textContent, /5\D+41/);
  assert.equal(q("#textbook-legacy").hidden, false);
  assert.ok(q('#level-links a[href="textbook.html?level=B1"]'));
  assert.equal(q("#activities").rows.length, 2);
  assert.equal(q("#types [data-type=listening]"), null);
  assert.equal(q("#achievements").children.length, 1);
  assert.match(q("#day-detail").textContent, /3 attempts.*45s/);
});

test("Source and activity filters update the whole chart, including the mobile picker", async t => {
  const { window, q } = await setup(t);
  assert.equal(q("#all-attempts").textContent, "4");
  q("#periods [data-period='30']").click();
  q("#metrics [data-metric=time]").click();
  q("#sources [data-source=textbook]").click();
  q("#type-select").value = "grammar";
  q("#type-select").dispatchEvent(new window.Event("change"));
  assert.equal(q("#all-attempts").textContent, "2");
  assert.equal(q("#all-accuracy").textContent, "50%");
  assert.equal(q("#metrics [data-metric=time] b").textContent, "20s");
  assert.equal(q("#chart").children.length, 30);
  assert.equal(q("#chart").dataset.metric, "time");
  q("#sources [data-source=personal]").click();
  assert.equal(q("#type-select").value, "grammar");
  assert.equal(q("#all-attempts").textContent, "1");
  assert.equal(q("#all-time").textContent, "5s");
  assert.match(q("#day-detail").textContent, /1 attempt.*5s/);
  assert.equal(q("#textbook-levels").hidden, true);
  q("#sources [data-source=all]").click();
  assert.equal(q("#all-attempts").textContent, "3");
  q("#types [data-type=all]").click();
  assert.equal(q("#all-attempts").textContent, "4");
  assert.equal(q("#all-time").textContent, "50s");
  assert.equal(q("#achievements").children.length, 1);
});

test("Empty textbook source never borrows overall attempts and still links to levels", async t => {
  const empty = { ...sources.textbook, ...report(summary(0, 0, null), {}), legacy_completed: 0,
    levels: [{ level: "A1", completed: 0, total: 18, mistakes: 0 }] };
  const { q } = await setup(t, "?source=textbook", { ...stats, sources: { ...sources, textbook: empty } });
  assert.equal(q("#all-attempts").textContent, "0");
  assert.equal(q("#all-accuracy").textContent, "—");
  assert.equal(q("#textbook-legacy").hidden, true);
  assert.ok(q('#level-links a[href="textbook.html?level=A1"]'));
  assert.match(q("#day-detail").textContent, /No attempts/);
});

test("An older stats service continues to show overall totals", async t => {
  const { q } = await setup(t, "?source=textbook", stats);
  assert.equal(q("#all-attempts").textContent, "4");
  assert.equal(q("#textbook-levels").hidden, true);
  q("#types [data-type=grammar]").click();
  assert.equal(q("#all-time").textContent, "25s");
});
