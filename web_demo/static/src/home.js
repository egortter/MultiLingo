async function loadCourse() {
  const statusLine = document.querySelector("#progress");
  try {
    const lesson = await api("/api/lesson");
    document.querySelector("#topic").textContent = lesson.topic;
    document.querySelector("#lesson-title").textContent = lesson.title;
    document.querySelector(".description").textContent = lesson.description;
    const progress = await api("/api/me/progress");
    statusLine.textContent = progressText(progress);
    if (progress.solved) document.querySelector("#start").textContent = "Пройти ещё раз";
  } catch (error) {
    statusLine.textContent = error.message;
  }
}

loadCourse();
