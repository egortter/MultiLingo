// Studio is a local visual layer. The app still handles all keyboard, pointer
// and network events. Watch the resulting state instead of simulating clicks.
(() => {
  const active = document.querySelector("#site-header nav [aria-current]");
  if (active) {
    const nav = active.parentElement;
    if (nav.scrollWidth > nav.clientWidth) {
      nav.scrollLeft = active.offsetLeft - nav.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
    }
  }

  function animate(element, from, duration = 180) {
    if (!element?.animate || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    element.animate([from, { transform: "none", opacity: 1 }], { duration, easing: "ease-out" });
  }

  const flip = document.querySelector(".review #flip");
  if (flip) {
    const word = flip.querySelector("#word");
    const prompt = flip.querySelector(".prompt");
    const changes = new MutationObserver(records => {
      if (records.some(record => record.target === word)) {
        animate(prompt, { transform: "translateY(12px)", opacity: .35 });
      } else {
        const angle = flip.getAttribute("aria-expanded") === "true" ? -50 : 50;
        animate(prompt, { transform: `perspective(680px) rotateY(${angle}deg)`, opacity: .3 }, 230);
      }
    });
    changes.observe(flip, { attributes: true, attributeFilter: ["aria-expanded"] });
    changes.observe(word, { childList: true });
  }

  const message = document.querySelector(".blast #message");
  if (message) {
    new MutationObserver(() => {
      if (message.dataset.state === "miss") {
        // The tray sits to the right of the words on wide screens.
        if (message.firstChild?.nodeType === Node.TEXT_NODE && message.textContent.endsWith("Choose one below.")) {
          message.firstChild.data = message.textContent.replace("Choose one below.", "Choose one from the tray.");
        }
        const gap = document.querySelector(".blast-slot[aria-pressed=true] .gap");
        animate(gap, { transform: "translateX(5px) rotate(8deg)" });
      } else if (message.dataset.state === "hit") {
        animate(document.getElementById("score"), { transform: "scale(1.13)" });
      }
    }).observe(message, { childList: true });
  }

  // selection.js loads asynchronously. Its live region already follows the
  // selected word, including when a previous save finishes after a new selection.
  function watchMenu() {
    const menu = document.querySelector(".selection-menu");
    if (!menu) return;
    const save = menu.querySelector("[data-action=save]");
    const label = save.querySelector("span");
    const original = label.textContent;
    const note = menu.querySelector(".selection-note");
    let lastFailure;
    function refresh() {
      const status = note.textContent;
      let state = "";
      if (save.disabled && status.startsWith("Saving “")) state = "saving";
      else if (save.disabled && ["Word saved", "Already in your dictionary"].includes(status)) state = "saved";
      else if (!save.disabled && status && (menu.dataset.save === "saving" || status === lastFailure)) state = "retry";
      lastFailure = state === "retry" ? status : null;
      menu.dataset.save = state;
      label.textContent = { saving: "Saving…", saved: "Saved", retry: "Retry" }[state] || original;
    }
    new MutationObserver(refresh).observe(note, { childList: true });
    refresh();
  }
  if (document.readyState === "complete") watchMenu();
  else window.addEventListener("load", watchMenu, { once: true });
})();
