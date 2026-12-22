(() => {
  const byId = id => document.getElementById(id);
  const flip = byId("flip");
  const ratings = byId("ratings");
  const progress = byId("progress");
  const status = byId("status");
  const retry = byId("retry");
  const listen = byId("listen");
  let queue = [], completed = 0, total = 0, busy = false, audio;

  function stopAudio() {
    if (audio) audio.pause();
    audio = null;
    listen.setAttribute("aria-pressed", "false");
    byId("audio-status").textContent = "";
  }

  listen.onclick = async () => {
    if (audio) return stopAudio();
    const clip = new Audio("/api/vocabulary/audio?word=" + encodeURIComponent(queue[0].word));
    audio = clip;
    listen.setAttribute("aria-pressed", "true");
    clip.onended = () => { if (clip === audio) stopAudio(); };
    clip.onerror = () => {
      if (clip !== audio) return;
      stopAudio();
      byId("audio-status").textContent = "Не удалось озвучить слово. Попробуй ещё раз.";
    };
    try { await clip.play(); } catch { clip.onerror(); }
  };
  window.addEventListener("pagehide", stopAudio);

  function turn(back) {
    ratings.hidden = !back;
    flip.setAttribute("aria-expanded", String(back));
    byId("side").textContent = back ? "Перевод" : "Вспомни перевод";
    byId("meaning").hidden = back;
    byId("translation").hidden = !back;
    byId("turn-label").textContent = back ? "К определению" : "Показать перевод";
  }
  flip.onclick = () => { if (!busy) turn(ratings.hidden); };

  function show(focus) {
    stopAudio();
    byId("round").hidden = !queue.length;
    byId("summary").hidden = Boolean(queue.length);
    progress.hidden = !queue.length && !completed;
    progress.max = completed + queue.length || 1;
    progress.value = completed;
    byId("position").textContent = queue.length ? "Карточка " + (completed + 1) + " из " + progress.max : "";
    if (!queue.length) {
      const title = byId("summary-title");
      title.textContent = completed ? "На сегодня всё!" : total ? "Сегодня можно отдохнуть" : "Пока нет слов";
      byId("summary-text").textContent = completed ? "Карточек за этот подход — " + completed + "."
        : total ? "На сегодня карточек больше нет. Загляни позже."
        : "Выдели английское слово в уроке и нажми «В словарь».";
      byId("next-step").href = total ? "vocabulary.html" : "lesson.html";
      byId("next-step").textContent = total ? "В словарь" : "К уроку";
      if (focus) title.focus();
      return;
    }
    const card = queue[0];
    byId("word").textContent = card.word;
    byId("meaning").textContent = card.meaning || "";
    byId("translation").textContent = card.translation || "Перевод не указан";
    listen.setAttribute("aria-label", "Послушать слово " + card.word);
    turn(false);
    if (focus) flip.focus();
  }

  function lock(value) {
    busy = flip.disabled = ratings.disabled = retry.disabled = value;
  }

  async function load(conflict = false) {
    const focus = conflict || !retry.hidden;
    lock(true);
    status.textContent = "Загружаем карточки…";
    try {
      const result = await api("/api/cards");
      if (!Array.isArray(result.cards) || !Number.isInteger(result.total)
          || result.total < result.cards.length
          || result.cards.some(card => typeof card?.word !== "string" || !card.word.trim())) {
        throw new Error("Некорректный список");
      }
      total = result.total;
      queue = result.cards.slice();
      retry.hidden = true;
      status.textContent = conflict ? "Эту карточку уже оценили. Список обновлён." : "";
      lock(false);
      show(focus);
    } catch {
      status.textContent = "Не удалось загрузить список. Попробуй ещё раз.";
      retry.hidden = retry.disabled = false;
    }
  }

  ratings.onclick = async event => {
    const button = event.target.closest("[data-level]");
    if (!button || busy || ratings.hidden || !queue.length) return;
    lock(true);
    const word = queue[0].word;
    status.textContent = "Сохраняем оценку…";
    try {
      const result = await api("/api/cards/answer", {
        method: "POST", body: { word, level: Number(button.dataset.level) },
      });
      if (result?.saved !== true) throw new Error();
    } catch (error) {
      // Перечитываем очередь с сервера, не засчитывая попытку за другую вкладку.
      if (error.status === 409) return load(true);
      status.textContent = "Не удалось сохранить оценку. Выбери её ещё раз.";
      lock(false);
      button.focus();
      return;
    }
    queue.shift();
    completed++;
    status.textContent = "";
    lock(false);
    show(true);
  };

  retry.onclick = () => load();
  load();
})();
