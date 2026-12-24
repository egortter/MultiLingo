// Общая шапка.
const sections = [
  ["index", "My course", "graduation-cap"],
  ["listening", "Listening", "headphones"],
  ["speaking", "Speaking", "audio-lines"],
  ["vocabulary", "Dictionary", "book-open"],
  ["cards", "Flashcards", "cards"],
  ["games", "Games", "gamepad-2"],
];

function showHeader(page) {
  function current(id) {
    return page === id ? 'aria-current="page"' : "";
  }

  document.querySelector("#site-header").innerHTML = `
    <div class="wrap header-inner">
      <a href="index.html" class="brand" lang="en">
        <img src="assets/logo.svg" alt="" width="43" height="43">Multilingo
      </a>
      <nav aria-label="Course navigation">
        ${sections.map(([id, title, icon]) => `
          <a href="${id}.html" ${current(id)}>
            <img class="icon" src="assets/icons/${icon}.svg" alt="">${title}
          </a>`).join("")}
      </nav>
      <div class="profile-actions">
        <a class="progress-link" href="stats.html" ${current("stats")} aria-label="Progress" title="Progress" hidden>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
               stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
            <path d="M5 19v-5m7 5V5m7 14V9"/>
          </svg>
          <span>Progress</span>
        </a>
        <a class="profile" href="start.html" ${current("start")} aria-label="Profile">
          <img src="assets/avatars/mochi.webp" alt="" width="36" height="36">
          <span>Profile</span>
        </a>
        <a id="signin" class="sign-in" href="auth.html">Sign in</a>
        <button id="logout" type="button" hidden>Sign out</button>
        <p id="account-error" role="alert" hidden></p>
      </div>
    </div>`;
  if (document.readyState === "loading" || typeof getSession !== "function") {
    document.addEventListener("DOMContentLoaded", setupAccount, { once: true });
  } else {
    setupAccount();
  }
}

async function setupAccount() {
  const accountError = document.querySelector("#account-error");
  let session;
  try {
    session = await getSession();
  } catch {
    // При сбое проверки можно открыть страницу входа и повторить запрос.
    return;
  }
  if (session.mode === "anonymous") return goToPage("auth.html#login");
  const onProfile = document.body.dataset.page === "start";
  if (session.mode === "guest") {
    if (onProfile) {
      const note = document.querySelector("#questions #status");
      if (note) note.textContent = "Use made-up details for this demo. Guest profiles are temporary.";
    } else {
      try { showProfileAvatar((await api("/api/me")).avatar); }
      catch { /* Гостевая страница доступна и без портрета. */ }
    }
    return;
  }
  if (session.mode !== "signed") return;
  // В профиле ответ /auth/session может прийти уже после смены аватара.
  if (!onProfile) showProfileAvatar(session.avatar);

  document.querySelector("#signin").hidden = true;
  document.querySelector(".progress-link").hidden = false;
  const logout = document.querySelector("#logout");
  logout.hidden = false;
  logout.onclick = async () => {
    logout.disabled = true;
    accountError.hidden = true;
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch (error) {
      if (error.status !== 401) {
        accountError.textContent = "Couldn’t sign out. Try again.";
        accountError.hidden = false;
        logout.disabled = false;
        return;
      }
    }
    goToPage("auth.html#login");
  };
}

showHeader(document.body.dataset.page);

// Общее меню для всех страниц курса, включая аудирование.
const selectionStyle = document.createElement("link");
selectionStyle.rel = "stylesheet";
selectionStyle.href = "src/selection.css";
const selectionScript = document.createElement("script");
selectionScript.src = "src/selection.js";
document.head.append(selectionStyle, selectionScript);
