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
      <a class="profile" href="start.html" ${current("start")} aria-label="Анкета знакомства">
        <img src="assets/avatar.svg" alt="" width="38" height="38">
        Анкета
        <img class="icon" src="assets/icons/chevron-right.svg" alt="">
      </a>
    </div>`;
}

showHeader(document.body.dataset.page);

// Общее меню для всех страниц курса, включая аудирование.
const selectionStyle = document.createElement("link");
selectionStyle.rel = "stylesheet";
selectionStyle.href = "src/selection.css";
const selectionScript = document.createElement("script");
selectionScript.src = "src/selection.js";
document.head.append(selectionStyle, selectionScript);
