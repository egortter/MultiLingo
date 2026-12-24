const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
require(path.join(dir, "src/fillword-engine.js"));
const {build} = globalThis.FillwordEngine;

function random(seed) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  };
}

const cards = text => text.split(" ").map(word => ({word, translation: "перевод " + word}));

function check({size, rows, words, available}, count) {
  assert.equal(rows.length, size);
  for (const row of rows) {
    assert.equal(row.length, size);
    assert.match(row, /^[A-Z]+$/);
  }
  assert.equal(words.length, count);
  assert.ok(count <= available);
  assert.equal(new Set(words.map(item => item.word)).size, count);
  for (const {word, row, col, direction} of words) {
    // Ищем все вхождения, в том числе перекрывающиеся и пересекающиеся.
    const found = [];
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        const across = rows[r].slice(c, c + word.length);
        const down = rows.slice(r, r + word.length).map(line => line[c]).join("");
        if (across === word.toUpperCase()) found.push([r, c, "across"]);
        if (down === word.toUpperCase()) found.push([r, c, "down"]);
      }
    }
    assert.deepEqual(found, [[row, col, direction]], word);
  }
}

test("Три размера, оба направления, все координаты однозначны", () => {
  const pool = cards("bridge ticket train map island journey station suitcase passport adventure " +
    "destination reservation accommodation sightseeing underground platform arrival departure luggage");
  const original = structuredClone(pool);
  for (const [size, count] of [[8, 6], [10, 10], [12, 14]]) {
    for (let seed = 0; seed < 20; seed++) {
      const result = build(pool, size, random(seed));
      check(result, count);
      assert.equal(result.words.filter(entry => entry.direction === "down").length, count / 2);
      assert.equal(result.available, pool.filter(entry => entry.word.length <= size).length);
      for (const {word, translation} of result.words) assert.equal(translation, "перевод " + word);
    }
  }
  assert.deepEqual(pool, original);
});

test("Без подходящих переводов нет учебных слов, без определений можно играть", () => {
  const pool = [null, {}, ...cards("in ice-cream accommodation café Key"), {word: "try again", translation: "снова"},
    {word: "word", meaning: "definition"}, {word: "name", translation: " - "}, {word: "map", translation: "  "}];
  const empty = build(pool, 8);
  assert.equal(empty.available, 0);
  check(empty, 0);
  pool.push({word: " Door ", translation: " дверь "}, {word: "door", translation: "повтор"},
    {word: "BUS", translation: "автобус"}, {word: "elephant", translation: "слон"});
  const small = build(pool, 8, random(3));
  assert.equal(small.available, 3);
  check(small, 3);
  assert.equal(small.words.find(entry => entry.word === "door").translation, "дверь");
});

test("Вложенное слово не дублируется, несовместимые задания не выдаются вместе", () => {
  check(build(cards("cart art car"), 8, random(2)), 3);
  check(build(cards("banana ana"), 10, random(3)), 1);
  check(build(cards("aaa aaaa aaaaa aaaaaa"), 8, () => 0), 1);
  check(build(cards("aaa bbb ccc ddd eee fff"), 8, () => 0), 6);
});

test("Большой словарь и воспроизводимый раунд", () => {
  const pool = Array.from({length: 25000}, (_, i) => ({
    word: "map" + [1, 26, 676, 17576].map(n => String.fromCharCode(97 + Math.floor(i / n) % 26)).join(""),
    translation: String(i),
  }));
  const result = build(pool, 12, random(42));
  assert.equal(result.available, pool.length);
  check(result, 14);
  assert.deepEqual(result, build(pool, 12, random(42)));
});
