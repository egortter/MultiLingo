function showPair({ masked, meaning }) {
  const [before, after] = masked.split("_");
  const gap = document.createElement("span");
  gap.textContent = "_";
  const word = document.createElement("b");
  word.lang = "en";
  word.append(before, gap, after);

  const row = document.createElement("li");
  row.append(word, meaning);
  document.querySelector("#pairs").append(row);
}

async function loadRound() {
  const status = document.querySelector("#status");
  try {
    const round = await api("/api/games/round");
    round.pairs.forEach(showPair);
    const letters = document.querySelector("#letters");
    for (const letter of round.letters) {
      const tile = document.createElement("span");
      tile.textContent = letter;
      letters.append(tile);
    }
    document.querySelector("#clue").textContent = round.clue;
    status.hidden = true;
    document.querySelector("#games").hidden = false;
  } catch (error) {
    status.setAttribute("role", "alert");
    status.textContent = "Не удалось загрузить раунд. Обнови страницу.";
  }
}

loadRound();
