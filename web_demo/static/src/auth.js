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
  note.textContent = "Sign-in test. Use made-up details. We’ll delete them when the test ends.";
  form.before(note);
  document.querySelector(".postcard-copy").textContent =
    "Choose a test password you don’t use anywhere else.";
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
  toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");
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
  document.title = (register ? "Sign up" : "Sign in") + " · Multilingo";
  document.querySelector("#account-title").textContent = register ? "Create an account" : "Welcome back!";
  document.querySelector("#confirmation").hidden = !register;
  confirmation.required = register;
  if (ready) password.autocomplete = register ? "new-password" : "current-password";
  password.placeholder = register ? "Create a password" : "Enter your password";
  submit.querySelector("span").textContent = register ? "Create account" : "Sign in";
  guestLink.href = register ? "start.html" : "index.html";
  guestLink.querySelector("span").textContent = register ? "Preview profile questions" : "Continue as a guest";
  clearPasswords();
  for (const field of [login, password, confirmation]) field.removeAttribute("aria-invalid");
  if (ready) tell(register ? "Choose a username and a password with at least 10 characters. No email needed." : "");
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
  if (!profile || Array.isArray(profile) || typeof profile !== "object") throw new Error("Profile unavailable");
  goToPage(Object.keys(profile).some(key => key !== "avatar") ? "index.html" : "start.html");
}

async function checkAccess() {
  retry.hidden = true;
  tell("Checking your sign-in status…");
  try {
    const session = await getSession();
    if (session.mode === "signed") return await enterCourse();
    if (session.mode === "guest") {
      login.autocomplete = "off";
      password.autocomplete = confirmation.autocomplete = "off";
      submit.hidden = true;
      guestLink.hidden = document.querySelector("#course-link").hidden = false;
      tell("You can study as a guest. This form is a preview, so you won’t need a password.", "preview");
      return;
    }
    ready = true;
    showMode();
  } catch {
    submit.hidden = true;
    retry.hidden = false;
    tell("We couldn’t check your sign-in status. Check your connection and try again.", "problem");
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
  if (!name) return invalid(login, "Enter your username.");
  if (name.includes("@")) return invalid(login, "Enter a username without an @ sign.");
  if (!password.value) return invalid(password, "Enter your password.");
  if (register && Array.from(password.value).length < 10) {
    return invalid(password, "Your password must be at least 10 characters long.");
  }
  if (register && password.value !== confirmation.value) {
    return invalid(confirmation, "The passwords don’t match. Enter your password again.");
  }
  busy = true;
  controls();
  tell(register ? "Creating your account…" : "Signing in…");
  try {
    await api(register ? "/api/auth/register" : "/api/auth/login", {
      method: "POST", body: { login: name, password: password.value },
    });
    clearPasswords();
    // Не повторяем создание аккаунта при сбое проверки cookie или загрузки анкеты.
    ready = false;
    const session = await getSession();
    if (session.mode !== "signed") throw new Error("Session unconfirmed");
    if (register) goToPage("start.html");
    else await enterCourse();
  } catch (error) {
    clearPasswords();
    if (!ready) {
      submit.hidden = true;
      retry.hidden = false;
      history.replaceState(null, "", "#login");
      showMode();
      tell("We couldn’t open your profile. Make sure cookies are enabled and sign in again.", "problem");
    } else {
      const hints = {
        401: "Incorrect username or password.",
        409: "That username is taken. Try another one.",
        422: "Check that your username and password meet the requirements.",
        429: "Too many attempts. Try again later.",
        503: register
          ? "We couldn’t sign you in. Your account may have been created. Try signing in later with the same username."
          : "We couldn’t sign you in. Try again later.",
      };
      tell(hints[error.status] || "We couldn’t reach the server. Try again.", "problem");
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
