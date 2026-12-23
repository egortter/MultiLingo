// Весь взрыв рисуем поверх страницы, за пределами обрезанной рамки поля.
window.WordBlastFX = (() => {
  const tau = 2 * Math.PI;
  const ink = "#22202c";
  const colors = ["#ff6748", "#ffda41", "#68e5ab", "#a58bff", "#53caff"];
  const clamp = t => Math.max(0, Math.min(1, t));
  const easeOut = t => 1 - (1 - clamp(t)) ** 3;
  const motion = window.matchMedia?.("(prefers-reduced-motion: reduce)");
  let canvas, frame;

  function clear() {
    if (!canvas) return;
    cancelAnimationFrame(frame);
    canvas.remove();
    canvas = null;
  }

  // Два неровных контура и смещённая тень, как у печатной иллюстрации.
  function star(ctx, tips, radius, notch, color, line) {
    ctx.beginPath();
    for (let i = 0; i < 2 * tips; i++) {
      const angle = i * Math.PI / tips;
      const r = radius * (i % 2 ? notch : .89 + .11 * Math.cos(i * 4));
      ctx.lineTo(Math.cos(angle) * r, Math.sin(angle) * r);
    }
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
    if (line) {
      ctx.lineWidth = line;
      ctx.stroke();
    }
  }

  function impact(ctx, points, t) {
    if (t >= .59) return;
    const size = 1.12 * easeOut(t / .19) - .12 * easeOut((t - .19) / .16);
    ctx.save();
    ctx.globalAlpha = clamp((.59 - t) / .19);
    ctx.rotate(-.11);
    ctx.scale(size, size * .77);
    // Лучи раскрываются чуть позже вспышки и гаснут до исчезновения надписи.
    ctx.save();
    ctx.globalAlpha = clamp((.44 - t) / .2);
    for (let i = 0; i < 15; i++) {
      const reach = 200 + (90 + (i % 3) * 32) * easeOut(t / .34);
      ctx.rotate(tau / 15);
      ctx.fillStyle = i % 2 ? ink : "#ff8c24";
      ctx.beginPath();
      ctx.moveTo(132, -8);
      ctx.lineTo(reach, 0);
      ctx.lineTo(132, 8);
      ctx.fill();
    }
    ctx.restore();
    ctx.translate(4, 11);
    star(ctx, 15, 234, .59, ink, 7);
    ctx.translate(-4, -11);
    star(ctx, 15, 234, .59, "#ff6748", 7);
    star(ctx, 15, 200, .59, "#ffda41", 0);
    ctx.rotate(.19);
    star(ctx, 12, 144, .62, "#fff6ac", 0);
    ctx.rotate(-.19);
    ctx.scale(1, 1 / .77);
    ctx.font = "900 99px Onest, Arial, sans-serif";
    ctx.textAlign = "center";
    ctx.lineWidth = 12;
    const label = "+" + points;
    ctx.strokeText(label, 3, 40);
    ctx.strokeText(label, 0, 33);
    ctx.fillStyle = "#fffdf3";
    ctx.fillText(label, 0, 33);
    ctx.restore();
  }

  function debris(letters, finale) {
    const count = finale ? 76 : 45;
    return Array.from({ length: letters.length + count }, (_, i) => {
      const letter = letters[i];
      const angle = tau * (letter ? (i + .4) / letters.length : (i + Math.random()) / count);
      const radius = letter ? 330 + 65 * (i % 2) : 180 + Math.random() * 315;
      return {
        letter, color: colors[i % colors.length], shape: i % 3,
        dx: Math.cos(angle) * radius, dy: Math.sin(angle) * radius * .78 - 68,
        spin: (i % 2 ? 1 : -1) * (letter ? .5 + Math.random() : 3 + Math.random() * 6),
        size: letter ? 1 : .52 + Math.random() * .95,
        duration: letter ? .83 : .55 + Math.random() * .45,
      };
    });
  }

  function drawPiece(ctx, p, time) {
    const t = time / p.duration;
    if (t >= 1) return;
    const distance = 1 - (1 - t) ** 2;
    const size = p.size * easeOut(t / .25);
    ctx.save();
    ctx.globalAlpha = clamp((1 - t) * 3);
    ctx.translate(distance * p.dx, distance * p.dy + 148 * t * t);
    ctx.rotate(t * p.spin);
    ctx.scale(size, size);
    ctx.fillStyle = p.color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    if (p.letter) {
      if (ctx.roundRect) ctx.roundRect(-22, -24, 44, 48, 9);
      else ctx.rect(-22, -24, 44, 48);
      ctx.shadowOffsetY = 4;
      ctx.shadowColor = ink;
      ctx.fill();
      ctx.stroke();
      ctx.shadowOffsetY = 0;
      ctx.shadowColor = "transparent";
      ctx.font = "900 31px Onest, Arial, sans-serif";
      ctx.textAlign = "center";
      ctx.fillStyle = ink;
      ctx.fillText(p.letter, 0, 11);
    } else if (p.shape === 0) {
      star(ctx, 4, 19, .34, p.color, 2.5);
    } else {
      if (p.shape === 1) ctx.arc(0, 0, 6, 0, tau);
      else ctx.rect(-4, -10, 8, 20);
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
  }

  function play(row, points, finale) {
    clear();
    if (motion?.matches || document.hidden) return;
    const word = row.querySelector(".blast-word");
    const box = word.getBoundingClientRect();
    const scale = Math.min(1, innerWidth / 570, innerHeight / 460) * (finale ? 1.24 : 1);
    const x = box.left + box.width / 2, y = box.top + box.height / 2;
    // Отодвигаем центр от края экрана, чтобы очки оставались видны на телефоне.
    const cx = Math.max(184 * scale, Math.min(innerWidth - 184 * scale, x));
    const cy = Math.max(136 * scale, Math.min(innerHeight - 136 * scale, y));
    const layer = document.createElement("canvas");
    const ctx = layer.getContext("2d");
    if (!ctx) return;
    canvas = layer;
    const width = Math.min(innerWidth, 1100 * scale);
    const height = Math.min(innerHeight, 940 * scale);
    const left = Math.max(0, Math.min(innerWidth - width, cx - width / 2));
    const top = Math.max(0, Math.min(innerHeight - height, cy - height / 2));
    const ratio = Math.min(devicePixelRatio || 1, 2, Math.sqrt(2000000 / (width * height)));
    layer.className = "blast-fx";
    layer.setAttribute("aria-hidden", "true");
    layer.width = Math.ceil(width * ratio);
    layer.height = Math.ceil(height * ratio);
    Object.assign(layer.style, { left: left + "px", top: top + "px", width: width + "px", height: height + "px" });
    document.body.append(layer);

    const pieces = debris(word.textContent, finale).reverse();
    const start = performance.now();
    function draw(now) {
      const t = clamp((now - start) / (finale ? 1240 : 970));
      if (t === 1) return clear();
      const shift = easeOut(t / .22);
      ctx.clearRect(0, 0, layer.width, layer.height);
      ctx.save();
      ctx.scale(ratio, ratio);
      ctx.translate(x + (cx - x) * shift - left, y + (cy - y) * shift - top);
      ctx.scale(scale, scale);
      ctx.lineJoin = "round";
      if (t < .47) {
        ctx.beginPath();
        ctx.arc(0, 0, 321 * easeOut(t / .47), 0, tau);
        ctx.strokeStyle = "#ffb520";
        ctx.lineWidth = 16 * (1 - t / .47);
        ctx.globalAlpha = 1 - t / .47;
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
      ctx.strokeStyle = ink;
      for (const piece of pieces) drawPiece(ctx, piece, t);
      impact(ctx, points, t);
      ctx.restore();
      frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);
  }

  motion?.addEventListener?.("change", clear);
  document.addEventListener("visibilitychange", () => { if (document.hidden) clear(); });
  window.addEventListener("pagehide", clear);
  window.addEventListener("resize", clear);
  return { play, clear };
})();
