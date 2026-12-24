globalThis.FillwordEngine = (() => {
  const alphabet = "abcdefghijklmnopqrstuvwxyz";

  function vocabulary(cards, size) {
    const pool = new Map();
    for (const card of cards) {
      const raw = typeof card?.word === "string" ? card.word.trim() : "";
      const translation = typeof card?.translation === "string" ? card.translation.trim() : "";
      if (raw.length > size || !/^[a-zA-Z]{3,}$/.test(raw) || !translation || translation === "-") continue;
      const word = raw.toLowerCase();
      if (!pool.has(word)) pool.set(word, {word, translation});
    }
    return [...pool.values()];
  }

  // Первые size строк идут слева направо, остальные — столбцы сверху вниз.
  function write(lines, line, start, text, size) {
    const replace = (s, at, part) => s.slice(0, at) + part + s.slice(at + part.length);
    lines[line] = replace(lines[line], start, text);
    for (let i = 0; i < text.length; i++) {
      const other = (line < size ? size : 0) + start + i;
      lines[other] = replace(lines[other], line % size, text[i]);
    }
  }

  function unique(text, word) {
    return text.indexOf(word) === text.lastIndexOf(word);
  }

  function place(lines, words, word, size, balance, rng, parallel) {
    const board = lines.join(".");
    const found = board.indexOf(word);
    if (found >= 0) {
      // Например, для 'art' внутри 'cart' используем уже готовый отрезок.
      if (found !== board.lastIndexOf(word)) return null;
      return {line: Math.floor(found / (size + 1)), start: found % (size + 1), lines};
    }
    const options = [];
    for (let line = 0; line < lines.length; line++) {
      if (parallel && line >= size) break;
      const preferred = line < size ? balance < 0 : balance > 0;
      for (let start = 0; start + word.length <= size; start++) {
        let i = 0, shared = 0;
        for (; i < word.length; i++) {
          const cell = lines[line][start + i];
          if (cell === word[i]) shared++;
          else if (cell !== ".") break;
        }
        if (i === word.length) {
          options.push({line, start, score: (preferred ? 2 : 0) + shared + rng()});
        }
      }
    }
    options.sort((a, b) => b.score - a.score);
    for (const {line, start} of options) {
      const next = lines.slice();
      write(next, line, start, word, size);
      const text = next.join(".");
      if (unique(text, word) && words.every(entry => unique(text, entry.word))) {
        return {line, start, lines: next};
      }
    }
    return null;
  }

  function fill(lines, words, size, rng) {
    // Новое вхождение может проходить только через заполняемую клетку.
    function creates(line, at, word) {
      const start = line.indexOf(word, at - word.length + 1);
      return start >= 0 && start <= at;
    }

    for (let row = 0; row < size; row++) {
      for (let col = 0; col < size; col++) {
        if (lines[row][col] !== ".") continue;
        const first = Math.floor(rng() * alphabet.length);
        for (let i = 0; i < alphabet.length; i++) {
          write(lines, row, col, alphabet[(first + i) % alphabet.length], size);
          if (!words.some(({word}) => creates(lines[row], col, word) || creates(lines[size + col], row, word))) break;
        }
      }
    }
    return lines.slice(0, size).map(line => line.toUpperCase());
  }

  function build(cards, size, rng = Math.random) {
    if (![8, 10, 12].includes(size)) throw new RangeError("Expected board size 8, 10 or 12");
    const pool = vocabulary(cards, size);
    const limit = {8: 6, 10: 10, 12: 14}[size];
    const target = Math.min(pool.length, limit);
    let best;
    for (let attempt = 0; attempt < 12; attempt++) {
      // Из большого словаря выбираем небольшую случайную часть без повторов.
      const count = Math.min(target * 2, pool.length);
      for (let i = 0; i < count; i++) {
        const j = i + Math.floor(rng() * (pool.length - i));
        [pool[i], pool[j]] = [pool[j], pool[i]];
      }
      const sample = pool.slice(0, attempt % 3 === 0 ? target : count);
      sample.sort((a, b) => b.word.length - a.word.length);
      if (attempt % 3 === 1) sample.splice(0, sample.length - target);
      let lines = Array(size * 2).fill(".".repeat(size));
      const words = [];
      let balance = 0;
      for (const card of sample) {
        // Если длинные слова мешают друг другу, последняя попытка идёт по строкам.
        const match = place(lines, words, card.word, size, balance, rng, attempt === 11);
        if (!match) continue;
        const {line, start} = match;
        lines = match.lines;
        const across = line < size;
        words.push({...card, row: across ? line : start, col: across ? start : line - size,
          direction: across ? "across" : "down"});
        balance += across ? 1 : -1;
        if (words.length === target) break;
      }
      const score = words.length * size * 2 - Math.abs(balance);
      if (!best || score > best.score) best = {lines, words, score};
      if (words.length === target && Math.abs(balance) <= 1) break;
    }
    const rows = fill(best.lines, best.words, size, rng);
    // Даже если все варианты буквы создают повтор, не выдаём неоднозначное задание.
    const text = best.lines.join(".");
    const words = best.words.filter(entry => unique(text, entry.word));
    return {size, rows, words, available: pool.length, limit};
  }

  return {build};
})();
