// Список и состояние загружаются отдельно от общего курса.
// Заново зайдя на страницу, ученик продолжает тот же урок.
(() => {
  const root = document.querySelector("#personal");
  const part = name => document.getElementById("personal-" + name);
  const route = "/api/my-lessons";
  const details = part("details");
  const practice = document.querySelector("#extra-practice");
  const retry = part("retry");
  const refresh = part("refresh");
  const start = part("open");
  const errorLine = part("error");
  let current, timer, busy = false, polling = false, refreshPending = false;

  // Пока нет урока, можно заниматься по общему курсу. Не мешаем ручному выбору.
  let practiceChosen = false;
  practice.addEventListener("click", () => { practiceChosen = true; });
  function offerPractice(needed) {
    if (!practiceChosen && location.hash !== "#outline-title" && !practice.contains(document.activeElement)) {
      practice.open = needed;
    }
  }

  function setText(el, value) {
    if (el.textContent !== value) el.textContent = value;
  }

  async function activities() {
    if (!details.open || !current) return;
    const { id, solved } = current;
    const list = part("tasks");
    const loading = part("loading");
    list.replaceChildren();
    loading.textContent = "Loading activities…";
    try {
      const lesson = await api(route + "/" + id);
      if (current?.id !== id || current.solved !== solved) return;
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
      if (current?.id !== id || current.solved !== solved) return;
      loading.textContent = error.message + " ";
      const again = document.createElement("button");
      again.textContent = "Retry";
      again.onclick = activities;
      loading.append(again);
    }
  }

  function show({ lessons, status, next_status: next, profile_level: level, needs_profile: needsProfile }) {
    const item = needsProfile ? null : lessons?.[0];
    const changed = current?.id !== item?.id || current?.total !== item?.total ||
      JSON.stringify(current?.words) !== JSON.stringify(item?.words);
    const progressChanged = current?.solved !== item?.solved;
    current = item;
    offerPractice(!item && !needsProfile);
    part("library").hidden = !item;
    start.hidden = !item;
    part("profile").hidden = !needsProfile;
    part("progress").parentElement.hidden = !item;
    part("label").textContent = level ? "Personal lesson · " + level : "Personal lesson";
    let note = "";
    if (item) {
      setText(part("topic"), item.topic);
      part("caption").textContent = item.grammar + " · " + item.words.length + (item.words.length === 1 ? " word" : " words");
      part("progress").max = item.total;
      part("progress").value = item.solved;
      part("count").textContent = item.solved + " of " + item.total + " complete";
      start.href = "lesson.html?personal=" + item.id;
      start.querySelector("span").textContent = item.solved ? "Continue lesson" : "Start lesson";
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
      }
      if (changed || progressChanged) activities();
      if (next === "failed") note = "We couldn’t prepare your next lesson. You can keep studying this one.";
    } else if (needsProfile) {
      setText(part("topic"), "What do you love?");
      part("caption").textContent = "Tell us about your interests and goals so we can prepare your first lesson.";
    } else if (status === "generating") {
      setText(part("topic"), "Preparing your lesson");
      part("caption").textContent = "We’re choosing words and activities for your level.";
      note = "This may take a few minutes. You can leave this page.";
    } else {
      setText(part("topic"), "Your personal lesson");
      part("caption").textContent = status === "failed"
        ? "We couldn’t prepare your lesson. Please try again."
        : "Your lesson isn’t available yet.";
      refresh.hidden = status !== "empty";
    }

    root.classList.toggle("preparing", !needsProfile && !item && status === "generating");
    setText(part("state"), note);
    retry.hidden = needsProfile || (item ? next : status) !== "failed";
    retry.classList.toggle("primary", !item);
    root.hidden = false;
  }

  // ensure запускает первый урок один раз. Для проверки готовности достаточно GET.
  async function update(action = "ensure") {
    if (busy) {
      if (action === "ensure") refreshPending = true;
      return;
    }
    busy = true;
    refreshPending = false;
    clearTimeout(timer);
    retry.disabled = refresh.disabled = true;
    errorLine.hidden = refresh.hidden = true;
    try {
      const path = action === "ensure" ? route + "/ensure" : route;
      const payload = await api(path, { method: action === "poll" ? "GET" : "POST" });
      polling = false;
      if (!payload.can_generate) {
        offerPractice(true);
        root.hidden = true;
        return;
      }
      polling = !payload.needs_profile && (payload.status === "generating" || payload.next_status === "generating");
      show(payload);
    } catch (error) {
      offerPractice(!current);
      if (root.hidden && [404, 405].includes(error.status)) return;
      root.hidden = false;
      errorLine.textContent = error.message;
      errorLine.hidden = false;
      refresh.hidden = !retry.hidden;
    } finally {
      busy = false;
      retry.disabled = refresh.disabled = false;
      if (!document.hidden) {
        if (refreshPending) update();
        else if (polling) timer = setTimeout(() => update("poll"), 5000);
      }
    }
  }

  details.ontoggle = activities;
  retry.onclick = () => update("retry");
  refresh.onclick = () => update();
  // При возврате из bfcache api.js перезагружает страницу и ensure запускается заново.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else update();
  });
  update();
})();
