function showSection(section, tasks, next) {
  const block = document.createElement("section");
  const heading = document.createElement("h3");
  const count = document.createElement("small");
  const done = tasks.filter(task => task.solved).length;
  count.textContent = `${done} из ${tasks.length}`;
  heading.append(section, count);
  block.append(heading);
  for (const task of tasks) {
    const link = document.createElement("a");
    link.href = "lesson.html?id=" + task.exercise_id;
    const mark = document.createElement("span");
    mark.className = "step";
    mark.textContent = task.solved ? "✓" : task.position;
    if (task.solved) {
      link.className = "solved";
      link.setAttribute("aria-label", task.title + " — выполнено");
    } else if (task === next) {
      link.className = "resume";
      link.setAttribute("aria-label", task.title + " — продолжить отсюда");
    }
    const arrow = document.createElement("img");
    arrow.src = "assets/icons/chevron-right.svg";
    arrow.alt = "";
    link.append(mark, task.title, arrow);
    block.append(link);
  }
  document.querySelector("#outline").append(block);
}

async function loadCourse() {
  const statusLine = document.querySelector("#progress");
  try {
    const tasks = await api("/api/course");
    if (!tasks.length) throw new Error("В курсе пока нет заданий.");
    const sections = new Map();
    tasks.forEach((task, i) => {
      task.position = i + 1;
      if (!sections.has(task.section)) sections.set(task.section, []);
      sections.get(task.section).push(task);
    });
    const next = tasks.find(task => !task.solved);
    const done = tasks.filter(task => task.solved).length;
    const start = document.querySelector("#start");
    start.textContent = !next ? "Пройти ещё раз" : done ? "Продолжить курс" : "Начать курс";
    start.parentElement.href = "lesson.html?id=" + (next || tasks[0]).exercise_id;
    start.parentElement.hidden = false;
    document.querySelector("#topic").textContent = next
      ? `${next.section} · Задание ${next.position} из ${tasks.length}` : "Курс пройден";
    document.querySelector(".description").textContent = next
      ? (done ? next.title : "Подбери слова, разберись с грамматикой, прочитай два текста и напиши о своём хобби.")
      : "Все задания выполнены. Можно повторить любое из них.";
    statusLine.textContent = `Выполнено ${done} из ${tasks.length}`;
    const meter = document.querySelector("#meter");
    meter.max = tasks.length;
    meter.value = done;
    meter.hidden = false;
    for (const [section, items] of sections) showSection(section, items, next);
  } catch (error) {
    statusLine.textContent = error.message;
  }
}

loadCourse();
