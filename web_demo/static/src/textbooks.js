// The course page previews the learner’s next topic. Only the lesson assigns questions.
(() => {
  const root = document.getElementById("textbooks");
  if (!root) return;
  const path = "/api/textbooks";
  const find = selector => root.querySelector(selector);
  const book = `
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
      </svg>`;
  const form = find("#tb-exercise");

  function progress({ completed, total }) {
    find(".tb-progress").hidden = !total;
    find("progress").max = total || 1;
    find("progress").value = completed;
    find("#tb-count").textContent = completed + " of " + total + " complete";
  }

  if (!form) {
    // Older links opened an inline form.
    function legacyLink() {
      if (location.hash === "#textbooks") location.replace("textbook.html");
    }
    window.addEventListener("hashchange", legacyLink);
    if (location.hash === "#textbooks") return legacyLink();

    root.lang = "en";
    root.setAttribute("aria-labelledby", "tb-title");
    root.innerHTML = `
      <div class="tb-cover">
        <div class="tb-heading">
          <span id="tb-badge"></span>
          <h2 id="tb-title">Textbook practice</h2>
          ${book}
        </div>
        <p id="tb-topic" aria-live="polite"></p>
        <div class="tb-progress" hidden>
          <progress aria-label="Exercises attempted at this level"></progress>
          <span id="tb-count"></span>
        </div>
        <a id="tb-start" class="primary" href="textbook.html">
          <span>Start lesson</span><img class="icon" src="assets/icons/arrow-right.svg" alt="">
        </a>
        <div class="tb-error" role="alert" hidden>
          <span></span>
          <button type="button" class="tb-link">Try again</button>
        </div>
      </div>`;
    const error = find(".tb-error");
    const start = find("#tb-start");
    async function preview() {
      const retry = error.querySelector("button");
      retry.disabled = true;
      try {
        const data = await api(path);
        error.hidden = true;
        find("#tb-badge").textContent = data.level;
        find("#tb-topic").textContent = data.task?.topic || "Level complete!";
        progress(data);
        start.querySelector("span").textContent = !data.task
          ? data.mistakes ? "Review lesson" : "Choose level"
          : data.completed || data.assigned ? "Continue lesson" : "Start lesson";
        start.hidden = false;
      } catch (e) {
        if (e.status === 401) return;
        error.querySelector("span").textContent = e.message || "Couldn’t load your lesson.";
        error.hidden = false;
        start.hidden = true;
        retry.onclick = preview;
      } finally {
        retry.disabled = false;
        root.hidden = false;
      }
    }
    preview();
    return;
  }

  find("#tb-illustration").innerHTML = book;
  const level = find("#tb-level");
  const review = find("#tb-review");
  const finish = find("#tb-finish");
  const choices = find(".tb-options");
  const check = find("#tb-check");
  const next = find("#tb-next");
  const feedback = find(".tb-feedback");
  const errorBox = find(".tb-error");
  // Use the same visibility and inactivity rules as personal lessons.
  const timer = typeof createStudyTimer === "function" ? createStudyTimer() : null;
  const levels = ["A1", "A2", "B1", "B2", "C1", "C2"];
  let state, reviewing = false, inFlight = 0;

  function showLesson() {
    const { task, completed, total, mistakes, profile_level } = state;
    level.replaceChildren(...levels.map(value =>
      new Option(value === profile_level ? value + " · My level" : value, value)));
    level.value = state.level;
    level.hidden = false;
    const topic = task ? task.topic : total ? "Level complete!" : "No exercises yet";
    find("#tb-topic").textContent = reviewing ? "Review · " + topic : topic;
    progress(state);
    form.hidden = !task;
    finish.hidden = !!task;
    if (task) return;
    review.hidden = !mistakes || completed < total;
    review.textContent = "Review mistakes (" + mistakes + ")";
    finish.querySelector("p").textContent = !total ? "Choose another level to practise." :
      mistakes ? "You’ve answered every question. Revisit the ones you missed." :
      "You’ve mastered this set. Choose another level or return to your course.";
    finish.querySelector("a").className = review.hidden ? "primary" : "tb-link";
    (review.hidden ? level : review).focus({ preventScroll: true });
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
    timer?.reset();
    timer?.start();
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
      next.textContent = completed === total ? "Finish lesson" : "Next question";
    }
    next.focus({ preventScroll: true });
    find(".tb-submit").scrollIntoView?.({ block: "nearest" });
  }

  async function load(action, value) {
    const ticket = ++inFlight;
    if (action !== "answer") timer?.pause();
    root.setAttribute("aria-busy", "true");
    errorBox.hidden = true;
    for (const el of [level, review, check, next, find("fieldset")]) el.disabled = true;
    try {
      const payload = action === "preview"
        ? await api(path + (value ? "?level=" + encodeURIComponent(value) : ""))
        : await api(path + "/" + action, { method: "POST", body: value });
      if (ticket !== inFlight) return;
      if (action === "preview" && payload.task) {
        return load("next", { level: payload.level, review: !!payload.review });
      }
      state = payload;
      reviewing = !!state.task && (action === "answer" ? reviewing : !!(state.review ?? value?.review));
      const url = new URL(location.href);
      if (state.level === state.profile_level) url.searchParams.delete("level");
      else url.searchParams.set("level", state.level);
      if (url.href !== location.href) history.replaceState(null, "", url);
      showLesson();
      if (action === "answer") {
        showResult();
      } else {
        if (state.task) showQuestion();
        if (root.getBoundingClientRect().top < 0) root.scrollIntoView?.({ block: "start" });
      }
    } catch (error) {
      if (ticket !== inFlight || error.status === 401) return;
      if (state) level.value = state.level;
      else find("#tb-topic").textContent = "Lesson unavailable";
      errorBox.hidden = false;
      find(".tb-error span").textContent = error.message || "Couldn’t load your lesson.";
      const retry = find(".tb-error button");
      const stale = error.status === 409;
      retry.textContent = stale ? "Refresh lesson" : "Try again";
      // After a timeout, retry the same attempt, choice and captured study time.
      retry.onclick = () => stale ? load("preview", value?.level || state?.level) : load(action, value);
      errorBox.scrollIntoView?.({ block: "nearest" });
    } finally {
      if (ticket === inFlight) {
        root.removeAttribute("aria-busy");
        level.disabled = review.disabled = next.disabled = false;
        find("fieldset").disabled = !!state?.result || !errorBox.hidden;
        check.disabled = !find("input:checked") || !errorBox.hidden;
      }
    }
  }

  level.onchange = () => load("preview", level.value);
  review.onclick = () => load("next", { level: state.level, review: true });
  choices.onchange = () => { check.disabled = false; };
  form.onsubmit = event => {
    event.preventDefault();
    const selected = find("input:checked");
    if (!selected || check.disabled || check.hidden) return;
    load("answer", {
      level: state.level, id: state.task.id, attempt: state.task.attempt,
      choice: Number(selected.value), duration_seconds: timer?.pause() ?? 0
    });
  };
  next.onclick = () => {
    if (reviewing ? state.mistakes === 0 : state.completed === state.total) load("preview", state.level);
    else load("next", { level: state.level, review: reviewing });
  };
  const initialLevel = new URLSearchParams(location.search).get("level");
  load("preview", levels.includes(initialLevel) ? initialLevel : null);
})();
