function showWords(list, words) {
  for (const { word, meaning } of words) {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    term.lang = "en";
    term.textContent = word;
    const translation = document.createElement("dd");
    translation.textContent = meaning;
    row.append(term, translation);
    list.append(row);
  }
}

async function loadVocabulary() {
  const status = document.querySelector("#status");
  try {
    const words = await api("/api/vocabulary");
    showWords(document.querySelector("#learned"), words.learned);
    showWords(document.querySelector("#upcoming"), words.upcoming);
    status.hidden = true;
    document.querySelector("#vocabulary").hidden = false;
  } catch (error) {
    status.setAttribute("role", "alert");
    status.textContent = "Не удалось загрузить словарь. Обнови страницу.";
  }
}

loadVocabulary();
