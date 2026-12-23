// Run with Node 24 and jsdom. No live server, microphone or network needed.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const read = file => readFileSync(path.join(__dirname, file), "utf8");
const app = file => read("../../web_demo/static/" + file);
const tick = () => new Promise(resolve => setImmediate(resolve));

async function setup(t, page, scripts, api) {
  const virtualConsole = new VirtualConsole();
  const errors = [], motion = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(app(page + ".html"), {
    url: "http://localhost/" + page + ".html", runScripts: "outside-only", virtualConsole,
  });
  const w = dom.window;
  const d = w.document;
  const $ = sel => d.querySelector(sel);
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  w.Range.prototype.getBoundingClientRect = () => new w.DOMRect(80, 120, 55, 20);
  w.Element.prototype.animate = function () { motion.push(this); };
  runInContext(app("src/api.js"), dom.getInternalVMContext(), { filename: "api.js" });
  w.getSession = async () => ({ mode: "signed" });
  w.api = api;
  for (const link of d.querySelectorAll('link[rel="stylesheet"]')) {
    d.head.appendChild(d.createElement("style")).textContent = app(link.getAttribute("href"));
  }
  d.head.appendChild(d.createElement("style")).textContent = read("studio.css");
  d.head.appendChild(d.createElement("style")).textContent = app("src/selection.css");
  for (const script of ["header", "selection", ...scripts]) {
    runInContext(app("src/" + script + ".js"), dom.getInternalVMContext(), { filename: script + ".js" });
  }
  runInContext(read("studio.js"), dom.getInternalVMContext(), { filename: "studio.js" });
  await tick();
  return { w, $, motion, key: key => d.dispatchEvent(new w.KeyboardEvent("keydown", { key })) };
}

test("Studio applies after the app styles", async t => {
  for (const page of ["stats", "index", "vocabulary", "games"]) {
    const { w, $ } = await setup(t, page, []);
    assert.match(w.getComputedStyle($("main h1")).fontFamily, /Georgia/);
    assert.ok($(".progress-link"));
  }
});

test("Ratings advance the deck, free practice never rates a card", async t => {
  const cards = [
    { word: "cat", translation: "кот", meaning: "A small animal that purrs." },
    { word: "dog", translation: "пёс", meaning: "An animal that barks." },
  ];
  const examples = {
    cat: { en: "A cat is asleep.", ru: "Кот спит." },
    dog: { en: "A dog is running.", ru: "Пёс бежит." },
  };
  const answers = [];
  const { w, $, motion, key } = await setup(t, "cards", ["paging", "cards"], async (url, opts) => {
    if (url === "/api/vocabulary/details") return { word: opts.body.word, example: examples[opts.body.word] };
    if (url === "/api/cards/answer") {
      answers.push(opts.body.word);
      return { saved: true };
    }
    return { cards: [...cards], total: 2 };
  });
  assert.equal($("#sentence").textContent, examples.cat.en);
  $("#next").click();
  assert.equal($("#word").textContent, "dog");
  key("ArrowLeft");
  for (const card of cards) {
    $("#flip").click();
    await tick();
    assert.equal($("#translation").textContent, card.translation);
    assert.equal($("#sentence").textContent, examples[card.word].ru);
    $("#ratings [data-level='3']").click();
    await tick();
  }
  assert.equal($("#all").getAttribute("aria-pressed"), "true");
  assert.ok(motion.includes($(".prompt")));
  w.matchMedia = () => ({ matches: true });
  motion.length = 0;
  $("#next").click();
  $("#flip").click();
  await tick();
  assert.equal($("#ratings").hidden, true);
  assert.deepEqual(answers, ["cat", "dog"]);
  assert.deepEqual(motion, []);
});

test("Word Blast supports mistakes, repeated letters and a fresh round", async t => {
  const words = ["map", "fan", "pet", "ink", "dot"].map(en => ({ en, idx: 1, letter: en[1], ru: "тест" }));
  const { $, key, motion } = await setup(t, "wordblast", ["wordblast"], async () => ({ words, win: 10, lose: 5 }));
  key("z");
  await tick();
  assert.match($("#message").textContent, /tray/);
  key("e");
  await tick();
  assert.equal($("#message").dataset.state, "miss");
  assert.ok(motion.includes($(".gap")));
  for (const letter of "aaeno") key(letter);
  await tick();
  assert.equal($("#score").textContent, "50 pts");
  assert.equal($("#next").hidden, false);
  $("#next").click();
  await tick();
  assert.equal($("#score").textContent, "0 pts");
});

test("Save word confirms only the selected word and allows retry after 503", async t => {
  const calls = [];
  const { w, $ } = await setup(t, "lesson", [], (url, opts) => new Promise((resolve, reject) => {
    calls.push({ text: opts.body.text, resolve, reject });
  }));
  function select(text) {
    $("#passage").textContent = text;
    $("#passage").hidden = false;
    w.getSelection().selectAllChildren($("#passage"));
    w.document.dispatchEvent(new w.Event("selectionchange"));
  }
  const save = $("[data-action=save]");
  const state = () => $(".selection-menu").dataset.save;
  select("listening");
  save.click();
  save.click();
  await tick();
  assert.equal(state(), "saving");
  select("music");
  calls[0].resolve({ added: true });
  await tick();
  assert.equal(state(), "");
  save.click();
  await tick();
  calls[1].reject(Object.assign(new Error("Service error"), { status: 503 }));
  await tick();
  assert.equal(state(), "retry");
  save.click();
  calls[2].resolve({ added: false });
  await tick();
  assert.equal($(".selection-note").textContent, "Already in your dictionary");
  select("apple");
  save.click();
  calls[3].resolve({ added: true });
  await tick();
  assert.equal(state(), "saved");
  assert.equal($(".selection-note").textContent, "Word saved");
  assert.deepEqual(calls.map(call => call.text), ["listening", "music", "music", "apple"]);
});
