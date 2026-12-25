const test = require("node:test");
const assert = require("node:assert/strict");
const { existsSync, readFileSync } = require("node:fs");
const path = require("node:path");

const assets = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = path.join(assets, "stats.html");
const script = path.join(assets, "src/stats.js");
const skip = !process.env.MULTILINGO_STATIC && !existsSync(html) && "Set MULTILINGO_STATIC to the Progress assets";
const games = {
  minigame_crossword: "Crossword", minigame_fillword: "Fillword",
  minigame_snake: "Snake", minigame_wordblast: "Word Blast",
};

async function setup(t) {
  const { JSDOM } = require("jsdom");
  const { window } = new JSDOM(readFileSync(html, "utf8"), {
    url: "https://multilingo.test/stats.html", runScripts: "outside-only",
  });
  t.after(() => window.close());
  const empty = { count: 0, active_days: 0, scored_count: 0 };
  const source = { daily: [], overall: empty, activities: {} };
  const blast = { ...empty, count: 2, total_seconds: 18, active_days: 1, recent_mistakes: ["ship"] };
  window.api = async () => ({
    today: "2026-12-25", overall: { ...blast, recent_mistakes: [] }, achievements: [],
    activities: { minigame_wordblast: blast }, sources: { personal: source, textbook: source },
    activity_labels: { grammar: "Grammar", flashcards: "Flashcards", ...games },
    daily: [{ day: "2026-12-25", activity_type: "minigame_wordblast",
      total_seconds: 18, attempts_count: 2, score_sum: 0, score_max_count: 0 }],
  });
  window.eval(readFileSync(script, "utf8"));
  await new Promise(resolve => setImmediate(resolve));
  const q = key => window.document.querySelector(key);
  assert.equal(q("#report").hidden, false);
  const key = name => window.document.activeElement.dispatchEvent(
    new window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true }));
  return { window, q, key, toggle: q("#games-toggle"), options: q("#game-options"), picker: q("#type-select") };
}

test("Games groups only game filters and closes on selection without resetting the chart", { skip }, async t => {
  const { q, toggle, options, picker } = await setup(t);
  assert.ok(q("#types > button[data-type=flashcards]"));
  assert.equal(q("#types > [data-type^=minigame_]"), null);
  assert.equal(q("#types > #game-filter:last-child #games-toggle"), toggle);
  assert.equal(toggle.textContent.trim(), "Games");
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  assert.ok(options.hidden);
  const buttons = options.querySelectorAll("button[data-type][aria-pressed]");
  assert.deepEqual(Array.from(buttons, b => b.dataset.type).sort(), Object.keys(games).sort());
  q('[data-period="30"]').click();
  q('[data-metric="time"]').click();
  toggle.click();
  assert.equal(toggle.getAttribute("aria-expanded"), "true");
  assert.equal(options.hidden, false);
  assert.equal(picker.value, "all");
  const blast = q("#game-options [data-type=minigame_wordblast]");
  blast.focus();
  blast.click();
  assert.ok(options.hidden);
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  assert.equal(q(":focus"), toggle);
  assert.equal(blast.getAttribute("aria-pressed"), "true");
  assert.equal(toggle.textContent.trim(), "Word Blast");
  assert.equal(picker.value, "minigame_wordblast");
  assert.equal(q("#chart").dataset.period, "30");
  assert.equal(q("#chart").dataset.metric, "time");
  assert.equal(q("#metrics [data-metric=time] b").textContent, "18s");
  assert.match(q("#practice-rule").textContent, /ship/);
  q("#types [data-type=grammar]").click();
  assert.equal(toggle.textContent.trim(), "Games");
  assert.equal(blast.getAttribute("aria-pressed"), "false");
});

test("ArrowDown enters the game list, Escape and outside clicks dismiss it", { skip }, async t => {
  const { q, key, toggle, options, picker } = await setup(t);
  toggle.focus();
  key("ArrowDown");
  assert.equal(options.hidden, false);
  assert.equal(q(":focus"), options.querySelector("button"));
  key("ArrowUp");
  assert.equal(q(":focus"), options.lastElementChild);
  key("ArrowDown");
  assert.equal(q(":focus"), options.firstElementChild);
  key("Escape");
  assert.ok(options.hidden);
  assert.equal(q(":focus"), toggle);
  toggle.click();
  assert.equal(options.hidden, false);
  q("#summary-title").click();
  assert.ok(options.hidden);
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  assert.equal(picker.value, "all");
});

test("Mobile picker, breakdown and lesson sources share the active filter", { skip }, async t => {
  const { window, q, picker, toggle } = await setup(t);
  const group = q('#type-select optgroup[label="Games"]');
  assert.deepEqual(Array.from(group.children, item => item.value).sort(), Object.keys(games).sort());
  picker.value = "minigame_snake";
  picker.dispatchEvent(new window.Event("change"));
  assert.equal(toggle.textContent.trim(), "Snake");
  assert.equal(q("#all-attempts").textContent, "0");
  for (const source of ["personal", "textbook"]) {
    q("#types [data-type=all]").click();
    q("#activities button").click();
    assert.equal(q(":focus"), q("#games-toggle"));
    assert.equal(picker.value, "minigame_wordblast");
    assert.equal(q("#summary-title").textContent, "Word Blast · All time");
    q("#sources [data-source=" + source + "]").click();
    assert.equal(picker.value, "all");
    assert.equal(q("#game-filter"), null);
    assert.equal(q("#type-select optgroup"), null);
    assert.doesNotMatch(q("#practice-rule").textContent, /ship/);
    q("#sources [data-source=all]").click();
    assert.equal(q("#games-toggle").textContent.trim(), "Games");
  }
});
