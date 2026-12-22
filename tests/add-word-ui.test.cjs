// Node 24 + jsdom. Все запросы и микрофон имитируются внутри теста.
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync, existsSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");
const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const html = readFileSync(path.join(dir, "vocabulary.html"), "utf8");
const url = "/api/vocabulary";
const tick = () => new Promise(resolve => setImmediate(resolve));
const card = word => ({ word, meaning: "Meaning of " + word, translation: "Перевод " + word });

async function page(t, { permission = () => {}, recorder = true } = {}) {
  const virtualConsole = new VirtualConsole();
  const calls = [], saves = [], audio = [], errors = [], devices = [];
  virtualConsole.on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(html, { url: "https://multilingo.test/vocabulary.html", runScripts: "outside-only", virtualConsole });
  const w = dom.window;
  t.after(() => {
    w.close();
    assert.deepEqual(errors, []);
  });
  const $ = id => w.document.getElementById(id);
  const input = $("new-word");
  const type = value => {
    assert.ok(!input.disabled && !input.readOnly);
    input.value = value;
    input.dispatchEvent(new w.Event("input", { bubbles: true }));
  };
  const cards = [];
  w.api = async (endpoint, { method = "GET", body } = {}) => {
    if (method === "POST" && endpoint === url + "/details") {
      return { ...card(body.word), example: { en: "A test.", ru: "Тест." } };
    }
    calls.push({ method, endpoint, body: body && JSON.parse(JSON.stringify(body)) });
    if (method === "GET" && endpoint === url) return { cards: structuredClone(cards), relatives: [] };
    if (method === "POST" && endpoint === url) {
      const result = Promise.withResolvers();
      saves.push(result);
      const added = await result.promise;
      const item = card(body.text);
      if (added) cards.push(item);
      return { added, card: item };
    }
    errors.push(method + " " + endpoint);
    throw new Error("Неизвестный запрос");
  };

  const tracks = [1, 2].map(() => ({ stopped: false, stop() { this.stopped = true; } }));
  w.navigator.mediaDevices = { async getUserMedia() {
    await permission();
    return { getTracks: () => tracks };
  } };
  w.isSecureContext = true;
  w.MediaRecorder = class {
    static isTypeSupported() { return true; }
    constructor(stream) {
      this.stream = stream;
      this.state = "inactive";
      this.mimeType = "audio/webm";
      devices.push(this);
    }
    start() { this.state = "recording"; }
    stop() {
      this.state = "inactive";
      // Как у реального устройства, последний фрагмент и stop приходят позже.
      queueMicrotask(() => {
        this.ondataavailable?.({ data: new w.Blob([new Uint8Array(4096)], { type: this.mimeType }) });
        this.onstop?.();
      });
    }
  };
  if (!recorder) delete w.MediaRecorder;
  w.fetch = (endpoint, options) => {
    const response = Promise.withResolvers();
    // Отвечаем даже после abort, чтобы проверить защиту от устаревшего ответа.
    audio.push({ endpoint, ...options, finish(text, status = 200) {
      response.resolve({ ok: status === 200, status, json: async () => ({ text }) });
    } });
    return response.promise;
  };

  for (const file of ["paging.js", "vocabulary.js", "add-word.js"]) {
    assert.ok(w.document.querySelector('script[src="src/' + file + '"]'));
    const src = path.join(dir, "src", file);
    runInContext(readFileSync(existsSync(src) ? src : path.join(dir, file), "utf8"),
      dom.getInternalVMContext(), { filename: file });
  }
  await tick();
  assert.deepEqual(calls.shift(), { method: "GET", endpoint: url, body: undefined });
  assert.ok($("word-editor").hidden);
  $("open-add").click();
  assert.ok(!$("word-editor").hidden);
  assert.equal(w.document.activeElement, input);
  assert.equal($("word-status").getAttribute("role"), "status");
  const mic = async () => { $("word-mic").click(); await tick(); };
  const submit = async () => { $("save-word").click(); await tick(); };
  return { w, $, input, type, mic, submit, calls, saves, audio, devices, tracks };
}

for (const [raw, word] of [["  Journey!  ", "journey"], ["Don’t", "don't"], ["Well-known", "well-known"]]) {
  test("Нормализация и однократное сохранение слова " + raw, async t => {
    const { w, $, type, submit, calls, saves } = await page(t);
    type(raw);
    await submit();
    $("word-form").dispatchEvent(new w.Event("submit", { bubbles: true, cancelable: true }));
    await tick();
    assert.deepEqual(calls, [{ method: "POST", endpoint: url, body: { text: word } }]);
    saves[0].resolve(true);
    await tick();
    assert.deepEqual(calls.slice(1), [{ method: "GET", endpoint: url, body: undefined }]);
    assert.equal($("words").rows[0].dataset.word, word);
    assert.ok($("word-editor").hidden);
    assert.equal($("word-status").closest("[hidden]"), null);
    assert.ok($("word-status").textContent.trim());
  });
}

test("Пустой ввод и фраза не уходят на сервер", async t => {
  const { $, type, submit, calls } = await page(t);
  for (const raw of ["", "   ", "good morning"]) {
    type(raw);
    await submit();
    assert.ok(!$("word-editor").hidden);
    assert.deepEqual(calls, []);
  }
});

test("Ошибка оставляет введённое слово, повтор сообщает о дубликате", async t => {
  const { $, input, type, submit, saves } = await page(t);
  type("calm");
  await submit();
  saves[0].reject(new Error("Сервис недоступен"));
  await tick();
  assert.ok(!$("word-editor").hidden);
  assert.equal(input.value, "calm");
  await submit();
  saves[1].resolve(false);
  await tick();
  assert.match($("word-status").textContent, /already/i);
  assert.equal($("word-status").closest("[hidden]"), null);
});

test("Запись отправляется на распознавание, сохранение требует подтверждения", async t => {
  const { w, input, mic, submit, devices, audio, tracks, calls, saves } = await page(t);
  await mic();
  assert.equal(devices[0].state, "recording");
  assert.equal(audio.length, 0);
  await mic();
  assert.ok(tracks.every(track => track.stopped));
  assert.equal(audio.length, 1);
  assert.equal(audio[0].endpoint, "/api/speaking/transcribe");
  assert.equal(audio[0].method, "POST");
  assert.ok(audio[0].body instanceof w.Blob && audio[0].body.size > 0);
  audio[0].finish("London.");
  await tick();
  assert.equal(input.value, "london");
  assert.deepEqual(calls, []);
  await submit();
  assert.deepEqual(calls, [{ method: "POST", endpoint: url, body: { text: "london" } }]);
  saves[0].resolve(true);
  await tick();
});

test("Недоступный микрофон не мешает писать и сохранять", async t => {
  const permission = () => { throw new DOMException("Нет доступа", "NotAllowedError"); };
  const { type, mic, submit, devices, audio, calls, saves } = await page(t, { permission });
  await mic();
  assert.equal(devices.length, 0);
  assert.equal(audio.length, 0);
  type("quiet");
  await submit();
  assert.deepEqual(calls, [{ method: "POST", endpoint: url, body: { text: "quiet" } }]);
  saves[0].resolve(true);
  await tick();
});

test("Сбой записи освобождает дорожки и не отправляет звук", async t => {
  const { type, mic, devices, tracks, audio, input } = await page(t);
  await mic();
  devices[0].onerror({ error: new Error("Запись прервана") });
  devices[0].onstop?.();
  await tick();
  assert.ok(tracks.every(track => track.stopped));
  assert.equal(audio.length, 0);
  type("apple");
  assert.equal(input.value, "apple");
});

for (const stage of ["запрос доступа", "запись", "распознавание"]) {
  test("Отмена на этапе «" + stage + "» освобождает микрофон и сохраняет новый ввод", async t => {
    const access = Promise.withResolvers();
    const { $, type, input, mic, devices, tracks, audio, calls } = await page(t, { permission: () => access.promise });
    if (stage !== "запрос доступа") access.resolve();
    await mic();
    if (stage !== "запрос доступа") assert.equal(devices[0].state, "recording");
    if (stage === "распознавание") await mic();
    $("cancel-word").click();
    assert.ok($("word-editor").hidden);
    $("open-add").click();
    type("apple");
    if (stage === "запрос доступа") access.resolve();
    if (stage === "распознавание") audio[0].finish("London.");
    await tick();
    assert.ok(tracks.every(track => track.stopped));
    assert.equal(audio.length, stage === "распознавание" ? 1 : 0);
    assert.equal(input.value, "apple");
    assert.deepEqual(calls, []);
  });
}

test("Без MediaRecorder доступен ручной ввод", async t => {
  const { $, type, submit, saves, devices } = await page(t, { recorder: false });
  assert.ok($("word-mic").hidden || $("word-mic").disabled);
  type("book");
  await submit();
  assert.equal(saves.length, 1);
  assert.equal(devices.length, 0);
  saves[0].resolve(true);
  await tick();
});

test("Через 5 секунд запись останавливается, фразу можно исправить вручную", async t => {
  const { w, mic, input, tracks, audio, submit, type, calls, saves } = await page(t);
  const later = w.setTimeout.bind(w);
  let stop;
  w.setTimeout = (fn, ms) => ms === 5000 ? (stop = fn, 42) : later(fn, ms);
  await mic();
  stop();
  await tick();
  assert.ok(tracks.every(track => track.stopped));
  assert.equal(audio.length, 1);
  audio[0].finish("A Station.");
  await tick();
  assert.equal(input.value, "a station");
  await submit();
  assert.deepEqual(calls, []);
  type("station");
  await submit();
  assert.equal(saves.length, 1);
  saves[0].resolve(true);
  await tick();
});

test("Ручной ввод важнее запоздалого распознавания", async t => {
  const { type, mic, input, audio, calls } = await page(t);
  await mic();
  await mic();
  type("apple");
  assert.ok(audio[0].signal.aborted);
  audio[0].finish("Ever.");
  await tick();
  assert.equal(input.value, "apple");
  assert.deepEqual(calls, []);
});

test("При ошибке распознавания остаётся введённое слово", async t => {
  const { $, type, mic, input, audio, calls } = await page(t);
  type("pen");
  await mic();
  await mic();
  audio[0].finish("", 422);
  await tick();
  assert.equal(input.value, "pen");
  assert.ok(!$("save-word").disabled);
  assert.match($("word-status").textContent, /recognize/);
  assert.deepEqual(calls, []);
});

test("При уходе со страницы запись отменяется без отправки", async t => {
  const { w, mic, tracks, audio } = await page(t);
  await mic();
  w.dispatchEvent(new w.Event("pagehide"));
  await tick();
  assert.ok(tracks.every(track => track.stopped));
  assert.deepEqual(audio, []);
});
