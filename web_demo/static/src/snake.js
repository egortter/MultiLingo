// Время и управление принадлежат странице. Правила одного шага — в snake-engine.js.
(() => {
  const $ = id => document.getElementById(id);
  const engine = window.SnakeEngine;
  const directions = { ArrowUp: "up", ArrowRight: "right", ArrowDown: "down", ArrowLeft: "left" };
  const angles = { up: -90, right: 0, down: 90, left: 180 };
  const arrows = document.querySelectorAll("[data-dir]");
  const action = $("action");
  const hint = $("hint");
  const arena = document.querySelector(".arena");
  const stepMs = 320;
  let game, timer, phase, hinted, roundId, forceDemo;
  let nextTimer, nextRound, pauseAfterCheck, wordsBeforeBatch;

  function center(n) { return 40 * n + 20; }

  function drawSnake() {
    const points = game.body.map(p => center(p.x) + "," + center(p.y)).join(" ");
    for (const id of ["body", "outline", "spots"]) $(id).setAttribute("points", points);
    const { x, y } = game.body[0];
    $("head").setAttribute("transform", "translate(" + center(x) + " " + center(y) + ") rotate(" + angles[game.dir] + ")");
  }

  function drawApples() {
    const svg = name => document.createElementNS("http://www.w3.org/2000/svg", name);
    $("apples").replaceChildren();
    for (const {x, y, letter} of game.apples) {
      const apple = svg("g"), fruit = svg("use"), label = svg("text");
      apple.setAttribute("transform", "translate(" + center(x) + " " + center(y) + ")");
      fruit.setAttribute("href", "#fruit");
      label.setAttribute("y", 11);
      label.textContent = letter.toUpperCase();
      apple.append(fruit, label);
      $("apples").append(apple);
    }
  }

  function showWord() {
    const {word, definition} = game.words[game.index];
    $("progress").textContent = "Word " + (wordsBeforeBatch + game.index + 1);
    $("score").textContent = "Score " + game.score;
    $("meaning").textContent = definition;
    const slots = $("spelling");
    slots.replaceChildren();
    Array.from(word.toUpperCase()).forEach((letter, i) => {
      const tile = document.createElement("span");
      if (i < game.step) tile.className = "filled";
      if (i === game.step) tile.className = "current";
      if (i < game.step || (hinted && i === game.step)) tile.textContent = letter;
      slots.append(tile);
    });
    hint.disabled = hinted;
  }

  function showPhase(value) {
    clearInterval(timer);
    phase = value;
    arena.dataset.state = value;
    const word = game.words[game.index].word.toUpperCase();
    const reason = {
      wall: "You hit a wall.",
      self: "You ran into your tail.",
      letter: "You needed " + word[game.step] + " but picked up " + game.eaten?.toUpperCase() + ".",
    };
    const states = {
      checking: ["Checking…", "Checking the letters and score…"],
      retry: ["Retry check", "Couldn’t confirm the result. Your moves are still here."],
      expired: ["New round", "This round can’t be verified. Start a new round to play again."],
      ready: ["Start", "Use the clue to spell the word. The snake starts moving to the right."],
      playing: ["Pause", "Steer the snake towards the next letter."],
      paused: ["Resume", "Paused. Resume when you’re ready."],
      word: ["Pause", "Correct! " + word + " · +" + word.length + " pts"],
      lost: ["Play again", reason[game.reason] + " The word was " + word + "."],
    };
    [action.textContent, $("message").textContent] = states[value];
    action.disabled = value === "checking";
    hint.hidden = game.status !== "playing";
    for (const button of arrows) button.disabled = !canSteer();
    if (value === "playing") timer = setInterval(move, stepMs);
  }

  function startBatch(batch) {
    roundId = batch.round_id;
    if (game) engine.next(game, batch.words);
    else game = engine.create(batch.words);
    const personal = batch.source === "personal";
    $("source").textContent = personal ? "My words" : "Practice";
    $("dictionary-note").hidden = personal || forceDemo;
  }

  function advance(paused = false) {
    clearTimeout(nextTimer);
    if (nextRound) {
      wordsBeforeBatch += game.words.length;
      startBatch(nextRound);
      nextRound = null;
    } else {
      engine.next(game);
    }
    ready(paused ? "paused" : "playing");
  }

  async function verify() {
    pauseAfterCheck = false;
    showPhase("checking");
    try {
      const result = await api("/api/games/snake/check", {
        method: "POST", body: { round_id: roundId, moves: game.moves, endless: true },
      });
      if (result.status !== game.status || result.reason !== game.reason || result.score !== game.score) {
        return showPhase("expired");
      }
      $("score").textContent = "Score " + result.score;
      if (result.status === "lost") return showPhase("lost");

      // "won" подтверждает пять слов. Следующая пятёрка уже в этом ответе.
      if (result.status === "won") {
        nextRound = result.next_round;
        if (!nextRound?.round_id || !nextRound.words?.length) return showPhase("expired");
      } else {
        const nextWord = game.words[game.index + 1];
        if (result.next_cells?.length !== nextWord.bank.length) return showPhase("expired");
        nextWord.cells = result.next_cells;
      }
      if (pauseAfterCheck || document.hidden) return advance(true);
      showPhase("word");
      nextTimer = setTimeout(() => advance(document.hidden), 850);
    } catch (error) {
      if (error.status === 401) return;
      showPhase([404, 410, 422].includes(error.status) ? "expired" : "retry");
    }
  }

  function move() {
    const before = game.score;
    engine.tick(game);
    drawSnake();
    if (game.score !== before) {
      hinted = false;
      drawApples();
      showWord();
    }
    if (game.status !== "playing") verify();
  }

  function ready(state = "ready") {
    hinted = false;
    drawApples();
    drawSnake();
    showWord();
    showPhase(state);
  }

  async function load(demo = false) {
    clearInterval(timer);
    clearTimeout(nextTimer);
    wordsBeforeBatch = 0;
    nextRound = null;
    game = null;
    phase = "loading";
    $("match").hidden = $("source").hidden = $("recovery").hidden = true;
    $("loading").hidden = false;
    $("status").textContent = "Choosing words…";
    try {
      const result = await api("/api/games/snake" + (demo ? "?demo=true" : ""));
      forceDemo = demo;
      startBatch(result);
      ready();
      $("loading").hidden = true;
      $("source").hidden = $("match").hidden = false;
    } catch (error) {
      game = null;
      if (error.status === 401) return; // api.js уже направляет на вход.
      $("status").textContent = "Couldn’t load the words. Try again.";
      $("recovery").hidden = false;
      $("demo").hidden = demo;
    }
  }

  function toggle() {
    if (!game || phase === "checking") return;
    if (phase === "playing") return showPhase("paused");
    if (phase === "retry") return verify();
    if (phase === "lost" || phase === "expired") return load(forceDemo);
    if (phase === "word") return advance(true);
    showPhase("playing");
  }

  function canSteer() {
    return game && (game.status === "playing" || phase === "word" ||
      (phase === "checking" && game.status !== "lost"));
  }

  function steer(direction) {
    if (!canSteer()) return;
    // Во время проверки и короткой паузы можно заранее повернуть от стены.
    const accepted = engine.turn(game, direction);
    if (game.status === "playing" && phase !== "playing" && (accepted || game.dir === direction)) {
      showPhase("playing");
    }
  }

  document.addEventListener("keydown", event => {
    if (!game || event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
    if (Object.hasOwn(directions, event.key)) {
      if (!canSteer()) return;
      event.preventDefault();
      if (!event.repeat) steer(directions[event.key]);
    } else if (event.code === "Space" && event.target !== hint) {
      event.preventDefault();
      if (!event.repeat) toggle();
    }
  });
  for (const button of arrows) button.onclick = () => steer(button.dataset.dir);
  action.onclick = toggle;
  hint.onclick = () => {
    hinted = true;
    showWord();
  };
  $("retry").onclick = () => load();
  $("demo").onclick = () => load(true);
  function pause() {
    if (phase === "checking") pauseAfterCheck = true;
    if (phase === "word") return advance(true);
    if (phase === "playing") showPhase("paused");
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
  window.addEventListener("blur", pause);
  window.addEventListener("pagehide", pause);
  load();
})();
