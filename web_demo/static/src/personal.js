// Список и состояние загружаются отдельно от общего курса.
// Заново зайдя на страницу, ученик продолжает тот же урок.
(() => {
  const root = document.querySelector("#personal");
  const part = name => document.getElementById("personal-" + name);
  const route = "/api/my-lessons";
  const history = part("history");
  const details = part("details");
  const create = part("create");
  const sample = part("sample");
  const retry = part("refresh");
  const start = part("open");
  const errorLine = part("error");
  let lessons = [], current, status, timer, busy = false, canGenerate = true;

  function setText(el, value) {
    if (el.textContent !== value) el.textContent = value;
  }

  function display(item) {
    return (item.source === "sample" ? "Sample · " : "") + item.topic + " · " + item.level;
  }

  async function activities() {
    if (!details.open || !current) return;
    const id = current.id;
    const list = part("tasks");
    const loading = part("loading");
    list.replaceChildren();
    loading.textContent = "Loading activities…";
    try {
      const lesson = await api(route + "/" + id);
      if (current?.id !== id) return;
      loading.textContent = "";
      list.replaceChildren(...lesson.exercises.map((task, i) => {
        const li = document.createElement("li");
        const link = document.createElement("a");
        link.href = "lesson.html?personal=" + id + "&id=" + encodeURIComponent(task.exercise_id);
        const mark = document.createElement("span");
        mark.className = "step";
        mark.textContent = task.solved ? "✓" : i + 1;
        if (task.solved) {
          li.className = "solved";
          link.setAttribute("aria-label", task.title + " · Complete");
        }
        link.append(mark, task.title);
        li.append(link);
        return li;
      }));
    } catch (error) {
      if (current?.id !== id) return;
      loading.textContent = error.message + " ";
      const again = document.createElement("button");
      again.textContent = "Retry";
      again.onclick = activities;
      loading.append(again);
    }
  }

  function show(item) {
    const changed = current?.id !== item?.id;
    const preparing = status === "generating";
    const failed = status === "failed";
    current = item;
    part("library").hidden = !item;
    start.hidden = !item;
    part("progress").parentElement.hidden = !item;
    const example = item?.source === "sample";
    const done = item && item.solved === item.total;
    if (item) {
      history.value = String(item.id);
      part("label").textContent = (example ? "Sample lesson" : "Personal lesson") + " · " + item.level;
      part("topic").textContent = item.topic;
      part("caption").textContent = item.grammar + " · " + item.words.length + (item.words.length === 1 ? " word" : " words");
      part("progress").max = item.total;
      part("progress").value = item.solved;
      part("count").textContent = item.solved + " of " + item.total + " complete";
      start.href = "lesson.html?personal=" + item.id;
      start.querySelector("span").textContent = done ? "Review lesson" : item.solved ? "Continue lesson" : "Start lesson";
      if (changed) {
        part("words").replaceChildren(...item.words.map(({ word, translation }) => {
          const pair = document.createElement("div");
          const term = document.createElement("dt");
          const meaning = document.createElement("dd");
          term.textContent = word;
          meaning.lang = "ru";
          meaning.textContent = translation;
          pair.append(term, meaning);
          return pair;
        }));
        activities();
      }
    } else {
      part("label").textContent = "Personal lesson";
      part("topic").textContent = preparing ? "Building your lesson" : canGenerate ? "Learn what you love" : "Explore a sample lesson";
      part("caption").textContent = preparing ? "Practise with a sample while you wait."
        : canGenerate ? "AI uses your level, goal and interests to create a lesson. Try a sample right away."
        : "Practise vocabulary, grammar, reading and writing in this offline preview.";
    }

    root.classList.toggle("preparing", preparing);
    setText(part("state"), preparing
      ? (item ? "Creating your lesson. " : "") + "This may take a few minutes. You can leave this page."
      : failed ? "We couldn’t create your new lesson. Try again in a moment." : "");
    const latest = lessons.find(row => row.source !== "sample");
    create.hidden = !canGenerate || preparing || !!(latest && latest.solved < latest.total && !failed);
    if (item && !create.hidden && !failed) setText(part("state"), "AI uses your level, goal and interests for each new lesson.");
    create.textContent = failed ? "Try again" : latest ? "Create next lesson" : "Create my lesson";
    create.classList.toggle("primary", !item || !!done);
    start.classList.toggle("primary", !done || create.hidden);
    sample.hidden = !!(example || (!preparing && !failed && item));
    sample.classList.toggle("primary", !item && create.hidden);
    sample.textContent = lessons.some(row => row.source === "sample") ? "Open sample · A2" : "Try a sample · A2";
  }

  function render(payload, action) {
    canGenerate = payload.can_generate !== false;
    const previous = lessons[0]?.id;
    const wasPreparing = status === "generating";
    status = payload.status;
    lessons = payload.lessons;
    const newReady = (wasPreparing || action === "create") && status === "ready" && lessons[0]?.id !== previous;
    const selected = action === "sample" ? lessons.find(row => row.source === "sample")
      : newReady ? lessons[0] : lessons.find(row => row.id === current?.id);
    part("switch").hidden = lessons.length < 2;
    if (previous !== lessons[0]?.id || history.options.length !== lessons.length) {
      history.replaceChildren(...lessons.map(row =>
        new Option(display(row) + (row.solved === row.total ? " · Complete" : " · " + row.solved + "/" + row.total),
          String(row.id))));
    }
    show(selected || lessons[0]);
    root.hidden = false;
  }

  async function update(action = "get") {
    if (busy) return;
    busy = true;
    clearTimeout(timer);
    create.disabled = sample.disabled = retry.disabled = true;
    errorLine.hidden = retry.hidden = true;
    const isSample = action === "sample";
    if (action !== "get") (isSample ? sample : create).textContent = isSample ? "Opening…" : "Starting…";
    try {
      const payload = await api(route + (isSample ? "/sample" : ""), { method: action === "get" ? "GET" : "POST" });
      render(payload, action);
    } catch (error) {
      if (error.status === 404 && !status) return;
      root.hidden = false;
      if (status) show(current);
      errorLine.textContent = error.message;
      errorLine.hidden = retry.hidden = false;
    } finally {
      busy = false;
      create.disabled = sample.disabled = retry.disabled = false;
      if (status === "generating" && !document.hidden) timer = setTimeout(update, 5000);
    }
  }

  history.onchange = () => show(lessons.find(item => String(item.id) === history.value));
  details.ontoggle = activities;
  create.onclick = () => update("create");
  sample.onclick = () => {
    const existing = lessons.find(row => row.source === "sample");
    if (existing) show(existing);
    else update("sample");
  };
  retry.onclick = () => update();
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else if (status === "generating") update();
  });
  update();
})();
