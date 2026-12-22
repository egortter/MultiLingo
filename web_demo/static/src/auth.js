const form = document.querySelector("#auth-form");
const login = document.querySelector("#login");
const password = document.querySelector("#password");
const confirmation = document.querySelector("#confirm-password");
const toggle = document.querySelector("#toggle-password");
const submit = document.querySelector("#submit-auth");
const message = document.querySelector("#auth-message");
const retry = document.querySelector("#retry-auth");
const guestLink = document.querySelector("#guest-link");
const links = document.querySelectorAll(".modes a");
if (location.hostname === "localhost" && location.port === "18761") {
  const note = document.createElement("p");
  note.className = "preview";
  note.textContent = "Проверка входа. Используй вымышленные данные. После остановки теста они удалятся.";
  form.before(note);
  document.querySelector(".postcard-copy").textContent =
    "Придумай отдельный тестовый пароль, который ты больше нигде не используешь.";
  login.autocomplete = "off";
}
let register = false;
let ready = false;
let busy = false;

function tell(text, style = "") {
  message.className = style;
  message.textContent = text;
}

function controls() {
  for (const field of [login, password, toggle, submit]) field.disabled = !ready || busy;
  confirmation.disabled = !ready || busy || !register;
  form.setAttribute("aria-busy", String(busy));
  for (const link of links) link.setAttribute("aria-disabled", String(busy));
}

function visible(show) {
  password.type = confirmation.type = show ? "text" : "password";
  toggle.setAttribute("aria-pressed", String(show));
  toggle.setAttribute("aria-label", show ? "Скрыть пароль" : "Показать пароль");
}

function clearPasswords() {
  password.value = confirmation.value = "";
  visible(false);
}

function showMode() {
  register = location.hash === "#register";
  for (const link of links) {
    if ((link.hash === "#register") === register) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.title = (register ? "Регистрация" : "Вход") + " · Multilingo";
  document.querySelector("#account-title").textContent = register ? "Создай аккаунт" : "С возвращением!";
  document.querySelector("#confirmation").hidden = !register;
  confirmation.required = register;
  if (ready) password.autocomplete = register ? "new-password" : "current-password";
  password.placeholder = register ? "Придумай пароль" : "Введи пароль";
  submit.querySelector("span").textContent = register ? "Создать аккаунт" : "Войти";
  guestLink.href = register ? "start.html" : "index.html";
  guestLink.querySelector("span").textContent = register ? "Посмотреть анкету" : "Продолжить как гость";
  clearPasswords();
  for (const field of [login, password, confirmation]) field.removeAttribute("aria-invalid");
  if (ready) tell(register ? "Выбери псевдоним и пароль от 10 символов. Почта не нужна." : "");
  controls();
}

for (const link of links) link.onclick = event => {
  event.preventDefault();
  if (busy || (link.hash === "#register") === register) return;
  history.replaceState(null, "", link.hash);
  showMode();
};
window.addEventListener("hashchange", () => { if (!busy) showMode(); });
window.addEventListener("pagehide", clearPasswords);
toggle.onclick = () => visible(password.type === "password");

async function enterCourse() {
  const profile = await api("/api/me");
  if (!profile || Array.isArray(profile) || typeof profile !== "object") throw new Error("Нет анкеты");
  goToPage(Object.keys(profile).length ? "index.html" : "start.html");
}

async function checkAccess() {
  retry.hidden = true;
  tell("Проверяем доступ…");
  try {
    const session = await getSession();
    if (session.mode === "signed") return await enterCourse();
    if (session.mode === "guest") {
      login.autocomplete = "off";
      password.autocomplete = confirmation.autocomplete = "off";
      submit.hidden = true;
      guestLink.hidden = document.querySelector("#course-link").hidden = false;
      tell("Сейчас можно заниматься как гость. Это пример формы, вводить пароль пока не нужно.", "preview");
      return;
    }
    ready = true;
    showMode();
  } catch {
    submit.hidden = true;
    retry.hidden = false;
    tell("Не удалось проверить вход. Проверь подключение и попробуй ещё раз.", "problem");
  }
}

function invalid(field, text) {
  field.setAttribute("aria-invalid", "true");
  field.focus();
  tell(text, "problem");
}

form.onsubmit = async event => {
  event.preventDefault();
  if (!ready || busy) return;
  const name = login.value.trim();
  for (const field of [login, password, confirmation]) field.removeAttribute("aria-invalid");
  if (!name) return invalid(login, "Введи логин.");
  if (name.includes("@")) return invalid(login, "Введи псевдоним без адреса почты.");
  if (!password.value) return invalid(password, "Введи пароль.");
  if (register && Array.from(password.value).length < 10) {
    return invalid(password, "Для регистрации нужно не менее 10 символов.");
  }
  if (register && password.value !== confirmation.value) {
    return invalid(confirmation, "Пароли не совпадают. Повтори пароль.");
  }
  busy = true;
  controls();
  tell(register ? "Создаём аккаунт…" : "Входим…");
  try {
    await api(register ? "/api/auth/register" : "/api/auth/login", {
      method: "POST", body: { login: name, password: password.value },
    });
    clearPasswords();
    // Не повторяем создание аккаунта при сбое проверки cookie или загрузки анкеты.
    ready = false;
    const session = await getSession();
    if (session.mode !== "signed") throw new Error("Сеанс не подтверждён");
    if (register) goToPage("start.html");
    else await enterCourse();
  } catch (error) {
    clearPasswords();
    if (!ready) {
      submit.hidden = true;
      retry.hidden = false;
      history.replaceState(null, "", "#login");
      showMode();
      tell("Не удалось открыть профиль. Проверь, что cookie разрешены, и повтори вход.", "problem");
    } else {
      const hints = {
        401: "Неверный логин или пароль.",
        409: "Этот логин уже занят. Попробуй другой.",
        422: "Проверь, что логин и пароль соответствуют требованиям.",
        429: "Слишком много попыток. Попробуй чуть позже.",
        503: register
          ? "Сервер не открыл сеанс. Аккаунт мог сохраниться. Позже попробуй войти с тем же логином."
          : "Не удалось открыть сеанс. Попробуй войти позже.",
      };
      tell(hints[error.status] || "Не удалось связаться с сервером. Попробуй ещё раз.", "problem");
    }
  } finally {
    busy = false;
    controls();
  }
};

form.oninput = event => event.target.removeAttribute("aria-invalid");
retry.onclick = () => {
  submit.hidden = false;
  checkAccess();
};
showMode();
checkAccess();
