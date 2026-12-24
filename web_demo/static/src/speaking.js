const byId = id => document.getElementById(id);
const listen = byId("listen");
const examSeconds = 40;
const record = byId("record");
const preview = byId("preview");
let picker, draftKey;
const answered = new Map();
const player = new Audio();
let clipUrl;
const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
let catalog = [];
let task;
let index = 0;
let answers = [];
let playing = false;
let loading;
let recorder = null;
let stoppedAt = null;
let pendingMic = null;
let timer;
let busy = false;
let leftPage = false;

function message(text, error = false) {
  byId("notice").textContent = text;
  byId("notice").classList.toggle("error", error);
}

function controls(locked = false) {
  busy = locked;
  const block = busy || !!recorder;
  record.disabled = !canRecord || busy;
  listen.disabled = block || !clipUrl;
  for (const button of byId("steps").children) button.disabled = block;
  picker.lock(block);
  byId("next").disabled = byId("summary").disabled = block;
  byId("another").disabled = block || catalog.length < 2;
}

function stopClip() {
  playing = false;
  player.pause();
  listen.setAttribute("aria-pressed", "false");
  listen.style.removeProperty("--played");
  byId("play-label").textContent = "Play question";
}

listen.onclick = () => {
  if (playing) return stopClip();
  preview.pause();
  playing = true;
  listen.setAttribute("aria-pressed", "true");
  byId("play-label").textContent = "Stop";
  const url = clipUrl;
  player.src = url;
  player.playbackRate = byId("slow").checked ? 0.8 : 1;
  player.play().catch(error => {
    if (!playing || url !== clipUrl || error.name === "AbortError") return;
    stopClip();
    byId("sound").textContent = "Couldn’t play the audio.";
  });
};

player.addEventListener("ended", stopClip);
player.addEventListener("timeupdate", () => {
  if (playing && player.duration) {
    listen.style.setProperty("--played", (100 * player.currentTime / player.duration) + "%");
  }
});
preview.addEventListener("play", stopClip);
byId("slow").onchange = () => { player.playbackRate = byId("slow").checked ? 0.8 : 1; };

function clearClip() {
  loading?.abort();
  stopClip();
  preview.pause();
  if (clipUrl) URL.revokeObjectURL(clipUrl);
  clipUrl = null;
}

async function loadClip() {
  const request = new AbortController();
  loading = request;
  byId("sound").textContent = "Loading audio…";
  controls();
  try {
    const url = "/api/speaking/interviews/" + task.id + "/audio/" + (index + 1);
    const response = await fetch(url, { signal: request.signal });
    if (!response.ok) throw new Error("Audio unavailable");
    const blob = await response.blob();
    if (request.signal.aborted) return;
    clipUrl = URL.createObjectURL(blob);
    byId("sound").textContent = "";
    controls(busy);
  } catch {
    if (request.signal.aborted) return;
    byId("sound").textContent = "Audio is unavailable. You can read the question instead.";
    showText(true);
  }
}

function showText(visible) {
  byId("question").hidden = !visible;
  byId("listen-hint").hidden = visible;
  byId("show-text").textContent = visible ? "Hide text" : "Show text";
  byId("show-text").setAttribute("aria-expanded", String(visible));
}
byId("show-text").onclick = () => showText(byId("question").hidden);

function duration(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function timingNote(seconds) {
  return seconds > examSeconds
    ? "Over the " + examSeconds + "-second limit (+" + duration(seconds - examSeconds) + ")"
    : "";
}

function updateClock(seconds) {
  byId("elapsed").textContent = duration(seconds);
  byId("fill").style.width = Math.min(100, seconds / examSeconds * 100) + "%";
  byId("clock").classList.toggle("overtime", seconds > examSeconds);
}

// Не сбрасываем выделение в расшифровке, когда приходит оценка.
function showTranscript(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

function renderAnswer() {
  const answer = answers[index];
  byId("record-label").textContent = answer ? "Record again" : "Record answer";
  byId("result").hidden = !answer;
  showTranscript(byId("heard"), answer?.text || "");
  byId("transcript-feedback").textContent = answer?.feedback || "";
  byId("transcript-feedback").hidden = !answer?.feedback;
  byId("caption").textContent = answer?.error || answer?.request ? "Your recording" : "What Multilingo heard";
  if (answer) {
    if (preview.src !== answer.url) preview.src = answer.url;
  } else {
    preview.removeAttribute("src");
    preview.load();
  }
  updateClock(answer?.seconds || 0);
  byId("timing").textContent = timingNote(answer?.seconds || 0);
  const last = index === task.questions.length - 1;
  byId("next-label").textContent = last ? "Review answers" : answer ? "Next" : "Skip";
  byId("summary").textContent = "Recordings · " + answers.filter(Boolean).length + " of " + task.questions.length;
  Array.from(byId("steps").children).forEach((button, i) => {
    const previous = !answers[i] && answered.get(task.id).has(i + 1);
    button.classList.toggle("answered", !!answers[i] || previous);
    button.title = previous ? "Answered previously" : "";
    button.setAttribute("aria-current", i === index ? "step" : "false");
    button.setAttribute("aria-label", "Question " + (i + 1) + (answers[i] ? ", recorded" : previous ? ", answered previously" : ""));
  });
  if (answer?.request) message(answer.pendingText);
  else if (answer?.error) message(answer.error, true);
  else if (answer) message("Compare the transcript with your recording. Record again if you need to.");
  else if (!canRecord) message("Your microphone is unavailable. You can still listen and answer out loud without recording.");
  else message("The timer starts when you begin recording. Press Stop when you finish.");
}

function discard(answer) {
  if (!answer) return;
  answer.request?.abort();
  URL.revokeObjectURL(answer.url);
}

function summaryText(element, answer) {
  const [text, feedback] = element.children;
  showTranscript(text, answer.text || (answer.request ? "" : "No transcript"));
  feedback.textContent = answer.request ? answer.pendingText : answer.feedback || "";
  feedback.hidden = !feedback.textContent;
}

function refreshAnswer(number, answer) {
  if (!byId("review").hidden) {
    summaryText(byId("answers").children[number].querySelector(".transcript"), answer);
  } else if (number === index && !recorder && !busy) {
    renderAnswer();
  }
}

function transcriptionError(status, detail) {
  switch (status) {
    case 401: return "Your session expired. Sign in again to record an answer.";
    case 409: return "Your session or interview has changed. Reload the page before recording again.";
    case 413: return "The recording is too large. Try a shorter answer.";
    case 415: return "This recording format isn’t supported. Try a different browser.";
    case 422:
      return detail === "Запись пустая. Попробуй ещё раз."
        ? "The recording was empty. Try again."
        : "Couldn’t understand the recording. Try answering again in English.";
    case 429: return "Speech recognition is busy. Try again in a moment.";
    case 503: return "Speech recognition is unavailable. You can still play your recording.";
    default: return "Couldn’t transcribe your answer. You can still play your recording.";
  }
}

async function transcribe(blob, seconds) {
  preview.pause();
  const number = index;
  discard(answers[number]);
  const request = new AbortController();
  const answer = { url: URL.createObjectURL(blob), seconds, request, pendingText: "Transcribing…" };
  answers[number] = answer;
  renderAnswer();
  controls();
  let timedOut = false;
  const timeout = setTimeout(() => { timedOut = true; request.abort(); }, 90000);
  try {
    const query = new URLSearchParams({
      variant_id: task.id, number: number + 1,
      duration_seconds: Math.min(3600, Math.max(1, seconds)), ai_check: "true",
    });
    const response = await fetch("/api/speaking/transcribe?" + query, {
      method: "POST", body: blob, signal: request.signal,
      headers: draftKey ? { "X-Practice-Draft": draftKey } : {},
    });
    const data = await response.json().catch(() => null);
    if (answers[number] !== answer) return;
    if (response.ok && typeof data?.text === "string") {
      answer.text = data.text;
      answered.get(task.id).add(number + 1);
      picker.update();
      if (typeof data.ticket !== "string") throw new Error("Missing feedback ticket");
      answer.pendingText = "Checking your answer…";
      refreshAnswer(number, answer);
      const review = await fetch("/api/speaking/feedback", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ticket: data.ticket }), signal: request.signal,
      });
      if (!review.ok) throw new Error("Feedback unavailable");
      answer.feedback = (await review.json()).feedback;
    } else answer.error = transcriptionError(response.status, data?.detail);
  } catch {
    if (answer.text) answer.feedback = "Couldn’t load feedback. You can still review your transcript.";
    else answer.error = "The server didn’t respond. You can still play your recording.";
  } finally {
    clearTimeout(timeout);
  }
  // Пока сервер работал, ученик мог перейти дальше или перезаписать ответ.
  if ((!timedOut && request.signal.aborted) || answers[number] !== answer) return;
  answer.request = null;
  refreshAnswer(number, answer);
}

function releaseMic(device) {
  clearInterval(timer);
  for (const track of device.stream.getTracks()) track.stop();
  recorder = null;
  record.classList.remove("recording");
}

async function startRecording() {
  // Старая разметка могла остаться в кэше при обновлении скрипта.
  if (byId("check-transcript")) {
    message(transcriptionError(409), true);
    return;
  }
  stopClip();
  preview.pause();
  controls(true);
  message("Allow microphone access to record your answer.");
  const request = {};
  pendingMic = request;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (pendingMic !== request) {
      for (const track of stream.getTracks()) track.stop();
      return;
    }
    const device = new MediaRecorder(stream);
    const chunks = [];
    device.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    device.onerror = () => {
      if (recorder !== device) return;
      releaseMic(device);
      renderAnswer();
      message("Recording stopped unexpectedly. Check your microphone.", true);
      controls();
    };
    device.onstop = () => {
      if (recorder !== device) return;
      releaseMic(device);
      if (!chunks.length) {
        renderAnswer();
        message("The recording was empty. Try again.", true);
        controls();
        return;
      }
      const type = chunks[0].type || device.mimeType || "audio/webm";
      // Задержка выдачи файла после нажатия «Остановить» не входит во время ответа.
      const seconds = Math.ceil(((stoppedAt ?? performance.now()) - started) / 1000);
      transcribe(new Blob(chunks, { type }), seconds);
    };
    device.start();
    const started = performance.now();
    stoppedAt = null;
    recorder = device;
    byId("timing").textContent = "";
    byId("result").hidden = true;
    record.classList.add("recording");
    message("Speak in English. Press Stop when you finish.");
    byId("record-label").textContent = "Stop";
    let overTime = false;
    function tick() {
      const seconds = Math.floor((performance.now() - started) / 1000);
      updateClock(seconds);
      if (seconds >= examSeconds && !overTime) {
        overTime = true;
        message(examSeconds + " seconds have passed. You’re still recording.");
      }
    }
    tick();
    timer = setInterval(tick, 200);
  } catch {
    stream?.getTracks().forEach(track => track.stop());
    if (pendingMic !== request) return;
    renderAnswer();
    message("Your microphone is unavailable. Allow microphone access and try again.", true);
  }
  pendingMic = null;
  controls();
}

record.onclick = () => {
  if (!recorder) return startRecording();
  if (recorder.state !== "recording") return;
  stoppedAt = performance.now();
  clearInterval(timer);
  controls(true);
  recorder.stop();
};

function showQuestion(number, focus = true) {
  clearClip();
  index = number;
  byId("review").hidden = true;
  byId("exercise").hidden = false;
  byId("step").textContent = "Question " + (index + 1) + " of " + task.questions.length;
  byId("question").textContent = task.questions[index];
  renderAnswer();
  loadClip();
  if (focus) byId("step").focus();
}

function review() {
  clearClip();
  byId("exercise").hidden = true;
  byId("review").hidden = false;
  byId("total").textContent = "Recorded this time · " + answers.filter(Boolean).length + " of " + task.questions.length;
  const list = byId("answers");
  list.replaceChildren();
  task.questions.forEach((question, i) => {
    const answer = answers[i];
    const item = document.createElement("div");
    const button = document.createElement("button");
    const label = document.createElement("small");
    const details = answer
      ? [duration(answer.seconds), timingNote(answer.seconds), "Play recording"].filter(Boolean)
      : [answered.get(task.id).has(i + 1) ? "Answered previously · Record again" : "Answer"];
    label.textContent = ["Question " + (i + 1), ...details].join(" · ");
    const prompt = document.createElement("strong");
    prompt.lang = "en";
    prompt.textContent = question;
    button.append(label, prompt);
    button.onclick = () => showQuestion(i);
    item.append(button);
    if (answer) {
      // Двойной щелчок по слову не должен открывать вопрос.
      const transcript = document.createElement("div");
      transcript.className = "transcript";
      transcript.lang = "en";
      transcript.innerHTML = '<span data-lookup></span><small data-lookup></small>';
      summaryText(transcript, answer);
      item.append(transcript);
    }
    list.append(item);
  });
  byId("total").focus();
}

function clearAnswers() {
  answers.forEach(discard);
  byId("answers").replaceChildren();
  answers = [];
}

function choose(item) {
  if (answers.some(Boolean) && !window.confirm("Switching topics will delete your recordings for this interview. Switch topics?")) {
    return false;
  }
  clearAnswers();
  task = item;
  picker.update(item);
  byId("steps").replaceChildren();
  task.questions.forEach((_, i) => {
    const button = document.createElement("button");
    button.textContent = i + 1;
    button.onclick = () => showQuestion(i);
    byId("steps").append(button);
  });
  const firstMissing = task.questions.findIndex((_, i) => !answered.get(task.id).has(i + 1));
  showQuestion(Math.max(0, firstMissing), false);
}

byId("another").onclick = () => picker.shuffle();
byId("summary").onclick = review;
byId("next").onclick = () => index + 1 < task.questions.length ? showQuestion(index + 1) : review();

window.addEventListener("pagehide", () => {
  leftPage = true;
  pendingMic = null;
  if (recorder) releaseMic(recorder);
  clearClip();
  clearAnswers();
});
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

// Translate only the topic labels. Keep new topics and interview questions intact.
const interviewTopics = new Map([
  ["Интервью", "Interview"],
  ["Спорт в регионе", "Sports in your area"],
  ["Хобби", "Hobbies"],
  ["Дружба", "Friendship"],
  ["Экстремальный спорт", "Extreme sports"],
  ["Школа", "School"],
  ["Жизнь в городе", "City life"],
  ["Семья и поездки", "Family trips"],
  ["Здоровый образ жизни", "Healthy living"],
  ["Путешествия", "Travel"],
  ["Загрязнение среды", "Pollution"],
  ["Высшее образование", "Higher education"],
  ["Летние каникулы", "Summer holidays"],
  ["Технологии в учёбе", "Technology in education"],
  ["Праздники", "Holidays"],
  ["Выбор профессии", "Choosing a career"],
  ["Наука и изобретения", "Science and inventions"],
  ["Музыка", "Music"],
  ["Кино", "Films"],
  ["Искусство", "Art"],
  ["Английский язык", "English"],
  ["Завтрак в семье", "Family breakfasts"],
  ["Спорт и форма", "Sports and fitness"],
  ["Поход в музей", "Visiting a museum"],
  ["Иностранные языки", "Foreign languages"],
  ["Праздничные традиции", "Holiday traditions"],
  ["Времена года", "Seasons"],
  ["Транспорт", "Transport"],
  ["Животные", "Animals"],
  ["Живопись", "Painting"],
  ["Чтение", "Reading"],
  ["Покупки", "Shopping"],
  ["Изучение языков", "Learning languages"],
  ["Школьные экскурсии", "School trips"],
  ["Профессия и семья", "Work and family"],
  ["История", "History"],
  ["Волонтёрство", "Volunteering"],
  ["Забота о здоровье", "Looking after your health"],
  ["Семейные традиции", "Family traditions"],
  ["Туризм в регионе", "Tourism in your area"],
  ["Культурное наследие", "Cultural heritage"],
  ["Природа и переработка отходов", "Nature and recycling"],
  ["Музеи и школьники", "Museums and schoolchildren"],
  ["Поэзия", "Poetry"],
  ["Одежда и мода", "Clothes and fashion"],
  ["Социальные сети", "Social media"],
  ["Планы на будущее", "Future plans"],
  ["Летняя подработка", "Summer jobs"],
  ["Дом и район", "Home and neighbourhood"],
  ["Городские парки", "City parks"],
  ["Любимый завтрак", "Favourite breakfast"],
  ["Питание и перекусы", "Meals and snacks"],
]);

async function loadSpeaking() {
  try {
    // A first-time guest needs the session cookie before the second request.
    const history = await practiceHistory();
    draftKey = history?.draft_key;
    const items = await api("/api/speaking/interviews");
    if (leftPage) return;
    catalog = items;
    for (const item of catalog) answered.set(item.id, new Set(history?.speaking[item.id]));
    picker = createPracticePicker({
      items, select: choose, hasHistory: !!history,
      onBrowse() { stopClip(); preview.pause(); },
      describe(item) {
        const count = answered.get(item.id).size;
        const total = item.questions.length;
        const done = count === total;
        return {
          title: interviewTopics.get(item.title) ?? item.title,
          info: "Interview · No. " + item.id,
          done, status: done ? "Completed" : count ? count + "/" + total + " answered" : "",
        };
      },
    });
    choose(picker.random());
    byId("status").hidden = true;
    byId("speaking").hidden = false;
  } catch {
    byId("status").setAttribute("role", "alert");
    byId("status").textContent = "Couldn’t load the interview. Refresh the page or try again later.";
  }
}
loadSpeaking();
