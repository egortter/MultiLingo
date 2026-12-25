"use strict";

// В файле одно упражнение на строку. Запятые в описании заключены в кавычки.
function readCatalog(csv) {
  function fields(line) {
    return Array.from(line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g),
      match => match[1] === undefined ? match[2] : match[1].replaceAll('""', '"'));
  }
  const [header, ...lines] = csv.trim().split(/\r?\n/);
  const keys = fields(header);
  return lines.map(line => {
    const values = fields(line);
    if (values.length !== keys.length) throw Error("Неверная запись каталога");
    return Object.fromEntries(keys.map((key, index) => [key, values[index]]));
  });
}

function rotation(items) {
  const seen = new Set();
  let previous;
  return function draw(level, preferredId) {
    const pool = items.filter(item => item.estimated_level === level);
    if (!pool.length) return null;
    const preferred = pool.find(item => item.id === preferredId);
    if (!preferred && pool.every(item => seen.has(item.id))) {
      for (const item of pool) seen.delete(item.id);
    }
    const free = pool.filter(item => !seen.has(item.id));
    const other = free.filter(item => item.id !== previous?.id);
    const fresh = other.filter(item => item.context !== previous?.context &&
      item.skill_id !== previous?.skill_id);
    const candidates = fresh.length ? fresh : other.length ? other : free;
    previous = preferred || candidates[Math.floor(Math.random() * candidates.length)];
    seen.add(previous.id);
    const number = pool.filter(item => seen.has(item.id)).length;
    return { item: previous, number, total: pool.length };
  };
}

function startPractice(tasks, catalog, params) {
  const el = id => document.getElementById(id);
  const level = el("level");
  const refs = new Map(catalog.map(row => [row.id, row]));
  const drawTask = rotation(tasks);
  const drawRef = rotation(catalog);
  const form = el("exercise");
  const guide = el("guide");
  let task, page, inBook = false;

  function example({ en, ru }) {
    const box = document.createElement("div");
    const line = document.createElement("p");
    line.lang = "en";
    en.split("*").forEach((word, i) => {
      if (i % 2 === 0) line.append(word);
      else {
        const mark = document.createElement("mark");
        mark.textContent = word;
        line.append(mark);
      }
    });
    const translation = document.createElement("small");
    translation.textContent = ru;
    box.append(line, translation);
    return box;
  }

  function option(value, index) {
    const label = document.createElement("label");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "answer";
    radio.value = String(index);
    radio.required = true;
    const span = document.createElement("span");
    span.textContent = value;
    label.append(radio, span);
    return label;
  }

  function renderHeader() {
    const current = inBook ? page : task;
    const ref = inBook ? page.item : refs.get(task.item.reference);
    const name = inBook ? "Номер" : "Задание";
    el("position").textContent = level.value + " · " + name + " " + current.number + " из " + current.total;
    el("topic").textContent = inBook ? "Spotlight 9" : task.item.title;
    el("source").textContent = inBook ? "Уровень указан ориентировочно" :
      "По теме Spotlight 9 · с. " + ref.book_page + ", № " + ref.exercise;
    el("switch").textContent = inBook ? "Назад к заданию" : "В учебнике";
    form.hidden = inBook;
    el("book").hidden = !inBook;
  }

  function showTask(id) {
    task = drawTask(level.value, id);
    const { item } = task;
    inBook = false;
    renderHeader();
    el("question").textContent = item.question;
    el("sentence").textContent = item.passage;
    el("sentence").lang = /[а-яё]/i.test(item.passage) ? "ru" : "en";
    el("examples").replaceChildren(...item.examples.map(example));
    el("rule").textContent = item.hint;
    guide.open = false;
    el("choices").replaceChildren(...item.choices.map(option));
    el("result").textContent = "";
    el("options").disabled = false;
    form.classList.remove("answered");
    el("check").disabled = true;
    el("check").hidden = false;
    el("continue").hidden = true;
    el("skip").hidden = false;
    el("continue").textContent = task.number === task.total ? "Новый круг" : "Дальше";
  }

  function showReference(id) {
    page = drawRef(level.value, id);
    const { item } = page;
    inBook = true;
    renderHeader();
    el("description").textContent = item.label;
    el("paper").textContent = "Модуль " + item.module + " · " + item.section +
      " · с. " + item.book_page + ", № " + item.exercise + " (PDF " + item.pdf_page + ")";
    el("theory").textContent = "Теория · " + item.theory + " (PDF " + item.theory_pdf + ")";
    el("another").textContent = page.number === page.total ? "Новый круг" : "Другой номер";
  }

  form.addEventListener("change", () => {
    el("result").textContent = "";
    el("check").disabled = false;
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (inBook || el("check").disabled || el("options").disabled) return;
    const { item } = task;
    const answer = form.querySelector("input:checked");
    if (!answer) return;
    const index = Number(answer.value);
    if (index !== item.answer) {
      el("result").textContent = item.feedback[index];
      el("check").disabled = true;
      return;
    }
    el("options").disabled = true;
    form.classList.add("answered");
    el("result").textContent = "Верно! " + item.why;
    el("skip").hidden = true;
    el("check").hidden = true;
    el("continue").hidden = false;
    el("continue").focus({ preventScroll: true });
  });

  function advance() {
    if (inBook) showReference();
    else showTask();
    el("topic").focus();
  }
  el("skip").onclick = el("continue").onclick = el("another").onclick = advance;
  el("switch").onclick = () => {
    if (inBook) {
      inBook = false;
      renderHeader();
    } else {
      showReference(task.item.reference);
    }
    el("topic").focus();
  };
  level.onchange = () => {
    const keepBook = inBook;
    showTask();
    if (keepBook) showReference(task.item.reference);
  };

  const first = tasks.find(item => item.id === params.get("task"));
  if (first) level.value = first.estimated_level;
  showTask(first?.id);
  guide.open = params.get("guide") === "open";
  el("practice").hidden = false;
  el("loading").hidden = true;
  level.disabled = false;
}

async function loadPractice() {
  const [problems, index] = await Promise.all([
    fetch("grammar/practice.json"), fetch("grammar/spotlight9.csv")
  ]);
  if (!problems.ok || !index.ok) throw Error("Нет данных");
  startPractice(await problems.json(), readCatalog(await index.text()), new URLSearchParams(location.search));
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { readCatalog, rotation, startPractice };
} else {
  loadPractice().catch(() => {
    document.getElementById("loading").textContent = "Не удалось загрузить задания. Обнови страницу.";
  });
}
