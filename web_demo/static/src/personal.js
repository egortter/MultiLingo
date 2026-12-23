// Список и состояние загружаются отдельно от общего курса.
// Заново зайдя на страницу, ученик продолжает тот же урок.
(() => {
  const root = document.querySelector("#personal");
  const part = name => document.getElementById("personal-" + name);
  const route = "/api/my-lessons";
  const details = part("details");
  const create = part("create");
  const retry = part("refresh");
  const start = part("open");
  const errorLine = part("error");
  let current, status, level, timer, busy = false;

  function setText(el, value) {
    if (el.textContent !== value) el.textContent = value;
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
    part("label").textContent = level ? "Personal lesson · " + level : "Personal lesson";
    const done = item && item.solved === item.total;
    if (item) {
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
      part("topic").textContent = preparing ? "Building your lesson" : "Learn what you love";
      part("caption").textContent = preparing
        ? "We’re choosing words and activities for your level."
        : "Practise English with a lesson based on your level, goals and interests.";
    }

    root.classList.toggle("preparing", preparing);
    setText(part("state"), preparing
      ? (item ? "Creating your next lesson. " : "") + "This may take a few minutes. You can leave this page."
      : failed ? "We couldn’t create your lesson. Please try again." : "");
    create.hidden = preparing || !!(item && !done);
    create.textContent = failed ? "Try again" : item ? "Create next lesson" : "Create my lesson";
    start.classList.toggle("primary", !done || create.hidden);
    root.hidden = false;
  }

  async function update(method = "GET") {
    if (busy) return;
    busy = true;
    clearTimeout(timer);
    create.disabled = retry.disabled = true;
    errorLine.hidden = retry.hidden = true;
    if (method === "POST") create.textContent = "Starting…";
    try {
      const payload = await api(route, { method });
      if (!payload.can_generate) {
        root.hidden = true;
        status = undefined;
        return;
      }
      status = payload.status;
      level = payload.profile_level;
      show(payload.lessons[0]);
    } catch (error) {
      if (error.status === 404 && !status) return;
      root.hidden = false;
      if (status) show(current);
      errorLine.textContent = error.message;
      errorLine.hidden = retry.hidden = false;
    } finally {
      busy = false;
      create.disabled = retry.disabled = false;
      if (status === "generating" && !document.hidden) timer = setTimeout(update, 5000);
    }
  }

  details.ontoggle = activities;
  create.onclick = () => update("POST");
  retry.onclick = () => update();
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else if (status === "generating") update();
  });
  update();
})();
