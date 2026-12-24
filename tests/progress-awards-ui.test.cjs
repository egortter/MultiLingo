const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { JSDOM } = require("jsdom");
const assets = process.env.MULTILINGO_STATIC;
const read = file => readFileSync(file, "utf8");

test("Progress lists all current awards and describes the two activity targets", {
  skip: !assets && "Set MULTILINGO_STATIC to the staged website assets",
}, async t => {
  const api = read(path.join(__dirname, "../app/main.py"));
  const fn = api.slice(api.indexOf("def _achievements("), api.indexOf("def create_attempt("));
  const codes = Array.from(fn.matchAll(/\badd\("([a-z0-9_]+)"/g), match => match[1]);
  assert.equal(new Set(codes).size, 30);
  const { window } = new JSDOM(read(path.join(assets, "stats.html")), {
    url: "https://multilingo.test/stats.html", runScripts: "outside-only",
  });
  t.after(() => window.close());
  const targets = { all_rounder: 5, all_types_day: 10 };
  window.api = async () => ({
    today: "2026-12-24", daily: [], overall: { count: 0, active_days: 0, scored_count: 0 },
    activities: {}, activity_labels: {}, achievements: codes.map(code => ({
      code, title: "Missing label", description: "Missing label", unlocked: false,
      progress: { current: 0, target: targets[code] || 1 },
    })),
  });
  window.eval(read(path.join(assets, "src/stats.js")));
  await new Promise(resolve => setImmediate(resolve));
  const q = key => window.document.querySelector(key);
  assert.equal(q("#earned").textContent, "0 of 30 earned");
  assert.equal(q("#more-awards").textContent, "Show all 30 achievements");
  q("#more-awards").click();
  const list = [...window.document.querySelectorAll("#achievements li:not([hidden])")];
  assert.equal(list.length, 30);
  const award = label => list.find(li => li.querySelector("h3").textContent === label);
  assert.match(award("All-rounder").textContent, /Try 5 different activities.*Flashcards.*0 \/ 5/);
  assert.match(award("A bit of everything").textContent, /10 activities in one UTC day.*0 \/ 10/);
  assert.doesNotMatch(q("#achievements").textContent, /Missing label|Mastery|Master 10|First milestone|\{target\}/);
});
