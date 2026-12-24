(() => {
  const $ = id => document.getElementById(id);
  const levels = document.querySelectorAll("[data-level]");
  const rows = $("slots").children;
  const tiles = $("tiles").children;
  const timer = createStudyTimer();
  let request = 0, level = 1, round, active, score, solved, firstLetters;

  function message(text, state = "") {
    $("message").textContent = text;
    $("message").dataset.state = state;
  }

  function updateScore() {
    $("progress").textContent = solved + " of 5";
    $("meter").value = solved;
    $("score").textContent = score + " pts";
  }

  function select(index) {
    active = index;
    for (const row of rows) row.setAttribute("aria-pressed", row === rows[active]);
  }

  function move(step) {
    // Завершённые слова остаются на месте, но больше не участвуют в выборе.
    if (solved === rows.length) return;
    let next = active;
    do { next = (next + step + rows.length) % rows.length; } while (rows[next].disabled);
    select(next);
  }

  function answer(tile) {
    if (!round || tile.disabled || solved === rows.length) return;
    const word = round.words[active];
    // Ученик выбирает строки в любом порядке и может исправлять одну букву несколько раз.
    firstLetters[active] ??= tile.textContent.toLowerCase();
    if (tile.textContent !== word.letter.toUpperCase()) {
      const penalty = Math.min(score, round.lose);
      score -= penalty;
      message((penalty ? "−" + penalty + " pts. " : "") + "Try a different letter.", "miss");
      updateScore();
      return;
    }
    const row = rows[active];
    row.querySelector(".gap").textContent = tile.textContent;
    row.querySelector(".blast-number").textContent = "✓";
    row.disabled = tile.disabled = true;
    row.setAttribute("aria-pressed", "false");
    score += round.win;
    solved++;
    updateScore();
    if (solved < rows.length) {
      message("+" + round.win + " pts. " + word.en + " is correct!", "hit");
      move(1);
      rows[active].focus({ preventScroll: true });
    } else {
      $("tiles").hidden = true;
      $("next").hidden = false;
      message("All five words complete! You scored " + score + " pts.", "hit");
      saveRound(round);
      $("next").focus();
    }
    window.WordBlastFX?.play(row, round.win, solved === rows.length);
  }

  function saveRound(completed) {
    const duration_seconds = timer.pause();
    if (!completed.round_id) return;
    const letters = Array.from(rows, row => row.querySelector(".gap").textContent).join("").toLowerCase();
    const body = { round_id: completed.round_id, letters, first_letters: firstLetters.join(""), duration_seconds };
    const result = $("message").textContent;
    async function send() {
      try {
        const reply = await api("/api/games/wordblast/check", { method: "POST", body });
        if (!reply?.saved) throw new Error("Unconfirmed round");
        if (completed === round) message(result, "hit");
      } catch (error) {
        if (completed !== round) return;
        if (error.status === 410) return message("This round expired. Start a new round to save progress.", "miss");
        message("Couldn’t confirm progress. ", "miss");
        const retry = document.createElement("button");
        retry.type = "button";
        retry.className = "primary";
        retry.textContent = "Retry save";
        retry.onclick = () => {
          if (completed !== round || retry.disabled) return;
          retry.disabled = true;
          retry.textContent = "Saving…";
          send();
        };
        $("message").append(retry);
      }
    }
    send();
  }

  function span(className, text) {
    const node = document.createElement("span");
    node.className = className;
    node.textContent = text;
    return node;
  }

  // Плитка удерживает указатель. Строку под ним выбираем по координатам,
  // даже когда палец оказался над переводом, галочкой или краем кнопки.
  let drag, skipClick;

  function highlight() {
    const row = document.elementFromPoint(drag.x, drag.y)?.closest(".blast-slot:enabled");
    if (row === drag.row) return;
    drag.row?.classList.remove("drop-target");
    row?.classList.add("drop-target");
    drag.row = row;
  }

  // Дотянуться до всех пяти слов на невысоком экране.
  function scrollBoard() {
    const bounds = $("slots").getBoundingClientRect();
    const dy = drag.y < 48 && bounds.top < 0 ? -9 :
      drag.y > window.innerHeight - 48 && bounds.bottom > window.innerHeight ? 9 : 0;
    if (dy) {
      window.scrollBy(0, dy);
      highlight();
      drag.frame = requestAnimationFrame(scrollBoard);
    } else {
      drag.frame = null;
    }
  }

  function track(event) {
    if (!drag || drag.id !== event.pointerId) return;
    if (!drag.ghost) {
      if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 6) return;
      drag.tile.classList.add("in-flight");
      drag.ghost = span("blast-ghost", drag.tile.textContent);
      drag.ghost.setAttribute("aria-hidden", "true");
      document.body.append(drag.ghost);
      $("round").classList.add("dragging");
    }
    drag.x = event.clientX;
    drag.y = event.clientY;
    drag.ghost.style.left = drag.x + "px";
    drag.ghost.style.top = (drag.y - (event.pointerType === "touch" ? 48 : 0)) + "px";
    highlight();
    if (!drag.frame) scrollBoard();
  }

  function cancelDrag() {
    if (!drag) return;
    const { ghost, tile, row, id, frame } = drag;
    drag = null;
    if (frame) cancelAnimationFrame(frame);
    ghost?.remove();
    row?.classList.remove("drop-target");
    tile.classList.remove("in-flight");
    $("round").classList.remove("dragging");
    if (tile.hasPointerCapture?.(id)) tile.releasePointerCapture(id);
    skipClick = true;
  }

  $("tiles").addEventListener("pointerdown", event => {
    const tile = event.target.closest("button:enabled");
    if (!round || !tile || drag || event.button !== 0 || event.isPrimary === false) return;
    skipClick = false;
    drag = { tile, id: event.pointerId, x: event.clientX, y: event.clientY };
    tile.setPointerCapture?.(event.pointerId);
  });
  document.addEventListener("pointermove", track);
  document.addEventListener("pointerup", event => {
    if (!drag || drag.id !== event.pointerId) return;
    track(event);
    const { ghost, tile, row } = drag;
    cancelDrag();
    // После отпускания браузер может отправить click той же плитке.
    // Обычное короткое нажатие по-прежнему отвечает в выбранной строке.
    skipClick = Boolean(ghost);
    if (row) {
      select(Array.from(rows).indexOf(row));
      answer(tile);
    }
  });
  for (const type of ["pointercancel", "lostpointercapture"]) {
    document.addEventListener(type, event => {
      if (event.pointerId === drag?.id) cancelDrag();
    });
  }
  window.addEventListener("blur", cancelDrag);
  window.addEventListener("pagehide", cancelDrag);
  document.addEventListener("visibilitychange", () => { if (document.hidden) cancelDrag(); });

  function buildBoard(words) {
    const letters = words.map(word => word.letter.toUpperCase());
    for (let i = letters.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [letters[i], letters[j]] = [letters[j], letters[i]];
    }

    $("slots").replaceChildren();
    $("tiles").replaceChildren();
    words.forEach(({ en, ru, idx }, index) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "blast-slot";
      const word = span("blast-word", "");
      // Отдельные буквы разлетаются от центра, не меняя размеры строки.
      Array.from(en.toUpperCase()).forEach((letter, i) => {
        const glyph = i === idx ? span("gap", "?") : span("glyph", letter);
        const offset = (i - (en.length - 1) / 2) / Math.max(en.length / 2, 1);
        glyph.style.setProperty("--dx", Math.round(offset * 74) + "px");
        glyph.style.setProperty("--dy", (i % 2 ? 1 : -1) * (28 + (i % 3) * 11) + "px");
        glyph.style.setProperty("--twist", (i % 2 ? -1 : 1) * (30 + (i % 4) * 19) + "deg");
        word.append(glyph);
      });
      const clue = span("blast-clue", ru);
      clue.lang = "ru";
      row.append(span("blast-number", index + 1), word, clue);
      row.onclick = () => {
        select(index);
        message("Choose a letter for word " + (index + 1) + ".");
      };
      $("slots").append(row);
    });
    for (const letter of letters) {
      const tile = document.createElement("button");
      tile.type = "button";
      tile.textContent = letter;
      tile.onclick = event => {
        if (!drag && (!skipClick || !event.detail)) answer(tile);
        skipClick = false;
      };
      $("tiles").append(tile);
    }
    $("tiles").hidden = false;
    $("next").hidden = true;
    score = solved = 0;
    firstLetters = [];
    select(0);
    updateScore();
    message("Drag a letter onto any word, or choose a word and tap or type a letter.");
  }

  async function load(value) {
    cancelDrag();
    timer.reset();
    window.WordBlastFX?.clear();
    const current = ++request;
    level = value;
    round = null;
    for (const button of levels) button.setAttribute("aria-pressed", Number(button.dataset.level) === level);
    $("round").hidden = $("source").hidden = $("demo-note").hidden = $("retry").hidden = true;
    $("loading").hidden = false;
    $("status").textContent = "Choosing five words…";
    try {
      const data = await api("/api/games/wordblast?level=" + level);
      if (current !== request) return;
      if (data.words.length !== 5 || !data.words.every(({ en, idx, letter }) => en[idx] === letter)) {
        throw new Error("Invalid round");
      }
      buildBoard(data.words);
      round = data;
      const personal = data.source === "personal";
      $("source").textContent = personal ? "My words" : "Demo round";
      $("demo-note").hidden = personal;
      $("loading").hidden = true;
      $("source").hidden = $("round").hidden = false;
      timer.start();
    } catch (error) {
      if (current !== request || error.status === 401) return;
      $("status").textContent = "Couldn’t load the words. Try again.";
      $("retry").hidden = false;
    }
  }

  for (const button of levels) {
    button.onclick = () => {
      const value = Number(button.dataset.level);
      if (level !== value) load(value);
    };
  }
  $("retry").onclick = $("next").onclick = () => load(level);

  document.addEventListener("keydown", event => {
    if (drag) {
      if (event.key === "Escape") cancelDrag();
      return;
    }
    if (!round || solved === rows.length || event.repeat || event.isComposing ||
        event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
    if (event.target !== document && event.target !== document.body && !event.target.closest(".blast")) return;
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      move(event.key === "ArrowUp" ? -1 : 1);
      rows[active].focus();
    } else if (/^[a-z]$/i.test(event.key)) {
      const tile = Array.from(tiles).find(button => !button.disabled && button.textContent === event.key.toUpperCase());
      if (tile) answer(tile);
      else message("That letter isn’t available. Choose one below.", "miss");
    }
  });
  load(1);
})();
