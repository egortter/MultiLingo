// Сводка и календарь приходят от сервера для текущего сеанса.
(() => {
  const $ = id => document.getElementById(id);
  const number = value => Number.isFinite(value)
    ? value.toLocaleString("en-US", { maximumFractionDigits: 1 }) : "—";
  const percent = value => Number.isFinite(value) ? number(value) + "%" : "—";
  const streak = days => Number.isFinite(days) ? days + (days === 1 ? " day" : " days") : "—";
  const utc = (date, options) => date.toLocaleString("en-GB", { ...options, timeZone: "UTC" });
  const calendar = { day: "numeric", month: "short" };
  const labels = { attempts: "Attempts", time: "Study time", accuracy: "Accuracy" };
  const format = { attempts: number, time: duration, accuracy: percent };

  // У старых попыток 0 означает, что время не записывалось.
  function duration(seconds) {
    if (!Number.isFinite(seconds) || seconds <= 0) return "—";
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds / 60) % 60;
    const rest = seconds % 60;
    if (hours) return hours + "h" + (minutes ? " " + minutes + "m" : "");
    return ((minutes ? minutes + "m " : "") + (rest ? rest + "s" : "")).trimEnd();
  }

  function showLevel(level, hasScores) {
    const hasGoals = level.goals_count > 0;
    const hasEstimate = (hasScores || hasGoals) && Number.isFinite(level.level_score);
    $("estimate").textContent = hasEstimate && level.cefr_estimate ? level.cefr_estimate : "—";
    $("level-score").textContent = hasEstimate ? number(level.level_score) + " / 100" : "—";
    $("estimate-note").textContent = hasEstimate
      ? "Multilingo estimates your CEFR level from your practice. This is not a formal test."
      : "Complete a scored exercise to get a CEFR estimate from Multilingo.";
    $("goals").textContent = number(level.goals_count);
    for (const [name, value] of [
      ["mastery", hasGoals ? level.avg_mastery : null],
      ["accuracy", hasScores ? level.avg_accuracy : null],
      ["coverage", hasGoals ? level.coverage : null],
    ]) {
      $(name).textContent = percent(value);
      $(name).parentElement.style.setProperty("--value", (Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : 0) + "%");
    }
  }

  function showSummary(stats) {
    const activities = Object.entries(stats.activities);
    const last = stats.last_activity_at && new Date(stats.last_activity_at);
    $("last-practice").textContent = last && Number.isFinite(last.getTime())
      ? "Last practice · " + utc(last, { ...calendar, year: "numeric", hour: "2-digit", minute: "2-digit" }) + " UTC" : "";
    $("first-step").hidden = Boolean(last || activities.some(([, row]) => row.count > 0));
    $("current-streak").textContent = streak(stats.current_streak_days);
    $("best-streak").textContent = streak(stats.best_streak_days);
    $("week-time").textContent = duration(stats.week_seconds);
    $("month-time").textContent = duration(stats.month_seconds);
    $("all-time").textContent = duration(stats.total_seconds);
    showLevel(stats.level, activities.some(([, row]) => Number.isFinite(row.avg_score_percent)));

    $("activities").replaceChildren();
    $("activities").closest("table").hidden = !activities.length;
    $("empty-activities").hidden = Boolean(activities.length);
    for (const [key, row] of activities) {
      const tr = $("activities").insertRow();
      const name = document.createElement("th");
      name.scope = "row";
      const titles = stats.activity_labels || {};
      name.textContent = Object.hasOwn(titles, key) ? titles[key] || key : key;
      tr.append(name);
      const headers = $("activities").closest("table").tHead.rows[0].cells;
      for (const text of [number(row.count), duration(row.total_seconds), percent(row.avg_score_percent)]) {
        const cell = tr.insertCell();
        cell.textContent = text;
        cell.dataset.label = headers[cell.cellIndex].textContent;
      }
    }
  }

  // score_sum — сумма процентов всех оценённых попыток, а не среднее по занятиям.
  function aggregate(rows) {
    let attempts = 0, time = 0, score = 0, count = 0;
    for (const row of rows) {
      attempts += row.attempts_count;
      time += row.total_seconds;
      score += row.score_sum;
      count += row.score_max_count;
    }
    return { attempts, time, accuracy: count ? score / count : null };
  }

  function showChart(today, rows) {
    const end = Date.parse(today + "T00:00:00Z");
    const days = Array.from({ length: 30 }, (_, i) => {
      const date = new Date(end - (29 - i) * 86400000);
      const key = date.toISOString().slice(0, 10);
      const values = rows.filter(row => row.day === key);
      return { date, key, values, ...aggregate(values) };
    });
    let period = 7, metric = "attempts", selected = days.at(-1);
    const chart = $("chart");

    function selectDay(day, focus) {
      selected = day;
      $("previous-day").disabled = day === days.at(-period);
      $("next-day").disabled = day === days.at(-1);
      for (const button of chart.children) {
        const active = button.dataset.day === day.key;
        button.setAttribute("aria-pressed", String(active));
        button.tabIndex = active ? 0 : -1;
        if (active && focus) button.focus();
      }
      const date = document.createElement("b");
      date.textContent = utc(day.date, { weekday: "short", ...calendar });
      const detail = document.createElement("span");
      detail.textContent = day.attempts
        ? number(day.attempts) + (day.attempts === 1 ? " attempt" : " attempts")
          + " · Time " + duration(day.time) + " · Accuracy " + percent(day.accuracy)
        : "No attempts";
      $("day-detail").replaceChildren(date, detail);
    }

    function draw() {
      const range = days.slice(-period);
      const total = aggregate(range.flatMap(day => day.values));
      for (const button of $("periods").children) {
        button.setAttribute("aria-pressed", String(Number(button.dataset.period) === period));
      }
      for (const button of $("metrics").children) {
        const key = button.dataset.metric;
        button.setAttribute("aria-pressed", String(key === metric));
        button.querySelector("b").textContent = format[key](total[key]);
      }

      const max = metric === "accuracy" ? 100 : Math.max(1, ...range.map(day => day[metric]));
      chart.dataset.period = period;
      chart.dataset.metric = metric;
      chart.setAttribute("aria-label", labels[metric] + " by day, last " + period + " days");
      chart.replaceChildren();
      range.forEach((day, i) => {
        const button = document.createElement("button");
        button.dataset.day = day.key;
        const value = format[metric](day[metric]);
        button.title = utc(day.date, calendar) + " · " + labels[metric] + " " + value;
        button.setAttribute("aria-label", button.title);
        const bar = document.createElement("span");
        const tick = document.createElement("small");
        if (period === 7) {
          tick.textContent = utc(day.date, { weekday: "short" });
          bar.dataset.value = value;
        } else if ((i % 7 === 0 && i < 27) || i === 29) {
          tick.textContent = utc(day.date, calendar);
        }
        if (day[metric] > 0) bar.style.height = Math.min(100, 100 * day[metric] / max) + "%";
        if (value === "—") bar.className = "unrecorded";
        button.append(bar, tick);
        button.onclick = () => selectDay(day, false);
        button.onkeydown = event => {
          const positions = { ArrowLeft: i - 1, ArrowRight: i + 1, End: period - 1, Home: 0 };
          if (!Object.hasOwn(positions, event.key)) return;
          event.preventDefault();
          selectDay(range[positions[event.key]] || day, true);
        };
        chart.append(button);
      });
      selectDay(range.includes(selected) ? selected : days.at(-1), false);
    }

    $("previous-day").onclick = () => selectDay(days[days.indexOf(selected) - 1], false);
    $("next-day").onclick = () => selectDay(days[days.indexOf(selected) + 1], false);
    for (const button of $("periods").children) {
      button.onclick = () => { period = Number(button.dataset.period); draw(); };
    }
    for (const button of $("metrics").children) {
      button.onclick = () => { metric = button.dataset.metric; draw(); };
    }
    draw();
  }

  async function load() {
    $("loading").hidden = false;
    $("load-error").hidden = true;
    try {
      const [stats, daily] = await Promise.all([
        api("/api/v1/stats"), api("/api/v1/stats/daily?days=30"),
      ]);
      showChart(stats.today, daily);
      showSummary(stats);
      $("report").hidden = false;
    } catch {
      $("load-error").hidden = false;
    } finally {
      $("loading").hidden = true;
    }
  }

  $("retry").onclick = load;
  load();
})();
