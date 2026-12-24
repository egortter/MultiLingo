// All progress and the active question belong to the signed-in learner on the server.
(() => {
  const root = document.getElementById("textbooks");
  if (!root) return;
  root.lang = "en";
  root.setAttribute("aria-labelledby", "tb-title");
  root.innerHTML = `
    <div class="tb-cover" hidden>
      <svg class="tb-art" viewBox="0 0 165 118" fill="none" aria-hidden="true">
        <ellipse cx="79" cy="104" rx="64" ry="7" fill="currentColor" opacity=".11"/>
        <g stroke="currentColor" stroke-width="3.3" stroke-linejoin="round" stroke-linecap="round">
          <path fill="var(--yellow)" d="m8 37 60 7 11 8 11-8 60-7-8 59q-29-3-54 8H70q-25-11-54-8z"/>
          <path fill="white" d="M17 25q35-2 62 17 27-19 62-17l-7 61q-30-2-55 12-25-14-55-12z"/>
          <path d="M79 42v55M33 43q18 1 32 9m-30 4q16 1 30 9m-28 4 15 3m40-20q15-8 30-9M92 65q13-7 29-9M92 78l15-5"/>
          <path fill="#ff9277" d="M102 32v31l9-10 8 6V27z"/>
          <path fill="var(--yellow)" d="m37 5 4 8 8 4-8 3-4 9-4-9-8-3 8-4zM149 4l3 7 7 3-7 3-3 7-3-7-7-3 7-3z"/>
          <path d="M79 26V15m-11 13-7-7m29 7 7-7"/>
        </g>
      </svg>
      <div class="tb-copy">
        <div class="tb-title-row">
          <h2 id="tb-title" tabindex="-1">Textbook practice</h2>
          <select id="tb-level" aria-label="Practice level"></select>
        </div>
        <p id="tb-topic" aria-live="polite"></p>
        <div class="tb-progress">
          <progress aria-label="Exercises attempted at this level"></progress>
          <span id="tb-count"></span>
        </div>
      </div>
      <div class="tb-actions">
        <button type="button" class="primary" id="tb-start"></button>
        <button type="button" class="tb-link" id="tb-review" hidden></button>
        <button type="button" class="tb-link" id="tb-back" hidden>Back to my course</button>
      </div>
    </div>
    <form id="tb-exercise" hidden>
      <fieldset>
        <legend tabindex="-1"></legend>
        <div class="tb-options"></div>
      </fieldset>
      <details lang="ru">
        <summary>Разобрать на примере</summary>
        <div class="tb-guide">
          <p id="tb-rule"></p>
          <p id="tb-example"></p>
        </div>
      </details>
      <div class="tb-feedback" role="status" hidden>
        <strong></strong>
        <p lang="ru"></p>
      </div>
      <div class="tb-submit">
        <button type="submit" class="primary" id="tb-check" disabled>Check answer</button>
        <button type="button" class="primary" id="tb-next" hidden>Next question</button>
        <small id="tb-source"></small>
      </div>
    </form>
    <div class="tb-error" role="alert" hidden>
      <span></span>
      <button type="button" class="tb-link">Try again</button>
    </div>`;

  const find = selector => root.querySelector(selector);
  const cover = find(".tb-cover");
  const level = find("#tb-level");
  const start = find("#tb-start");
  const review = find("#tb-review");
  const back = find("#tb-back");
  const form = find("form");
  const choices = find(".tb-options");
  const check = find("#tb-check");
  const next = find("#tb-next");
  const feedback = find(".tb-feedback");
  const errorBox = find(".tb-error");
  const path = "/api/textbooks";
  let state, reviewing = false, inFlight = 0;

  const isOpen = () => location.hash === "#textbooks";
  const position = () => root.scrollIntoView?.({ block: "start" });

  function showCover(active) {
    const { task, completed, total, mistakes, profile_level } = state;
    cover.hidden = false;
    root.classList.toggle("tb-open", active);
    level.replaceChildren(...["A1", "A2", "B1", "B2", "C1", "C2"].map(value =>
      new Option(value === profile_level ? value + " · My level" : value, value)));
    level.value = state.level;
    const title = task ? task.topic : total ? "Level complete!" : "No exercises yet. Try another level.";
    find("#tb-topic").textContent = reviewing ? "Review · " + title : title;
    find(".tb-progress").hidden = !total;
    find("progress").max = total || 1;
    find("progress").value = completed;
    find("#tb-count").textContent = completed + " of " + total + " complete";
    start.hidden = active || !task;
    start.textContent = reviewing ? "Continue review" :
      completed || state.assigned ? "Continue practice" : "Start practice";
    review.hidden = active || reviewing || !mistakes || completed < total;
    review.textContent = "Review mistakes (" + mistakes + ")";
    review.classList.toggle("primary", !task);
    review.classList.toggle("tb-link", !!task);
    back.hidden = !isOpen();
  }

  function showQuestion() {
    const { task } = state;
    find("legend").textContent = task.question;
    find("#tb-rule").textContent = task.rule;
    find("#tb-example").textContent = task.example;
    find("#tb-source").textContent = "Based on " + task.source;
    choices.replaceChildren(...task.choices.map((answer, i) => {
      const label = document.createElement("label");
      const radio = document.createElement("input");
      radio.name = "tb-answer";
      radio.type = "radio";
      radio.value = i;
      const text = document.createElement("span");
      text.textContent = answer;
      label.append(radio, text);
      return label;
    }));
    find("details").open = false;
    feedback.hidden = next.hidden = check.disabled = true;
    check.hidden = form.hidden = false;
    find("legend").focus({ preventScroll: true });
  }

  function showResult() {
    const { result, mistakes, completed, total, task } = state;
    for (const [i, label] of Array.from(choices.children).entries()) {
      label.classList.toggle("tb-right", i === result.answer);
      label.classList.toggle("tb-wrong", i !== result.answer && label.firstChild.checked);
    }
    find("details").open = false;
    feedback.classList.toggle("tb-correct", result.correct);
    find(".tb-feedback strong").textContent = result.correct
      ? "Correct!" : "Correct answer · " + task.choices[result.answer];
    find(".tb-feedback p").textContent = result.why;
    check.hidden = true;
    feedback.hidden = next.hidden = false;
    if (reviewing) {
      next.textContent = !mistakes ? "Finish review" :
        !result.correct && mistakes === 1 ? "Try again" : "Next mistake";
    } else {
      next.textContent = completed === total ? "Finish practice" : "Next question";
    }
    next.focus({ preventScroll: true });
    find(".tb-submit").scrollIntoView?.({ block: "nearest" });
  }

  // A changed hash can supersede an outstanding request, including a slow initial load.
  async function load(action, value) {
    const ticket = ++inFlight;
    root.setAttribute("aria-busy", "true");
    errorBox.hidden = true;
    for (const el of [level, start, review, check, next, find("fieldset")]) el.disabled = true;
    try {
      let payload;
      if (action === "preview") {
        payload = await api(path + (value ? "?level=" + encodeURIComponent(value) : ""));
      } else {
        payload = await api(path + "/" + action, { method: "POST", body: value });
      }
      if (ticket !== inFlight) return;
      if (action === "preview" && isOpen() && payload.task) {
        return load("next", { level: payload.level, review: !!payload.review });
      }
      state = payload;
      reviewing = !!state.task && (action === "answer" ? reviewing : !!(state.review ?? value?.review));
      root.hidden = false;
      const active = isOpen() && !!state.task;
      showCover(active);
      form.hidden = !active;
      if (action === "answer") {
        showResult();
      } else if (active) {
        showQuestion();
        position();
      } else if (isOpen()) {
        position();
        (review.hidden ? level : review).focus({ preventScroll: true });
      }
    } catch (error) {
      if (ticket !== inFlight || error.status === 401) return;
      if (state) level.value = state.level;
      root.hidden = errorBox.hidden = false;
      find(".tb-error span").textContent = error.message || "Couldn’t load practice.";
      const retry = find(".tb-error button");
      const stale = error.status === 409;
      retry.textContent = stale ? "Refresh practice" : "Try again";
      retry.onclick = () => stale ? load("preview", state?.level) : load(action, value);
      if (isOpen()) errorBox.scrollIntoView?.({ block: "nearest" });
    } finally {
      if (ticket === inFlight) {
        root.removeAttribute("aria-busy");
        level.disabled = start.disabled = review.disabled = next.disabled = false;
        find("fieldset").disabled = !!state?.result || !errorBox.hidden;
        check.disabled = !find("input:checked") || !errorBox.hidden;
      }
    }
  }

  function openTask(reviewMode) {
    if (!isOpen()) history.pushState(null, "", "#textbooks");
    load("next", { level: state.level, review: reviewMode });
  }

  function closeTask() {
    history.replaceState(null, "", location.pathname + location.search);
    load("preview", state.level);
    position();
    find("#tb-title").focus({ preventScroll: true });
  }

  start.onclick = () => openTask(reviewing);
  review.onclick = () => openTask(true);
  back.onclick = closeTask;
  level.onchange = () => load("preview", level.value);
  choices.onchange = () => { check.disabled = false; };
  form.onsubmit = event => {
    event.preventDefault();
    const selected = find("input:checked");
    if (!selected || check.disabled || check.hidden) return;
    load("answer", {
      level: state.level, id: state.task.id, attempt: state.task.attempt, choice: Number(selected.value)
    });
  };
  next.onclick = () => {
    if (reviewing ? state.mistakes === 0 : state.completed === state.total) closeTask();
    else openTask(reviewing);
  };
  window.addEventListener("hashchange", () => load("preview", state?.level));
  load("preview");
})();
