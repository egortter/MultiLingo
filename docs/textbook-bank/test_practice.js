const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const site = path.resolve(__dirname, "../../web_demo/static");
const { readCatalog, rotation, startPractice } = require(path.join(site, "grammar/practice.js"));
const tasks = require(path.join(site, "grammar/practice.json"));
const index = readCatalog(fs.readFileSync(path.join(site, "grammar/spotlight9.csv"), "utf8"));
const markup = fs.readFileSync(path.join(site, "grammar-practice.html"), "utf8");

test("The library contains one reference per number and two new examples per task", () => {
  assert.equal(index.length, 153);
  assert.equal(new Set(index.map(r => r.id)).size, 153);
  assert.equal(index[7].label, "Обсудить в диалоге, что уже сделано и что ещё предстоит");
  assert.equal(tasks.length, 18);
  for (const t of tasks) {
    assert.equal(t.examples.length, 2);
    for (const { en, ru } of t.examples) {
      assert.match(en, /^[^*]*(?:\*[^*]+\*[^*]*)+$/);
      assert.match(ru, /[а-я]/i);
    }
    assert.equal(t.feedback.length, t.choices.length);
    assert.equal(t.feedback[t.answer], null);
    assert.equal(t.feedback.filter(Boolean).length, 2);
    assert.ok(t.title && t.context && t.hint);
  }
});

test("Rotations keep levels separate and avoid consecutive contexts when possible", () => {
  for (const items of [index, tasks]) {
    const draw = rotation(items);
    assert.equal(draw("C1"), null);
    for (const level of ["A1", "A2", "B1", "B2"]) {
      const expected = items.filter(t => t.estimated_level === level);
      const used = new Set();
      let previous;
      for (let n = 1; n <= expected.length; n++) {
        const { item, number } = draw(level);
        assert.equal(number, n);
        assert.equal(item.estimated_level, level);
        assert.ok(!used.has(item.id));
        if (previous && expected.some(t => !used.has(t.id) &&
          t.context !== previous.context && t.skill_id !== previous.skill_id)) {
          assert.notEqual(item.context, previous.context);
          assert.notEqual(item.skill_id, previous.skill_id);
        }
        used.add(item.id);
        previous = item;
      }
      const next = draw(level);
      assert.equal(next.number, 1);
      assert.notEqual(previous.id, next.item.id);
    }
  }
});

// Test the event handlers against the actual IDs without an account or a network.
class Element {
  children = [];
  classList = { add() {}, remove() {} };
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  addEventListener(event, callback) { this[event] = callback; }
  focus() {}
  querySelector() { return this.selected; }
}

function openTask(task) {
  const elements = new Map(Array.from(markup.matchAll(/ id="([^"]+)"/g), m => [m[1], new Element()]));
  const el = key => elements.get(key);
  global.document = { getElementById: el, createElement: () => new Element() };
  startPractice(tasks, index, new URLSearchParams({ task, guide: "open" }));
  return el;
}

test("Direct links, all 54 answers, switching to the book and clearing the next task", () => {
  for (const task of tasks) {
    const el = openTask(task.id);
    const form = el("exercise");
    assert.equal(el("question").textContent, task.question);
    assert.equal(el("rule").textContent, task.hint);
    assert.ok(el("guide").open);
    for (const n of [0, 1, 2].filter(i => i !== task.answer).concat(task.answer)) {
      const radio = el("choices").children[n].children[0];
      form.selected = radio;
      form.change();
      el("guide").open = false;
      el("switch").onclick();
      assert.equal(el("book").hidden, false);
      assert.equal(el("description").textContent, index.find(r => r.id === task.reference).label);
      el("another").onclick();
      el("switch").onclick();
      assert.equal(form.hidden, false);
      assert.equal(el("choices").children[n].children[0], radio);
      assert.equal(el("result").textContent, "");
      form.submit({ preventDefault() {} });
      assert.equal(el("result").textContent, n === task.answer ? "Верно! " + task.why : task.feedback[n]);
      assert.equal(el("options").disabled, n === task.answer);
    }
    el("continue").onclick();
    assert.equal(el("guide").open, false);
    assert.equal(el("result").textContent, "");
    assert.notEqual(el("question").textContent, task.question);
    assert.ok(el("check").disabled);
    el("level").value = "A1";
    el("level").onchange();
    assert.match(el("position").textContent, /^A1/);
  }
});
