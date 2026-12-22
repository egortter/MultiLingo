const form = document.querySelector("#exercise");
const fields = form.querySelector("fieldset");
const answers = form.querySelector("#answers");
const feedback = form.querySelector(".feedback");
const button = form.querySelector("button");
const nextLink = form.querySelector("#next");
const skipLink = form.querySelector("#skip");
let tasks, lesson;

// От загрузки задания до ответа. Не считаем скрытую вкладку, ожидание API
// и паузы дольше двух минут без взаимодействия со страницей.
let working = false, started = null, elapsed = 0;
function trackTime() {
  const now = performance.now();
  if (started !== null) elapsed += Math.min(120000, now - started);
  started = working && !document.hidden ? now : null;
}
for (const event of ["visibilitychange", "keydown", "pointerdown", "scroll"]) {
  document.addEventListener(event, trackTime, { passive: true });
}

// В учебном примере можно посмотреть последний обмен данными под заданием.
function trace(method, body, result) {
  const payload = body ? "\n" + JSON.stringify(body, null, 2) : "";
  document.querySelector("#request").textContent = method + payload;
  document.querySelector("#response").textContent = JSON.stringify(result, null, 2);
}

function showChoices() {
  answers.className = "choices";
  answers.lang = "en";
  for (const choice of lesson.choices) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = lesson.kind === "multiple" ? "checkbox" : "radio";
    input.name = "answer";
    input.value = choice.id;
    input.required = input.type === "radio";
    const text = document.createElement("span");
    text.textContent = choice.text;
    label.append(input, text);
    answers.append(label);
  }
}

function showPairs() {
  answers.className = "translations";
  for (const word of lesson.words) {
    const label = document.createElement("label");
    const term = document.createElement("span");
    term.lang = "en";
    term.textContent = word;
    const select = document.createElement("select");
    select.required = true;
    select.name = "answer";
    select.add(new Option("Choose a translation", ""));
    for (const choice of lesson.choices) select.add(new Option(choice.text, choice.id));
    label.append(term, select);
    answers.append(label);
  }
}

function showText() {
  const writing = lesson.kind === "writing";
  const input = document.createElement(writing ? "textarea" : "input");
  if (!writing) input.type = "text";
  input.lang = "en";
  input.name = "answer";
  input.required = true;
  input.maxLength = 1000;
  input.spellcheck = false;
  input.placeholder = "Write your answer in English";
  input.setAttribute("aria-label", input.placeholder);
  answers.append(input);
  if (!writing) return;
  input.rows = 6;
  button.textContent = "Check word count";
  const counter = form.querySelector("#counter");
  counter.hidden = false;
  input.setAttribute("aria-describedby", "counter");
  function countWords() {
    const count = (input.value.match(/[a-zA-Z]+(?:['’-][a-zA-Z]+)*/g) || []).length;
    counter.textContent = `${count} words. Only the word count is checked (${lesson.min_words}–${lesson.max_words} words).`;
  }
  input.addEventListener("input", countWords);
  countWords();
}

function showProgress() {
  const done = tasks.filter(task => task.solved).length;
  form.querySelector("#progress").textContent = done === tasks.length
    ? "Course complete!" : `Completed ${done} of ${tasks.length}`;
}

async function loadLesson() {
  const legend = form.querySelector("legend");
  try {
    tasks = await api("/api/course");
    const id = new URLSearchParams(location.search).get("id");
    lesson = id === null ? tasks.find(task => !task.solved) || tasks[0]
      : tasks.find(task => String(task.exercise_id) === id);
    if (!lesson) throw new Error("Choose an activity from the course.");
    const index = tasks.indexOf(lesson);
    document.querySelector(".eyebrow").textContent =
      `${lesson.section_label || lesson.section} · Task ${index + 1} of ${tasks.length}`;
    document.querySelector("h1").textContent = lesson.title;
    document.title = lesson.title + " · Multilingo";
    legend.textContent = lesson.question;
    if (lesson.passage) {
      const passage = form.querySelector("#passage");
      passage.textContent = lesson.passage;
      passage.hidden = false;
    }
    if (lesson.kind === "pairs") showPairs();
    else if (lesson.choices) showChoices();
    else showText();
    skipLink.href = tasks[index + 1]
      ? "lesson.html?id=" + tasks[index + 1].exercise_id : "index.html#outline-title";
    skipLink.hidden = false;
    showProgress();
    trace("GET /api/course · current task", null, lesson);
    working = true;
    trackTime();
    fields.disabled = false;
    button.disabled = false;
  } catch (error) {
    legend.textContent = "Couldn’t open the task.";
    feedback.textContent = error.message;
    button.hidden = true;
  }
}

function finishExercise() {
  const repeating = tasks.every(task => task.solved);
  lesson.solved = true;
  const after = tasks.slice(tasks.indexOf(lesson) + 1);
  const next = repeating ? after[0] : after.find(task => !task.solved) || tasks.find(task => !task.solved);
  form.classList.add("answered");
  button.hidden = true;
  skipLink.hidden = true;
  nextLink.href = next ? "lesson.html?id=" + next.exercise_id : "index.html";
  nextLink.querySelector("span").textContent = next ? "Next" : "Back to course";
  nextLink.hidden = false;
  form.querySelector("#speaking").hidden = !!next;
  showProgress();
  nextLink.focus({ preventScroll: true });
}

form.addEventListener("input", () => { feedback.textContent = ""; });

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (button.disabled || button.hidden) return;
  const values = new FormData(form).getAll("answer");
  if (!values.length || values.some(value => !value.trim())) {
    feedback.textContent = lesson.kind === "multiple" ? "Select all true statements." : "Enter an answer.";
    return;
  }
  if (lesson.kind === "pairs" && new Set(values).size !== values.length) {
    feedback.textContent = "Use each translation only once.";
    return;
  }
  const many = lesson.kind === "pairs" || lesson.kind === "multiple";
  const body = { exercise_id: lesson.exercise_id, answer: many ? values : values[0] };
  working = false;
  trackTime();
  if (elapsed > 0) body.duration_seconds = Math.min(3600, Math.ceil(elapsed / 1000));
  const caption = button.textContent;
  button.disabled = true;
  fields.disabled = true;
  skipLink.hidden = true;
  button.textContent = "Checking…";
  try {
    const result = await api("/api/attempts", { method: "POST", body });
    elapsed = 0;
    trace("POST /api/attempts", body, result);
    feedback.textContent = result.feedback;
    feedback.classList.toggle("correct", result.correct);
    if (result.correct) finishExercise();
  } catch (error) {
    feedback.textContent = error.message;
    trace("POST /api/attempts", body, { error: error.message });
  } finally {
    button.textContent = caption;
    if (!button.hidden) {
      working = true;
      trackTime();
      button.disabled = false;
      fields.disabled = false;
      skipLink.hidden = false;
    }
  }
});

loadLesson();
