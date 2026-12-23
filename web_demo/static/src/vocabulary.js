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
  button.title = "Stop";

  // После переключения слова могут прийти события от предыдущего плеера.
  function failed() {
    if (active?.player !== player) return;
    stopWord();
    status.textContent = "Couldn’t play the word. Try again.";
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
let updating = false;
let revision = 0;
let navigation = 0;
let dictionaryEvents;
try {
  if ("BroadcastChannel" in window) {
    dictionaryEvents = new BroadcastChannel("multilingo-vocabulary");
    dictionaryEvents.onmessage = () => {
      details.clear();
      loadVocabulary();
    };
  }
} catch { /* При возвращении на вкладку список всё равно обновится. */ }

// Показываем сохранённые значения сразу. Переводы и определения для новых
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
  if (data.word !== word || !data.meaning || !data.translation) throw new Error();
  row.querySelector(".translation").textContent = translation || data.translation || "—";
  row.querySelector(".meaning").textContent = meaning || data.meaning || "—";
  row.querySelector(".loading").hidden = true;
  row.querySelector("[data-retry]").hidden = true;
}

async function loadNext() {
  if (fetching || updating) return;
  fetching = true;
  try {
    for (const row of waiting) {
      if (updating) break;
      waiting.delete(row);
      if (!row.isConnected) continue;
      observer?.unobserve(row);
      const word = row.entry.word;
      try {
        const data = details.get(word) || await api("/api/vocabulary/details", {
          method: "POST", body: { word, include_example: false },
        });
        if (!row.isConnected) continue;
        fill(row, data);
        details.set(word, data);
      } catch {
        const label = row.querySelector(".loading");
        label.textContent = "Couldn’t load the definition.";
        const retry = row.querySelector("[data-retry]");
        retry.hidden = false;
        retry.onclick = () => {
          retry.hidden = true;
          label.textContent = "Loading…";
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
  if (/^[ABC][12]$/.test(entry.level)) {
    const level = row.querySelector(".word-level");
    level.textContent = entry.level;
    level.title = "Estimated CEFR level · " + entry.level;
    level.hidden = false;
  }
  row.querySelector(".meaning").textContent = meaning || "";
  row.querySelector(".translation").textContent = translation || "…";
  const button = row.querySelector(".pronounce");
  button.title = "Listen to " + word;
  button.setAttribute("aria-label", button.title);
  button.onclick = () => playWord(word, button, row.querySelector("small"));
  if (candidate) {
    const add = row.querySelector("[data-add]");
    add.hidden = false;
    add.setAttribute("aria-label", "Save word · " + word);
    add.disabled = updating;
    add.onclick = () => addCandidate(word);
  }
  const remove = row.querySelector("[data-remove]");
  remove.textContent = candidate ? "Hide" : "Remove";
  remove.setAttribute("aria-label", remove.textContent + " · " + word);
  remove.disabled = updating;
  remove.onclick = () => askRemoval(word, candidate);
  if (candidate && (!meaning || !translation)) {
    if (details.has(word)) fill(row, details.get(word));
    else {
      row.querySelector(".loading").hidden = false;
      if (observer) observer.observe(row);
      else waiting.add(row);
    }
  } else {
    row.querySelector(".meaning").textContent = meaning || "—";
    row.querySelector(".translation").textContent = translation || "—";
  }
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
  group.page = Math.max(0, Math.min(group.page, last));
  const start = group.page * size;
  body.closest("table").hidden = !items.length;
  body.replaceChildren(...items.slice(start, start + size).map(item => showRow(item, group === relatives)));
  const pages = byId(id + "-pages");
  pages.hidden = !last;
  pages.querySelector("span").textContent = (group.page + 1) + " of " + (last + 1);
  byId(id + "-prev").disabled = group.page === 0;
  byId(id + "-next").disabled = group.page === last;
  loadNext();
}

for (const group of [words, relatives]) {
  const table = byId(group.id).closest("table");
  const controls = byId(group.id + "-pages");
  function move(offset) {
    const next = group.page + offset;
    if (next < 0 || next * group.size >= group.items.length) return;
    if (group === words) navigation++;
    group.page = next;
    render(group);
    if (table.getBoundingClientRect().top < 0) table.scrollIntoView({ block: "start" });
  }
  byId(group.id + "-prev").onclick = () => move(-1);
  byId(group.id + "-next").onclick = () => move(1);
  enablePaging(table, controls, move);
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
  const before = navigation;
  try {
    const data = await api("/api/vocabulary");
    if (request !== revision) return;
    words.items = data.cards.slice().reverse();
    if (focusWord && before === navigation) {
      const index = words.items.findIndex(item => item.word.toLowerCase() === focusWord.toLowerCase());
      if (index >= 0) words.page = Math.floor(index / words.size);
    }
    relatives.items = data.relatives || [];
    showVocabulary();
  } catch {
    if (request !== revision) return;
    byId("status").hidden = false;
    byId("status").textContent = "Couldn’t update the dictionary. Reload the page to try again.";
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

function setUpdating(busy) {
  updating = busy;
  for (const button of document.querySelectorAll(".entry-actions button")) button.disabled = busy;
  if (!busy) loadNext();
}

const removal = byId("remove-word");
const cancelRemoval = byId("remove-cancel");
const confirmRemoval = byId("remove-confirm");
cancelRemoval.onclick = () => removal.close();
removal.oncancel = event => { if (updating) event.preventDefault(); };
removal.onkeydown = event => event.stopPropagation();

function askRemoval(word, candidate) {
  if (updating || removal.open) return;
  const action = candidate ? "Hide" : "Remove";
  const group = candidate ? relatives : words;
  const error = byId("remove-error");
  byId("remove-title").textContent = action + " “" + word + "” from " + (candidate ? "suggestions?" : "your dictionary?");
  byId("restore-hint").hidden = word.length > 64 || !/^[a-z]+(?:['-][a-z]+)*$/i.test(word);
  error.textContent = "";
  confirmRemoval.textContent = action;
  confirmRemoval.onclick = async () => {
    if (updating || !removal.open) return;
    if (!group.items.some(item => item.word === word)) return removal.close();
    setUpdating(true);
    cancelRemoval.disabled = confirmRemoval.disabled = true;
    confirmRemoval.textContent = candidate ? "Hiding…" : "Removing…";
    error.textContent = "";
    try {
      const result = await api("/api/vocabulary/remove", { method: "POST", body: { word } });
      if (result?.removed !== true) throw new Error();
      // Поздний ответ на запрос списка до удаления не должен вернуть слово.
      revision++;
      const other = entry => entry.word.toLowerCase() !== word.toLowerCase();
      words.items = words.items.filter(other);
      relatives.items = relatives.items.filter(other);
      details.delete(word);
      const status = byId(candidate ? "add-status" : "word-status");
      status.dataset.error = "false";
      status.textContent = candidate ? "Suggestion hidden." : "Word removed from your dictionary.";
      if (!candidate) byId("add-status").textContent = "";
      removal.close();
      showVocabulary();
      (byId(group.id).querySelector(".pronounce") || byId("open-add")).focus({ preventScroll: true });
      dictionaryEvents?.postMessage("changed");
    } catch (failure) {
      error.textContent = failure.message || "Couldn’t update the dictionary. Try again.";
    } finally {
      cancelRemoval.disabled = confirmRemoval.disabled = false;
      confirmRemoval.textContent = action;
      setUpdating(false);
    }
  };
  removal.showModal();
}

async function addToDictionary(word, relative = false) {
  if (updating || removal.open) throw new Error("Please finish the current dictionary update first.");
  setUpdating(true);
  try {
    const body = relative ? { text: word, relative: true } : { text: word };
    const result = await api("/api/vocabulary", { method: "POST", body });
    if (!result?.card?.word) throw new Error("Couldn’t load the saved word.");
    await saved(result.card);
    return result;
  } finally {
    setUpdating(false);
  }
}

async function addCandidate(word) {
  const status = byId("add-status");
  status.textContent = "Saving “" + word + "”…";
  try {
    await addToDictionary(word, true);
    status.textContent = "“" + word + "” is now in your dictionary.";
  } catch (error) {
    status.textContent = error.message || "Couldn’t save the word. Try again.";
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
