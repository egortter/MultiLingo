// Страницы и API находятся на одном сервере. Сеансом управляет сервер через cookie.
function goToPage(path) {
  window.location.replace(path);
}

// Не оставляем на экране анкету другого ученика после смены сеанса в соседней вкладке.
let accountEvents;
try {
  if ("BroadcastChannel" in window) {
    accountEvents = new BroadcastChannel("multilingo-auth");
    accountEvents.onmessage = () => window.location.reload();
  }
} catch { /* Вкладки могут быть изолированы настройками браузера. */ }

async function api(path, { method = "GET", body } = {}) {
  const account = path.startsWith("/api/auth/");
  const options = { method, credentials: "same-origin", cache: "no-store", redirect: "error" };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const controller = new AbortController();
  // Служба словаря ждёт до 80 с, сервер закрывает соединение через 85 с.
  const wordRequest = method === "POST" && (path === "/api/vocabulary" || path === "/api/selection/translate");
  const timeout = setTimeout(() => controller.abort(), wordRequest ? 90000 : 15000);
  try {
    let response;
    try {
      response = await fetch(path, { ...options, signal: controller.signal });
    } catch {
      if (wordRequest && controller.signal.aborted) {
        throw new Error(path === "/api/vocabulary"
          ? "Ответ задержался. Проверь словарь перед повторной попыткой."
          : "Перевод задержался. Попробуй ещё раз.");
      }
      throw new Error("Сервер недоступен. Проверь подключение и попробуй ещё раз.");
    }
    if (account && method === "POST" && response.ok) accountEvents?.postMessage("changed");
    if (response.status === 204) return null;
    const result = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401 && !account && document.body.dataset.page !== "auth") {
        goToPage("auth.html#login");
      }
      // Ответ валидатора может содержать введённые поля. Для входа показываем свои подсказки.
      const error = new Error(!account && typeof result?.detail === "string"
        ? result.detail : "Не удалось выполнить запрос.");
      error.status = response.status;
      throw error;
    }
    if (result === null) throw new Error("Сервер вернул неожиданный ответ.");
    return result;
  } finally {
    clearTimeout(timeout);
  }
}

// Только отсутствие маршрута означает, что запущен прежний учебный пример.
async function getSession() {
  try {
    const session = await api("/api/auth/session");
    if (session?.authenticated !== true) throw new Error("Некорректный сеанс");
    return { mode: "signed" };
  } catch (error) {
    if (error.status === 401) return { mode: "anonymous" };
    if (error.status === 404 || error.status === 405) return { mode: "guest" };
    throw error;
  }
}

// После выхода не показываем сохранённую браузером страницу предыдущего ученика.
window.addEventListener("pageshow", event => {
  if (event.persisted) window.location.reload();
});

function progressText(progress) {
  return `Попыток — ${progress.attempts} · Верных ответов — ${progress.correct} · Решено заданий — ${progress.solved}`;
}

// Только время работы с заданием. Скрыв вкладку или отправив ответ,
// ученик не тратит время на ожидание. Длинные паузы ограничиваем двумя минутами.
function createStudyTimer() {
  let running = false, started = null, elapsed = 0;
  function tick() {
    const now = performance.now();
    if (started !== null) elapsed += Math.min(120000, now - started);
    started = running && !document.hidden ? now : null;
  }
  const events = ["visibilitychange", "keydown", "pointerdown", "scroll"];
  function start() {
    if (running) return;
    running = true;
    tick();
    for (const event of events) document.addEventListener(event, tick, { passive: true });
  }
  function pause() {
    if (running) {
      running = false;
      tick();
      for (const event of events) document.removeEventListener(event, tick);
    }
    return Math.min(3600, Math.ceil(elapsed / 1000));
  }
  return {
    tick, start, pause,
    reset() { pause(); elapsed = 0; },
  };
}
