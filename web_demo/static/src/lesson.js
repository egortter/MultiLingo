const form = document.querySelector("#exercise");
const feedback = form.querySelector(".feedback");
const button = form.querySelector("button");
let lesson;

// Можно посмотреть последний обмен данными прямо под заданием.
function trace(method, body, result) {
  const payload = body ? "\n" + JSON.stringify(body, null, 2) : "";
  document.querySelector("#request").textContent = method + payload;
  document.querySelector("#response").textContent = JSON.stringify(result, null, 2);
}

function showChoice(choice) {
  const label = document.createElement("label");
  const radio = document.createElement("input");
  radio.type = "radio";
  radio.name = "answer";
  radio.value = choice.id;
  radio.required = true;
  const text = document.createElement("span");
  text.textContent = choice.text;
  label.append(radio, text);
  form.querySelector(".choices").append(label);
}

async function loadLesson() {
  try {
    lesson = await api("/api/lesson");
    document.querySelector(".eyebrow").textContent = lesson.topic;
    document.querySelector("h1").textContent = lesson.title;
    form.querySelector("legend").textContent = lesson.question;
    lesson.choices.forEach(showChoice);
    trace("GET /api/lesson", null, lesson);
    button.disabled = false;
  } catch (error) {
    form.querySelector("legend").textContent = "Не удалось открыть задание.";
    feedback.textContent = error.message;
  }
}

form.addEventListener("change", () => { feedback.textContent = ""; });

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (button.disabled || button.hidden) return;
  const body = {
    exercise_id: lesson.exercise_id,
    answer: new FormData(form).get("answer"),
  };
  button.disabled = true;
  button.textContent = "Проверяем…";
  const choices = form.querySelectorAll("input");
  for (const input of choices) input.disabled = true;
  try {
    const result = await api("/api/attempts", { method: "POST", body });
    trace("POST /api/attempts", body, result);
    feedback.textContent = result.feedback;
    feedback.classList.toggle("correct", result.correct);
    document.querySelector("#progress").textContent = progressText(result.progress);
    if (result.correct) {
      form.classList.add("answered");
      button.hidden = true;
      const next = form.querySelector("a");
      next.hidden = false;
      next.focus();
    }
  } catch (error) {
    feedback.textContent = error.message;
    trace("POST /api/attempts", body, { error: error.message });
  } finally {
    button.textContent = "Проверить";
    if (!button.hidden) {
      button.disabled = false;
      for (const input of choices) input.disabled = false;
    }
  }
});

loadLesson();
