(() => {
  const $ = id => document.getElementById(id);
  const levels = document.querySelectorAll("[data-level]");
  const rows = $("slots").children;
  const tiles = $("tiles").children;
  let request = 0, level = 1, round, active, score, solved;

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
      $("next").focus();
    }
  }

  function span(className, text) {
    const node = document.createElement("span");
    node.className = className;
    node.textContent = text;
    return node;
  }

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
      word.append(en.slice(0, idx).toUpperCase(), span("gap", "?"), en.slice(idx + 1).toUpperCase());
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
      tile.onclick = () => answer(tile);
      $("tiles").append(tile);
    }
    $("tiles").hidden = false;
    $("next").hidden = true;
    score = solved = 0;
    select(0);
    updateScore();
    message("Tap or type a letter. Use ↑ and ↓ to choose a word.");
  }

  async function load(value) {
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
