const test = require("node:test");
const assert = require("node:assert/strict");
const { cols, rows, create, turn, tick, next } = require("../web_demo/static/src/snake-engine.js");

const card = word => ({ word, definition: "пример", bank: [...word.toLowerCase(), "x", "y", "z"] });
const start = () => create([card("Apple"), card("bread")], () => 0);

test("На поле достаточно места для десяти букв и трёх лишних, объезды и старт свободны", () => {
  const word = card("strawberry");
  for (const n of [0, 0.25, 0.5, 0.99]) {
    const game = create([word], () => n);
    assert.deepEqual(game.apples.map(a => a.letter).sort(), [...word.bank].sort());
    for (const [i, a] of game.apples.entries()) {
      assert.ok(a.x > 0 && a.x < cols - 1 && a.y > 0 && a.y < rows - 1);
      assert.notEqual(a.y, game.body[0].y);
      for (const b of game.apples.slice(i + 1)) {
        assert.ok(Math.max(Math.abs(a.x - b.x), Math.abs(a.y - b.y)) >= 3);
      }
    }
    for (let i = 0; i < 5; i++) tick(game);
    assert.equal(game.status, "playing");
    assert.deepEqual(game.body[0], { x: 9, y: 6 });
    assert.equal(game.body.length, 3);
    assert.equal(game.score, 0);
  }
});

test("Повороты выполняются по одному за шаг, без разворота и длинной очереди", () => {
  const game = start();
  assert.equal(turn(game, "left"), false);
  assert.equal(turn(game, "right"), false);
  assert.equal(turn(game, "unknown"), false);
  assert.equal(turn(game, "up"), true);
  assert.equal(turn(game, "down"), false);
  assert.equal(turn(game, "left"), true);
  assert.equal(turn(game, "down"), false);
  tick(game);
  assert.deepEqual(game.body[0], { x: 4, y: 5 });
  tick(game);
  assert.deepEqual(game.body[0], { x: 3, y: 5 });
  tick(game);
  assert.deepEqual(game.body[0], { x: 2, y: 5 });
});

test("Стена останавливает раунд, после проигрыша нельзя повернуть или сменить слово", () => {
  const game = start();
  for (let x = 5; x < cols; x++) tick(game);
  assert.equal(game.status, "playing");
  tick(game);
  assert.equal(game.status, "lost");
  assert.equal(game.reason, "wall");
  assert.equal(turn(game, "up"), false);
  tick(game);
  next(game);
  assert.equal(game.index, 0);
  assert.deepEqual(game.body[0], { x: cols - 1, y: 6 });
});

test("Можно занять клетку уходящего хвоста, но врезаться в тело нельзя", () => {
  const game = start();
  game.body = [{ x: 4, y: 6 }, { x: 4, y: 7 }, { x: 5, y: 7 }, { x: 5, y: 6 }];
  const longer = start();
  longer.body = [...game.body, { x: 5, y: 5 }];
  tick(game);
  assert.equal(game.status, "playing");
  assert.deepEqual(game.body[0], { x: 5, y: 6 });
  assert.equal(game.body.length, 4);
  tick(longer);
  assert.equal(longer.status, "lost");
  assert.equal(longer.reason, "self");
});

test("Неверная буква завершает игру и не увеличивает счёт", () => {
  const game = start();
  // Съедаем P, когда слово ещё требует A.
  turn(game, "up");
  for (let i = 0; i < 3; i++) tick(game);
  turn(game, "right");
  tick(game);
  turn(game, "up");
  tick(game);
  tick(game);
  assert.equal(game.status, "lost");
  assert.equal(game.reason, "letter");
  assert.equal(game.eaten, "p");
  assert.equal(game.score, 0);
});

test("Два слова подряд, обе буквы P, рост, пауза между полями и победа", () => {
  const game = start();
  function move(dir, distance) {
    assert.equal(turn(game, dir), true);
    for (let i = 0; i < distance; i++) tick(game);
  }
  // При random() = 0 верные буквы лежат в верхнем ряду слева направо.
  for (let round = 0; round < 2; round++) {
    assert.equal(game.index, round);
    assert.equal(game.step, 0);
    assert.equal(game.dir, "right");
    assert.equal(game.body.length, 3);
    move("up", 3);
    move("left", 3);
    move("up", 2);
    move("right", 1);
    for (let i = 1; i <= 5; i++) {
      if (i > 1) for (let j = 0; j < 3; j++) tick(game);
      assert.equal(game.score, 5 * round + i);
      assert.equal(game.step, i);
      assert.equal(game.body.length, 3 + i);
      assert.equal(game.apples.length, 8 - i);
    }
    assert.equal(game.status, round ? "won" : "word");
    tick(game);
    assert.deepEqual(game.body[0], { x: 14, y: 1 });
    next(game);
  }
  assert.equal(game.status, "won");
  assert.equal(game.score, 10);
  assert.equal(game.words[0].bank.length, 8);
});
