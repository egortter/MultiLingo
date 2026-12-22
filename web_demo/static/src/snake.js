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
  let game, timer, phase, hinted;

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
    $("progress").textContent = "Слово " + (game.index + 1) + " из " + game.words.length;
    $("score").textContent = "Счёт " + game.score;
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
      wall: "Змейка врезалась в стену.",
      self: "Змейка задела свой хвост.",
      letter: "Вместо " + word[game.step] + " попалась " + game.eaten?.toUpperCase() + ".",
    };
    const states = {
      ready: ["Начать", "Собери слово по подсказке. Змейка поползёт вправо."],
      playing: ["Пауза", "Направляй змейку к следующей букве."],
      paused: ["Продолжить", "Пауза. Продолжи, когда будешь готов."],
      word: ["Следующее слово", "Верно! " + word + ". Приготовься к следующему слову."],
      won: ["Новый раунд", "Победа! Все пять слов собраны."],
      lost: ["Сыграть ещё раз", reason[game.reason] + " Ответ — " + word + "."],
    };
    [action.textContent, $("message").textContent] = states[value];
    hint.hidden = game.status !== "playing";
    for (const button of arrows) button.disabled = hint.hidden;
    if (value === "playing") timer = setInterval(move, stepMs);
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
    if (game.status !== "playing") showPhase(game.status);
  }

  function ready() {
    hinted = false;
    drawApples();
    drawSnake();
    showWord();
    showPhase("ready");
  }

  async function load(demo = false) {
    clearInterval(timer);
    game = null;
    phase = "loading";
    $("match").hidden = $("source").hidden = $("recovery").hidden = true;
    $("loading").hidden = false;
    $("status").textContent = "Подбираем слова…";
    try {
      const result = await api("/api/games/snake" + (demo ? "?demo=true" : ""));
      game = engine.create(result.words);
      ready();
      const personal = result.source === "personal";
      $("source").textContent = personal ? "Мои слова" : "Пробный раунд";
      $("dictionary-note").hidden = personal || demo;
      $("loading").hidden = true;
      $("source").hidden = $("match").hidden = false;
    } catch (error) {
      game = null;
      if (error.status === 401) return; // api.js уже направляет на вход.
      $("status").textContent = "Не удалось загрузить слова. Попробуй ещё раз.";
      $("recovery").hidden = false;
      $("demo").hidden = demo;
    }
  }

  function toggle() {
    if (!game) return;
    if (phase === "playing") return showPhase("paused");
    if (phase === "won") return load();
    if (phase === "word" || phase === "lost") {
      if (phase === "word") engine.next(game);
      else game = engine.create(game.words);
      return ready();
    }
    showPhase("playing");
  }

  function steer(direction) {
    if (!game || game.status !== "playing") return;
    const accepted = engine.turn(game, direction);
    if (phase !== "playing" && (accepted || game.dir === direction)) showPhase("playing");
  }

  document.addEventListener("keydown", event => {
    if (!game || event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
    if (Object.hasOwn(directions, event.key)) {
      if (game.status !== "playing") return;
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
    if (phase === "playing") showPhase("paused");
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
  window.addEventListener("blur", pause);
  window.addEventListener("pagehide", pause);
  load();
})();
