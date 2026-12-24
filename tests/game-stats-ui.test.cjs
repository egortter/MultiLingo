// Run with node --test and jsdom. All account data is synthetic.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const assets = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");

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
  const html = readFileSync(path.join(assets, "stats.html"), "utf8");
  const script = readFileSync(path.join(assets, "src/stats.js"), "utf8");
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

test("Games: recent words, both filters, clean source changes, first achievements", {
  skip: !process.env.MULTILINGO_STATIC && "Set MULTILINGO_STATIC to the staged website assets"
}, async t => {
  const games = {
    minigame_crossword: { ...summary(1, 21, null), scored_count: 0, recent_mistakes: ["train", "plane"] },
    minigame_fillword: { ...summary(2, 33, null), scored_count: 0 },
    minigame_wordblast: { ...summary(1, 15, null), scored_count: 0, recent_mistakes: ["ship"] },
    minigame_snake: { ...summary(1, 14, null), scored_count: 0, recent_mistakes: ["city"] },
  };
  const labels = { ...stats.activity_labels, minigame_crossword: "Crossword", minigame_fillword: "Fillword",
                   minigame_wordblast: "Word Blast", minigame_snake: "Snake"};
  const achievements = ["crossword_first", "fillword_first", "wordblast_first", "snake_first"].map(code => ({
      code, unlocked: true, progress: { current: 1, target: 1 }
  }));
  const { q, window } = await setup(t, "", { ...stats, sources,
    ...report({ ...summary(9,133,50), scored_count: 4 }, { ...stats.activities, ...games }),
    activity_labels: labels, achievements,
  });
  const missed = () => q("#practice-rule strong")?.textContent;
  assert.equal(missed(), undefined);
  assert.equal(q("#earned").textContent, "4 of 4 earned");
  assert.deepEqual([...window.document.querySelectorAll("#achievements h3")].map(node=>node.textContent),
                   ["Crossword","Fillword","Word Blast","Snake"]);
  q("#types [data-type=minigame_crossword]").click();
  assert.equal(missed(), "Recently missed · train, plane");
  assert.equal(q("#all-attempts").textContent, "1");
  assert.equal(q("#all-accuracy").textContent, "—");
  assert.match(q("#practice-rule").textContent, /Each solved puzzle/);
  const picker = q("#type-select");
  picker.value = "minigame_wordblast";
  picker.dispatchEvent(new window.Event("change"));
  assert.equal(missed(), "Recently missed · ship");
  q("#types [data-type=minigame_fillword]").click();
  assert.equal(missed(), undefined);
  assert.match(q("#practice-rule").textContent, /Find all the words/);
  assert.equal(q("#all-attempts").textContent,"2");
  q("#types [data-type=minigame_snake]").click();
  assert.equal(missed(), "Recently missed · city");
  q("#types [data-type=all]").click();
  assert.equal(missed(), undefined);
  assert.equal(q("#all-attempts").textContent, "9");
  for (const source of ["personal", "textbook"]) {
    q("#types [data-type=minigame_crossword]").click();
    assert.equal(missed(), "Recently missed · train, plane");
    q("#sources [data-source=" + source + "]").click();
    assert.equal(picker.value, "all");
    assert.equal(missed(), undefined);
    assert.equal(q("#types [data-type^=minigame]"), null);
    assert.equal(q("#earned").textContent, "4 of 4 earned");
    q("#sources [data-source=all]").click();
    assert.equal(missed(), undefined);
  }
});
