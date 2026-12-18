/**
 * Agent Scout — Telegram callback bot (Cloudflare Worker, zero dependencies).
 *
 * Handles the inline buttons sent by `send_telegram_pr_alert` in
 * src/scout/pipeline/propose.py:
 *   scout_merge:<pr>            squash-merge a LOW-risk PR
 *   scout_close:<pr>            close a PR, then offer rejection-reason buttons
 *   scout_label:<pr>:<reason>   add `reject:<reason>` (read by the weekly reflect run)
 *
 * Secrets (set with `wrangler secret put`, never in wrangler.toml):
 *   TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET, ALLOWED_USER_ID, GITHUB_TOKEN, GITHUB_REPO
 */

export const REJECT_REASONS = ["duplicate", "too-niche", "low-quality", "unsafe"];
const BLOCKED_RISK_LABELS = ["risk:medium", "risk:high"];
const GITHUB_API = "https://api.github.com";
const PR_NUMBER_RE = /^[1-9]\d{0,9}$/;
const REPO_RE = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

export function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Rebuilds Telegram-HTML from a received message's plain text + entities, so editing the
 * message keeps the original bold text and the "Review PR Diff" link. Offsets are UTF-16
 * code units, which is exactly how JavaScript strings index. Overlapping/nested entities
 * are skipped (the text inside them is still kept, just unformatted).
 */
export function messageToHtml(message) {
  const text = String(message?.text ?? "");
  const entities = [...(message?.entities ?? [])].sort((a, b) => a.offset - b.offset);
  let out = "";
  let pos = 0;
  for (const ent of entities) {
    if (ent.offset < pos || ent.offset + ent.length > text.length) continue;
    const inner = escapeHtml(text.slice(ent.offset, ent.offset + ent.length));
    let wrapped;
    switch (ent.type) {
      case "bold":
        wrapped = `<b>${inner}</b>`;
        break;
      case "italic":
        wrapped = `<i>${inner}</i>`;
        break;
      case "code":
        wrapped = `<code>${inner}</code>`;
        break;
      case "text_link":
        wrapped = `<a href="${escapeHtml(ent.url)}">${inner}</a>`;
        break;
      default:
        continue; // unknown type: leave the text to be emitted as plain text
    }
    out += escapeHtml(text.slice(pos, ent.offset)) + wrapped;
    pos = ent.offset + ent.length;
  }
  return out + escapeHtml(text.slice(pos));
}

export function parseCallbackData(data) {
  const parts = String(data ?? "").split(":");
  const [action, pr, reason] = parts;
  if (!PR_NUMBER_RE.test(pr ?? "")) return null;
  if ((action === "scout_merge" || action === "scout_close") && parts.length === 2) {
    return { action, pr };
  }
  if (action === "scout_label" && parts.length === 3) {
    return { action, pr, reason };
  }
  return null;
}

function shortError(prefix, res) {
  const msg = res?.data?.message ? `: ${res.data.message}` : "";
  return `${prefix} (HTTP ${res?.status ?? "?"}${msg})`.slice(0, 190); // alert limit is 200
}

// ---------------------------------------------------------------------------
// API clients
// ---------------------------------------------------------------------------

async function github(env, method, path, body) {
  let resp;
  try {
    resp = await fetch(`${GITHUB_API}/repos/${env.GITHUB_REPO}${path}`, {
      method,
      headers: {
        Accept: "application/vnd.github+json",
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        "User-Agent": "agent-scout-telegram-bot",
        "X-GitHub-Api-Version": "2022-11-28",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    return { ok: false, status: 0, data: { message: "network error" } };
  }
  let data = null;
  try {
    data = await resp.json();
  } catch {
    data = null;
  }
  return { ok: resp.ok, status: resp.status, data };
}

async function telegram(env, method, payload) {
  try {
    const resp = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return resp.ok;
  } catch {
    return false;
  }
}

function answer(env, cq, text, showAlert = false) {
  return telegram(env, "answerCallbackQuery", {
    callback_query_id: cq.id,
    text: String(text).slice(0, 200),
    show_alert: showAlert,
  });
}

function editMessage(env, cq, appendedHtml, inlineKeyboard) {
  const target = cq.message
    ? { chat_id: cq.message.chat.id, message_id: cq.message.message_id }
    : { inline_message_id: cq.inline_message_id };
  return telegram(env, "editMessageText", {
    ...target,
    text: messageToHtml(cq.message) + appendedHtml,
    parse_mode: "HTML",
    disable_web_page_preview: true,
    reply_markup: { inline_keyboard: inlineKeyboard },
  });
}

// ---------------------------------------------------------------------------
// Actions
// ---------------------------------------------------------------------------

async function handleMerge(env, cq, pr) {
  const got = await github(env, "GET", `/pulls/${pr}`);
  if (!got.ok) return answer(env, cq, shortError(`Could not load PR #${pr}`, got), true);

  const info = got.data ?? {};
  if (info.state !== "open") {
    return answer(env, cq, `Refusing: PR #${pr} is ${info.state ?? "not open"}.`, true);
  }
  const labels = (info.labels ?? []).map((l) => String(l?.name ?? "").toLowerCase());
  const blocked = labels.find((l) => BLOCKED_RISK_LABELS.includes(l));
  const title = String(info.title ?? "").toLowerCase();
  if (blocked || /\[(medium|high) risk\]/.test(title)) {
    return answer(
      env,
      cq,
      `Refusing 1-tap merge: PR #${pr} is ${blocked ?? "not low risk"}. Review it on GitHub.`,
      true,
    );
  }

  const merged = await github(env, "PUT", `/pulls/${pr}/merge`, { merge_method: "squash" });
  if (!merged.ok) return answer(env, cq, shortError(`Merge failed for PR #${pr}`, merged), true);

  await editMessage(env, cq, `\n\n✅ <b>Merged PR #${pr}</b>`, []);
  return answer(env, cq, `Merged PR #${pr}`);
}

async function handleClose(env, cq, pr) {
  const closed = await github(env, "PATCH", `/pulls/${pr}`, { state: "closed" });
  if (!closed.ok) return answer(env, cq, shortError(`Close failed for PR #${pr}`, closed), true);

  const button = (text, reason) => ({ text, callback_data: `scout_label:${pr}:${reason}` });
  await editMessage(
    env,
    cq,
    `\n\n🗑️ <b>Closed PR #${pr}</b> — tag reason for weekly reflect:`,
    [
      [button("Duplicate", "duplicate"), button("Too niche", "too-niche")],
      [button("Low quality", "low-quality"), button("Unsafe", "unsafe")],
    ],
  );
  return answer(env, cq, `Closed PR #${pr}`);
}

async function handleLabel(env, cq, pr, reason) {
  if (!REJECT_REASONS.includes(reason)) return answer(env, cq, "Unknown reason.", true);

  const labeled = await github(env, "POST", `/issues/${pr}/labels`, {
    labels: [`reject:${reason}`],
  });
  if (!labeled.ok) return answer(env, cq, shortError(`Labeling failed for PR #${pr}`, labeled), true);

  await editMessage(env, cq, `\n🏷️ Labeled <code>reject:${reason}</code>`, []);
  return answer(env, cq, `Labeled reject:${reason}`);
}

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------

/** Constant-time string comparison (avoids leaking the secret through timing). */
function safeEqual(a, b) {
  const x = new TextEncoder().encode(String(a ?? ""));
  const y = new TextEncoder().encode(String(b ?? ""));
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i] ?? 0) ^ (y[i] ?? 0);
  return diff === 0;
}

const ok = () => new Response("ok", { status: 200 });

export async function handleRequest(request, env) {
  if (request.method !== "POST") return new Response("Method Not Allowed", { status: 405 });

  const secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token");
  if (!env.TELEGRAM_WEBHOOK_SECRET || !safeEqual(secret, env.TELEGRAM_WEBHOOK_SECRET)) {
    return new Response("Unauthorized", { status: 401 });
  }

  let update;
  try {
    update = await request.json();
  } catch {
    return ok(); // malformed body: acknowledge so Telegram doesn't retry forever
  }
  const cq = update?.callback_query;
  if (!cq) return ok();

  if (!env.ALLOWED_USER_ID || String(cq.from?.id) !== String(env.ALLOWED_USER_ID)) {
    await answer(env, cq, "Unauthorized", true);
    return ok();
  }
  if (!REPO_RE.test(String(env.GITHUB_REPO ?? "")) || !env.GITHUB_TOKEN) {
    await answer(env, cq, "Worker misconfigured: GITHUB_REPO / GITHUB_TOKEN missing.", true);
    return ok();
  }

  const parsed = parseCallbackData(cq.data);
  try {
    if (!parsed) {
      await answer(env, cq, "Unknown action.", true);
    } else if (parsed.action === "scout_merge") {
      await handleMerge(env, cq, parsed.pr);
    } else if (parsed.action === "scout_close") {
      await handleClose(env, cq, parsed.pr);
    } else {
      await handleLabel(env, cq, parsed.pr, parsed.reason);
    }
  } catch {
    await answer(env, cq, "Internal error. Check the PR state on GitHub before retrying.", true);
  }
  // Always 200 for authenticated updates so Telegram does not redeliver (and re-run) taps.
  return ok();
}

export default {
  fetch: (request, env) => handleRequest(request, env),
};
