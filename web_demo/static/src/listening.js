(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const blocks = {
    "1": ["Matching", "Who said what?", "Choose a speaker (A–F), then select the matching statement. One statement is extra."],
    "2": ["Dialogue", "True or false?", "Choose True or False for each statement. Choose Not stated if the speakers don’t mention it."],
    "3-9": ["Questions", "What’s the topic?", "Listen to the recording. For each question from 3 to 9, choose one of the three answers."],
  };
  const labels = ["True", "False", "Not stated"];
  const track = byId("track");
  const taskUrl = item => "/api/listening/" + item.id;
  // The bank has no topic field. New sets still work with their exam type and number.
  const topics = {
    "1-4912": "School and classmates", "1-4915": "Starting a job", "1-4922": "Books we love",
    "1-4957": "Protecting our planet", "1-4960": "Greener habits", "1-4963": "Eating habits",
    "1-4983": "Time management", "1-28064": "School uniforms", "1-40806": "Travelling",
    "2-4920": "Tini’s career plans", "2-4930": "Computer courses", "2-4946": "Life as a rock star",
    "2-4958": "Emily’s research", "2-4961": "Planning a holiday", "2-8884": "David’s recovery",
    "2-15936": "Catching up at school", "2-28065": "Jake’s plans after school", "2-89973": "Air travel",
    "3-9-4910": "Crispin and music", "3-9-4916": "Reading James Bond", "3-9-4921": "Moving to the USA",
    "3-9-4939": "Viral marketing", "3-9-4956": "Vintage Inns", "3-9-4962": "Understanding dreams",
    "3-9-6133": "Cruelty-free fashion", "3-9-32700": "Skateboarding", "3-9-90046": "Photography",
  };
  // Keep the original Set 1–9 numbers stable even if the bank grows or changes order.
  // Columns: Task 1, Task 2, Tasks 3–9. The original task IDs still own all answers.
  const setNumbers = [
    [4912, 4920, 4910],
    [4915, 4930, 4916],
    [4922, 4946, 4921],
    [4957, 4958, 4939],
    [4960, 4961, 4956],
    [4963, 8884, 4962],
    [4983, 15936, 6133],
    [28064, 28065, 32700],
    [40806, 89973, 90046],
  ];
  const sets = [];
  const setOf = new Map();
  const taskName = item => item.block === "3-9" ? "Tasks 3–9" : "Task " + item.block;

  function groupTasks(items) {
    const byKey = new Map(items.map(item => [item.id, item]));
    setNumbers.forEach(([first, second, questions], i) => {
      const parts = ["1-" + first, "2-" + second, "3-9-" + questions].map(id => byKey.get(id)).filter(Boolean);
      if (parts.length) sets.push({ name: "Set " + (i + 1), parts });
    });
    for (const set of sets) for (const part of set.parts) setOf.set(part, set);
    // Keep new tasks accessible until they have an assigned set.
    for (const item of items) {
      if (setOf.has(item)) continue;
      const single = { parts: [item] };
      sets.push(single);
      setOf.set(item, single);
    }
    return sets.flatMap(set => set.parts);
  }

  function randomSet(current) {
    const others = sets.filter(set => set !== setOf.get(current));
    const unfinished = others.filter(set => set.parts.some(part => !results[part.id]));
    const pool = unfinished.length ? unfinished : others;
    const set = pool[Math.floor(Math.random() * pool.length)] || setOf.get(current);
    return set.parts.find(part => !results[part.id]) || set.parts[0];
  }

  function nextPart() {
    const { parts } = setOf.get(task);
    return parts[parts.indexOf(task) + 1] || parts.find(part => !results[part.id]);
  }

  const storeKey = "multilingo.listening.v2";
  let saved = {}, results = {}, draftKey, picker;
  let catalog, task, attempt, active, spoken;
  const pending = new Set();
  const checking = () => pending.has(task.id);
  const letter = i => "ABCDEFG"[i];
  const count = () => attempt.values.filter(Boolean).length;

  // В каждом наборе свой таймер. Прослушивание без нажатий тоже считается занятием.
  const timers = new Map();
  const positions = new Map();
  track.addEventListener("timeupdate", () => timers.get(task)?.tick());

  function element(tag, name, text) {
    const node = document.createElement(tag);
    if (name) node.className = name;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(name, text, click, pressed) {
    const node = element("button", name, text);
    node.type = "button";
    node.onclick = click;
    if (pressed !== undefined) node.setAttribute("aria-pressed", pressed);
    return node;
  }

  function save() {
    saved[task.id] = attempt;
    if (!draftKey) return;
    try { sessionStorage.setItem(storeKey, JSON.stringify({ draftKey, saved })); } catch {}
  }

  // Два источника звука не играют одновременно.
  function stopLine() {
    if (!spoken) return;
    spoken.audio.pause();
    spoken.button.setAttribute("aria-pressed", "false");
    spoken = null;
  }

  function speak(line, node) {
    const again = spoken?.button === node;
    stopLine();
    byId("voice-error").textContent = "";
    if (again) return;
    track.pause();
    const audio = new Audio(taskUrl(task) + "/voice/" + line);
    spoken = {audio, button: node};
    node.setAttribute("aria-pressed", "true");
    audio.playbackRate = Number(byId("speed").value);
    audio.onended = () => { if (spoken?.audio === audio) stopLine(); };
    audio.play().catch(() => {
      if (spoken?.audio !== audio) return;
      stopLine();
      byId("voice-error").textContent = "Couldn’t read this aloud. You can still play the exercise recording.";
    });
  }

  function sound(line, text) {
    const node = button("read", "", () => speak(line, node), false);
    node.title = "Read aloud in English";
    node.setAttribute("aria-label", "Read aloud " + text);
    node.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9h4l5-4v14l-5-4H3zM16 8q4 4 0 8m3-11q7 7 0 14"/></svg>';
    return node;
  }

  function clock(t) {
    if (!Number.isFinite(t)) return "–:––";
    return Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0");
  }

  function timeline() {
    const end = Number.isFinite(track.duration) && track.duration > 0 ? track.duration : 0;
    const seek = byId("seek");
    seek.disabled = !end;
    seek.max = end || 1;
    seek.value = track.currentTime;
    seek.style.setProperty("--played", (end ? track.currentTime / end * 100 : 0) + "%");
    seek.setAttribute("aria-valuetext", clock(track.currentTime));
    byId("elapsed").textContent = clock(track.currentTime);
    byId("duration").textContent = clock(track.duration);
  }

  function showPlaying() {
    const playing = !track.paused && !track.ended;
    byId("play").setAttribute("aria-pressed", playing);
    byId("play").setAttribute("aria-label", playing ? "Pause" : "Play");
  }

  function play() {
    stopLine();
    const current = task;
    byId("audio-error").textContent = "";
    track.playbackRate = Number(byId("speed").value);
    track.play().catch(error => {
      if (current === task && error.name !== "AbortError")
        byId("audio-error").textContent = "Couldn’t play the recording. Try again.";
    });
  }

  track.addEventListener("loadedmetadata", () => {
    const position = positions.get(task);
    if (position && position < track.duration) track.currentTime = position;
  });
  for (const event of ["loadedmetadata", "durationchange", "timeupdate"]) track.addEventListener(event, timeline);
  for (const event of ["play", "pause", "ended"]) track.addEventListener(event, showPlaying);
  byId("play").onclick = () => track.paused ? play() : track.pause();
  byId("restart").onclick = () => { track.currentTime = 0; play(); };
  byId("backward").onclick = () => { track.currentTime = Math.max(0, track.currentTime - 10); };
  byId("forward").onclick = () => {
    if (Number.isFinite(track.duration)) track.currentTime = Math.min(track.duration, track.currentTime + 10);
  };
  byId("seek").oninput = event => { track.currentTime = Number(event.target.value); };
  byId("speed").onchange = event => {
    track.playbackRate = Number(event.target.value);
    if (spoken) spoken.audio.playbackRate = track.playbackRate;
  };
  window.addEventListener("pagehide", () => { track.pause(); stopLine(); });

  function navigate(item) {
    if (item && item !== task) location.hash = item.id;
  }

  function describe(item) {
    const set = setOf.get(item);
    const completed = set.parts.filter(part => results[part.id]).length;
    const sectionProgress = completed + " of " + set.parts.length + " completed";
    const group = item.block.replace("-", "–") + " · " + blocks[item.block][0];
    const best = results[item.id];
    const draft = saved[item.id]?.values.some(Boolean);
    return {
      title: topics[item.id] || blocks[item.block][1],
      info: taskName(item) + " · " + blocks[item.block][0] + " · No. " + item.number,
      section: set.name,
      sectionProgress,
      currentInfo: set.name ? set.name + " · " + sectionProgress + " · No. " + item.number : undefined,
      group, done: !!best, status: best ? "Best " + best.score + "/" + best.total : draft ? "In progress" : "",
    };
  }

  function showParts() {
    const { name, parts } = setOf.get(task);
    const bar = byId("blocks");
    bar.hidden = parts.length < 2;
    bar.setAttribute("aria-label", (name || "Listening") + " tasks");
    const focus = bar.contains(document.activeElement) && document.activeElement.dataset.id;
    bar.replaceChildren();
    for (const part of parts) {
      const tab = button("set-part", "", () => navigate(part));
      tab.dataset.id = part.id;
      if (part === task) tab.setAttribute("aria-current", "true");
      const best = results[part.id];
      tab.classList.toggle("checked", !!best);
      tab.append(element("strong", "", taskName(part)), element("span", "", blocks[part.block][0]));
      if (best) tab.append(element("small", "", "✓ " + best.score + "/" + best.total));
      bar.append(tab);
      if (part.id === focus) tab.focus({ preventScroll: true });
    }
  }

  function resumeTimer() {
    if (!attempt.result && !checking() && !byId("practice-library").open) timers.get(task).start();
  }

  function openTask() {
    const current = catalog.find(x => x.id === location.hash.slice(1)) || picker.random();
    if (location.hash !== "#" + current.id) history.replaceState(null, "", "#" + current.id);
    if (current === task) return;
    if (task && track.readyState) positions.set(task, track.ended ? 0 : track.currentTime);
    track.pause();
    stopLine();
    timers.get(task)?.pause();
    task = current;
    attempt = saved[task.id] || {values: Array(task.block === "1" ? 6 : 7).fill(null)};
    if (!timers.has(task)) timers.set(task, createStudyTimer());
    resumeTimer();
    active = Math.max(0, attempt.values.indexOf(null));
    save();
    picker.update(task);
    const [, title, guide] = blocks[task.block];
    showParts();
    byId("track-tag").textContent = taskName(task) + "  ·  EGE";
    byId("track-title").textContent = title;
    byId("guide").textContent = guide;
    const instructions = {
      "1": "You will hear six speakers twice. Match speakers A–F with statements 1–7. Use each statement once. One statement is extra.",
      "2": "Listen to the dialogue twice. Decide whether each statement is true, false or not stated in the recording.",
      "3-9": "Listen to the recording twice. Choose the correct answer (1, 2 or 3) for each question.",
    };
    byId("instruction").textContent = /[А-Яа-яЁё]/.test(task.instruction)
      ? instructions[task.block] : task.instruction;
    byId("sheet-title").textContent = task.block === "3-9" ? "Questions 3–9" : "Statements";
    for (const id of ["voice-error", "error", "audio-error"]) byId(id).textContent = "";
    track.src = taskUrl(task) + "/recording";
    track.load();
    showPlaying();
    timeline();
    render();
    window.scrollTo(0, 0);
  }

  function answer(index, value) {
    if (checking() || attempt.result) return;
    const values = attempt.values;
    if (task.block === "1") {
      const other = values.indexOf(value);
      if (other !== -1 && other !== index) values[other] = values[index];
      values[index] = values[index] === value ? null : value;
      // После выбора сразу переходим к следующему свободному говорящему.
      if (values[index]) {
        const free = values.indexOf(null, index + 1);
        active = free >= 0 ? free : Math.max(0, values.indexOf(null));
      }
    } else {
      values[index] = value;
    }
    byId("error").textContent = "";
    save();
    picker.update();
    render();
  }

  function slots() {
    const group = byId("slots");
    group.replaceChildren();
    group.hidden = task.block !== "1";
    if (group.hidden) return;
    attempt.values.forEach((value, i) => {
      const slot = button("slot", letter(i), () => { active = i; render(); }, !attempt.result && i === active);
      slot.append(element("b", "", value || "–"));
      slot.disabled = !!attempt.result || checking();
      slot.setAttribute("aria-label", "Speaker " + letter(i) + ", " + (value || "no answer selected"));
      if (attempt.result) {
        const right = attempt.result.correct[i];
        slot.classList.add(value === right ? "good" : "bad");
        slot.append(element("span", "", value === right ? "✓" : "→ " + right));
        slot.setAttribute("aria-label", slot.getAttribute("aria-label") + ", correct answer " + right);
      }
      group.append(slot);
    });
  }

  // В Safari текст внутри button плохо выделяется, особенно после проверки.
  // Кнопка под текстом по-прежнему принимает нажатия по номеру и с клавиатуры.
  function answerBox(control, text, prefix, suffix) {
    const box = element("div", "answer-box");
    const copy = element("span", "answer-copy");
    const label = element("span", "answer-text", text);
    copy.append(prefix, label);
    if (suffix) copy.append(suffix);
    copy.setAttribute("aria-hidden", "true");
    control.setAttribute("aria-label", [...copy.children].map(node => node.textContent).join(" "));
    control.disabled = checking() || !!attempt.result;
    box.append(control, copy);
    if (control.disabled) return box;

    // Первый клик не должен перестроить строки до двойного щелчка по слову.
    let timer;
    const selecting = () => {
      const selection = window.getSelection();
      return selection?.rangeCount && !selection.isCollapsed && selection.getRangeAt(0).intersectsNode(label);
    };
    label.onpointerdown = () => clearTimeout(timer);
    label.onclick = event => {
      clearTimeout(timer);
      if (event.detail > 1 || selecting()) return;
      if (!event.detail || event.pointerType === "touch") return control.click();
      timer = setTimeout(() => {
        if (control.isConnected && !selecting()) control.click();
      }, 350);
    };
    return box;
  }

  function choice(index, value, text) {
    const selected = attempt.values[index] === value;
    const option = button("choice", "", () => answer(index, value), selected);
    option.lang = "en";
    let mark;
    if (attempt.result) {
      if (attempt.result.correct[index] === value) {
        option.classList.add("good");
        mark = element("span", "mark", " ✓");
      } else if (selected) {
        option.classList.add("bad");
        mark = element("span", "mark", " ×");
      }
    }
    const prefix = element("span", "index", value + (task.block === "2" ? " · " : ". "));
    return answerBox(option, text, prefix, mark);
  }

  function promptLine(mark, text, code) {
    const row = element("div", "line");
    row.append(element("b", "number", mark), element("span", "", text), sound(code, text));
    return row;
  }

  function buildRows() {
    const rows = byId("rows");
    rows.replaceChildren();
    for (const [i, text] of task.statements.entries()) {
      const row = element("div", "row");
      if (task.block === "1") {
        const assigned = attempt.values.indexOf(i + 1);
        const pick = button("match", "", () => answer(active, i + 1), assigned >= 0);
        const speaker = assigned >= 0 ? element("b", "speaker", letter(assigned)) : null;
        if (speaker && attempt.result) pick.classList.add(attempt.result.correct[assigned] === i + 1 ? "good" : "bad");
        row.classList.add("matching");
        row.append(answerBox(pick, text, element("b", "number", i + 1), speaker), sound("s" + (i + 1), text));
      } else {
        const choices = element("div", "answers");
        labels.forEach((label, n) => choices.append(choice(i, n + 1, label)));
        row.append(promptLine(letter(i), text, "s" + (i + 1)), choices);
      }
      rows.append(row);
    }
    for (const [i, question] of task.questions.entries()) {
      const code = "q" + (i + 3);
      const row = element("div", "row");
      row.append(promptLine(i + 3, question.text, code));
      question.options.forEach((text, n) => {
        const option = element("div", "option");
        option.append(choice(i, n + 1, text), sound(code + "-" + (n + 1), text));
        row.append(option);
      });
      rows.append(row);
    }
  }

  function render() {
    const sheet = byId("rows");
    const focus = [...sheet.querySelectorAll("button")].indexOf(document.activeElement);
    const slotFocus = [...byId("slots").children].indexOf(document.activeElement);
    stopLine();
    slots();
    buildRows();
    if (focus >= 0) sheet.querySelectorAll("button")[focus]?.focus({preventScroll: true});
    if (slotFocus >= 0) byId("slots").children[slotFocus]?.focus({preventScroll: true});
    const result = attempt.result;
    const total = attempt.values.length;
    byId("filled").textContent = result ? "Correct answers · " + result.score + " of " + total :
      task.block === "1" ? "Speaker " + letter(active) : "Answered " + count() + " of " + total;
    const next = result && nextPart();
    byId("check").disabled = checking() || count() !== total || (!!result && !next && sets.length < 2);
    const nextLabel = next ? taskName(next) + " →" : "Next set →";
    byId("check").textContent = checking() ? "Checking…" : result ? nextLabel :
      count() === total ? "Check answers" : "Check · " + count() + " of " + total;
    byId("retry").hidden = !result;
    byId("score").textContent = result ? (result.score === total ? "All correct!" :
      "Correct answers · " + result.score + " of " + total + (task.block === "1" ?
        ". Follow each arrow to the correct number." : ". Check marks show the correct answers.")) : "";
  }

  byId("check").onclick = async () => {
    if (checking()) return;
    if (attempt.result) {
      const next = nextPart();
      return next ? navigate(next) : picker.shuffle();
    }
    const item = task;
    const current = attempt;
    pending.add(item.id);
    const duration = timers.get(item).pause();
    byId("error").textContent = "";
    render();
    try {
      const result = await api(taskUrl(item) + "/check", {
        method: "POST", body: {answers: current.values, duration_seconds: duration, draft_key: draftKey},
      });
      timers.get(item).reset();
      current.result = result;
      if (!results[item.id] || result.score > results[item.id].score) {
        results[item.id] = { score: result.score, total: result.total };
      }
      save();
      picker.update();
      showParts();
    } catch (error) {
      if (task === item) byId("error").textContent = error.message;
    } finally {
      pending.delete(item.id);
      if (task === item) {
        resumeTimer();
        render();
        if (current.result) {
          track.pause();
          byId("score").focus({preventScroll: true});
          document.querySelector(".answer-sheet").scrollIntoView({block: "start"});
        }
      }
    }
  };

  byId("retry").onclick = () => {
    attempt.values.fill(null);
    delete attempt.result;
    timers.get(task).start();
    active = 0;
    track.pause();
    positions.delete(task);
    track.currentTime = 0;
    save();
    render();
    byId("play").focus({preventScroll: true});
    window.scrollTo(0, 0);
  };

  async function start() {
    try {
      const [items, history] = await Promise.all([api("/api/listening"), practiceHistory()]);
      catalog = groupTasks(items);
      results = history?.listening || {};
      draftKey = history?.draft_key;
      try {
        const draft = JSON.parse(sessionStorage.getItem(storeKey));
        if (draftKey && draft?.draftKey === draftKey) saved = draft.saved;
      } catch { /* Drafts are optional. */ }
      picker = createPracticePicker({
        items: catalog, describe, select: navigate, randomItem: randomSet, hasHistory: !!history,
        onBrowse() { track.pause(); stopLine(); timers.get(task).pause(); },
        onClose: resumeTimer,
      });
      byId("shuffle").disabled = sets.length < 2;
      byId("loading").hidden = true;
      byId("workbook").hidden = false;
      window.addEventListener("hashchange", openTask);
      openTask();
    } catch (error) {
      byId("workbook").hidden = true;
      byId("loading").hidden = false;
      byId("loading").textContent = error.message;
    }
  }
  start();
})();
