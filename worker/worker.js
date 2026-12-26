const STATE_FILENAME = "pnr_tracker_state.json";

const HELP_TEXT = [
  "🚆 IRCTC PNR Notifier Bot",
  "",
  "Commands:",
  "/pnr <10-digit PNR> — Check PNR status once",
  "/track <10-digit PNR> — Send daily updates until confirmed or DOJ",
  "/stop <10-digit PNR> — Stop tracking a PNR",
].join("\n");

function formatPnrStatus(result) {
  if (!result || !result.success) {
    return "Failed to fetch PNR status.";
  }

  const data = result.data;
  const passengers = data.passengers || [];
  if (passengers.length === 0) {
    return "No passenger details found.";
  }

  const allConfirmed = passengers.every((p) => p.status === "CNF");
  const lines = [
    "🚆 Train PNR Status",
    "",
    `PNR: ${data.pnr}`,
    `Train: ${data.trainNumber} - ${data.trainName}`,
    `DOJ: ${data.journeyDate}`,
    `Class: ${data.class}`,
    `Route: ${data.from.code} → ${data.to.code}`,
    "",
    `Booking Status: ${allConfirmed ? "✅ ALL CONFIRMED" : "⚠️ NOT ALL CONFIRMED"}`,
    "",
    "Passenger Details:",
  ];

  for (const p of passengers) {
    if (p.status === "CNF") {
      lines.push(`✅ Passenger ${p.number}: CNF | Coach: ${p.coach} | Seat: ${p.seat} | ${p.berth}`);
    } else if (p.status === "WL") {
      lines.push(`⏳ Passenger ${p.number}: WL ${p.seat}`);
    } else {
      lines.push(`⚠️ Passenger ${p.number}: ${p.raw || p.status}`);
    }
  }

  lines.push("", `Chart Status: ${data.chartStatus || "N/A"}`);
  return lines.join("\n");
}

async function fetchPnr(pnr, apiToken) {
  const resp = await fetch(`https://api.irctc.dev/api/v1/pnr/${pnr}`, {
    headers: { "x-api-key": apiToken },
  });
  const result = await resp.json();
  const formatted = formatPnrStatus(result);

  if (!result || !result.success) {
    return { data: null, allConfirmed: false, doj: "", formatted };
  }

  const passengers = result.data.passengers || [];
  const allConfirmed = passengers.length > 0 && passengers.every((p) => p.status === "CNF");
  return {
    data: result.data,
    allConfirmed,
    doj: result.data.journeyDate || "",
    formatted,
  };
}

async function sendTelegramMessage(botToken, chatId, text) {
  await fetch(`https://api.telegram.org/bot${botToken}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: String(chatId), text }),
  });
}

function gistHeaders(gistToken) {
  return {
    Authorization: `Bearer ${gistToken}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "train-pnr-notifier-worker",
  };
}

async function loadState(gistId, gistToken) {
  const defaultState = { last_update_id: 0, last_daily_run: "", trackers: [] };
  if (!gistId || !gistToken) return defaultState;

  const resp = await fetch(`https://api.github.com/gists/${gistId}`, {
    headers: gistHeaders(gistToken),
  });
  if (!resp.ok) return defaultState;

  const gist = await resp.json();
  const content = gist.files?.[STATE_FILENAME]?.content;
  if (!content) return defaultState;

  const state = JSON.parse(content);
  state.trackers = state.trackers || [];
  return state;
}

async function saveState(gistId, gistToken, state) {
  if (!gistId || !gistToken) return;

  await fetch(`https://api.github.com/gists/${gistId}`, {
    method: "PATCH",
    headers: { ...gistHeaders(gistToken), "Content-Type": "application/json" },
    body: JSON.stringify({
      files: { [STATE_FILENAME]: { content: JSON.stringify(state, null, 2) } },
    }),
  });
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return new Response("OK", { status: 200 });
    }

    if (env.TELEGRAM_WEBHOOK_SECRET) {
      const secretHeader = request.headers.get("X-Telegram-Bot-Api-Secret-Token");
      if (secretHeader !== env.TELEGRAM_WEBHOOK_SECRET) {
        return new Response("Unauthorized", { status: 401 });
      }
    }

    const update = await request.json();
    const message = update.message;
    if (!message || !message.chat || !message.text) {
      return new Response("OK", { status: 200 });
    }

    const chatId = String(message.chat.id);
    const text = message.text.trim();

    if (text.startsWith("/start") || text.startsWith("/help")) {
      await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, HELP_TEXT);
      return new Response("OK", { status: 200 });
    }

    if (text.startsWith("/stop")) {
      const match = text.match(/\b\d{10}\b/);
      if (!match) {
        await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, "Usage: /stop <10-digit PNR>");
        return new Response("OK", { status: 200 });
      }
      const pnr = match[0];
      const state = await loadState(env.GIST_ID, env.GIST_TOKEN);
      const before = state.trackers.length;
      state.trackers = state.trackers.filter((t) => !(t.chat_id === chatId && t.pnr === pnr));
      await saveState(env.GIST_ID, env.GIST_TOKEN, state);
      const reply = state.trackers.length < before ? "Stopped tracking that PNR." : "No active tracker found for that PNR.";
      await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, reply);
      return new Response("OK", { status: 200 });
    }

    const isTrack = text.startsWith("/track");
    const isPnrCmd = text.startsWith("/pnr") || /^\d{10}$/.test(text);
    if (!isTrack && !isPnrCmd) {
      await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, HELP_TEXT);
      return new Response("OK", { status: 200 });
    }

    const match = text.match(/\b\d{10}\b/);
    if (!match) {
      await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, "Please provide a valid 10-digit PNR number.");
      return new Response("OK", { status: 200 });
    }

    const pnr = match[0];
    const { data, allConfirmed, doj, formatted } = await fetchPnr(pnr, env.IRCTC_DEV_AUTH_TOKEN);
    await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, formatted);

    if (isTrack && data) {
      if (allConfirmed) {
        await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, chatId, "✅ All passengers are already confirmed!");
      } else {
        const state = await loadState(env.GIST_ID, env.GIST_TOKEN);
        const exists = state.trackers.some((t) => t.chat_id === chatId && t.pnr === pnr);
        if (exists) {
          await sendTelegramMessage(
            env.TELEGRAM_BOT_TOKEN,
            chatId,
            "🔔 This PNR is already tracked for daily alerts."
          );
        } else {
          state.trackers.push({ chat_id: chatId, pnr, doj });
          await saveState(env.GIST_ID, env.GIST_TOKEN, state);
          await sendTelegramMessage(
            env.TELEGRAM_BOT_TOKEN,
            chatId,
            "🔔 Daily alerts enabled! You will receive updates until all tickets are confirmed or DOJ passes."
          );
        }
      }
    }

    return new Response("OK", { status: 200 });
  },

  async scheduled(event, env, ctx) {
    ctx.waitUntil(runDailyNotifications(env));
  },
};

function getIstTodayStr() {
  const istNow = new Date(Date.now() + 5.5 * 60 * 60 * 1000);
  return istNow.toISOString().slice(0, 10);
}

function parseJourneyDateIso(dateStr) {
  if (!dateStr) return null;
  const trimmed = dateStr.trim();

  const dmyMatch = trimmed.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
  if (dmyMatch) {
    const [, day, month, year] = dmyMatch;
    return `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
  }

  const ymdMatch = trimmed.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (ymdMatch) {
    return trimmed;
  }

  const parsed = new Date(trimmed);
  if (Number.isNaN(parsed.getTime())) return null;
  const year = parsed.getFullYear();
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  const day = String(parsed.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

async function runDailyNotifications(env) {
  const state = await loadState(env.GIST_ID, env.GIST_TOKEN);
  const todayStr = getIstTodayStr();
  if (state.last_daily_run === todayStr) {
    return;
  }

  const remaining = [];
  const seen = new Set();

  for (const tracker of state.trackers) {
    const key = `${tracker.chat_id}:${tracker.pnr}`;
    if (seen.has(key)) continue;
    seen.add(key);

    const dojIso = parseJourneyDateIso(tracker.doj);
    if (dojIso && todayStr > dojIso) {
      await sendTelegramMessage(
        env.TELEGRAM_BOT_TOKEN,
        tracker.chat_id,
        `🚆 Journey date (${tracker.doj}) has passed for PNR ${tracker.pnr}. Stopping daily alerts.`
      );
      continue;
    }

    const { data, allConfirmed, formatted } = await fetchPnr(tracker.pnr, env.IRCTC_DEV_AUTH_TOKEN);
    await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, tracker.chat_id, formatted);

    if (data && allConfirmed) {
      await sendTelegramMessage(
        env.TELEGRAM_BOT_TOKEN,
        tracker.chat_id,
        "✅ All passengers confirmed! Stopping daily alerts."
      );
      continue;
    }

    remaining.push(tracker);
  }

  state.trackers = remaining;
  state.last_daily_run = todayStr;
  await saveState(env.GIST_ID, env.GIST_TOKEN, state);
}
