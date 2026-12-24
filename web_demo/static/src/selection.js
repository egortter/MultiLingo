// Отправляем выделенный текст только после нажатия кнопки.
(() => {
  "use strict";
  const main = document.querySelector("main");
  if (!main) return;

  const menu = document.createElement("section");
  menu.className = "selection-menu";
  menu.hidden = true;
  menu.setAttribute("aria-label", "Selected text");
  menu.innerHTML = `
    <div class="selection-actions">
      <button type="button" data-action="audio" aria-pressed="false">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 9h4l5-4v14l-5-4H3z M16 9a4.5 4.5 0 0 1 0 6 M19 6a9 9 0 0 1 0 12"/>
        </svg><span>Listen</span>
      </button>
      <button type="button" data-action="translate">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 5h12M9 3v2m3 0c-.5 6-4 9-9 12m2-9c1 3 3 5 6 7m1 6 5-12 5 12m-8.5-4h7"/>
        </svg><span>Translate</span>
      </button>
      <button type="button" data-action="save">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-4z M9 10h6m-3-3v6"/>
        </svg><span>Save word</span>
      </button>
    </div>
    <div role="status" aria-live="polite">
      <p class="selection-translation" lang="ru"></p><p class="selection-note"></p>
    </div>`;
  document.body.append(menu);
  const [sound, translate, save] = menu.querySelectorAll("button");
  const [translation, note] = menu.querySelectorAll("p");
  let current, playback, pending, lastSaved;

  // Запрос принадлежит странице. Смена выделения не отменяет запись на сервере.
  function showState() {
    if (!current) return;
    const saved = lastSaved?.key === current.text.toLowerCase();
    translate.disabled = Boolean(pending || current.translation);
    save.disabled = Boolean(pending || saved);
    translation.textContent = current.translation || "";
    note.textContent = pending?.message || current.error || (saved ? lastSaved.message : "");
    place();
  }

  function stop() {
    if (!playback) return;
    playback.request.abort();
    playback.audio.pause();
    if (playback.url) URL.revokeObjectURL(playback.url);
    playback = null;
    sound.setAttribute("aria-pressed", "false");
    sound.querySelector("span").textContent = "Listen";
    place();
  }

  function close() {
    stop();
    current = null;
    menu.hidden = true;
  }

  function place() {
    if (!current) return;
    const rect = current.range.getBoundingClientRect();
    const view = window.visualViewport;
    const left = view?.offsetLeft || 0;
    const top = view?.offsetTop || 0;
    const right = left + (view?.width || innerWidth);
    const bottom = top + (view?.height || innerHeight);
    menu.hidden = rect.bottom <= top || rect.top >= bottom || rect.right <= left || rect.left >= right;
    if (menu.hidden) return;
    const x = (rect.left + rect.right - menu.offsetWidth) / 2;
    const y = rect.top - menu.offsetHeight - 10;
    menu.style.left = Math.max(left + 8, Math.min(x, right - menu.offsetWidth - 8)) + "px";
    menu.style.top = (y >= top + 8 ? y :
      Math.max(top + 8, Math.min(rect.bottom + 10, bottom - menu.offsetHeight - 8))) + "px";
  }

  const privateFields = "input, textarea, select, [contenteditable], [role=textbox], " +
    ".trace, .intro, [data-private], pre, code";
  function update() {
    const selection = window.getSelection();
    if (!selection?.rangeCount || selection.isCollapsed) {
      if (!menu.contains(document.activeElement)) close();
      return;
    }
    const range = selection.getRangeAt(0);
    if (menu.contains(range.commonAncestorContainer)) return;
    if (!main.contains(range.commonAncestorContainer)) return close();
    for (const field of main.querySelectorAll(privateFields)) {
      if (range.intersectsNode(field)) return close();
    }
    // В интервью выделение должно целиком лежать в ответе или в разборе.
    for (const transcript of main.querySelectorAll(".transcript")) {
      if (!range.intersectsNode(transcript)) continue;
      const blocks = transcript.querySelectorAll("[data-lookup]");
      if (![...blocks].some(block => block.contains(range.commonAncestorContainer))) return close();
    }
    let text = selection.toString().replace(/\s+/g, " ").trim()
      .replace(/[’‘]/g, "'").replace(/[‐‑]/g, "-");
    const start = range.startContainer;
    if (start.parentElement?.closest(".choice") || start.matches?.(".choice")) {
      text = text.replace(/^[1-3]\s*[.·]\s+/, "").replace(/\s*[✓×]$/, "");
    }
    // У отдельного слова убираем кавычки и внешнюю пунктуацию.
    // Для фразы сохраняем в том числе вопросительный знак и запятые.
    const word = text.replace(/^•\s*/, "").replace(/^[“"'«(\[.,;:!?…–—]+|[”"'»)\].,;:!?…–—]+$/g, "").trim();
    const single = /^[a-z]+(?:['-][a-z]+)*$/i.test(word);
    if (single) text = word;
    if (!/[a-z]/i.test(text) || text.length > 240 ||
        /[^a-z0-9 ,.!?;:'"()&…–—-]/i.test(text)) return close();
    if (current?.text !== text) {
      stop();
      save.hidden = text.length > 64 || !single;
      current = {text};
    }
    current.range = range.cloneRange();
    showState();
  }

  sound.onclick = async () => {
    if (playback) return stop();
    const {text} = current;
    // Остановить запись задания и уже играющую реплику.
    for (const audio of main.querySelectorAll("audio")) audio.pause();
    main.querySelector(':is(.read, [data-clip], .pronounce)[aria-pressed="true"]')?.click();
    const clip = {audio: new Audio(), request: new AbortController()};
    playback = clip;
    sound.setAttribute("aria-pressed", "true");
    sound.querySelector("span").textContent = "Stop";
    current.error = "";
    showState();
    try {
      const response = await fetch("/api/selection/audio", {
        method: "POST", signal: clip.request.signal,
        headers: {"Content-Type": "application/json"}, body: JSON.stringify({text}),
      });
      if (!response.ok) throw new Error();
      const wav = await response.blob();
      if (playback !== clip) return;
      clip.url = URL.createObjectURL(wav);
      clip.audio.src = clip.url;
      clip.audio.onended = () => { if (playback === clip) stop(); };
      await clip.audio.play();
    } catch {
      if (playback !== clip) return;
      stop();
      current.error = "Couldn’t play the audio. Try again.";
      showState();
    }
  };

  async function requestWord(adding) {
    if (!current || pending || (adding ? save.hidden || save.disabled : translate.disabled)) return;
    const {text} = current;
    const key = text.toLowerCase();
    const request = {
      message: adding ? `Saving “${text}”. This may take up to 90 seconds.` : "Translating…",
    };
    pending = request;
    current.error = "";
    showState();
    try {
      const result = await api(adding ? "/api/vocabulary" : "/api/selection/translate",
        {method: "POST", body: {text}});
      if (pending !== request) return;
      if (adding) {
        lastSaved = {key, message: result.added ? "Word saved" : "Already in your dictionary"};
        window.dispatchEvent(new CustomEvent("vocabularychange", {detail: result.card}));
      } else if (current?.text === text) {
        current.translation = result.translation;
      }
    } catch (error) {
      if (pending !== request || current?.text.toLowerCase() !== key) return;
      current.error = error.status === 429
        ? "Please wait a few seconds and try again."
        : error.message;
    } finally {
      if (pending === request) {
        pending = null;
        showState();
      }
    }
  }

  translate.onclick = () => requestWord(false);
  save.onclick = () => requestWord(true);

  // При перетаскивании мыши ждём окончания выделения. На телефоне границы
  // можно менять и после отпускания пальца, а с клавиатуры — без указателя.
  let dragging = false;
  document.addEventListener("pointerdown", event => {
    dragging = false;
    if (menu.contains(event.target)) {
      if (event.target.closest("button")) event.preventDefault();
      return;
    }
    close();
    dragging = event.pointerType === "mouse" && event.button === 0;
  });
  document.addEventListener("pointerup", () => {
    if (dragging) update();
    dragging = false;
  });
  document.addEventListener("pointercancel", () => { dragging = false; });
  window.addEventListener("blur", () => { dragging = false; });
  document.addEventListener("selectionchange", () => { if (!dragging) update(); });
  // Событие click после выделения на кнопке не должно засчитать ответ.
  main.addEventListener("click", event => {
    const control = event.target.closest("button, label, a");
    if (!control || !current) return;
    // С клавиатуры и из кода можно переключать плеер, не меняя выделение.
    if (!event.detail || control.matches(".read, .pronounce")) return stop();
    if (!current.range.intersectsNode(control)) return close();
    event.preventDefault();
    event.stopPropagation();
  }, true);
  document.addEventListener("keydown", event => {
    if (menu.hidden) return;
    if (event.key === "Escape") {
      close();
      window.getSelection().removeAllRanges();
    } else if (event.key === "Tab" && !event.shiftKey && !menu.contains(document.activeElement)) {
      event.preventDefault();
      sound.focus({preventScroll: true});
    }
  });
  menu.addEventListener("focusout", event => {
    if (event.relatedTarget && !menu.contains(event.relatedTarget)) close();
  });
  document.addEventListener("scroll", place, true);
  window.addEventListener("resize", place);
  window.addEventListener("pagehide", () => {
    pending = lastSaved = null;
    close();
  });
  window.addEventListener("hashchange", close);
})();
