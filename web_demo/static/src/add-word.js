// Распознавание заполняет поле. Только отправка формы меняет словарь.
(() => {
  const open = byId("open-add");
  const editor = byId("word-editor");
  const form = byId("word-form");
  const input = byId("new-word");
  const cancel = byId("cancel-word");
  const save = byId("save-word");
  const mic = byId("word-mic");
  const status = byId("word-status");
  const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
  let voice = null;
  let saving = false;

  function normalize(text) {
    return text.trim().replace(/[‘’]/g, "'").replace(/[‐‑]/g, "-")
      .replace(/^[ .,!?;:'"()…]+|[ .,!?;:'"()…]+$/g, "").toLowerCase();
  }

  function valid(word) {
    return word.length <= 64 && /^[a-z]+(?:['-][a-z]+)*$/.test(word);
  }

  function report(message, error = false) {
    status.dataset.error = String(error);
    status.textContent = message;
  }

  function refresh() {
    const recording = voice?.device?.state === "recording";
    open.disabled = cancel.disabled = input.disabled = saving;
    save.disabled = saving || Boolean(voice);
    save.textContent = saving ? "Добавляем…" : "Добавить";
    mic.disabled = !canRecord || saving || (voice !== null && !recording);
    mic.setAttribute("aria-pressed", String(recording));
    byId("mic-label").textContent = recording ? "Остановить" : "Произнести";
  }

  function release(stream) {
    stream?.getTracks().forEach(track => track.stop());
  }

  // Даже после отмены могут прийти разрешение на запись, событие stop или ответ API.
  function cancelVoice() {
    const take = voice;
    if (!take) return;
    voice = null;
    clearTimeout(take.timer);
    take.request.abort();
    if (take.device?.state === "recording") take.device.stop();
    release(take.stream);
    refresh();
  }

  function closeEditor() {
    if (saving) return;
    cancelVoice();
    form.reset();
    input.removeAttribute("aria-invalid");
    editor.hidden = true;
    open.setAttribute("aria-expanded", "false");
    report("");
    open.focus();
  }

  function recordingFailed(take) {
    if (voice !== take) return;
    cancelVoice();
    report("Не удалось записать звук. Проверь доступ к микрофону или введи слово вручную.", true);
  }

  async function recognize(take) {
    if (voice !== take) return;
    clearTimeout(take.timer);
    release(take.stream);
    refresh();
    report("Распознаём слово…");
    take.timer = setTimeout(() => take.request.abort(), 30000);
    try {
      if (!take.chunks.length) throw new Error();
      const type = take.chunks[0].type || take.device.mimeType || "audio/webm";
      const response = await fetch("/api/speaking/transcribe", {
        method: "POST", body: new Blob(take.chunks, { type }), signal: take.request.signal,
        credentials: "same-origin", cache: "no-store", redirect: "error",
      });
      if (voice !== take) return;
      if (response.status === 401) return goToPage("auth.html#login");
      if (!response.ok) throw new Error();
      const { text } = await response.json();
      if (voice !== take) return;
      const word = normalize(text);
      if (!word) throw new Error();
      input.value = word;
      if (valid(word)) {
        report("Проверь слово и нажми «Добавить».");
      } else {
        report("Оставь в поле одно английское слово или произнеси его ещё раз.", true);
      }
      input.focus();
    } catch {
      if (voice === take) report("Не удалось распознать слово. Повтори или введи его вручную.", true);
    } finally {
      if (voice === take) cancelVoice();
    }
  }

  function stopRecording(take) {
    if (voice !== take || take.device?.state !== "recording") return;
    take.device.stop();
    clearTimeout(take.timer);
    release(take.stream);
    refresh();
  }

  mic.onclick = async () => {
    if (voice) return stopRecording(voice);
    stopWord();
    input.removeAttribute("aria-invalid");
    const take = { request: new AbortController(), chunks: [] };
    voice = take;
    refresh();
    report("Ждём доступа к микрофону…");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (take !== voice) return release(stream);
      take.stream = stream;
      const device = take.device = new MediaRecorder(stream);
      device.ondataavailable = event => {
        if (voice === take && event.data.size) take.chunks.push(event.data);
      };
      device.onerror = () => recordingFailed(take);
      device.onstop = () => recognize(take);
      device.start();
      take.timer = setTimeout(() => stopRecording(take), 5000);
      refresh();
      report("Произнеси одно слово по-английски и нажми «Остановить».");
    } catch {
      recordingFailed(take);
    }
  };

  open.onclick = () => {
    if (!editor.hidden) return closeEditor();
    editor.hidden = false;
    open.setAttribute("aria-expanded", "true");
    report("");
    input.focus();
  };
  cancel.onclick = closeEditor;
  input.oninput = () => {
    cancelVoice();
    input.removeAttribute("aria-invalid");
    report("");
  };
  document.addEventListener("keydown", event => {
    if (!editor.hidden && event.key === "Escape") closeEditor();
  });
  form.onsubmit = async event => {
    event.preventDefault();
    if (saving || voice || editor.hidden) return;
    const word = normalize(input.value);
    if (!valid(word)) {
      input.setAttribute("aria-invalid", "true");
      report("Введи одно английское слово до 64 символов. Можно использовать дефис и апостроф.", true);
      input.focus();
      return;
    }
    saving = true;
    refresh();
    report("Добавляем «" + word + "». Подбираем перевод и определение…");
    try {
      const result = await addToDictionary(word);
      saving = false;
      refresh();
      closeEditor();
      report("«" + result.card.word + (result.added === false ? "» уже есть в словаре." : "» теперь в словаре."));
    } catch (error) {
      saving = false;
      refresh();
      report(error.message || "Не удалось добавить слово. Попробуй ещё раз.", true);
      input.focus();
    }
  };

  function interrupt() {
    if (!voice) return;
    cancelVoice();
    report("Запись отменена. Попробуй ещё раз или введи слово.");
  }
  window.addEventListener("pagehide", interrupt);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) interrupt();
  });
  if (!canRecord) {
    mic.hidden = true;
    byId("word-hint").textContent = "Голосовой ввод недоступен. Введи одно английское слово.";
  }
  refresh();
})();
