async function loadSpeaking() {
  const status = document.querySelector("#status");
  try {
    const task = await api("/api/speaking");
    document.querySelector("#situation").textContent = task.situation;
    document.querySelector("#instruction").textContent = task.instruction;
    document.querySelector("#line").textContent = task.line;
    document.querySelector("#example").textContent = task.example;
    status.hidden = true;
    document.querySelector("#speaking").hidden = false;
  } catch (error) {
    status.setAttribute("role", "alert");
    status.textContent = "Не удалось загрузить задание. Обнови страницу.";
  }
}

loadSpeaking();
