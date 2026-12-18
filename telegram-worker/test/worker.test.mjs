// Offline tests for worker.js (node --test). `fetch` is mocked: zero live network.
import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import worker, { messageToHtml, parseCallbackData } from "../worker.js";

const ENV = {
  TELEGRAM_BOT_TOKEN: "bot-token",
  TELEGRAM_WEBHOOK_SECRET: "s3cret",
  ALLOWED_USER_ID: "42",
  GITHUB_TOKEN: "gh-token",
  GITHUB_REPO: "me/agent-scout",
};

let calls;
let githubRoutes;
const realFetch = globalThis.fetch;

beforeEach(() => {
  calls = [];
  githubRoutes = {};
  globalThis.fetch = async (url, init = {}) => {
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ url: String(url), method: init.method ?? "GET", headers: init.headers, body });
    if (String(url).startsWith("https://api.telegram.org/")) {
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    }
    const key = `${init.method ?? "GET"} ${new URL(url).pathname}`;
    const [status, data] = githubRoutes[key] ?? [404, { message: "Not Found" }];
    return new Response(JSON.stringify(data), { status });
  };
});

afterEach(() => {
  globalThis.fetch = realFetch;
});

const MESSAGE = {
  message_id: 7,
  chat: { id: 1001 },
  text: "AGENT SCOUT — PR #5\nReview PR Diff on GitHub",
  entities: [
    { type: "bold", offset: 0, length: 19 },
    { type: "text_link", offset: 20, length: 24, url: "https://github.com/me/agent-scout/pull/5" },
  ],
};

function update(data, fromId = 42) {
  return { callback_query: { id: "cq1", from: { id: fromId }, data, message: MESSAGE } };
}

function post(body, secret = "s3cret") {
  const headers = { "Content-Type": "application/json" };
  if (secret !== null) headers["X-Telegram-Bot-Api-Secret-Token"] = secret;
  return new Request("https://worker.example/", {
    method: "POST",
    headers,
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
}

const github = () => calls.filter((c) => c.url.startsWith("https://api.github.com/"));
const tg = (method) => calls.filter((c) => c.url.endsWith(`/${method}`));

test("rejects a missing or wrong webhook secret with 401 and does nothing", async () => {
  for (const secret of [null, "wrong", ""]) {
    const res = await worker.fetch(post(update("scout_merge:5"), secret), ENV);
    assert.equal(res.status, 401);
  }
  assert.equal(calls.length, 0);
});

test("ignores non-callback updates and malformed JSON with 200", async () => {
  assert.equal((await worker.fetch(post({ message: { text: "hi" } }), ENV)).status, 200);
  assert.equal((await worker.fetch(post("{not json"), ENV)).status, 200);
  assert.equal(calls.length, 0);
});

test("unauthorized Telegram users get an Unauthorized toast and no GitHub calls", async () => {
  const res = await worker.fetch(post(update("scout_merge:5", 999)), ENV);
  assert.equal(res.status, 200);
  assert.equal(github().length, 0);
  assert.equal(tg("answerCallbackQuery")[0].body.text, "Unauthorized");
});

test("merges an open low-risk PR, edits the message, and sends GitHub headers", async () => {
  githubRoutes["GET /repos/me/agent-scout/pulls/5"] = [
    200,
    { state: "open", title: "feat(scout): add skill `x` [low risk]", labels: [{ name: "risk:low" }] },
  ];
  githubRoutes["PUT /repos/me/agent-scout/pulls/5/merge"] = [200, { merged: true }];

  await worker.fetch(post(update("scout_merge:5")), ENV);

  const put = github().find((c) => c.method === "PUT");
  assert.deepEqual(put.body, { merge_method: "squash" });
  for (const c of github()) {
    assert.equal(c.headers["User-Agent"], "agent-scout-telegram-bot");
    assert.equal(c.headers.Accept, "application/vnd.github+json");
  }
  const edit = tg("editMessageText")[0].body;
  assert.ok(edit.text.endsWith("\n\n✅ <b>Merged PR #5</b>"));
  assert.ok(edit.text.includes('<a href="https://github.com/me/agent-scout/pull/5">'));
  assert.deepEqual(edit.reply_markup.inline_keyboard, []);
  assert.equal(edit.chat_id, 1001);
  assert.equal(edit.message_id, 7);
});

test("refuses to merge risk:medium / risk:high labeled or closed PRs", async () => {
  const cases = [
    { state: "open", title: "t", labels: [{ name: "risk:medium" }] },
    { state: "open", title: "t", labels: [{ name: "Risk:High" }] },
    { state: "open", title: "feat(scout): add mcp `y` [medium risk]", labels: [] },
    { state: "closed", title: "t", labels: [] },
  ];
  for (const pr of cases) {
    calls = [];
    githubRoutes["GET /repos/me/agent-scout/pulls/5"] = [200, pr];
    await worker.fetch(post(update("scout_merge:5")), ENV);
    assert.equal(github().filter((c) => c.method === "PUT").length, 0, JSON.stringify(pr));
    assert.equal(tg("editMessageText").length, 0);
    assert.equal(tg("answerCallbackQuery")[0].body.show_alert, true);
  }
});

test("close shows four reason buttons; label applies reject:<reason>", async () => {
  githubRoutes["PATCH /repos/me/agent-scout/pulls/5"] = [200, { state: "closed" }];
  await worker.fetch(post(update("scout_close:5")), ENV);
  assert.deepEqual(github()[0].body, { state: "closed" });
  const edit = tg("editMessageText")[0].body;
  assert.ok(edit.text.endsWith("\n\n🗑️ <b>Closed PR #5</b> — tag reason for weekly reflect:"));
  const buttons = edit.reply_markup.inline_keyboard.flat();
  assert.deepEqual(
    buttons.map((b) => [b.text, b.callback_data]),
    [
      ["Duplicate", "scout_label:5:duplicate"],
      ["Too niche", "scout_label:5:too-niche"],
      ["Low quality", "scout_label:5:low-quality"],
      ["Unsafe", "scout_label:5:unsafe"],
    ],
  );

  calls = [];
  githubRoutes["POST /repos/me/agent-scout/issues/5/labels"] = [200, [{ name: "reject:too-niche" }]];
  await worker.fetch(post(update("scout_label:5:too-niche")), ENV);
  assert.deepEqual(github()[0].body, { labels: ["reject:too-niche"] });
  const labelEdit = tg("editMessageText")[0].body;
  assert.ok(labelEdit.text.endsWith("\n🏷️ Labeled <code>reject:too-niche</code>"));
  assert.deepEqual(labelEdit.reply_markup.inline_keyboard, []);
});

test("invalid reasons and callback data never reach GitHub", async () => {
  for (const data of ["scout_label:5:evil", "scout_merge:0", "scout_merge:5:x", "scout_close:abc", "x"]) {
    await worker.fetch(post(update(data)), ENV);
  }
  assert.equal(github().length, 0);
});

test("GitHub errors become a short alert instead of a crash", async () => {
  githubRoutes["PATCH /repos/me/agent-scout/pulls/5"] = [403, { message: "Resource not accessible" }];
  const res = await worker.fetch(post(update("scout_close:5")), ENV);
  assert.equal(res.status, 200);
  const ans = tg("answerCallbackQuery")[0].body;
  assert.equal(ans.show_alert, true);
  assert.match(ans.text, /HTTP 403: Resource not accessible/);
  assert.equal(tg("editMessageText").length, 0);
});

test("helpers: callback parsing and HTML rebuild escape untrusted text", () => {
  assert.deepEqual(parseCallbackData("scout_label:12:unsafe"), {
    action: "scout_label",
    pr: "12",
    reason: "unsafe",
  });
  assert.equal(parseCallbackData("scout_merge:-1"), null);
  const html = messageToHtml({ text: "a <b> & 🛠️ bold", entities: [{ type: "bold", offset: 12, length: 4 }] });
  assert.equal(html, "a &lt;b&gt; &amp; 🛠️ <b>bold</b>");
});
