const questions = document.querySelector("#questions");
const statusLine = document.querySelector("#status");
const save = questions.querySelector("button");

async function loadProfile() {
  try {
    const profile = await api("/api/me");
    for (const input of questions.querySelectorAll("input")) {
      if (input.type === "checkbox") {
        input.checked = (profile.interests || []).includes(input.value);
      } else if (input.type === "radio") {
        input.checked = profile[input.name] === input.value;
      } else {
        input.value = profile[input.name] || "";
      }
    }
    save.disabled = false;
  } catch (error) {
    statusLine.textContent = error.message;
  }
}

questions.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (save.disabled) return;
  const fields = new FormData(questions);
  const profile = {
    goal: fields.get("goal"),
    occupation: fields.get("occupation"),
    interests: fields.getAll("interests"),
    hobbies: fields.get("hobbies"),
  };
  save.disabled = true;
  try {
    await api("/api/me", { method: "PUT", body: profile });
    window.location.href = "index.html";
  } catch (error) {
    statusLine.textContent = error.message;
    save.disabled = false;
  }
});

loadProfile();
