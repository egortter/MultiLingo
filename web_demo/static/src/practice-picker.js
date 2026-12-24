// Both pages can still open an exercise if its history is temporarily unavailable.
async function practiceHistory() {
  try {
    return await api("/api/practice/history");
  } catch {
    return null;
  }
}

function createPracticePicker({ items, describe, select, hasHistory, onBrowse, onClose, randomItem,
                                compact = false, libraryTitle, allowRandom, inlineTypes = false }) {
  if (!items.length) throw new Error("No exercises available.");
  const $ = id => document.getElementById(id);
  const icon = path => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
  const heading = document.querySelector("main h1");
  const progress = document.createElement("button");
  progress.type = "button";
  progress.id = compact ? "lesson-completion" : "progress";
  progress.setAttribute("aria-haspopup", "dialog");
  progress.innerHTML = '<span class="practice-ring"></span><span></span>';
  progress.title = "View completed exercises";
  if (!compact) heading.after(progress);

  $("practice-picker").innerHTML = `
    <div class="practice-card">
      <div class="practice-current" aria-live="polite" aria-atomic="true">
        <span class="practice-symbol" aria-hidden="true"></span>
        <div>
          <div class="practice-meta"><span id="practice-info"></span><span id="practice-status"></span></div>
          <h2 id="practice-title"></h2>
        </div>
      </div>
      <div class="practice-actions">
        <button type="button" id="shuffle">
          ${icon("M3 6h2c6 0 8 12 14 12h2m-3-3 3 3-3 3M3 18h2c2 0 3-1 4.5-3m5-6C16 7 17 6 19 6h2m-3-3 3 3-3 3")}
          Random
        </button>
        <button type="button" id="browse" aria-haspopup="dialog">
          ${icon("M8 5h13M8 12h13M8 19h13M3 5h.2M3 12h.2M3 19h.2")}
          All exercises
        </button>
      </div>
    </div>
    <p id="practice-warning" hidden>History is unavailable. Only progress on this page is shown.</p>
    <dialog id="practice-library" aria-labelledby="practice-heading">
      <div class="practice-tools">
        <div class="practice-top">
          <h2 id="practice-heading"></h2>
          <button type="button" id="practice-close" aria-label="Close">${icon("M6 6l12 12M6 18 18 6")}</button>
        </div>
        <div class="practice-query">
          <label>
            ${icon("M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5")}
            <input id="practice-search" type="search" placeholder="Search by topic or number" aria-label="Search by topic or number">
          </label>
          ${inlineTypes
            ? '<div id="practice-types" role="radiogroup" aria-label="Exercise type" hidden></div>'
            : '<select id="practice-group" aria-label="Exercise type" hidden><option value="">All types</option></select>'}
        </div>
        <div id="practice-filters" role="group" aria-label="Completion">
          <button type="button" data-filter="all">All <span></span></button>
          <button type="button" data-filter="todo">To do <span></span></button>
          <button type="button" data-filter="done">Completed <span></span></button>
        </div>
      </div>
      <div id="practice-list"></div>
      <p id="practice-empty" role="status" hidden></p>
    </dialog>`;

  if (compact) {
    const card = $("practice-picker").querySelector(".practice-card");
    card.classList.add("practice-compact");
    card.querySelector(".practice-current").replaceWith(progress);
  }
  const library = $("practice-library");
  const search = $("practice-search");
  const group = $(inlineTypes ? "practice-types" : "practice-group");
  const list = $("practice-list");
  const filters = [...$("practice-filters").children];
  const groups = new Set(items.map(item => describe(item).group).filter(Boolean));
  if (groups.size > 1) {
    if (inlineTypes) {
      search.placeholder = "Topic or number";
      for (const name of ["", ...[...groups].sort()]) {
        const label = document.createElement("label");
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "practice-type";
        radio.value = name;
        radio.checked = !name;
        const caption = document.createElement("span");
        caption.textContent = name || "All types";
        label.append(radio, caption);
        group.append(label);
      }
    } else {
      for (const name of groups) group.add(new Option(name, name));
    }
    group.hidden = false;
  }
  $("practice-heading").textContent = libraryTitle || heading.textContent + " exercises";
  $("practice-warning").hidden = hasHistory;
  let current, filter = "all", locked = false;

  function random() {
    if (randomItem) return randomItem(current);
    const others = items.filter(item => item !== current);
    const todo = others.filter(item => !describe(item).done);
    const pool = todo.length ? todo : others;
    // Some interview sets share a topic or even the same questions.
    const title = current && describe(current).title;
    const different = current && pool.filter(item => describe(item).title !== title);
    const choices = different?.length ? different : pool;
    return choices[Math.floor(Math.random() * choices.length)] || current;
  }

  function renderList() {
    const query = search.value.trim().toLowerCase();
    const type = inlineTypes ? group.querySelector("input:checked")?.value : group.value;
    const matches = items.map(item => ({ item, ...describe(item) })).filter(row =>
      (!type || type === row.group) &&
      [row.section, row.title, row.info, row.keywords, row.item.id].join(" ").toLowerCase().includes(query));
    const done = matches.filter(row => row.done).length;
    const counts = { all: matches.length, todo: matches.length - done, done };
    for (const button of filters) {
      button.setAttribute("aria-pressed", button.dataset.filter === filter);
      button.firstElementChild.textContent = counts[button.dataset.filter];
    }
    const rows = document.createDocumentFragment();
    let section;
    for (const row of matches) {
      if (filter !== "all" && row.done !== (filter === "done")) continue;
      if (row.section && row.section !== section) {
        section = row.section;
        const heading = document.createElement("h3");
        heading.className = "practice-section";
        heading.textContent = section;
        const summary = document.createElement("span");
        summary.textContent = row.sectionProgress;
        heading.append(summary);
        rows.append(heading);
      }
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.id = row.item.id;
      if (row.item === current) button.setAttribute("aria-current", "true");
      button.innerHTML = `<span class="practice-row-text"><strong></strong><small></small></span>
        <span class="practice-mark"></span>${icon("M9 6l6 6-6 6")}`;
      button.querySelector("strong").textContent = row.title;
      button.querySelector("small").textContent = row.info + (row.item === current ? " · Current" : "");
      const mark = button.querySelector(".practice-mark");
      mark.classList.toggle("done", row.done);
      mark.textContent = row.status || "To do";
      button.onclick = () => {
        if (row.item !== current && select(row.item) === false) return;
        library.close();
      };
      rows.append(button);
    }
    list.replaceChildren(rows);
    const empty = $("practice-empty");
    empty.hidden = !!list.childElementCount;
    empty.textContent = query || type ? "No matches. Try a different search or filter." :
      filter === "done" ? "Exercises you complete will appear here." : "All done! Pick an exercise to practise again.";
  }

  function open(mode) {
    if (locked) return;
    filter = mode;
    search.value = "";
    if (!inlineTypes) group.value = "";
    else if (!group.hidden) group.querySelector("input").checked = true;
    renderList();
    onBrowse();
    library.showModal();
    // A mobile keyboard would cover the list before anyone starts searching.
    if (window.matchMedia?.("(pointer: fine)").matches) search.focus();
    library.scrollTop = list.scrollTop = 0;
  }
  $("browse").onclick = () => open("all");
  progress.onclick = () => open("done");
  $("practice-close").onclick = () => library.close();
  library.onclose = onClose;
  library.onclick = event => {
    if (event.target === library) library.close();
  };
  search.oninput = group.onchange = () => { renderList(); list.scrollTop = 0; };
  for (const button of filters) button.onclick = () => {
    filter = button.dataset.filter;
    renderList();
    list.scrollTop = 0;
  };

  function shuffle() {
    if (!locked && !$("shuffle").disabled) select(random());
  }
  $("shuffle").onclick = shuffle;

  function update(item = current) {
    current = item;
    if (!compact) {
      const { title, info, status, done, currentInfo = info } = describe(item);
      if ($("practice-title").textContent !== title) $("practice-title").textContent = title;
      if ($("practice-info").textContent !== currentInfo) $("practice-info").textContent = currentInfo;
      if ($("practice-status").textContent !== (status || "")) $("practice-status").textContent = status || "";
      $("practice-status").classList.toggle("done", done);
    }
    lock(locked);
    const completed = items.filter(item => describe(item).done).length;
    progress.lastElementChild.textContent = completed + " of " + items.length + " completed";
    progress.style.setProperty("--completed", (completed / items.length * 100) + "%");
    if (library.open) renderList();
  }

  function lock(value) {
    locked = value;
    $("browse").disabled = progress.disabled = value;
    $("shuffle").disabled = value || items.length < 2 || !!(allowRandom && !allowRandom(current));
  }
  if (!compact) lock(false);
  return { random, shuffle, update, lock };
}
