(() => {
  const $ = id => document.getElementById(id);
  const grid = $("grid"), answers = $("answers"), buttons = document.querySelectorAll("[data-size]");
  const found = new Set();
  const timer = createStudyTimer();
  const prompt = "Find words from left to right or top to bottom.";
  let cards, round, start, drag, marked = [], size = 10;

  function message(text, state = "") {
    $("message").textContent = text;
    $("message").dataset.state = state;
  }

  function progress() {
    $("count").textContent = found.size + " / " + round.words.length;
    $("meter").max = round.words.length;
    $("meter").value = found.size;
    $("intro").hidden = found.size > 0;
  }

  function playing() {
    return round && found.size < round.words.length;
  }

  function register(board) {
    const words = board.words.map(({ row, col, direction, word }) => ({
      row, col, direction, length: word.length,
    }));
    return api("/api/games/fillword", { method: "POST", body: { rows: board.rows, words } })
      .then(result => result?.round_id, () => null);
  }

  // Играть можно сразу. Ответы сервера и отрезки привязаны к конкретному полю.
  async function saveRound(board) {
    const round_id = await board.registration;
    try {
      if (!round_id) throw new Error("Missing round");
      await api("/api/games/fillword/check", {
        method: "POST", body: { round_id, paths: board.paths, duration_seconds: board.seconds },
      });
      if (board === round) message(board.complete, "hit");
    } catch (error) {
      if (board !== round) return;
      if (error?.status === 410) {
        message("This board has expired. Start a new game to save progress.", "miss");
        return;
      }
      message("All words found! Couldn’t save progress.", "miss");
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "primary";
      retry.textContent = "Retry saving";
      retry.onclick = () => {
        retry.disabled = true;
        if (!round_id) board.registration = register(board);
        saveRound(board);
      };
      $("message").append(retry);
    }
  }

  function line(a, b) {
    if (b == null || b < a) return [];
    const step = Math.floor(a / size) === Math.floor(b / size) ? 1 : (b - a) % size === 0 ? size : 0;
    return step ? Array.from({ length: 1 + (b - a) / step }, (_, i) => a + i * step) : [];
  }

  function highlight(indices) {
    for (const cell of marked) {
      cell.classList.remove("picked");
      cell.setAttribute("aria-pressed", "false");
    }
    marked = indices.map(i => grid.children[i]);
    for (const cell of marked) {
      cell.classList.add("picked");
      cell.setAttribute("aria-pressed", "true");
    }
  }

  function cancel() {
    start = drag = null;
    highlight([]);
    if (playing()) message(prompt);
  }

  function finish(a, b) {
    cancel();
    const path = line(a, b);
    if (!path.length) return message("Go right or down in a straight line.", "miss");
    const entry = round.words.find(item =>
      a === item.row * size + item.col && path.length === item.word.length &&
      b === a + (item.direction === "across" ? 1 : size) * (item.word.length - 1));
    if (!entry) return message("That isn’t one of the hidden words. Try again.", "miss");
    if (found.has(entry)) return message("You already found this word.");
    found.add(entry);
    round.paths.push([a, b]);
    for (const i of path) grid.children[i].classList.add("found");

    // Подсказок в разметке нет. Создаём подпись только для найденного отрезка.
    const item = document.createElement("li");
    const word = document.createElement("b");
    word.textContent = entry.word;
    const translation = document.createElement("span");
    translation.lang = "ru";
    translation.textContent = entry.translation;
    item.append(word, translation);
    answers.append(item);
    answers.scrollTop = answers.scrollHeight;
    progress();
    const pair = entry.word + " — " + entry.translation;
    message(playing() ? pair : pair + " · All words found!", "hit");
    $("game").classList.toggle("complete", !playing());
    if (!playing()) {
      round.seconds = timer.pause();
      round.complete = $("message").textContent;
      saveRound(round);
    }
  }

  function tap(index) {
    if (start === index) return cancel();
    if (start != null) return finish(start, index);
    start = index;
    highlight([index]);
    message("Now choose the last letter.");
  }

  function cellIndex(event) {
    const cell = document.elementFromPoint(event.clientX, event.clientY);
    if (cell?.parentElement === grid) return Number(cell.dataset.index);
    if (cell !== grid) return null;
    // Узкие промежутки между кнопками тоже относятся к ближайшей клетке.
    const rect = grid.getBoundingClientRect();
    const col = Math.floor((event.clientX - rect.left) * size / rect.width);
    const row = Math.floor((event.clientY - rect.top) * size / rect.height);
    return col >= 0 && col < size && row >= 0 && row < size ? row * size + col : null;
  }

  grid.onpointerdown = event => {
    if (!playing() || drag || !event.isPrimary || event.button !== 0) return;
    const index = cellIndex(event);
    if (index == null) return;
    drag = { id: event.pointerId, index };
    grid.setPointerCapture(event.pointerId);
    highlight(start == null ? [index] : line(start, index));
  };

  grid.onpointermove = event => {
    if (!drag || drag.id !== event.pointerId) return;
    const end = cellIndex(event);
    const path = line(drag.index === end && start != null ? start : drag.index, end);
    highlight(path.length ? path : [drag.index]);
  };

  grid.onpointerup = event => {
    if (!drag || drag.id !== event.pointerId) return;
    const first = drag.index, end = cellIndex(event);
    drag = null;
    if (end == null) cancel();
    else if (first === end) tap(end);
    else finish(first, end);
  };

  grid.onpointercancel = grid.onlostpointercapture = event => {
    if (drag?.id === event.pointerId) cancel();
  };
  window.addEventListener("blur", () => { if (drag || start != null) cancel(); });

  // Браузер посылает click и после pointerup. Отдельно обрабатываем только активацию с клавиатуры.
  grid.onclick = event => {
    if (playing() && event.detail === 0 && event.target.parentElement === grid) tap(Number(event.target.dataset.index));
  };
  grid.onkeydown = event => {
    if (event.key === "Escape") return cancel();
    const delta = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: size, ArrowUp: -size }[event.key];
    if (!delta || !playing()) return;
    event.preventDefault();
    const i = Number(event.target.dataset.index), next = i + delta;
    if (next < 0 || next >= size * size) return;
    if (Math.abs(delta) === 1 && Math.floor(i / size) !== Math.floor(next / size)) return;
    grid.children[next].focus();
    if (start != null) highlight(line(start, next));
  };
  grid.onfocusin = event => {
    const last = grid.querySelector('[tabindex="0"]');
    if (last) last.tabIndex = -1;
    event.target.tabIndex = 0;
  };

  function build() {
    cancel();
    timer.reset();
    found.clear();
    message("");
    answers.replaceChildren();
    grid.replaceChildren();
    round = FillwordEngine.build(cards, size);
    for (const button of buttons) button.setAttribute("aria-pressed", Number(button.dataset.size) === size);
    $("game").classList.remove("complete");
    $("loading").hidden = true;
    $("game").hidden = !playing();
    $("hint").hidden = !playing();
    $("empty").hidden = !!playing();
    if (!playing()) {
      $("empty-note").textContent = "Save English words with translations, 3 to " + size +
        " letters long." + (size < 12 ? " Or try a larger grid." : "");
      return;
    }
    grid.style.setProperty("--size", size);
    const cells = document.createDocumentFragment();
    [...round.rows.join("")].forEach((letter, i) => {
      const button = document.createElement("button");
      button.type = "button";
      button.tabIndex = i === 0 ? 0 : -1;
      button.dataset.index = i;
      button.setAttribute("aria-pressed", "false");
      button.setAttribute("aria-label", letter + ", row " + (Math.floor(i / size) + 1) + ", column " + (i % size + 1));
      button.textContent = letter;
      cells.append(button);
    });
    grid.append(cells);
    $("limited").hidden = round.words.length >= round.limit;
    $("limited").textContent = "Short round · " + round.words.length +
      (round.words.length === 1 ? " word fits" : " words fit") + " from your dictionary.";
    progress();
    message(prompt);
    round.paths = [];
    round.registration = register(round);
    timer.start();
  }

  async function load() {
    $("restart").disabled = true;
    $("retry").hidden = true;
    $("loading").hidden = false;
    $("status").textContent = "Loading your words…";
    for (const button of buttons) button.disabled = true;
    try {
      const dictionary = await api("/api/vocabulary");
      cards = dictionary.cards;
      build();
    } catch (error) {
      $("status").textContent = "Couldn’t load your words. Please try again.";
      $("retry").hidden = false;
      $("hint").hidden = !playing();
    } finally {
      $("restart").disabled = false;
      for (const button of buttons) button.disabled = false;
    }
  }

  for (const button of buttons) button.onclick = () => {
    const next = Number(button.dataset.size);
    if (size === next) return;
    size = next;
    if (cards) build();
    else load();
  };
  $("restart").onclick = $("retry").onclick = load;
  load();
})();
