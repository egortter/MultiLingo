// Один вызов tick — один шаг. Время, паузу и отрисовку задаёт страница.
var SnakeEngine = (() => {
  const cols = 17, rows = 13;
  const moves = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };

  function startWord(game) {
    game.step = 0;
    game.body = [{ x: 4, y: 6 }, { x: 3, y: 6 }, { x: 2, y: 6 }];
    game.dir = "right";
    game.turns = [];
    game.status = "playing";
    game.reason = null;
    game.eaten = null;

    // Между яблоками остаются два свободных ряда и проход вдоль стен.
    // Змейка может объехать любую букву, а на старте весь её ряд свободен.
    const cells = [];
    for (const y of [1, 4, 8, 11]) {
      for (const x of [2, 5, 8, 11, 14]) cells.push({ x, y });
    }
    game.apples = game.words[game.index].bank.map(letter => {
      const i = Math.floor(game.random() * cells.length);
      const [cell] = cells.splice(i, 1);
      return { ...cell, letter };
    });
  }

  function create(words, random = Math.random) {
    const game = { words, random, index: 0, score: 0 };
    startWord(game);
    return game;
  }

  function turn(game, dir) {
    if (game.status !== "playing" || !Object.hasOwn(moves, dir) || game.turns.length >= 2) {
      return false;
    }
    // Два быстрых поворота выполняем за два шага. Разворот на месте запрещён.
    const last = game.turns.at(-1) ?? game.dir;
    const vertical = d => d === "up" || d === "down";
    if (vertical(dir) === vertical(last)) return false;
    game.turns.push(dir);
    return true;
  }

  function lose(game, reason, letter = null) {
    game.status = "lost";
    game.reason = reason;
    game.eaten = letter;
  }

  function tick(game) {
    if (game.status !== "playing") return;
    game.dir = game.turns.shift() ?? game.dir;
    const [dx, dy] = moves[game.dir];
    const x = game.body[0].x + dx, y = game.body[0].y + dy;
    if (x < 0 || x >= cols || y < 0 || y >= rows) return lose(game, "wall");

    const here = cell => cell.x === x && cell.y === y;
    // Хвост уйдёт с этой клетки на том же шаге. Под ним яблок быть не может.
    if (game.body.slice(0, -1).some(here)) return lose(game, "self");

    const i = game.apples.findIndex(here);
    if (i === -1) {
      game.body.pop();
    } else {
      const { letter } = game.apples[i];
      const { word } = game.words[game.index];
      if (letter.toLowerCase() !== word[game.step].toLowerCase()) {
        return lose(game, "letter", letter);
      }
      game.apples.splice(i, 1);
      game.step++;
      game.score++;
      if (game.step === word.length) {
        game.status = game.index === game.words.length - 1 ? "won" : "word";
      }
    }
    game.body.unshift({ x, y });
  }

  function next(game) {
    if (game.status !== "word") return;
    game.index++;
    startWord(game);
  }

  return { cols, rows, create, turn, tick, next };
})();

if (typeof module !== "undefined") module.exports = SnakeEngine;
