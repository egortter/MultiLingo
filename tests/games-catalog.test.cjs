const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync, existsSync } = require("node:fs");
const { JSDOM } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const page = file => JSDOM.fragment(readFileSync(path.join(dir, file), "utf8"));

test("Games links each card to its game and every game back to the catalog", () => {
  const catalog = page("games.html");
  const cards = [...catalog.querySelectorAll("main .game-card")];
  assert.deepEqual(cards.map(card => [
    card.querySelector("h2").textContent, card.getAttribute("href"),
  ]), [
    ["Snake", "snake.html"],
    ["Word Blast", "wordblast.html"],
    ["Crossword", "crossword.html"],
    ["Fillword", "fillword.html"],
  ]);
  for (const card of cards) {
    assert.ok(card.matches("a"));
    assert.equal(card.querySelector("a, button"), null);
    assert.equal(card.querySelector(".primary").textContent.trim(), "Play");
    const game = page(card.getAttribute("href"));
    assert.ok(game.querySelector('a[href="games.html"]'));
  }
  for (const img of catalog.querySelectorAll("main img")) {
    const src = img.getAttribute("src");
    assert.ok(existsSync(path.join(dir, src)), src);
  }
});
