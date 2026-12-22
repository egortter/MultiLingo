// Все страницы и API отдаются одним FastAPI. Адрес сервера в коде не нужен.
async function api(path, { method = "GET", body } = {}) {
  const options = { method };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Сервер недоступен. Проверь, что app.py запущен.");
  }
  const result = await response.json();
  if (!response.ok) {
    const message = typeof result.detail === "string" ? result.detail : "Проверь данные формы.";
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return result;
}

function progressText(progress) {
  return `Попыток — ${progress.attempts} · Верных ответов — ${progress.correct} · Решено заданий — ${progress.solved}`;
}
