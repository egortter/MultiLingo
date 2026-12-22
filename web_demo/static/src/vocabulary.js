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

const byId = id => document.getElementById(id);
const words = { id: "words", page: 0, size: 5, items: [] };
const relatives = { id: "relatives", page: 0, size: 3, items: [] };
const details = new Map();
const waiting = new Set();
let fetching = false;
let adding = "";
let revision = 0;

// Показываем сохранённые значения сразу. Примеры и подсказки для новых
// слов запрашиваем по одной строке, пока она видна на экране.
const observer = typeof IntersectionObserver === "function" ? new IntersectionObserver(entries => {
  for (const { target, isIntersecting } of entries) {
    if (isIntersecting) waiting.add(target);
    else waiting.delete(target);
  }
  loadNext();
}) : null;

function fill(row, data) {
  const { word, translation, meaning } = row.entry;
  if (!data.example?.en || data.word !== word) throw new Error();
  row.querySelector(".translation").textContent = translation || data.translation || "—";
  row.querySelector(".meaning").textContent = meaning || data.meaning || "—";
  row.querySelector(".example").textContent = data.example.en;
  row.querySelector(".example-ru").textContent = data.example.ru || "";
  row.querySelector(".loading").hidden = true;
  row.querySelector("[data-retry]").hidden = true;
}

async function loadNext() {
  if (fetching || adding) return;
  fetching = true;
  try {
    for (const row of waiting) {
      if (adding) break;
      waiting.delete(row);
      if (!row.isConnected) continue;
      observer?.unobserve(row);
      const word = row.entry.word;
      try {
        const data = details.get(word) || await api("/api/vocabulary/details", {
          method: "POST", body: { word },
        });
        fill(row, data);
        details.set(word, data);
      } catch {
        const label = row.querySelector(".loading");
        label.textContent = "Не удалось загрузить.";
        const retry = row.querySelector("[data-retry]");
        retry.hidden = false;
        retry.onclick = () => {
          retry.hidden = true;
          label.textContent = "Загружаем…";
          waiting.add(row);
          loadNext();
        };
      }
    }
  } finally {
    fetching = false;
  }
}

function showRow(entry, candidate) {
  const { word, meaning, translation } = entry;
  const row = byId("word-row").content.querySelector("tr").cloneNode(true);
  row.entry = entry;
  row.dataset.word = word;
  row.querySelector(".entry-word span").textContent = word;
  row.querySelector(".meaning").textContent = meaning || "…";
  row.querySelector(".translation").textContent = translation || "…";
  const button = row.querySelector(".pronounce");
  button.title = "Послушать " + word;
  button.setAttribute("aria-label", button.title);
  button.onclick = () => playWord(word, button, row.querySelector("small"));
  if (candidate) {
    const add = row.querySelector("[data-add]");
    add.hidden = false;
    add.setAttribute("aria-label", "Добавить в словарь " + word);
    add.disabled = Boolean(adding);
    add.onclick = () => addCandidate(word);
  }
  if (details.has(word)) fill(row, details.get(word));
  else if (observer) observer.observe(row);
  else waiting.add(row);
  return row;
}

function render(group) {
  const { id, items, size } = group;
  const body = byId(id);
  if (active && body.contains(active.button)) stopWord();
  for (const row of body.rows) {
    observer?.unobserve(row);
    waiting.delete(row);
  }
  const last = Math.max(0, Math.ceil(items.length / size) - 1);
  group.page = Math.min(group.page, last);
  const start = group.page * size;
  body.closest("table").hidden = !items.length;
  body.replaceChildren(...items.slice(start, start + size).map(item => showRow(item, group === relatives)));
  const pages = byId(id + "-pages");
  pages.hidden = !last;
  pages.querySelector("span").textContent = (group.page + 1) + " из " + (last + 1);
  byId(id + "-prev").disabled = group.page === 0;
  byId(id + "-next").disabled = group.page === last;
  loadNext();
}

for (const group of [words, relatives]) {
  for (const [direction, offset] of [["prev", -1], ["next", 1]]) {
    byId(group.id + "-" + direction).onclick = () => {
      group.page += offset;
      render(group);
      const table = byId(group.id).closest("table");
      if (table.getBoundingClientRect().top < 0) table.scrollIntoView({ block: "start" });
    };
  }
}

function showVocabulary() {
  byId("status").hidden = true;
  byId("empty").hidden = words.items.length !== 0;
  byId("discovery").hidden = false;
  byId("no-relatives").hidden = relatives.items.length !== 0;
  byId("word-count").hidden = false;
  byId("word-count").textContent = words.items.length;
  byId("relative-count").textContent = relatives.items.length;
  render(words);
  render(relatives);
}

async function loadVocabulary(focusWord) {
  const request = ++revision;
  try {
    const data = await api("/api/vocabulary");
    if (request !== revision) return;
    words.items = data.cards.slice().reverse();
    if (focusWord) {
      const index = words.items.findIndex(item => item.word.toLowerCase() === focusWord.toLowerCase());
      if (index >= 0) words.page = Math.floor(index / words.size);
    }
    relatives.items = data.relatives || [];
    showVocabulary();
  } catch {
    if (request !== revision) return;
    byId("status").hidden = false;
    byId("status").textContent = "Не удалось обновить словарь. Попробуй перезагрузить страницу.";
  }
}

function saved(card) {
  revision++;
  const other = entry => entry.word.toLowerCase() !== card.word.toLowerCase();
  words.items = [card, ...words.items.filter(other)];
  words.page = 0;
  relatives.items = relatives.items.filter(other);
  showVocabulary();
  // Аяз пополняет список связанных слов при каждом добавлении.
  return loadVocabulary(card.word);
}

async function addToDictionary(word, relative = false) {
  if (adding) throw new Error("Сначала дождись добавления слова «" + adding + "».");
  adding = word;
  for (const button of document.querySelectorAll("[data-add]")) button.disabled = true;
  try {
    const body = relative ? { text: word, relative: true } : { text: word };
    const result = await api("/api/vocabulary", { method: "POST", body });
    if (!result?.card?.word) throw new Error("Не удалось получить добавленное слово.");
    await saved(result.card);
    return result;
  } finally {
    adding = "";
    for (const button of document.querySelectorAll("[data-add]")) button.disabled = false;
    loadNext();
  }
}

async function addCandidate(word) {
  const status = byId("add-status");
  status.textContent = "Добавляем «" + word + "»…";
  try {
    await addToDictionary(word, true);
    status.textContent = "«" + word + "» теперь в словаре.";
  } catch (error) {
    status.textContent = error.message || "Не удалось добавить слово. Попробуй ещё раз.";
  }
}

window.addEventListener("vocabularychange", event => saved(event.detail));
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) loadVocabulary();
});
window.addEventListener("pageshow", event => {
  if (event.persisted) loadVocabulary();
});
loadVocabulary();
