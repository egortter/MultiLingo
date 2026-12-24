// Результат считает и сохраняет сервер. Форма профиля остаётся на странице.
(() => {
  const $ = id => document.getElementById(id);
  const route = "/api/me/placement";
  const dialog = $("placement");
  const open = $("take-test");
  const next = $("test-next");
  const back = $("test-back");
  const progress = $("test-progress");
  const draftKey = "multilingo.placement";
  let quiz, answers, index, loading = false, saving = false;

  function draft() {
    try { return JSON.parse(sessionStorage.getItem(draftKey)); }
    catch { return null; }
  }

  function remember() {
    // Только текущая вкладка. Версия привязана к сеансу и вопросам.
    try {
      if (quiz) sessionStorage.setItem(draftKey, JSON.stringify({ version: quiz.version, answers, index }));
      else sessionStorage.removeItem(draftKey);
    } catch { /* При запрете хранения черновик остаётся в памяти. */ }
  }

  function shuffle(options) {
    const keys = Object.keys(options);
    for (let i = keys.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [keys[i], keys[j]] = [keys[j], keys[i]];
    }
    return keys;
  }

  function screen(id) {
    for (const name of ["test-loading", "test-body", "test-result"]) $(name).hidden = name !== id;
    dialog.scrollTop = 0;
  }

  async function begin() {
    if (loading) return;
    loading = true;
    screen("test-loading");
    $("test-loading").querySelector("p").textContent = "Getting your questions…";
    $("test-retry").hidden = true;
    try {
      const data = await api(route);
      for (const item of data.questions) item.order = shuffle(item.options);
      const saved = draft();
      const resume = saved?.version === data.version && Number.isInteger(saved.index)
        && data.questions[saved.index] && Array.isArray(saved.answers)
        && saved.answers.length === data.questions.length
        && saved.answers.every((v, i) => v === null ? i >= saved.index : v === "skip" || data.questions[i].order.includes(v));
      quiz = data;
      index = resume ? saved.index : 0;
      answers = resume ? saved.answers : Array(quiz.questions.length).fill(null);
      showQuestion();
    } catch (error) {
      $("test-loading").querySelector("p").textContent = error.message;
      $("test-retry").hidden = false;
    } finally { loading = false; }
  }

  function fillGap(element, question, answer) {
    const [before, after] = question.split("___");
    const gap = document.createElement("mark");
    gap.textContent = answer || "___";
    element.replaceChildren(before, gap, (after || "").replace(/^ +(?=[.?!,])/, ""));
  }

  function selection() {
    const item = quiz.questions[index];
    fillGap($("test-question"), item.question, item.options[answers[index]]);
    next.disabled = answers[index] === null;
    progress.value = answers.filter(v => v !== null).length;
    $("test-error").hidden = true;
    remember();
  }

  function showQuestion() {
    const item = quiz.questions[index];
    screen("test-body");
    $("test-count").textContent = (index + 1) + " / " + quiz.questions.length;
    progress.max = quiz.questions.length;
    const choices = $("test-choices");
    choices.replaceChildren();
    // Переставляем только позиции. Отправляем исходный ключ варианта Аяза.
    [...item.order, "skip"].forEach((value, i) => {
      const label = document.createElement("label");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "choice";
      radio.value = value;
      radio.checked = answers[index] === value;
      const number = document.createElement("kbd");
      number.textContent = i + 1;
      number.setAttribute("aria-hidden", "true");
      const text = document.createElement("span");
      text.append(number, value === "skip" ? "I don’t know" : item.options[value]);
      label.append(radio, text);
      radio.addEventListener("change", () => {
        answers[index] = value;
        selection();
      });
      choices.append(label);
    });
    const final = index === quiz.questions.length - 1;
    next.querySelector("span").textContent = final ? "Finish & save" : "Next";
    back.disabled = index === 0;
    $("test-hint").textContent = final ? "Finishing will update the level in your profile."
      : "You can pause and come back in this tab.";
    selection();
    if (dialog.open) $("test-question").focus({ preventScroll: true });
  }

  function showMistakes(mistakes = []) {
    const review = $("test-review");
    const list = $("test-mistakes");
    review.open = false;
    review.hidden = mistakes.length === 0;
    $("test-review-count").textContent = mistakes.length;
    list.replaceChildren();
    for (const mistake of mistakes) {
      const row = document.createElement("li");
      const label = document.createElement("small");
      label.textContent = "Question " + mistake.id + " · " + mistake.level;
      const answer = document.createElement("p");
      answer.className = "test-answer";
      fillGap(answer, mistake.question, mistake.correct);
      const choice = document.createElement("p");
      choice.className = "test-choice";
      choice.textContent = "Your answer · " + (mistake.selected ?? "I don’t know");
      const reason = document.createElement("p");
      reason.textContent = mistake.explanation;
      row.append(label, answer, choice, reason);
      list.append(row);
    }
  }

  function showResult({ level, by_level, mistakes }) {
    const names = { A1: "Beginner", A2: "Elementary", B1: "Intermediate", B2: "Upper intermediate", C1: "Advanced" };
    $("questions").elements.namedItem("english_level").value = level;
    $("test-level").textContent = level;
    $("test-description").textContent = names[level];
    let right = 0, count = 0;
    const list = $("test-breakdown");
    list.replaceChildren();
    for (const [stage, { correct, total }] of Object.entries(by_level)) {
      right += correct;
      count += total;
      const row = document.createElement("li");
      const bar = document.createElement("progress");
      bar.max = total;
      bar.value = correct;
      bar.setAttribute("aria-label", stage + " correct answers");
      const fraction = document.createElement("span");
      fraction.textContent = correct + " / " + total;
      row.append(stage, bar, fraction);
      list.append(row);
    }
    $("test-score").textContent = right + " / " + count;
    showMistakes(mistakes);
    $("test-invite-title").textContent = level + " · " + names[level];
    $("test-invite-note").textContent = "Last test · " + right + " of " + count + " correct";
    open.querySelector("span").textContent = "Retake test";
    quiz = null;
    remember();
    screen("test-result");
    $("test-result-title").focus();
  }

  async function finish() {
    saving = true;
    $("test-error").hidden = true;
    $("test-options").disabled = next.disabled = back.disabled = $("test-close").disabled = true;
    next.querySelector("span").textContent = "Saving…";
    try {
      const body = {
        version: quiz.version,
        answers: quiz.questions.map(({ id }, i) => ({ id, answer: answers[i] === "skip" ? null : answers[i] })),
      };
      showResult(await api(route, { method: "POST", body }));
    } catch (error) {
      if (error.status === 409) {
        quiz = null;
        remember();
        screen("test-loading");
        $("test-loading").querySelector("p").textContent = error.message;
        $("test-retry").hidden = false;
        $("test-retry").textContent = "Reload profile";
        $("test-retry").onclick = () => location.reload();
        setBusy(true);
      } else {
        $("test-error").textContent = error.message;
        $("test-error").hidden = false;
      }
    } finally {
      saving = false;
      next.querySelector("span").textContent = "Finish & save";
      $("test-options").disabled = next.disabled = back.disabled = $("test-close").disabled = false;
    }
  }

  open.onclick = () => {
    dialog.showModal();
    if (quiz) showQuestion();
    else begin();
  };
  $("test-retry").onclick = begin;
  $("test-close").onclick = $("test-done").onclick = () => dialog.close();
  dialog.addEventListener("cancel", e => { if (saving) e.preventDefault(); });
  dialog.addEventListener("close", () => {
    if (quiz) open.querySelector("span").textContent = "Resume test";
    else showMistakes();
    if (open.disabled) return location.reload();
    if (location.hash === "#level-test") history.replaceState(null, "", location.pathname + location.search);
    open.focus();
  });
  back.onclick = () => { index--; showQuestion(); };
  next.onclick = () => {
    if (saving || !quiz || !answers[index]) return;
    if (index + 1 === quiz.questions.length) return finish();
    index++;
    showQuestion();
  };
  dialog.addEventListener("keydown", e => {
    if (saving || !quiz || e.altKey || e.ctrlKey || e.metaKey || e.repeat) return;
    if (/^[1-4]$/.test(e.key)) {
      e.preventDefault();
      const radio = $("test-choices").querySelectorAll("input")[Number(e.key) - 1];
      radio.focus();
      radio.click();
    } else if (e.key === "Enter" && !e.target.closest("button")) {
      e.preventDefault();
      next.click();
    }
  });
  profileReady.then(() => {
    if (location.hash === "#level-test") open.click();
  });
})();
