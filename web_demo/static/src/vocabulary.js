let active = null;
let lastError = null;

function stopWord() {
  if (!active) return;
  const { player, button } = active;
  active = null;
  player.pause();
  player.removeAttribute("src");
  player.load();
  button.setAttribute("aria-pressed", "false");
  button.removeAttribute("aria-busy");
  button.title = button.getAttribute("aria-label");
}

function playWord(word, button, status) {
  if (lastError) lastError.textContent = "";
  const repeat = active?.button === button;
  stopWord();
  if (repeat) return;

  const player = new Audio();
  active = { player, button };
  button.setAttribute("aria-pressed", "true");
  button.setAttribute("aria-busy", "true");
  button.title = "Остановить";

  // После переключения слова могут прийти события от предыдущего плеера.
  function failed() {
    if (active?.player !== player) return;
    stopWord();
    status.textContent = "Не удалось озвучить слово. Нажми ещё раз.";
    lastError = status;
  }
  player.onplaying = () => {
    if (active?.player === player) button.removeAttribute("aria-busy");
  };
  player.onended = () => {
    if (active?.player === player) stopWord();
  };
  player.onerror = failed;
  player.src = "/api/vocabulary/audio?word=" + encodeURIComponent(word);
  player.play().catch(failed);
}

window.addEventListener("pagehide", stopWord);

function showWords(list, words) {
  const template = document.querySelector("#word-row");
  for (const { word, meaning } of words) {
    const row = template.content.cloneNode(true);
    row.querySelector("dt span").textContent = word;
    row.querySelector("dd span").textContent = meaning;
    const button = row.querySelector("button");
    const status = row.querySelector("small");
    button.title = "Послушать " + word;
    button.setAttribute("aria-label", button.title);
    button.onclick = () => playWord(word, button, status);
    list.append(row);
  }
}

async function loadVocabulary() {
  const status = document.querySelector("#status");
  try {
    const words = await api("/api/vocabulary");
    showWords(document.querySelector("#learned"), words.learned);
    showWords(document.querySelector("#upcoming"), words.upcoming);
    status.hidden = true;
    document.querySelector("#vocabulary").hidden = false;
  } catch (error) {
    status.setAttribute("role", "alert");
    status.textContent = "Не удалось загрузить словарь. Обнови страницу.";
  }
}

loadVocabulary();
