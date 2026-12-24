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

  const rules = {
    listening: "Each checked set counts once. Accuracy is the average percentage of correct answers per set.",
    speaking: "Each transcribed interview answer counts once. Study time measures recording time. Scores reflect grammar and meaning. If the check is unavailable, the answer has no score.",
    flashcards: "Each saved card rating counts once. Free practice and self-ratings don’t affect accuracy.",
    minigame_snake: "A completed set or a lost round counts once. Time is estimated from moves. Game points don’t affect accuracy.",
    minigame_wordblast: "Each completed five-word round counts once. Game points don’t affect accuracy.",
    writing: "Short writing needs 20–40 words and an average of at least 70/100 for grammar and meaning. Each graded answer counts once.",
  };

  function showSummary(summary, rows, label, key, today, source) {
    const last = summary.last_day;
    $("last-practice").textContent = last
      ? "Last practice · " + utc(new Date(last + "T00:00:00Z"), { ...calendar, year: "numeric" }) : "";
    $("summary-title").textContent = label + " · All time";
    $("current-streak").textContent = streak(summary.current_streak_days);
    $("best-streak").textContent = streak(summary.best_streak_days);
    const weekStart = new Date(Date.parse(today + "T00:00:00Z") - 6 * 86400000).toISOString().slice(0, 10);
    $("week-time").textContent = duration(aggregate(rows.filter(row => row.day >= weekStart)).time);
    $("month-time").textContent = duration(aggregate(rows).time);
    $("all-time").textContent = duration(summary.total_seconds);
    $("all-attempts").textContent = number(summary.count);
    $("all-accuracy").textContent = percent(summary.avg_score_percent);
    $("active-days").textContent = number(summary.active_days);
    $("scored-count").textContent = number(summary.scored_count);
    $("summary-note").textContent = !summary.count
      ? "No attempts yet." : !summary.scored_count
        ? "No scored attempts yet." : "Accuracy includes scored attempts only.";
    $("practice-rule").textContent = rules[key] || (key === "all" && source === "all"
      ? "Study time includes submitted answers, rated flashcards and completed rounds."
      : "Each checked answer counts as one attempt, including retries.");
  }

  function showBreakdown(stats, select, activityLabels) {
    const body = $("activities");
    body.replaceChildren();
    const entries = Object.entries(stats.activities).sort((a, b) => b[1].total_seconds - a[1].total_seconds);
    body.closest("table").hidden = !entries.length;
    $("empty-activities").hidden = Boolean(entries.length);
    for (const [key, row] of entries) {
      const tr = body.insertRow();
      const name = document.createElement("th");
      name.scope = "row";
      const link = document.createElement("button");
      link.textContent = activityLabels[key] || key;
      link.onclick = () => {
        select(key);
        const desktop = $("types").querySelector('[aria-pressed="true"]');
        const control = getComputedStyle($("types")).display === "none" ? $("type-select") : desktop;
        control.focus({ preventScroll: true });
        control.scrollIntoView?.({ block: "start" });
      };
      name.append(link);
      tr.append(name);
      const headers = body.closest("table").tHead.rows[0].cells;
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

  function showChart(today, rows, scope, state) {
    const end = Date.parse(today + "T00:00:00Z");
    const days = Array.from({ length: 30 }, (_, i) => {
      const date = new Date(end - (29 - i) * 86400000);
      const key = date.toISOString().slice(0, 10);
      const values = rows.filter(row => row.day === key);
      return { date, key, values, ...aggregate(values) };
    });
    let selected = days.find(day => day.key === state.day) || days.at(-1);
    const chart = $("chart");

    function selectDay(day, focus) {
      selected = day;
      state.day = day.key;
      $("previous-day").disabled = day === days.at(-state.period);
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
      const { period, metric } = state;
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
      chart.setAttribute("aria-label", scope + " · " + labels[metric] + " by day, last " + period + " days");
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
      button.onclick = () => { state.period = Number(button.dataset.period); draw(); };
    }
    for (const button of $("metrics").children) {
      button.onclick = () => { state.metric = button.dataset.metric; draw(); };
    }
    draw();
  }

  // Код, условие, счётчик и факт получения приходят из API. Тексты интерфейса — на английском.
  const awards = {
    first_attempt: ["First step", "Complete your first exercise."],
    time_1h: ["One hour in", "Study for one hour."],
    time_10h: ["Ten hours in", "Study for 10 hours."],
    time_100h: ["Century club", "Study for 100 hours."],
    attempts_100: ["A hundred tries", "Complete 100 exercises."],
    attempts_1000: ["A thousand tries", "Complete 1,000 exercises."],
    streak_3: ["On a roll", "Practise 3 days in a row."],
    streak_7: ["A perfect week", "Practise 7 days in a row."],
    streak_30: ["A steady habit", "Practise 30 days in a row."],
    streak_100: ["Unstoppable", "Practise 100 days in a row."],
    speaker_1: ["Speak up", "Record your first interview answer."],
    speaker_10: ["Finding your voice", "Record 10 interview answers."],
    speaker_50: ["Confident speaker", "Record 50 interview answers."],
    vocab_50: ["Word collector", "Complete 50 vocabulary exercises."],
    wordblast_first: ["Word Blast", "Complete a round of Word Blast."],
    snake_first: ["Snake", "Finish a round of Snake."],
    perfect_attempt: ["Spot on", "Score 100% on one exercise."],
    perfect_10: ["Perfect ten", "Score 100% on 10 exercises."],
    totally_wrong: ["Try again", "Finish an exercise with no correct answers."],
    correct_100: ["A hundred right", "Get 100 learning items right."],
    correct_1000: ["A thousand right", "Get 1,000 learning items right."],
    wrong_100: ["Learning from mistakes", "Keep practising through 100 mistakes."],
    early_bird: ["Early bird", "Practise before 07:00 UTC."],
    night_owl: ["Night owl", "Practise from 23:00 UTC."],
    weekend_warrior: ["Weekend practice", "Practise on Saturday or Sunday."],
    all_rounder: ["All-rounder", "Try four different activities."],
    all_types_day: ["A bit of everything", "Try every activity on the same day."],
    profile_complete: ["Ready to learn", "Set your first language, goal and study schedule."],
    first_mastered: ["First milestone", "Master your first learning item."],
    mastered_10: ["Making progress", "Master 10 learning items."],
    mastered_50: ["Mastery", "Master 50 learning items."],
  };

  function timedProgress(seconds) {
    return seconds ? duration(seconds) : "0s";
  }

  function showAwards(items) {
    const earned = items.filter(item => item.unlocked);
    const ratio = item => item.progress.current / item.progress.target;
    const pending = items.filter(item => !item.unlocked).sort((a, b) => ratio(b) - ratio(a));
    const list = $("achievements"), more = $("more-awards");
    const first = [...earned.slice(0, 3), ...pending.slice(0, 3)];
    const rest = [...earned.slice(3), ...pending.slice(3)];
    $("earned").textContent = earned.length + " of " + items.length + " earned";
    list.replaceChildren();
    for (const award of [...first, ...rest]) {
      const { code, unlocked, progress: { current, target } } = award;
      const [title, rule] = Object.hasOwn(awards, code) ? awards[code] : [award.title, award.description];
      const card = document.createElement("li");
      card.className = unlocked ? "unlocked" : "pending";
      const name = document.createElement("h3");
      name.textContent = title;
      const details = document.createElement("p");
      details.textContent = rule;
      const status = document.createElement("span");
      const value = code.startsWith("time_") ? timedProgress : number;
      status.textContent = unlocked ? "Earned" : value(current) + " / " + value(target);
      card.append(name, details, status);
      if (!unlocked) {
        const bar = document.createElement("progress");
        bar.max = target;
        bar.value = current;
        bar.setAttribute("aria-label", title);
        card.append(bar);
      }
      list.append(card);
    }
    function expand(open) {
      Array.from(list.children).slice(first.length).forEach(item => { item.hidden = !open; });
      more.setAttribute("aria-expanded", String(open));
      more.textContent = open ? "Show fewer" : "Show all " + items.length + " achievements";
    }
    more.hidden = !rest.length;
    more.onclick = () => expand(more.getAttribute("aria-expanded") !== "true");
    expand(false);
  }

  function showLevels(textbook) {
    const levels = textbook?.levels || [];
    $("textbook-levels").hidden = !levels.length;
    if (!levels.length) return;
    const sum = key => levels.reduce((total, row) => total + row[key], 0);
    $("textbook-count").textContent = number(sum("completed")) + " of " + number(sum("total")) + " answered";
    const earlier = textbook.legacy_completed || 0;
    $("textbook-legacy").hidden = !earlier;
    $("textbook-legacy").textContent = earlier
      ? number(earlier) + (earlier === 1 ? " earlier answer is" : " earlier answers are")
        + " included here. Only dated attempts appear in your stats."
      : "";
    const links = $("level-links");
    links.replaceChildren();
    for (const { level, completed, total, mistakes } of levels) {
      const link = document.createElement("a");
      link.href = "textbook.html?level=" + encodeURIComponent(level);
      const name = document.createElement("b");
      name.textContent = level;
      const progress = document.createElement("progress");
      progress.max = total || 1;
      progress.value = completed;
      progress.setAttribute("aria-label", level + " questions answered");
      const tally = document.createElement("span");
      tally.textContent = number(completed) + " / " + number(total);
      const status = document.createElement("small");
      status.textContent = mistakes ? number(mistakes) + " to review"
        : completed === total ? "Complete" : completed ? "Continue" : "Start";
      link.append(name, tally, progress, status);
      links.append(link);
    }
  }

  function showReport(stats) {
    const state = { period: 7, metric: "attempts", day: stats.today };
    const types = $("types"), picker = $("type-select"), sources = $("sources");
    const skills = {
      personal: ["vocabulary", "grammar", "reading", "writing"],
      textbook: ["vocabulary", "grammar"],
    };
    $("profile-level").textContent = stats.profile_level || "—";
    const empty = { count: 0, active_days: 0, scored_count: 0, current_streak_days: 0, best_streak_days: 0 };
    const links = Array.from(sources.children);
    for (const button of links) {
      const source = button.dataset.source;
      button.hidden = source !== "all" && !stats.sources?.[source];
      button.onclick = () => {
        const url = new URL(location.href);
        if (source === "all") url.searchParams.delete("source");
        else url.searchParams.set("source", source);
        history.replaceState(history.state, "", url);
        showSource(button);
      };
    }
    sources.hidden = links.filter(button => !button.hidden).length < 2;
    const requested = new URLSearchParams(location.search).get("source");
    showSource(links.find(button => !button.hidden && button.dataset.source === requested) || links[0]);
    showAwards(stats.achievements);

    function showSource(active) {
      const source = active.dataset.source;
      for (const button of links) button.setAttribute("aria-pressed", String(button === active));
      const data = source === "all" ? stats : stats.sources[source];
      const labels = { all: "Overall" };
      const keys = skills[source] || Object.keys(stats.activity_labels);
      for (const key of keys) labels[key] = stats.activity_labels[key] || key;
      const previous = picker.value;
      types.replaceChildren();
      picker.replaceChildren();
      for (const [key, title] of Object.entries(labels)) {
        const button = document.createElement("button");
        button.dataset.type = key;
        button.textContent = title;
        button.onclick = () => select(key);
        types.append(button);
        picker.add(new Option(title, key));
      }
      picker.onchange = () => select(picker.value);
      showBreakdown(data, select, labels);
      showLevels(source === "textbook" ? data : null);
      select(Object.hasOwn(labels, previous) ? previous : "all");

      function select(key) {
        const all = key === "all";
        const summary = all ? data.overall : data.activities[key] || empty;
        const daily = data.daily.filter(row => all || row.activity_type === key);
        for (const button of types.children) {
          button.setAttribute("aria-pressed", String(key === button.dataset.type));
        }
        picker.value = key;
        $("breakdown").hidden = !all;
        $("first-step").hidden = Boolean(data.overall.count) || !all || source === "textbook";
        const title = source === "all" ? labels[key] : active.textContent + (all ? "" : " · " + labels[key]);
        showSummary(summary, daily, title, key, stats.today, source);
        showChart(stats.today, daily, title, state);
      }
    }
  }

  async function load() {
    $("loading").hidden = false;
    $("load-error").hidden = true;
    try {
      showReport(await api("/api/v1/stats"));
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
