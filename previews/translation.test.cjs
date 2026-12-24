// Node 24 + jsdom. The preview loads only an empty text input, with no answer list.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const tasks = [
  { number: 7, label: "Video games", source: "Я играю в видеоигры каждый вечер после школы." },
  { number: 110, label: "Travel", source: "Наш пункт назначения — Лондон." },
];
const html = fs.readFileSync(path.join(__dirname, "translation.html"), "utf8")
  .replace("{{tasks}}", JSON.stringify(tasks)).replaceAll("{{origin}}", "http://127.0.0.1:18766");

test("Пишем свой перевод, исправляем его и открываем второе пустое поле", async t => {
  const dom = new JSDOM(html, { runScripts: "dangerously", url: "file:///MultiLingo.html" });
  t.after(() => dom.window.close());
  const w = dom.window;
  const $ = sel => w.document.querySelector(sel);
  const input = $("#answer");
  assert.equal(input.type, "text");
  assert.equal(input.value, "");
  assert.equal($("select, datalist, input[type=radio], input[type=checkbox], #examples"), null);
  assert.equal($("#passage").textContent, tasks[0].source);
  const submitted = [];
  w.fetch = async (url, opts) => {
    submitted.push(JSON.parse(opts.body));
    const correct = submitted.length > 1;
    return { ok: true, status: 200, json: async () => ({ correct, feedback: correct ? "Correct!" : "Check the time." }) };
  };
  const submit = async answer => {
    input.value = answer;
    input.dispatchEvent(new w.Event("input", { bubbles: true }));
    assert.equal($(".feedback").textContent, "");
    $("#exercise").requestSubmit();
    assert.equal($("fieldset").disabled, true);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal($("fieldset").disabled, false);
    assert.equal(input.value, answer);
  };
  await submit("I play games.");
  assert.equal($(".feedback").textContent, "Check the time.");
  await submit("Each evening after school I play video games.");
  assert.ok($(".feedback").classList.contains("correct"));
  $("#skip").click();
  assert.equal($("#passage").textContent, tasks[1].source);
  assert.equal(input.value, "");
  await submit("London is our destination.");
  assert.deepEqual(submitted, [
    { number: 7, answer: "I play games." },
    { number: 7, answer: "Each evening after school I play video games." },
    { number: 110, answer: "London is our destination." },
  ]);
});
