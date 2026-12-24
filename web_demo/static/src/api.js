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
  const wordRequest = method === "POST" &&
    ["/api/vocabulary", "/api/vocabulary/details", "/api/selection/translate"].includes(path);
  const longRequest = wordRequest || body?.ai_check === true || path === "/api/grammar/feedback";
  const timeout = setTimeout(() => controller.abort(), longRequest ? 90000 : 15000);
  try {
    let response;
    try {
      response = await fetch(path, { ...options, signal: controller.signal });
    } catch {
      if (wordRequest && controller.signal.aborted) {
        if (path === "/api/vocabulary/details") throw new Error("The definition is taking too long. Try again.");
        throw new Error(path === "/api/vocabulary"
          ? "This is taking longer than expected. Check your dictionary before trying again."
          : "The translation is taking too long. Try again.");
      }
      throw new Error("Can’t reach the server. Check your connection and try again.");
    }
    if (account && method === "POST" && response.ok) accountEvents?.postMessage("changed");
    if (response.status === 204) return null;
    const result = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401 && !account && document.body.dataset.page !== "auth") {
        goToPage("auth.html#login");
      }
      // Ответ валидатора может содержать введённые поля. Для входа показываем свои подсказки.
      const messages = {
        401: "Please sign in again.",
        404: "This item is no longer available. Reload the page.",
        409: "This item has changed. Reload the page.",
        422: "Check your answer and try again.",
        429: "Please wait a moment and try again.",
        503: "The service is temporarily unavailable. Try again shortly.",
      };
      const detail = !account && typeof result?.detail === "string" && !/[А-Яа-яЁё]/.test(result.detail);
      const error = new Error(detail ? result.detail : messages[response.status] || "Something went wrong. Please try again.");
      error.status = response.status;
      throw error;
    }
    if (result === null) throw new Error("Unexpected server response. Try again.");
    return result;
  } finally {
    clearTimeout(timeout);
  }
}

// Только имена из каталога могут попасть в адрес картинки.
const avatarLevels = {
  mochi: "A1", sprout: "A1", maple: "A1", glow: "A2",
  misty: "B1", ember: "B2", nova: "C1", halo: "C2",
};

function avatarId(id) {
  return typeof id === "string" && Object.hasOwn(avatarLevels, id) ? id : "mochi";
}

function avatarPath(id) {
  return "assets/avatars/" + avatarId(id) + ".webp";
}

function previewAvatarTheme(id) {
  document.documentElement.dataset.avatar = avatarId(id);
}

function showProfileAvatar(id) {
  previewAvatarTheme(id);
  for (const image of document.querySelectorAll("#site-header .profile img, .personal-art")) {
    image.src = avatarPath(id);
  }
}

// Только отсутствие маршрута означает, что запущен прежний учебный пример.
async function getSession() {
  try {
    const session = await api("/api/auth/session");
    if (session?.authenticated !== true) throw new Error("Invalid session");
    return { mode: "signed", avatar: session.avatar };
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
  return `Attempts · ${progress.attempts} · Correct · ${progress.correct} · Completed · ${progress.solved}`;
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
