(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const blocks = {
    "1": ["Matching", "Who said what?", "Choose a speaker (A–F), then select the matching statement. One statement is extra."],
    "2": ["Dialogue", "True or false?", "Choose True or False for each statement. Choose Not stated if the speakers don’t mention it."],
    "3-9": ["Questions", "What’s the topic?", "Listen to the recording. For each question from 3 to 9, choose one of the three answers."],
  };
  const labels = ["1 · True", "2 · False", "3 · Not stated"];
  const track = byId("track");
  const taskUrl = item => "/api/listening/" + item.id;
  const storeKey = "multilingo.listening.v1";
  let saved = {};
  try { saved = JSON.parse(sessionStorage.getItem(storeKey)) || {}; } catch {}
  let catalog, task, attempt, active, spoken;
  const pending = new Set();
  const checking = () => pending.has(task.id);
  const letter = i => "ABCDEFG"[i];
  const count = () => attempt.values.filter(Boolean).length;

  // В каждом наборе свой таймер. Прослушивание без нажатий тоже считается занятием.
  const timers = new Map();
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
    saved.current = task.id;
    saved[task.id] = attempt;
    try { sessionStorage.setItem(storeKey, JSON.stringify(saved)); } catch {}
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

  function move(delta) {
    const i = catalog.indexOf(task);
    navigate(catalog[(i + delta + catalog.length) % catalog.length]);
  }

  function navigation() {
    const passed = catalog.filter(x => saved[x.id]?.best !== undefined).length;
    byId("progress").textContent = "Checked " + passed + " of " + catalog.length;
    const select = byId("variant");
    select.replaceChildren();
    catalog.filter(item => item.block === task.block).forEach((item, index) => {
      const best = saved[item.id]?.best;
      const mark = best === undefined ? "" : " · " + best + "/" + (item.block === "1" ? 6 : 7);
      const option = element("option", "", "Set " + (index + 1) + " · No. " + item.number + mark);
      option.value = item.id;
      select.append(option);
    });
    select.value = task.id;
    for (const link of byId("blocks").children)
      link.setAttribute("aria-pressed", link.dataset.block === task.block);
  }

  function openTask() {
    const current = catalog.find(x => x.id === location.hash.slice(1)) ||
      catalog.find(x => x.id === saved.current) || catalog[0];
    if (location.hash !== "#" + current.id) history.replaceState(null, "", "#" + current.id);
    if (current === task) return;
    track.pause();
    stopLine();
    timers.get(task)?.pause();
    task = current;
    attempt = saved[task.id] || {values: Array(task.block === "1" ? 6 : 7).fill(null)};
    if (!timers.has(task)) timers.set(task, createStudyTimer());
    if (!attempt.result && !checking()) timers.get(task).start();
    active = Math.max(0, attempt.values.indexOf(null));
    save();
    navigation();
    const [, title, guide] = blocks[task.block];
    byId("track-tag").textContent = (task.block === "3-9" ? "Tasks 3–9" : "Task " + task.block) + "  ·  EGE";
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

  function choice(index, value, text) {
    const selected = attempt.values[index] === value;
    const option = button("choice", text, () => answer(index, value), selected);
    option.lang = "en";
    option.disabled = checking() || !!attempt.result;
    if (attempt.result) {
      if (attempt.result.correct[index] === value) {
        option.classList.add("good");
        option.append(" ✓");
      } else if (selected) {
        option.classList.add("bad");
        option.append(" ×");
      }
    }
    return option;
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
        pick.append(element("b", "number", i + 1), element("span", "", text));
        if (assigned >= 0) {
          pick.append(element("b", "speaker", letter(assigned)));
          if (attempt.result) pick.classList.add(attempt.result.correct[assigned] === i + 1 ? "good" : "bad");
        }
        pick.disabled = checking() || !!attempt.result;
        row.classList.add("matching");
        row.append(pick, sound("s" + (i + 1), text));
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
        option.append(choice(i, n + 1, (n + 1) + ". " + text), sound(code + "-" + (n + 1), text));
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
    byId("check").disabled = checking() || count() !== total;
    byId("check").textContent = checking() ? "Checking…" : result ? "Next set →" :
      count() === total ? "Check answers" : "Check · " + count() + " of " + total;
    byId("retry").hidden = !result;
    byId("score").textContent = result ? (result.score === total ? "All correct!" :
      "Correct answers · " + result.score + " of " + total + (task.block === "1" ?
        ". Follow each arrow to the correct number." : ". Check marks show the correct answers.")) : "";
  }

  byId("check").onclick = async () => {
    if (checking()) return;
    if (attempt.result) return move(1);
    const item = task;
    const current = attempt;
    pending.add(item.id);
    const duration = timers.get(item).pause();
    byId("error").textContent = "";
    render();
    try {
      const result = await api(taskUrl(item) + "/check", {
        method: "POST", body: {answers: current.values, duration_seconds: duration},
      });
      timers.get(item).reset();
      current.result = result;
      current.best = Math.max(current.best || 0, result.score);
      save();
      navigation();
    } catch (error) {
      if (task === item) byId("error").textContent = error.message;
    } finally {
      pending.delete(item.id);
      if (task === item) {
        if (!current.result) timers.get(item).start();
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
    track.currentTime = 0;
    save();
    render();
    byId("play").focus({preventScroll: true});
    window.scrollTo(0, 0);
  };
  byId("prev").onclick = () => move(-1);
  byId("next").onclick = () => move(1);
  byId("variant").onchange = event => navigate(catalog.find(x => x.id === event.target.value));

  async function start() {
    try {
      catalog = await api("/api/listening");
      for (const block of [...new Set(catalog.map(x => x.block))]) {
        const link = button("block", "", () => navigate(catalog.find(x => x.block === block)));
        link.dataset.block = block;
        link.append(element("b", "", block.replace("-", "–")), element("span", "", blocks[block][0]));
        byId("blocks").append(link);
      }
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
