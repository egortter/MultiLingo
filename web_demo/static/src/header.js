// Общая шапка.
const sections = [
  ["index", "Мой курс", "graduation-cap"],
  ["speaking", "Speaking", "audio-lines"],
  ["vocabulary", "Словарь", "book-open"],
  ["cards", "Карточки", "cards"],
  ["games", "Игры", "gamepad-2"],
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
      <nav aria-label="Разделы курса">
        ${sections.map(([id, title, icon]) => `
          <a href="${id}.html" ${current(id)}>
            <img class="icon" src="assets/icons/${icon}.svg" alt="">${title}
          </a>`).join("")}
      </nav>
      <div class="profile-actions">
        <a class="profile" href="start.html" ${current("start")} aria-label="Анкета знакомства">
          <img src="assets/avatar.svg" alt="" width="36" height="36">
          <span>Анкета</span>
        </a>
        <a id="signin" class="sign-in" href="auth.html">Войти</a>
        <button id="logout" type="button" hidden>Выйти</button>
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
  if (session.mode === "guest" && document.body.dataset.page === "start") {
    const note = document.querySelector("#questions #status");
    if (note) note.textContent = "Для примера используй вымышленные данные. Гостевая анкета временная.";
  }
  if (session.mode !== "signed") return;

  document.querySelector("#signin").hidden = true;
  const logout = document.querySelector("#logout");
  logout.hidden = false;
  logout.onclick = async () => {
    logout.disabled = true;
    accountError.hidden = true;
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch (error) {
      if (error.status !== 401) {
        accountError.textContent = "Не удалось выйти. Попробуй ещё раз.";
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
