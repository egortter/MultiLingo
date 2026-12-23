(() => {
  const byId = id => document.getElementById(id);
  const flip = byId("flip");
  const face = flip.closest(".flashcard");
  const term = byId("term");
  const meaning = byId("meaning");
  const ratings = byId("ratings");
  const progress = byId("progress");
  const status = byId("status");
  const retry = byId("retry");
  const listen = byId("listen");
  // Оценки меняют только очередь повторения. В словаре остаются все слова.
  const due = { cards: [], index: 0 };
  const all = { cards: [], index: 0 };
  let deck = due, completed = 0, total = 0, busy = false, audio;
  const currentCard = () => deck.cards[deck.index];
  const timer = createStudyTimer();
  const elapsed = new WeakMap();

  function pauseReview() {
    const card = currentCard();
    if (deck !== due || !card) return;
    const seconds = Math.min(3600, (elapsed.get(card) || 0) + timer.pause());
    elapsed.set(card, seconds);
    timer.reset();
    return seconds;
  }

  function stopAudio() {
    if (audio) audio.pause();
    audio = null;
    listen.setAttribute("aria-pressed", "false");
    byId("audio-status").textContent = "";
  }

  listen.onclick = async () => {
    if (audio) return stopAudio();
    const clip = new Audio("/api/vocabulary/audio?word=" + encodeURIComponent(currentCard().word));
    audio = clip;
    listen.setAttribute("aria-pressed", "true");
    clip.onended = () => { if (clip === audio) stopAudio(); };
    clip.onerror = () => {
      if (clip !== audio) return;
      stopAudio();
      byId("audio-status").textContent = "Couldn’t play the word. Try again.";
    };
    try { await clip.play(); } catch { clip.onerror(); }
  };
  window.addEventListener("pagehide", stopAudio);

  // Запрашиваем только показанные слова. Быстрое листание не занимает все слоты словаря.
  const sentence = byId("sentence");
  const sentenceRetry = byId("sentence-retry");
  const examples = new Map();
  const pending = new Set();

  async function loadExample(word) {
    pending.add(word);
    try {
      const result = await api("/api/vocabulary/details", {
        method: "POST", body: { word, include_example: true },
      });
      const { en, ru } = result?.example || {};
      if (result?.word !== word || typeof en !== "string" || !en.trim()) throw new Error();
      // Оригинал и перевод всегда относятся к одному ответу get_sentence_api.
      examples.set(word, { en: en.trim(), ru: typeof ru === "string" ? ru.trim() : "" });
    } catch {
      examples.set(word, null);
    } finally {
      pending.delete(word);
      // Пока ждали, ученик мог перевернуть, сменить или оценить карточку.
      const current = currentCard()?.word;
      if (current && (current === word || !examples.has(current))) showExample();
    }
  }

  function showExample() {
    const word = currentCard().word;
    const pair = examples.get(word);
    const back = face.dataset.side === "back";
    sentence.lang = "en";
    sentenceRetry.hidden = true;
    sentence.setAttribute("aria-busy", String(pair === undefined));
    if (pair === undefined) {
      sentence.textContent = "Loading example…";
      if (!pending.has(word) && pending.size < 2) loadExample(word);
      return;
    }
    if (!pair || (back && !pair.ru)) {
      sentence.textContent = pair ? "No translation for this example." : "Couldn’t load the example.";
      sentenceRetry.textContent = pair ? "Get another example" : "Retry example";
      sentenceRetry.hidden = false;
      return;
    }
    if (back) {
      sentence.lang = "ru";
      sentence.textContent = pair.ru;
      return;
    }
    const text = pair.en;

    // Не вставляем в HTML ответ модели. Выделяем только целое слово.
    const literal = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const match = new RegExp("\\b" + literal + "\\b", "i").exec(text);
    if (!match) {
      sentence.textContent = text;
      return;
    }
    const target = document.createElement("strong");
    target.textContent = match[0];
    sentence.replaceChildren(text.slice(0, match.index), target, text.slice(match.index + match[0].length));
  }

  sentenceRetry.onclick = () => {
    const word = currentCard().word;
    // Если для примера нет перевода, сначала показываем новый оригинал.
    const replacePair = Boolean(examples.get(word));
    examples.delete(word);
    if (replacePair) turn(false);
    else showExample();
    flip.focus();
  };

  let tapped = false;
  function showMeaning(visible) {
    if (!visible) tapped = false;
    meaning.hidden = !visible || !meaning.textContent;
    term.setAttribute("aria-expanded", String(!meaning.hidden));
  }

  term.addEventListener("pointerenter", event => {
    if (event.pointerType !== "touch") showMeaning(true);
  });
  term.parentElement.addEventListener("pointerleave", event => {
    if (event.pointerType !== "touch") showMeaning(false);
  });
  term.onfocus = () => showMeaning(true);
  term.onblur = () => showMeaning(false);
  term.onclick = () => {
    tapped = !tapped;
    showMeaning(tapped);
  };
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") showMeaning(false);
  });
  document.addEventListener("pointerdown", event => {
    if (!event.target.closest("#term, #meaning")) showMeaning(false);
  });

  function turn(back) {
    showMeaning(false);
    face.dataset.side = back ? "back" : "front";
    ratings.hidden = !back || deck === all;
    flip.setAttribute("aria-expanded", String(back));
    byId("side").textContent = back ? "Translation" : "Recall the translation";
    byId("word").hidden = back;
    byId("translation").hidden = !back;
    byId("turn-label").textContent = back ? "Show original" : "Show answer";
    showExample();
  }
  face.onclick = event => {
    if (busy || !currentCard() || event.target.closest("#term, #meaning")) return;
    turn(face.dataset.side === "front");
  };

  function syncControls() {
    const bounds = deck === due;
    byId("previous").disabled = busy || (bounds && deck.index === 0);
    byId("next").disabled = busy || (bounds && deck.index >= deck.cards.length - 1);
    byId("due").disabled = busy || !due.cards.length;
    byId("all").disabled = busy;
  }

  function show(focus) {
    stopAudio();
    const length = deck.cards.length;
    byId("round").hidden = !length;
    byId("summary").hidden = Boolean(length);
    byId("modes").hidden = !total;
    byId("due").setAttribute("aria-pressed", String(deck === due));
    byId("all").setAttribute("aria-pressed", String(deck === all));
    byId("due-count").textContent = due.cards.length;
    byId("all-count").textContent = total;
    progress.hidden = deck === all || (!length && !completed);
    progress.max = completed + due.cards.length || 1;
    progress.value = completed;
    byId("browse").hidden = length < 2;
    syncControls();
    const note = deck === due ? `Reviewed ${completed} of ${progress.max}`
      : !due.cards.length && completed ? "Review complete! Keep practicing without ratings."
      : "Free practice · Your review schedule stays the same.";
    byId("position").textContent = length ? `Card ${deck.index + 1} of ${length} · ${note}` : "";
    if (!length) {
      const title = byId("summary-title");
      title.textContent = completed ? "Review complete!" : total ? "You’re up to date" : "No words yet";
      byId("summary-text").textContent = completed ? "Cards reviewed this session · " + completed + "."
        : total ? "No cards due right now. Practice with all your words."
        : "Highlight a word in a lesson and select “Save word”.";
      byId("next-step").href = total ? "vocabulary.html" : "lesson.html";
      byId("next-step").textContent = total ? "My dictionary" : "Go to lesson";
      if (total) selectDeck(all, focus);
      else if (focus) title.focus();
      return;
    }
    const card = currentCard();
    byId("word").textContent = card.word;
    meaning.textContent = card.meaning?.trim() || "";
    term.disabled = !meaning.textContent;
    byId("translation").textContent = card.translation || "No translation available";
    listen.setAttribute("aria-label", "Listen to " + card.word);
    turn(false);
    if (deck === due) timer.start();
    if (focus) flip.focus();
  }

  function move(offset) {
    const length = deck.cards.length;
    if (busy || length < 2) return false;
    const next = deck.index + offset;
    if (deck === due && (next < 0 || next >= length)) return false;
    pauseReview();
    deck.index = (next + length) % length;
    status.textContent = "";
    show(true);
  }
  byId("previous").onclick = () => move(-1);
  byId("next").onclick = () => move(1);
  enablePaging(face.closest(".deck"), byId("browse"), move, document);

  function lock(value) {
    busy = flip.disabled = ratings.disabled = retry.disabled = value;
    listen.disabled = sentenceRetry.disabled = value;
    syncControls();
  }

  function validCards(cards) {
    return Array.isArray(cards) && cards.every(card => typeof card?.word === "string" && card.word.trim());
  }

  async function selectDeck(next, focus) {
    if (busy || next === deck) return;
    pauseReview();
    if (next === all && !all.cards.length) {
      stopAudio();
      lock(true);
      status.textContent = "Loading all words…";
      try {
        const { cards } = await api("/api/vocabulary");
        if (!validCards(cards) || !cards.length) throw new Error("Missing cards");
        all.cards = cards;
        total = cards.length;
      } catch {
        status.textContent = "Couldn’t load your dictionary. Select All words to retry.";
        lock(false);
        if (deck === due && currentCard()) timer.start();
        if (focus) byId("all").focus();
        return;
      }
      lock(false);
    }
    deck = next;
    status.textContent = "";
    show(focus);
  }
  byId("due").onclick = () => selectDeck(due, true);
  byId("all").onclick = () => selectDeck(all, true);

  async function load(conflict = false) {
    const focus = conflict || !retry.hidden;
    lock(true);
    status.textContent = "Loading flashcards…";
    try {
      const result = await api("/api/cards");
      if (!validCards(result.cards) || !Number.isInteger(result.total) || result.total < result.cards.length) {
        throw new Error("Invalid list");
      }
      total = result.total;
      deck = due;
      due.cards = result.cards;
      all.cards = [];
      due.index = all.index = 0;
      retry.hidden = true;
      status.textContent = conflict ? "This card was already rated. Your deck has been refreshed." : "";
      lock(false);
      show(focus);
    } catch {
      status.textContent = "Couldn’t load the cards. Try again.";
      retry.hidden = retry.disabled = false;
    }
  }

  ratings.onclick = async event => {
    const button = event.target.closest("[data-level]");
    if (!button || busy || deck !== due || ratings.hidden || !currentCard()) return;
    lock(true);
    const word = currentCard().word;
    const duration_seconds = pauseReview();
    status.textContent = "Saving rating…";
    try {
      const result = await api("/api/cards/answer", {
        method: "POST", body: { word, level: Number(button.dataset.level), duration_seconds },
      });
      if (result?.saved !== true) throw new Error();
    } catch (error) {
      // Перечитываем очередь с сервера, не засчитывая попытку за другую вкладку.
      if (error.status === 409) return load(true);
      status.textContent = "Couldn’t save your rating. Please try again.";
      lock(false);
      timer.start();
      button.focus();
      return;
    }
    due.cards.splice(due.index, 1);
    if (due.index >= due.cards.length) due.index = 0;
    completed++;
    status.textContent = "";
    lock(false);
    show(true);
  };

  // Слово могли убрать в другой вкладке. Сбрасываем и уже загруженный All words.
  try {
    if ("BroadcastChannel" in window) {
      const dictionaryEvents = new BroadcastChannel("multilingo-vocabulary");
      dictionaryEvents.onmessage = () => window.location.reload();
    }
  } catch { /* Вкладки могут быть изолированы. Сервер отклонит устаревшую оценку. */ }

  retry.onclick = () => load();
  load();
})();
