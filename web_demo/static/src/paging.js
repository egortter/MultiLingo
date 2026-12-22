// Buttons, arrow keys and horizontal swipes use the same bounds checks in move().
function enablePaging(content, controls, move) {
  function onKey(event) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    move(event.key === "ArrowRight" ? 1 : -1);
  }
  content.addEventListener("keydown", onKey);
  controls.addEventListener("keydown", onKey);

  let start;
  content.addEventListener("touchstart", event => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, { passive: true });
  content.addEventListener("touchcancel", () => { start = null; });
  content.addEventListener("touchend", event => {
    const first = start;
    start = null;
    if (!first || event.touches.length || !event.changedTouches.length) return;
    const end = event.changedTouches[0];
    const dx = end.clientX - first.clientX;
    const dy = end.clientY - first.clientY;
    if (Math.abs(dx) < 52 || Math.abs(dx) < 2 * Math.abs(dy)) return;
    if (!window.getSelection().isCollapsed) return;
    if (event.cancelable) event.preventDefault();
    move(dx < 0 ? 1 : -1);
  }, { passive: false });
}
