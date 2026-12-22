(() => {
  const byId = id => document.getElementById(id);
  const flip = byId("flip");
  const ratings = byId("ratings");
  const progress = byId("progress");
  const status = byId("status");
  const retry = byId("retry");
  const listen = byId("listen");
  let queue = [], index = 0, completed = 0, total = 0, busy = false, audio;

  function stopAudio() {
    if (audio) audio.pause();
    audio = null;
    listen.setAttribute("aria-pressed", "false");
    byId("audio-status").textContent = "";
  }

  listen.onclick = async () => {
    if (audio) return stopAudio();
    const clip = new Audio("/api/vocabulary/audio?word=" + encodeURIComponent(queue[index].word));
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

  function turn(back) {
    ratings.hidden = !back;
    flip.setAttribute("aria-expanded", String(back));
    byId("side").textContent = back ? "Translation" : "Recall the translation";
    byId("meaning").hidden = back;
    byId("translation").hidden = !back;
    byId("turn-label").textContent = back ? "Show definition" : "Show translation";
  }
  flip.onclick = () => { if (!busy) turn(ratings.hidden); };

  function show(focus) {
    stopAudio();
    byId("round").hidden = !queue.length;
    byId("summary").hidden = Boolean(queue.length);
    progress.hidden = !queue.length && !completed;
    progress.max = completed + queue.length || 1;
    progress.value = completed;
    byId("browse").hidden = queue.length < 2;
    byId("previous").disabled = index === 0;
    byId("next").disabled = index >= queue.length - 1;
    byId("position").textContent = queue.length
      ? `Card ${index + 1} of ${queue.length} · Reviewed ${completed} of ${progress.max}` : "";
    if (!queue.length) {
      const title = byId("summary-title");
      title.textContent = completed ? "Review complete!" : total ? "You’re up to date" : "No words yet";
      byId("summary-text").textContent = completed ? "Cards reviewed this session · " + completed + "."
        : total ? "You have no more cards due today. Check back later."
        : "Highlight a word in a lesson and select “Save word”.";
      byId("next-step").href = total ? "vocabulary.html" : "lesson.html";
      byId("next-step").textContent = total ? "My dictionary" : "Go to lesson";
      if (focus) title.focus();
      return;
    }
    const card = queue[index];
    byId("word").textContent = card.word;
    byId("meaning").textContent = card.meaning || "";
    byId("translation").textContent = card.translation || "No translation available";
    listen.setAttribute("aria-label", "Listen to " + card.word);
    turn(false);
    if (focus) flip.focus();
  }

  function move(offset) {
    if (busy || index + offset < 0 || index + offset >= queue.length) return;
    index += offset;
    status.textContent = "";
    show(true);
  }
  byId("previous").onclick = () => move(-1);
  byId("next").onclick = () => move(1);
  enablePaging(byId("flip").parentElement, byId("browse"), move);

  function lock(value) {
    byId("previous").disabled = value || index === 0;
    byId("next").disabled = value || index >= queue.length - 1;
    busy = flip.disabled = ratings.disabled = retry.disabled = value;
  }

  async function load(conflict = false) {
    const focus = conflict || !retry.hidden;
    lock(true);
    status.textContent = "Loading flashcards…";
    try {
      const result = await api("/api/cards");
      if (!Array.isArray(result.cards) || !Number.isInteger(result.total)
          || result.total < result.cards.length
          || result.cards.some(card => typeof card?.word !== "string" || !card.word.trim())) {
        throw new Error("Invalid list");
      }
      total = result.total;
      queue = result.cards.slice();
      index = 0;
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
    if (!button || busy || ratings.hidden || !queue.length) return;
    lock(true);
    const word = queue[index].word;
    status.textContent = "Saving rating…";
    try {
      const result = await api("/api/cards/answer", {
        method: "POST", body: { word, level: Number(button.dataset.level) },
      });
      if (result?.saved !== true) throw new Error();
    } catch (error) {
      // Перечитываем очередь с сервера, не засчитывая попытку за другую вкладку.
      if (error.status === 409) return load(true);
      status.textContent = "Couldn’t save your rating. Please try again.";
      lock(false);
      button.focus();
      return;
    }
    queue.splice(index, 1);
    if (index >= queue.length) index = 0;
    completed++;
    status.textContent = "";
    lock(false);
    show(true);
  };

  retry.onclick = () => load();
  load();
})();
