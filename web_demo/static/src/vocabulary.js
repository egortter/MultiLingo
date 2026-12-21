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

const table = document.querySelector("#vocabulary");
const list = table.querySelector("tbody");
const empty = document.querySelector("#empty");
const message = document.querySelector("#status");
const rows = new Map();
let revision = 0;

function showCard({ word, meaning, translation }) {
  const key = word.toLowerCase();
  let row = rows.get(key);
  if (!row) {
    row = document.querySelector("#word-row").content.querySelector("tr").cloneNode(true);
    row.querySelector(".entry-word span").textContent = word;
    const button = row.querySelector(".pronounce");
    button.title = "Послушать " + word;
    button.setAttribute("aria-label", button.title);
    button.onclick = () => playWord(word, button, row.querySelector("small"));
    rows.set(key, row);
    list.append(row);
  }
  row.querySelector(".meaning").textContent = meaning || "—";
  row.querySelector(".translation").textContent = translation || "—";
}

function showVocabulary() {
  message.hidden = true;
  table.hidden = rows.size === 0;
  empty.hidden = rows.size > 0;
}

async function loadVocabulary() {
  const request = ++revision;
  try {
    const { cards } = await api("/api/vocabulary");
    if (request !== revision) return;
    stopWord();
    list.replaceChildren();
    rows.clear();
    cards.forEach(showCard);
    showVocabulary();
  } catch {
    if (request !== revision) return;
    empty.hidden = true;
    message.hidden = false;
    message.textContent = "Не удалось загрузить словарь. Обнови страницу.";
  }
}

window.addEventListener("vocabularychange", ({ detail }) => {
  // Ответ на предыдущий запрос мог ещё не содержать только что добавленное слово.
  revision++;
  showCard(detail);
  showVocabulary();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) loadVocabulary();
});
window.addEventListener("pageshow", event => {
  if (event.persisted) loadVocabulary();
});

loadVocabulary();
