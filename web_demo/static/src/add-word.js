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
    save.textContent = saving ? "Saving…" : "Save";
    mic.disabled = !canRecord || saving || (voice !== null && !recording);
    mic.setAttribute("aria-pressed", String(recording));
    byId("mic-label").textContent = recording ? "Stop" : "Speak";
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
    report("Couldn’t record audio. Check microphone access or type the word.", true);
  }

  async function recognize(take) {
    if (voice !== take) return;
    clearTimeout(take.timer);
    release(take.stream);
    refresh();
    report("Transcribing…");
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
        report("Check the word, then select “Save”.");
      } else {
        report("Keep just one English word or try speaking again.", true);
      }
      input.focus();
    } catch {
      if (voice === take) report("Couldn’t recognize the word. Try again or type it in.", true);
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
    report("Waiting for microphone access…");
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
      report("Say one word in English, then select “Stop”.");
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
      report("Enter one English word of up to 64 characters. Hyphens and apostrophes are fine.", true);
      input.focus();
      return;
    }
    saving = true;
    refresh();
    report("Saving “" + word + "”. Looking up the translation and definition…");
    try {
      const result = await addToDictionary(word);
      saving = false;
      refresh();
      closeEditor();
      report("“" + result.card.word + (result.added === false ? "” is already in your dictionary." : "” is now in your dictionary."));
    } catch (error) {
      saving = false;
      refresh();
      report(error.message || "Couldn’t save the word. Try again.", true);
      input.focus();
    }
  };

  function interrupt() {
    if (!voice) return;
    cancelVoice();
    report("Recording cancelled. Try again or type the word.");
  }
  window.addEventListener("pagehide", interrupt);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) interrupt();
  });
  if (!canRecord) {
    mic.hidden = true;
    byId("word-hint").textContent = "Voice input is unavailable. Type one English word.";
  }
  refresh();
})();
