const questions = document.querySelector("#questions");
const statusLine = document.querySelector("#status");
const save = questions.querySelector('button[type="submit"]');
const picker = document.querySelector("#avatars");
const saveAvatar = document.querySelector("#save-avatar");
const avatarNote = document.querySelector("#avatar-note");
const levels = Array.from(questions.elements.english_level, input => input.value);
const characters = Object.keys(avatarLevels);
let savedLevel, savedAvatar, preferredAvatar;

function characterName(id) {
  return id[0].toUpperCase() + id.slice(1);
}

// Имена и уровни берём только из встроенного каталога.
document.querySelector("#avatar-options").innerHTML = characters.map(id => `
  <label>
    <input type="radio" name="avatar" value="${id}">
    <span class="avatar-tile">
      <img src="${avatarPath(id)}" alt="" width="68" height="68">
      <span class="avatar-lock" aria-label="Unlocks at ${avatarLevels[id]}">
        <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor"
             stroke-width="1.8" aria-hidden="true">
          <rect x="3" y="7" width="10" height="8" rx="2"/><path d="M5 7V5a3 3 0 0 1 6 0v2"/>
        </svg>${avatarLevels[id]}
      </span>
    </span>
    ${characterName(id)}
  </label>`).join("");

function unlocked(level) {
  const rank = Math.max(0, levels.indexOf(level));
  return characters.filter(id => levels.indexOf(avatarLevels[id]) <= rank);
}

function refreshAvatars() {
  const level = questions.elements.english_level.value || "A1";
  const available = unlocked(level);
  const selected = available.includes(preferredAvatar) ? preferredAvatar : null;
  for (const radio of questions.elements.avatar) {
    radio.disabled = !available.includes(radio.value);
    radio.checked = radio.value === selected;
    radio.setAttribute("aria-label", characterName(radio.value) +
      (radio.disabled ? ", unlocks at " + avatarLevels[radio.value] : ""));
  }
  const portrait = document.querySelector("#avatar-preview");
  previewAvatarTheme(selected);
  portrait.src = avatarPath(selected);
  portrait.alt = characterName(selected || "mochi");
  const count = available.length;
  document.querySelector("#avatar-count").textContent =
    level + " · " + count + " of " + characters.length + " avatars unlocked";
  document.querySelector("#avatar-meter").innerHTML = characters.map((_, i) =>
    i < count ? "<i class='earned'></i>" : "<i></i>").join("");
  const next = characters.find(id => !available.includes(id));
  const previous = unlocked(savedLevel);
  const newlyAvailable = available.filter(id => !previous.includes(id));
  const changed = selected && selected !== savedAvatar;
  saveAvatar.hidden = !changed;
  saveAvatar.textContent = level === savedLevel ? "Save avatar" : "Save & go to course";
  if (changed) {
    avatarNote.textContent = level === savedLevel ? characterName(selected) + " selected"
      : "Save your profile to apply your new level and avatar.";
  } else if (preferredAvatar && !selected) {
    avatarNote.textContent = characterName(preferredAvatar) + " unlocks at " + avatarLevels[preferredAvatar] + ".";
  } else if (newlyAvailable.length) {
    avatarNote.textContent = "New " + (newlyAvailable.length === 1 ? "avatar" : "avatars") +
      " · " + newlyAvailable.map(characterName).join(", ");
  } else {
    avatarNote.textContent = next ? characterName(next) + " unlocks at " + avatarLevels[next] + "."
      : "You’ve unlocked every avatar!";
  }
}

picker.addEventListener("change", event => {
  preferredAvatar = event.target.value;
  refreshAvatars();
});
document.querySelector("#english-level").addEventListener("change", refreshAvatars);

function applyTestLevel(level, avatar) {
  const previous = unlocked(savedLevel);
  const gained = unlocked(level).filter(id => !previous.includes(id));
  const result = document.querySelector("#test-unlock");
  result.hidden = !gained.length;
  result.textContent = gained.length ? "Unlocked · " + gained.map(characterName).join(", ") : "";
  const pending = preferredAvatar !== savedAvatar;
  savedLevel = questions.elements.english_level.value = level;
  savedAvatar = unlocked(level).includes(avatar) ? avatar : null;
  if (!pending) preferredAvatar = savedAvatar;
  showProfileAvatar(savedAvatar);
  refreshAvatars();
}

function setBusy(busy) {
  save.disabled = busy;
  picker.disabled = saveAvatar.disabled = busy;
  document.querySelector("#english-level").disabled = busy;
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
    savedLevel = questions.elements.english_level.value || "A1";
    savedAvatar = preferredAvatar = unlocked(savedLevel).includes(profile.avatar) ? profile.avatar : null;
    refreshAvatars();
    setBusy(false);
  } catch {
    statusLine.textContent = "We couldn’t load your profile. Reload the page to try again.";
  }
}

saveAvatar.addEventListener("click", async () => {
  if (saveAvatar.disabled || saveAvatar.hidden || document.querySelector("#placement").open) return;
  if ((questions.elements.english_level.value || "A1") !== savedLevel) {
    questions.requestSubmit(save);
    return;
  }
  const avatar = questions.elements.avatar.value;
  setBusy(true);
  avatarNote.textContent = "Saving…";
  try {
    // Быстрая смена портрета не отправляет черновик анкеты и не меняет урок.
    await api("/api/me", { method: "PUT", body: { avatar } });
    savedAvatar = avatar;
    showProfileAvatar(avatar);
    refreshAvatars();
    avatarNote.textContent = characterName(avatar) + " is now your avatar.";
  } catch (error) {
    avatarNote.textContent = error.status === 422 ? "Check your level and try again."
      : "Couldn’t save your avatar. Try again.";
  } finally {
    setBusy(false);
  }
});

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
  if (fields.has("avatar") && fields.get("avatar") !== savedAvatar) profile.avatar = fields.get("avatar");
  setBusy(true);
  try {
    await api("/api/me", { method: "PUT", body: profile });
    window.location.href = "index.html";
  } catch (error) {
    statusLine.textContent = error.status === 422
      ? "Check your answers and try again."
      : "We couldn’t save your profile. Try again.";
    if (!saveAvatar.hidden) avatarNote.textContent = statusLine.textContent;
    setBusy(false);
  }
});

setBusy(true);
const profileReady = loadProfile();
// Шапку вставляет отложенный скрипт. Ответ может прийти до его выполнения.
document.addEventListener("DOMContentLoaded", () => {
  profileReady.then(() => showProfileAvatar(savedAvatar));
}, { once: true });
