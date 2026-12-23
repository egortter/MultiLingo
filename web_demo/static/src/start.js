const questions = document.querySelector("#questions");
const statusLine = document.querySelector("#status");
const save = questions.querySelector('button[type="submit"]');

function setBusy(busy) {
  save.disabled = busy;
  document.querySelector("#take-test").disabled = busy;
}

async function loadProfile() {
  try {
    const profile = await api("/api/me");
    for (const input of questions.querySelectorAll("input")) {
      if (input.type === "checkbox") {
        input.checked = (profile.interests || []).includes(input.value);
      } else if (input.type === "radio") {
        const selected = profile[input.name] || (input.name === "english_level" ? "A1" : null);
        input.checked = selected === input.value;
      } else {
        const value = profile[input.name] || "";
        input.value = input.name === "display_name" && value === "Learner" ? "" : value;
      }
    }
    setBusy(false);
  } catch {
    statusLine.textContent = "We couldn’t load your profile. Reload the page to try again.";
  }
}

questions.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (save.disabled || document.querySelector("#placement").open) return;
  const fields = new FormData(questions);
  const profile = {
    display_name: fields.get("display_name").trim() || "Learner",
    native_language: fields.get("native_language").trim(),
    interests: fields.getAll("interests"),
  };
  for (const name of ["goal", "english_level", "study_frequency"]) {
    if (fields.has(name)) profile[name] = fields.get(name);
  }
  setBusy(true);
  try {
    await api("/api/me", { method: "PUT", body: profile });
    window.location.href = "index.html";
  } catch (error) {
    statusLine.textContent = error.status === 422
      ? "Check your answers and try again."
      : "We couldn’t save your profile. Try again.";
    setBusy(false);
  }
});

const profileReady = loadProfile();
