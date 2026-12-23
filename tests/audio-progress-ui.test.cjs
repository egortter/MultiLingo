const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const { runInContext } = require("node:vm");
const { JSDOM, VirtualConsole } = require("jsdom");

const dir = process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static");
const source = name => readFileSync(path.join(dir, name), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(t, name) {
  const errors = [];
  const virtualConsole = new VirtualConsole().on("jsdomError", error => errors.push(error.message));
  const dom = new JSDOM(source(name + ".html"), {
    runScripts: "outside-only", url: "https://multilingo.test/" + name + ".html", virtualConsole,
  });
  const w = dom.window;
  t.after(() => { w.close(); assert.deepEqual(errors, []); });
  w.scrollTo = w.HTMLElement.prototype.scrollIntoView = () => {};
  w.HTMLMediaElement.prototype.load = w.HTMLMediaElement.prototype.pause = () => {};
  let now = 0, hidden = false;
  w.performance.now = () => now;
  Object.defineProperty(w.document, "hidden", { get: () => hidden });
  function advance(seconds, background = false) {
    if (hidden !== background) {
      hidden = background;
      w.document.dispatchEvent(new w.Event("visibilitychange"));
    }
    now += seconds * 1000;
  }
  async function start() {
    for (const script of ["api", name]) {
      runInContext(source("src/" + script + ".js"), dom.getInternalVMContext());
    }
    await tick();
  }
  return { w, get: id => w.document.getElementById(id), advance, start };
}

test("Listening считает только время текущего набора до проверки, повтор начинает с нуля", async t => {
  const { w, get, advance, start } = page(t, "listening");
  const attempts = [];
  const sets = ["1-1", "1-2"].map(id => ({
    id, block: "1", number: id, questions: [], statements: Array(7).fill("An answer."),
  }));
  w.fetch = async (url, options) => {
    if (url === "/api/listening") return Response.json(sets);
    const request = Promise.withResolvers();
    attempts.push({ ...request, url, ...JSON.parse(options.body) });
    return request.promise;
  };
  await start();
  const open = id => {
    w.history.replaceState(null, "", "#" + id);
    w.dispatchEvent(new w.Event("hashchange"));
  };
  const fill = () => {
    for (let i = 0; i < 6; i++) get("rows").querySelectorAll(".match")[i].click();
  };
  advance(90);
  get("track").dispatchEvent(new w.Event("timeupdate"));
  advance(60);
  open("1-2");
  advance(30);
  open("1-1");
  advance(240, true);
  advance(7);
  fill();
  get("check").click();
  get("check").click();
  assert.equal(attempts.length, 1);
  assert.equal(attempts[0].url, "/api/listening/1-1/check");
  assert.equal(attempts[0].duration_seconds, 157);
  advance(21);
  attempts[0].reject(new Error("offline"));
  await tick();
  advance(2);
  get("check").click();
  assert.equal(attempts[1].duration_seconds, 159);
  attempts[1].resolve(Response.json({ score: 6, total: 6, correct: attempts[1].answers }));
  await tick();
  advance(20);
  get("retry").click();
  advance(4);
  fill();
  get("check").click();
  assert.equal(attempts[2].duration_seconds, 4);
  attempts[2].resolve(Response.json({ score: 6, total: 6, correct: attempts[2].answers }));
  await tick();
});

async function interview(t, reply = () => Response.json({ text: "My answer" })) {
  const { w, get, advance, start } = page(t, "speaking");
  const uploads = [];
  w.fetch = async (url, options) => {
    if (url === "/api/speaking/interviews") {
      return Response.json([{ id: 101, title: "Test", questions: ["What?", "Why?"] }]);
    }
    if (options.method !== "POST") return new Response(null, {status: 503});
    uploads.push(new URL(url, w.location.href));
    return reply(url, options);
  };
  w.URL.createObjectURL = () => "blob:test";
  w.URL.revokeObjectURL = () => {};
  w.navigator.mediaDevices = { getUserMedia: async () => ({ getTracks: () => [] }) };
  w.MediaRecorder = class {
    constructor(stream) { this.stream = stream; }
    start() { this.state = "recording"; }
    stop() {
      advance(8);
      this.ondataavailable({ data: new w.Blob(["speech"], { type: "audio/webm" }) });
      this.onstop();
    }
  };
  await start();
  return { get, advance, uploads };
}

test("Speaking передаёт вопрос и время записи до Stop без ожидания файла", async t => {
  const { get, advance, uploads } = await interview(t);
  get("next").click();
  advance(3);
  get("record").click();
  await tick();
  advance(12);
  get("record").click();
  await tick();
  assert.equal(uploads.length, 1);
  assert.equal(uploads[0].pathname, "/api/speaking/transcribe");
  assert.deepEqual(Object.fromEntries(uploads[0].searchParams), {
    variant_id: "101", number: "2", duration_seconds: "12",
  });
});

test("Speaking проверяет только выбранную запись и показывает отзыв текстом в обоих режимах", async t => {
  const response = Promise.withResolvers();
  const { get, uploads } = await interview(t, (url, options) => {
    if (url === "/api/speaking/feedback") {
      assert.deepEqual(JSON.parse(options.body), { ticket: "ticket" });
      return response.promise.then(data => Response.json(data));
    }
    return Response.json({ text: "Here is my answer.", ticket: "ticket" });
  });
  const check = get("check-transcript");
  assert.equal(check.checked, false);
  check.click();
  get("record").click();
  await tick();
  assert.equal(check.disabled, true);
  get("record").click();
  assert.equal(uploads[0].searchParams.get("ai_check"), "true");
  assert.equal(check.checked, false);
  assert.equal(check.disabled, false);
  get("summary").click();
  const feedback = "82/100 · <b>Good answer</b>";
  response.resolve({ feedback });
  await tick();
  const first = get("answers").firstElementChild;
  assert.ok(first.textContent.includes(feedback));
  assert.equal(first.querySelector("b"), null);
  first.click();
  assert.equal(get("transcript-feedback").textContent, feedback);
  assert.equal(get("transcript-feedback").hidden, false);
  assert.equal(get("heard").textContent, "Here is my answer.");
  get("record").click();
  await tick();
  get("record").click();
  await tick();
  assert.equal(uploads.length, 3);
  assert.equal(uploads[1].pathname, "/api/speaking/feedback");
  assert.equal(uploads[2].searchParams.has("ai_check"), false);
  assert.equal(get("heard").textContent, "Here is my answer.");
  assert.equal(get("transcript-feedback").hidden, true);
});
