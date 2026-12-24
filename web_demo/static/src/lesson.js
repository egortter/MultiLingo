const form = document.querySelector("#exercise");
const fields = form.querySelector("fieldset");
const answers = form.querySelector("#answers");
const feedback = form.querySelector(".feedback");
const button = form.querySelector("button");
const nextLink = form.querySelector("#next");
const skipLink = form.querySelector("#skip");
const params = new URLSearchParams(location.search);
const personal = params.get("personal");
const personalMode = personal !== null;
const coursePath = personalMode ? "/api/my-lessons/" + personal : "/api/course";
const attemptsPath = personalMode ? coursePath + "/attempts" : "/api/attempts";
const lessonLink = task => (personalMode ? "lesson.html?personal=" + personal + "&id=" : "lesson.html?id=")
  + encodeURIComponent(task.exercise_id);
let tasks, lesson;

function showPersonalSteps() {
  const steps = document.querySelector("#personal-steps");
  steps.hidden = false;
  steps.replaceChildren();
  tasks.forEach((task, i) => {
    const link = document.createElement("a");
    link.href = lessonLink(task);
    if (task === lesson) link.setAttribute("aria-current", "step");
    const label = (i + 1) + ". " + task.title + (task.solved ? " · Complete" : "");
    link.setAttribute("aria-label", label);
    link.title = label;
    link.className = task.solved ? "step-done" : "";
    link.textContent = task.solved ? "✓" : i + 1;
    steps.append(link);
  });
}

const studyTimer = createStudyTimer();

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

function wordCount(text) {
  return (text.match(/[a-zA-Z]+(?:['’-][a-zA-Z]+)*/g) || []).length;
}

function isTranslation() {
  return lesson.kind === "text" && lesson.translation === true;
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
  if (!writing && !isTranslation()) return;
  const hint = form.querySelector("#counter");
  hint.hidden = false;
  input.setAttribute("aria-describedby", hint.id);
  if (isTranslation()) {
    hint.textContent = "You can use your own words. Keep the same meaning.";
    return;
  }
  input.rows = 6;
  function countWords() {
    hint.textContent = `${wordCount(input.value)} words · Target ${lesson.min_words}–${lesson.max_words}`;
  }
  input.addEventListener("input", countWords);
  countWords();
}

function showProgress() {
  const done = tasks.filter(task => task.solved).length;
  form.querySelector("#progress").textContent = done === tasks.length
    ? (personalMode ? "Lesson complete!" : "Course complete!") : `Completed ${done} of ${tasks.length}`;
}

async function loadLesson() {
  const legend = form.querySelector("legend");
  try {
    if (personalMode) {
      const back = document.querySelector(".back");
      back.href = "index.html#personal";
      back.querySelector("span").textContent = "My course";
      document.querySelector(".trace").hidden = true;
      if (!/^[1-9]\d*$/.test(personal)) throw new Error("Choose a lesson from your course.");
    }
    const payload = await api(coursePath);
    tasks = personalMode ? payload.exercises : payload;
    const id = params.get("id");
    lesson = id === null ? tasks.find(task => !task.solved) || tasks[0]
      : tasks.find(task => String(task.exercise_id) === id);
    if (!lesson) throw new Error("Choose an activity from the course.");
    const index = tasks.indexOf(lesson);
    document.querySelector(".eyebrow").textContent =
      `${lesson.section_label || lesson.section} · Task ${index + 1} of ${tasks.length}`;
    if (personalMode) {
      const eyebrow = document.querySelector(".eyebrow");
      eyebrow.textContent = payload.topic + " · " + payload.level + " · " + eyebrow.textContent;
      document.querySelector(".lesson-band img").src = "assets/lesson-flight.svg";
      showPersonalSteps();
    }
    document.querySelector("h1").textContent = lesson.title;
    document.title = lesson.title + " · Multilingo";
    legend.textContent = lesson.question;
    if (lesson.passage) {
      const passage = form.querySelector("#passage");
      if (isTranslation()) passage.lang = "ru";
      passage.textContent = lesson.passage;
      passage.hidden = false;
    }
    if (lesson.kind === "pairs") showPairs();
    else if (lesson.choices) showChoices();
    else showText();
    skipLink.href = tasks[index + 1]
      ? lessonLink(tasks[index + 1]) : (personalMode ? "index.html#personal" : "index.html#outline-title");
    if (personalMode && !tasks[index + 1]) skipLink.textContent = "My course";
    skipLink.hidden = false;
    showProgress();
    if (!personalMode) trace("GET /api/course · current task", null, lesson);
    studyTimer.start();
    fields.disabled = false;
    button.disabled = false;
    // Подготовка следующего урока не задерживает ответы на задания текущего.
    if (personalMode && tasks.some(task => !task.solved)) {
      api(coursePath + "/start", { method: "POST" }).catch(() => {
        // При следующем открытии урока сервер повторно проверит состояние очереди.
      });
    }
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
  if (personalMode) showPersonalSteps();
  nextLink.href = next ? lessonLink(next) : (personalMode ? "index.html#personal" : "index.html");
  nextLink.querySelector("span").textContent = next ? "Next" : (personalMode ? "My course" : "Back to course");
  nextLink.hidden = false;
  form.querySelector("#speaking").hidden = !!next;
  showProgress();
  nextLink.focus({ preventScroll: true });
}

async function explainGrammar(ticket) {
  const pending = document.createElement("small");
  pending.className = "grammar-pending";
  pending.textContent = "Preparing an explanation…";
  feedback.append(pending);
  let explanation;
  try {
    ({ explanation } = await api("/api/grammar/feedback", { method: "POST", body: { ticket } }));
  } catch {
    // При сбое оставляем обычную подсказку к заданию.
  }
  // Редактирование и новая попытка удаляют индикатор именно этого запроса.
  if (pending.parentNode !== feedback) return;
  pending.remove();
  if (!explanation || ![explanation.mistake, explanation.correction, explanation.reason]
    .every(value => typeof value === "string" && value.trim())) return;
  const mistake = document.createElement("strong");
  mistake.textContent = explanation.mistake;
  const correction = document.createElement("strong");
  correction.className = "grammar-correction";
  correction.textContent = explanation.correction;
  const reason = document.createElement("span");
  reason.className = "grammar-reason";
  reason.textContent = explanation.reason;
  feedback.replaceChildren(mistake, " → ", correction, "\n", reason);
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
  if (lesson.kind === "writing") {
    if (form.querySelector("#check-writing")) {
      feedback.textContent = "Copy your text and reload the page to use the new writing check.";
      return;
    }
    const count = wordCount(body.answer);
    if (count < lesson.min_words || count > lesson.max_words) {
      feedback.textContent = `Write ${lesson.min_words}–${lesson.max_words} words in English.`;
      return;
    }
  }
  if (lesson.kind === "writing" || isTranslation()) body.ai_check = true;
  const seconds = studyTimer.pause();
  if (seconds) body.duration_seconds = seconds;
  const caption = button.textContent;
  button.disabled = true;
  fields.disabled = true;
  skipLink.hidden = true;
  feedback.textContent = "";
  button.textContent = "Checking…";
  try {
    const { explanation_ticket: ticket, ...result } = await api(attemptsPath, { method: "POST", body });
    studyTimer.reset();
    if (!personalMode) trace("POST /api/attempts", body, result);
    feedback.textContent = result.feedback;
    feedback.classList.toggle("correct", result.correct);
    if (result.correct) finishExercise();
    else if (typeof ticket === "string" && ticket.length === 32) void explainGrammar(ticket);
  } catch (error) {
    feedback.textContent = error.message;
    if (!personalMode) trace("POST /api/attempts", body, { error: error.message });
  } finally {
    button.textContent = caption;
    if (!button.hidden) {
      studyTimer.start();
      button.disabled = false;
      fields.disabled = false;
      skipLink.hidden = false;
    }
  }
});

loadLesson();
