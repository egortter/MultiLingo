function showSection(section, tasks, next) {
  const block = document.createElement("section");
  const heading = document.createElement("h3");
  const count = document.createElement("small");
  const done = tasks.filter(task => task.solved).length;
  count.textContent = `${done} of ${tasks.length}`;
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
      link.setAttribute("aria-label", task.title + " — complete");
    } else if (task === next) {
      link.className = "resume";
      link.setAttribute("aria-label", task.title + " — resume here");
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
    if (!tasks.length) throw new Error("This course has no activities yet.");
    const sections = new Map();
    tasks.forEach((task, i) => {
      task.position = i + 1;
      task.section_label ||= task.section;
      if (!sections.has(task.section_label)) sections.set(task.section_label, []);
      sections.get(task.section_label).push(task);
    });
    const next = tasks.find(task => !task.solved);
    const done = tasks.filter(task => task.solved).length;
    const start = document.querySelector("#start");
    start.textContent = !next ? "Start again" : done ? "Continue course" : "Start course";
    start.parentElement.href = "lesson.html?id=" + (next || tasks[0]).exercise_id;
    start.parentElement.hidden = false;
    document.querySelector("#topic").textContent = next
      ? `${next.section_label} · Task ${next.position} of ${tasks.length}` : "Course complete";
    document.querySelector(".description").textContent = next
      ? (done ? next.title : "Practise vocabulary and grammar, read two short texts and write about your hobby.")
      : "You’ve finished all the activities. Choose any one to practise again.";
    statusLine.textContent = `Completed ${done} of ${tasks.length}`;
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

async function showProfileLevel() {
  const chip = document.querySelector("#profile-level");
  try {
    const { english_level = "A1" } = await api("/api/me");
    if (english_level) {
      chip.textContent = english_level;
      chip.hidden = false;
      chip.parentElement.setAttribute("aria-label", "English " + english_level + " · Profile and level test");
    }
  } catch { /* The course still works if the profile is unavailable. */ }
}

showProfileLevel();
