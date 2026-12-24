(() => {
  const $ = id => document.getElementById(id);
  const grid = $("grid"), clues = $("clues"), input = $("entry");
  const help = $("word-help");
  const squares = new Map();
  const timer = createStudyTimer();
  const saveNote = element("p");
  saveNote.setAttribute("role", "status");
  saveNote.hidden = true;
  $("status").after(saveNote);
  let roundId;
  let words = [], active, cursor, solved, skipped = "";

  function element(tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function cellAt(row, col) {
    const key = row + "," + col;
    if (!squares.has(key)) {
      const button = element("button");
      button.type = "button";
      button.className = "square";
      button.tabIndex = -1;
      button.dataset.row = row;
      button.dataset.col = col;
      button.style.gridArea = (row + 1) + " / " + (col + 1);
      const letter = element("span");
      button.append(letter);
      const cell = { button, letter, words: [], row, col, locked: false };
      button.onclick = () => pick(cell);
      grid.append(button);
      squares.set(key, cell);
    }
    return squares.get(key);
  }

  function addWord(word) {
    const across = word.direction === "across";
    word.cells = Array.from(word.word, (_, i) => {
      const cell = cellAt(word.row + (across ? 0 : i), word.col + (across ? i : 0));
      cell.words.push(word);
      if (i === 0) cell.button.prepend(element("b", word.number));
      return cell;
    });
    const item = element("li");
    const button = word.clue = element("button");
    button.type = "button";
    button.className = "clue";
    button.append(element("b", word.number + (across ? " →" : " ↓")),
                  element("span", word.definition), element("small", word.word.length));
    button.onclick = () => {
      select(word);
      scrollToBoard();
    };
    const hint = word.hint = element("button", "?");
    hint.type = "button";
    hint.className = "clue-help";
    hint.title = "Get a hint";
    hint.setAttribute("aria-label", "Hint for " + word.number + " " + word.direction);
    hint.setAttribute("aria-haspopup", "dialog");
    hint.setAttribute("aria-controls", help.id);
    hint.onclick = () => openHelp(word);
    item.append(button, hint);
    clues.append(item);
  }

  function scrollToBoard() {
    if (window.matchMedia?.("(max-width: 780px)").matches) {
      grid.closest(".play-board").scrollIntoView({ block: "nearest" });
    }
  }

  // Подсказка показывает буквы отдельно от сетки. Проверку запускает только ввод.
  function showHelp({ letter = false, answer = false } = {}) {
    const { word, cells, hints } = active;
    const known = cells.map((cell, i) => hints.has(i) || cell.letter.textContent === word[i]);
    let missing = known.filter(value => !value).length;
    // Последнюю букву открываем только по явной просьбе показать ответ.
    if (letter && missing > 1) {
      const index = known.indexOf(false);
      hints.add(index);
      known[index] = true;
      missing--;
    }
    const pattern = $("help-pattern");
    pattern.style.setProperty("--letters", word.length);
    pattern.setAttribute("aria-label", answer || !missing ? word :
      known.map((visible, i) => visible ? word[i] : "blank").join(", "));
    pattern.replaceChildren(...known.map((visible, i) => {
      const tile = element("span", answer || visible ? word[i] : "_");
      if (hints.has(i) && !answer) tile.className = "given";
      return tile;
    }));
    $("help-note").hidden = !answer && missing > 0;
    $("help-letter").hidden = answer || missing <= 1;
    $("help-answer").hidden = answer || !missing;
    if (answer || !missing) $("help-back").focus();
    else if (missing === 1 && help.open) $("help-answer").focus();
  }

  function openHelp(word) {
    if (!word || word.solved || help.open) return;
    if (word !== active) select(word, null, false);
    $("help-title").textContent = "Hint · " + word.number + " " + word.direction;
    $("help-definition").textContent = word.definition;
    showHelp({ letter: !word.hints.size });
    help.showModal();
  }

  function closeHelp() {
    help.close();
    if (active) {
      scrollToBoard();
      input.focus({ preventScroll: true });
    }
  }

  $("active-help").onclick = () => openHelp(active);
  $("help-letter").onclick = () => showHelp({ letter: true });
  $("help-answer").onclick = () => showHelp({ answer: true });
  $("help-close").onclick = $("help-back").onclick = closeHelp;
  help.oncancel = event => {
    event.preventDefault();
    closeHelp();
  };
  help.onclick = event => { if (event.target === help) closeHelp(); };
  help.onclose = () => {
    if (help.open) return;
    $("help-pattern").replaceChildren();
    $("help-pattern").removeAttribute("aria-label");
  };

  function showCursor() {
    for (const cell of squares.values()) {
      const { button, letter, row, col } = cell;
      button.classList.toggle("selected", cell.words.includes(active));
      button.classList.toggle("locked", cell.locked);
      button.disabled = cell.words.every(w => w.solved);
      if (cell === cursor) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
      button.setAttribute("aria-label", "Row " + (row + 1) + ", column " + (col + 1) +
        ", " + (letter.textContent || "blank"));
    }
    if (!active) return;
    const label = active.number + " " + active.direction;
    input.setAttribute("aria-label", label + ". " + active.definition + " Letter " +
      (active.cells.indexOf(cursor) + 1) + " of " + active.cells.length + ". " +
      (cursor.letter.textContent || "Blank"));
    const miss = active.cells.every(cell => cell.letter.textContent);
    $("position").classList.toggle("miss", miss);
    $("position").textContent = label + " · " + active.cells.length + " letters" +
      (miss ? " · Try again" : "");
  }

  function select(word, cell, focus = true) {
    active = word;
    const first = word.cells.find(c => !c.locked);
    cursor = cell && !cell.locked ? cell : first;
    // Можно набирать всё слово или пропускать уже разгаданные пересечения.
    skipped = cursor === first ? word.word.slice(0, word.cells.indexOf(first)) : "";
    for (const other of words) other.clue.setAttribute("aria-pressed", other === word);
    $("definition").textContent = word.definition;
    const box = clues.getBoundingClientRect(), line = word.clue.getBoundingClientRect();
    if (line.bottom > box.bottom) clues.scrollTop += line.bottom - box.bottom + 5;
    if (line.top < box.top) clues.scrollTop += line.top - box.top - 5;
    showCursor();
    if (focus) input.focus({ preventScroll: true });
  }

  function pick(cell) {
    const choices = cell.words.filter(word => !word.solved);
    if (!choices.length) return;
    let word = choices.includes(active) ? active : choices[0];
    if (cell === cursor && choices.length === 2) word = choices.find(w => w !== active);
    select(word, cell);
  }

  function move(step) {
    if (!active) return;
    let index = words.indexOf(active);
    do { index = (index + step + words.length) % words.length; } while (words[index].solved);
    select(words[index]);
  }

  function solve(word) {
    word.solved = true;
    word.clue.disabled = true;
    word.hint.hidden = true;
    word.clue.setAttribute("aria-pressed", "false");
    word.clue.lastElementChild.textContent = "✓";
    for (const cell of word.cells) cell.locked = true;
    const chip = element("li");
    const translation = element("span", word.translation);
    translation.lang = "ru";
    chip.append(element("b", word.number + ". " + word.word), " — ", translation);
    $("answers").append(chip);
    $("empty").hidden = true;
    $("count").textContent = ++solved + " / " + words.length;
  }

  async function saveRound(body) {
    try {
      await api("/api/games/crossword/check", { method: "POST", body });
      if (roundId === body.round_id) saveNote.hidden = true;
    } catch (error) {
      if (roundId !== body.round_id) return;
      saveNote.hidden = false;
      if (error.status === 410) {
        saveNote.textContent = "This puzzle has expired. Progress couldn’t be saved.";
        return;
      }
      const retry = element("button", "Retry save");
      retry.type = "button";
      retry.className = "try-demo";
      retry.onclick = () => {
        retry.disabled = true;
        saveRound(body);
      };
      saveNote.replaceChildren("Couldn’t save your progress. ", retry);
    }
  }

  function check() {
    // Учитываем первую ошибку в заполненном слове. Соседу по пересечению
    // не приписываем промах, а саму введённую строку не сохраняем.
    if (!active.miss && active.cells.every(cell => cell.letter.textContent)) {
      const index = active.cells.findIndex((cell, i) =>
        cell.enteredFor === active && cell.letter.textContent !== active.word[i]);
      if (index >= 0) active.miss = { index, letter: active.cells[index].letter.textContent };
    }
    // Одна буква может одновременно завершить оба слова на пересечении.
    for (const word of words) {
      if (!word.solved && word.cells.every((cell, i) => cell.letter.textContent === word.word[i])) {
        solve(word);
      }
    }
    if (solved === words.length) {
      active = cursor = null;
      input.disabled = true;
      $("active-help").hidden = $("previous").hidden = $("next").hidden = true;
      $("puzzle").classList.add("complete");
      $("position").classList.remove("miss");
      $("position").textContent = "Puzzle complete!";
      $("definition").textContent = "You solved all " + solved + " words.";
      $("restart").focus({ preventScroll: true });
      showCursor();
      const duration_seconds = timer.pause();
      if (roundId) saveRound({
        round_id: roundId, duration_seconds,
        answers: words.map(word => word.cells.map(cell => cell.letter.textContent).join("")),
        first_answers: words.map(word => word.miss ?? null),
      });
    } else if (active.solved) {
      const suffix = skipped;
      move(1);
      skipped = suffix + skipped;
    } else if (cursor.locked) {
      select(active);
    } else {
      showCursor();
    }
  }

  function type(text) {
    if (!active) return;
    const letters = text.toLowerCase().replace(/[^a-z]/g, "");
    if (!letters) {
      $("position").textContent = "Use English letters A–Z";
      return;
    }
    const cells = active.cells;
    let index = cells.indexOf(cursor);
    if (letters.length === cells.length) {
      // Вставка целого слова с начала не меняет разгаданные пересечения.
      cells.forEach((cell, i) => {
        if (cell.locked) return;
        cell.enteredFor = active;
        cell.letter.textContent = letters[i];
      });
      skipped = "";
      check();
      return;
    }
    for (const letter of letters) {
      // В B[O]OK после B принимаем и OK, и OOK. При совпадении
      // первой заполняем свободную клетку, оставляя повтор необязательным.
      if (skipped.startsWith(letter)) {
        skipped = skipped.slice(1);
        if (letter !== active.word[index]) continue;
        // При переходе между словами сначала могут идти известные буквы
        // конца прошлого ответа и начала следующего, затем сама буква.
        skipped += letter;
      } else {
        skipped = "";
      }
      while (cells[index]?.locked) index++;
      if (index >= cells.length) break;
      cursor = cells[index++];
      cursor.enteredFor = active;
      cursor.letter.textContent = letter;
      while (cells[index]?.locked) skipped += cells[index++].letter.textContent;
      if (cells[index]) cursor = cells[index];
    }
    check();
  }

  function erase(backward) {
    skipped = "";
    if (backward && !cursor.letter.textContent) {
      const previous = active.cells.slice(0, active.cells.indexOf(cursor)).reverse().find(c => !c.locked);
      if (previous) cursor = previous;
    }
    cursor.letter.textContent = "";
    showCursor();
  }

  function arrow(key) {
    const horizontal = key === "ArrowRight" || key === "ArrowLeft";
    const step = key === "ArrowRight" || key === "ArrowDown" ? 1 : -1;
    const direction = horizontal ? "across" : "down";
    const word = cursor.words.find(w => !w.solved && w.direction === direction);
    if (!word) return;
    let i = word.cells.indexOf(cursor) + step;
    while (word.cells[i]?.locked) i += step;
    select(word, word.cells[i] || cursor);
  }

  document.addEventListener("keydown", event => {
    if (!active || help.open || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (event.target !== document && event.target !== document.body && event.target !== input) return;
    const key = event.key;
    if (key === "?") openHelp(active);
    else if (/^[a-z]$/i.test(key)) type(key);
    else if (/^[а-яё]$/i.test(key)) type(key);
    else if (key === "Backspace" || key === "Delete") erase(key === "Backspace");
    else if (key.startsWith("Arrow")) arrow(key);
    else if (key === "Enter") move(event.shiftKey ? -1 : 1);
    else if (key === " ") pick(cursor);
    else return;
    event.preventDefault();
  });

  // Невидимый пробел оставляет экранной клавиатуре символ для Backspace.
  input.value = "\u200b";
  input.addEventListener("input", event => {
    if (event.isComposing || !active || help.open) return;
    const text = input.value.replace(/\u200b/g, "");
    input.value = "\u200b";
    if (text === "?") openHelp(active);
    else if (event.inputType === "deleteContentBackward") erase(true);
    else if (text) type(text);
  });
  input.addEventListener("paste", event => {
    event.preventDefault();
    if (!help.open) type(event.clipboardData.getData("text"));
  });
  $("previous").onclick = () => move(-1);
  $("next").onclick = () => move(1);

  function clueText({ word, definition }) {
    // В карточках встречаются и заголовки «door - ...», и повторы в самом тексте.
    const blank = "_".repeat(word.length);
    const masked = definition.replace(/[\p{L}\p{M}\p{N}]+/gu,
      part => part.toLowerCase() === word ? blank : part);
    return masked.replace(/^_+\s*(?:[:–—]\s*|-\s+)/, "") || blank;
  }

  function render(round) {
    if (help.open) help.close();
    roundId = round.round_id;
    saveNote.hidden = true;
    saveNote.replaceChildren();
    timer.reset();
    words = round.words.map(word => ({
      ...word, definition: clueText(word), solved: false, hints: new Set(),
    }));
    solved = 0;
    squares.clear();
    grid.replaceChildren();
    clues.replaceChildren();
    $("answers").replaceChildren();
    words.forEach(addWord);
    grid.style.setProperty("--cols", 1 + Math.max(...Array.from(squares.values(), c => c.col)));
    grid.style.setProperty("--rows", 1 + Math.max(...Array.from(squares.values(), c => c.row)));
    $("count").textContent = "0 / " + words.length;
    $("source").textContent = round.source === "personal" ? "My words" : "Sample";
    $("demo-note").hidden = round.source === "personal";
    $("puzzle").classList.remove("complete");
    $("active-help").hidden = $("previous").hidden = $("next").hidden = $("empty").hidden = input.disabled = false;
    $("source").hidden = $("puzzle").hidden = false;
    $("status").hidden = true;
    clues.scrollTop = 0;
    select(words[0], null, false);
    timer.start();
  }

  async function load() {
    timer.pause();
    $("restart").disabled = true;
    $("status").textContent = "Building your crossword…";
    $("status").hidden = false;
    try {
      const round = await api("/api/games/crossword");
      render(round);
      $("restart").querySelector("span").textContent = "New puzzle";
    } catch (error) {
      if (active) timer.start();
      $("status").textContent = error.status === 409 ? error.message : "Couldn’t load the puzzle. Please try again.";
      $("restart").querySelector("span").textContent = "Try again";
    } finally {
      $("restart").disabled = false;
    }
  }

  $("restart").onclick = load;
  load();
})();
