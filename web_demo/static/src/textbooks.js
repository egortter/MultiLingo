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
        find("#tb-topic").textContent = data.task
          ? (data.assigned ? "Continue · " : "Up next · ") + data.task.title : "Level complete!";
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
  const source = find("#tb-source");
  const reading = find("#tb-reading");
  const levelToggle = find("#tb-level-toggle");
  const setExpanded = value => levelToggle.setAttribute("aria-expanded", String(value));
  levelToggle.onclick = () => setExpanded(levelToggle.getAttribute("aria-expanded") !== "true");
  find(".tb-level-row").onkeydown = event => {
    if (event.key === "Escape" && levelToggle.getAttribute("aria-expanded") === "true") {
      setExpanded(false);
      levelToggle.focus();
    }
  };
  const review = find("#tb-review");
  const finish = find("#tb-finish");
  const choices = find(".tb-options");
  const check = find("#tb-check");
  const next = find("#tb-next");
  const feedback = find(".tb-feedback");
  const errorBox = find(".tb-error");
  const timer = typeof createStudyTimer === "function" ? createStudyTimer() : null;
  const levels = ["A1", "A2", "B1", "B2", "C1", "C2"];
  let state, picker, busy = false;
  const levelButtons = levels.map(value => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = value;
    button.onclick = () => {
      setExpanded(false);
      if (value !== state.level) load("preview", { level: value });
    };
    find("#tb-level").append(button);
    return button;
  });

  // The scanned edition stays on the learner’s device for this tab only.
  let spotlightURL;
  function showReading(link) {
    reading.replaceChildren();
    reading.hidden = !link;
    if (!link) return;
    if (link.kind === "local") {
      const note = document.createElement("small");
      reading.append("Related topic · Spotlight 9 (2010), p. " + link.printed + " · ");
      if (!spotlightURL) {
        const label = document.createElement("label");
        const file = document.createElement("input");
        file.type = "file";
        file.accept = "application/pdf,.pdf";
        label.append("Choose your PDF", file);
        note.textContent = "The file stays on this device. The exercise above is by MultiLingo.";
        file.onchange = async () => {
          const selected = file.files[0];
          if (!selected) return;
          file.disabled = true;
          try {
            if (selected.size !== 34791517) throw new Error();
            const sum = await crypto.subtle.digest("SHA-256", await selected.arrayBuffer());
            const hex = Array.from(new Uint8Array(sum), n => n.toString(16).padStart(2, "0")).join("");
            if (hex !== "2ae30923261e36791667242de2c603bcb82ff4c9ec788f15ac19838ad92d9529") throw new Error();
            spotlightURL = URL.createObjectURL(selected);
            showReading(state.task?.link);
          } catch {
            note.textContent = "This copy may use different page numbers. Find printed page " + link.printed + " in your PDF.";
            file.disabled = false;
            file.value = "";
          }
        };
        reading.append(label, note);
        return;
      }
    } else if (link.kind !== "page" || !link.url.startsWith("https://")) {
      reading.hidden = true;
      return;
    }
    const a = document.createElement("a");
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    if (link.kind === "local") {
      a.href = spotlightURL + "#page=" + link.page;
      a.textContent = "Open PDF ";
    } else {
      reading.append(link.format ? "Exam format · " : "Related topic · ");
      a.href = link.url;
      a.textContent = link.label + " (PDF) ";
    }
    reading.append(a);
  }

  function showSource(task) {
    source.hidden = !task;
    if (!task) return;
    source.href = task.workbook.url;
    source.textContent = "MultiLingo PDF · " + task.workbook.number;
    source.title = "Open this exercise on page " + task.workbook.page + " of the " + state.level + " workbook";
    showReading(task.link);
  }

  function showPicker() {
    const { exercises, task, level } = state;
    const host = find("#practice-picker");
    const completion = find("#tb-completion");
    completion.replaceChildren();
    host.hidden = !exercises.length;
    if (host.hidden) return;
    const items = exercises.map((item, index) => ({ ...item, number: index + 1 }));
    const current = items.find(item => item.id === task?.id) || null;
    picker = createPracticePicker({
      items, compact: true, hasHistory: true, libraryTitle: "Textbook practice · " + level,
      describe(item) {
        const group = item.activity === "grammar" ? "Grammar" : "Vocabulary";
        return {
          title: item.title, keywords: item.topic + " " + item.source,
          group, info: "Exercise " + item.number + " · " + group,
          done: item.done, status: item.done ? "Completed" : "To do"
        };
      },
      allowRandom: item => items.some(other => other !== item && !other.done),
      select(item) { load("preview", { level, exercise: item.id }); },
      onBrowse() { timer?.pause(); },
      onClose() {
        if (!busy && !form.hidden && !state.result && errorBox.hidden) timer?.start();
      }
    });
    picker.update(current);
    completion.append(host.querySelector("#lesson-completion"));
    find("#shuffle").setAttribute("aria-label", "Random exercise");
    find("#shuffle").title = "Random exercise";
  }

  function showLesson(action) {
    const { task, completed, total, mistakes, profile_level, level, result } = state;
    const past = result && action === "preview";
    find(".tb-level-row").hidden = false;
    levelToggle.textContent = level;
    levelToggle.setAttribute("aria-label", "Practice level " + level);
    levelButtons.forEach((button, i) => {
      button.setAttribute("aria-pressed", levels[i] === level);
      button.title = levels[i] === profile_level ? "My level" : levels[i];
    });
    const label = task?.activity === "vocabulary" ? "Vocabulary" : "Grammar";
    find(".eyebrow").textContent = ["Textbook practice", level, task && label, state.review && "Review"]
      .filter(Boolean).join(" · ");
    find("#tb-topic").textContent = task ? task.title : total ? "Level complete!" : "No exercises yet";
    showSource(task);
    showPicker();
    form.hidden = !task;
    finish.hidden = !!task;
    if (!task) {
      review.hidden = !mistakes || completed < total;
      review.textContent = "Review mistakes (" + mistakes + ")";
      finish.querySelector("p").textContent = !total ? "Choose another level to practise." :
        mistakes ? "You’ve answered every question. Revisit the ones you missed." :
        "You’ve mastered this set. Choose another level or return to your course.";
      finish.querySelector("a").className = review.hidden ? "primary" : "tb-link";
      return;
    }
    find("#tb-rule").textContent = task.rule;
    find("#tb-example").textContent = task.example;
    if (!result || past) showQuestion(past);
    if (result) showResult(past);
  }

  function showQuestion(past) {
    const { task } = state;
    find("legend").textContent = task.question;
    choices.replaceChildren(...task.choices.map((answer, i) => {
      const row = document.createElement("label");
      const radio = document.createElement("input");
      radio.name = "tb-answer";
      radio.type = "radio";
      radio.value = i;
      radio.checked = !!past && state.choice === i;
      const text = document.createElement("span");
      text.textContent = answer;
      row.append(radio, text);
      return row;
    }));
    find("details").open = false;
    feedback.hidden = next.hidden = check.disabled = true;
    check.hidden = false;
    timer?.reset();
    if (!past) {
      timer?.start();
      find("legend").focus({ preventScroll: true });
    }
  }

  function showResult(past) {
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
    if (past) {
      next.textContent = completed === total ? "Back to summary" : "Continue lesson";
    } else if (state.review && completed === total) {
      next.textContent = !mistakes ? "Finish review" :
        !result.correct && mistakes === 1 ? "Try again" : "Next mistake";
    } else {
      next.textContent = completed === total ? "Finish lesson" : "Next exercise";
    }
    if (!past) find(".tb-submit").scrollIntoView?.({ block: "nearest" });
  }

  function lock(value) {
    busy = value;
    root.setAttribute("aria-busy", String(value));
    picker?.lock(value);
    for (const el of [...levelButtons, levelToggle, review, next]) el.disabled = value;
    find("fieldset").disabled = value || !!state?.result || !errorBox.hidden;
    check.disabled = value || !find("input:checked") || !errorBox.hidden;
  }

  async function load(action, value) {
    if (busy) return;
    if (action !== "answer") timer?.pause();
    errorBox.hidden = true;
    lock(true);
    try {
      if (action === "preview") {
        const query = new URLSearchParams(value).toString();
        let data = await api(path + (query ? "?" + query : ""));
        if (data.task && !data.assigned && !data.result) {
          const body = { level: data.level, id: data.task.id };
          if (data.replace_attempt) body.replace_attempt = data.replace_attempt;
          data = await api(path + "/next", { method: "POST", body });
        }
        state = data;
      } else {
        state = await api(path + "/" + action, { method: "POST", body: value });
      }
      const url = new URL(location.href);
      url.searchParams.delete("exercise");
      if (state.level === state.profile_level) url.searchParams.delete("level");
      else url.searchParams.set("level", state.level);
      if (url.href !== location.href) history.replaceState(null, "", url);
      showLesson(action);
      if (action !== "answer" && root.getBoundingClientRect().top < 0) root.scrollIntoView?.({ block: "start" });
    } catch (error) {
      if (error.status === 401) return;
      if (!state) find("#tb-topic").textContent = "Lesson unavailable";
      errorBox.hidden = false;
      find(".tb-error span").textContent = error.message || "Couldn’t load your lesson.";
      const retry = find(".tb-error button");
      const stale = error.status === 409;
      retry.textContent = stale ? "Refresh lesson" : "Try again";
      // After a timeout, retry the same attempt, choice and captured study time.
      retry.onclick = () => stale ? load("preview", { level: value.level }) : load(action, value);
      errorBox.scrollIntoView?.({ block: "nearest" });
    } finally {
      lock(false);
      if (errorBox.hidden && action === "answer") next.focus({ preventScroll: true });
    }
  }

  review.onclick = () => load("next", { level: state.level, review: true });
  choices.onchange = () => { check.disabled = false; };
  form.onsubmit = event => {
    event.preventDefault();
    const selected = find("input:checked");
    if (!selected || check.disabled || check.hidden || busy) return;
    load("answer", {
      level: state.level, id: state.task.id, attempt: state.task.attempt,
      choice: Number(selected.value), duration_seconds: timer?.pause() ?? 0
    });
  };
  next.onclick = () => {
    const { level, review, mistakes } = state;
    if (review && mistakes && state.completed === state.total) load("next", { level, review: true });
    else load("preview", { level });
  };
  const params = new URLSearchParams(location.search);
  const initial = {};
  if (levels.includes(params.get("level"))) {
    initial.level = params.get("level");
    if (params.get("exercise")) initial.exercise = params.get("exercise");
  }
  load("preview", initial);
})();
