const $ = (id) => document.getElementById(id);

const MOODS = {
  happy: "в хорошем настроении", calm: "спокойна", sad: "грустит",
  irritated: "раздражена", curious: "заинтересована", tired: "устала",
  excited: "воодушевлена",
};
const CATEGORIES = {
  name: "Имя", interest: "Интерес", preference: "Предпочтение",
  event: "Событие", goal: "Цель", fact: "Факт",
};

const state = { conversationId: null, busy: false, retry: null, editing: null };

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(label, onClick, className = "") {
  const node = element("button", label, className);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

async function api(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Сервер не отвечает. Он запущен?");
  }
  if (response.status === 204) return null;
  // FastAPI always answers with JSON; anything else means a static host replied.
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("Сервер Aimi не подключён. Чат, память, дневник и новости пока не работают.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Проверь введённые данные.");
  }
  return data;
}

function showError(error, retry = null) {
  $("error-text").textContent = error.message;
  $("retry").hidden = !retry;
  $("error").hidden = false;
  state.retry = retry;
}

function guard(action) {
  return async (...args) => {
    $("error").hidden = true;
    try {
      await action(...args);
    } catch (error) {
      showError(error, () => guard(action)(...args));
    }
  };
}

function showMood(mood) {
  $("mood").dataset.mood = mood.name;
  $("mood").textContent = `${MOODS[mood.name]} · ${mood.reason}`;
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" });
}

function sourceLink(source) {
  const item = element("div");
  const link = element("a", source.title);
  link.href = source.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  item.append(link, element("small", ` ${source.source}, ${formatDate(source.date)}`));
  return item;
}

const RATINGS = {
  like: "👍", boring: "скучная тема", harsh: "слишком колко",
  livelier: "веселее", pushy: "не навязывайся", more: "пиши чаще",
};

function feedbackBar(message) {
  const bar = element("div", "", "feedback");
  if (message.rating) {
    bar.append(element("small", `Твоя оценка: ${RATINGS[message.rating]}`));
    return bar;
  }
  bar.append(...Object.entries(RATINGS).map(([rating, label]) => button(label, guard(async () => {
    showAdaptation(await api(`messages/${message.id}/feedback`, "POST", { rating }));
    message.rating = rating;
    bar.replaceWith(feedbackBar(message));
  }))));
  return bar;
}

function card(title, text, note) {
  const item = element("li");
  if (title) item.append(element("strong", title));
  if (text) item.append(element("div", text));
  if (note) item.append(element("small", note));
  return item;
}

function fill(id, items, empty) {
  $(id).replaceChildren(...(items.length ? items : [card("", empty)]));
}

const SOURCES = { chat: "разговор", diary: "дневник" };

async function loadLife() {
  const { events, mood_log: log } = await api("life");
  fill("diary", events.map((event) => card(
    event.title, event.text,
    [formatDate(event.created_at), event.people.join(", "),
      event.continues ? `продолжение эпизода №${event.continues}` : "",
      `№${event.id}`].filter(Boolean).join(" · "),
  )), "Дневник пока пуст.");
  fill("mood-log", log.map((entry) => card(
    MOODS[entry.name], entry.reason,
    `${SOURCES[entry.source]} · ${formatDate(entry.created_at)}`,
  )), "Изменений пока не было.");
}

function showAdaptation(data) {
  const meter = (title, value, max) => {
    const item = card(title, "", String(value));
    const bar = element("meter");
    Object.assign(bar, { min: 0, max, value });
    item.append(bar);
    return item;
  };
  $("parameters").replaceChildren(
    meter("Юмор (1–3)", data.humor, 3),
    meter("Инициатива (0–3)", data.initiative, 3),
    ...Object.entries(data.topics).map(([topic, weight]) =>
      meter(`Тема: ${data.topic_names[topic]}`, weight, 2)),
  );
  fill("adaptation-log", data.log.map((entry) => card(
    `${entry.title}: ${entry.old_value} → ${entry.new_value}`, `Причина: ${entry.reason}`,
    formatDate(entry.created_at),
  )), "Пока ничего не менялось.");
}

async function loadProfile() {
  const profile = await api("profile");
  $("profile-summary").textContent = `${profile.city}. ${profile.summary}`;
  const partner = element("li", profile.partner.split(" —")[0], "partner");
  $("people").replaceChildren(partner, ...profile.friends.map((friend) => {
    const item = element("li", friend.name);
    item.title = `${friend.closeness}. ${friend.about}`;
    return item;
  }));
}

function addBubble(message) {
  $("messages").querySelector(".empty")?.remove();
  const bubble = element("article", "", `bubble ${message.role}`);
  bubble.append(element("span", message.content));
  if (message.sources?.length) {
    const sources = element("div", "", "sources");
    sources.append(element("strong", "Реальные источники"), ...message.sources.map(sourceLink));
    bubble.append(sources);
  }
  bubble.append(element("time", formatDate(message.created_at || new Date())));
  if (message.role === "assistant" && message.id) bubble.append(feedbackBar(message));
  $("messages").append(bubble);
  $("messages").scrollTop = $("messages").scrollHeight;
  return bubble;
}

function showEmpty() {
  $("messages").replaceChildren(element("p", "Здесь пока пусто. Напиши что-нибудь или нажми «Начни ты».", "empty"));
}

function setBusy(busy) {
  state.busy = busy;
  $("typing").hidden = !busy;
  for (const id of ["send", "initiate", "new-chat"]) $(id).disabled = busy;
}

async function loadConversations() {
  const list = await api("conversations");
  $("conversations").replaceChildren(...list.map((conversation) => {
    const item = element("li", "", conversation.id === state.conversationId ? "active" : "");
    const remove = button("×", guard(async () => {
      if (state.busy || !confirm("Удалить разговор? Память о фактах останется.")) return;
      await api(`conversations/${conversation.id}`, "DELETE");
      if (conversation.id === state.conversationId) startNew();
      await loadConversations();
    }));
    remove.setAttribute("aria-label", "Удалить разговор");
    item.append(button(conversation.title, () => openConversation(conversation.id), "open"), remove);
    return item;
  }));
  return list;
}

const openConversation = guard(async (id) => {
  if (state.busy) return;
  const messages = await api(`conversations/${id}/messages`);
  state.conversationId = id;
  $("messages").replaceChildren();
  messages.forEach(addBubble);
  $("side").classList.remove("shown");
  await loadConversations();
});

function startNew() {
  if (state.busy) return;
  state.conversationId = null;
  $("error").hidden = true;
  showEmpty();
  $("side").classList.remove("shown");
  loadConversations().catch(showError);
  $("input").focus();
}

async function runTurn(path, body, pending) {
  setBusy(true);
  $("error").hidden = true;
  try {
    const result = await api(path, "POST", body);
    state.conversationId = result.conversation_id;
    addBubble(result.message);
    showMood(result.mood);
    await Promise.all([loadConversations(), loadMemories(), loadLife()]);
  } catch (error) {
    // Nothing was saved on the server, so the text goes back to the input.
    if (pending) {
      pending.remove();
      $("input").value = body.message;
    }
    const again = body.news_url
      ? () => runTurn(path, body, addBubble({ role: "user", content: body.message }))
      : () => sendMessage();
    if (body.news_url) $("input").value = "";
    showError(error, path === "chat" ? again : () => initiate());
  } finally {
    setBusy(false);
  }
}

function sendMessage() {
  const text = $("input").value.trim();
  if (!text || state.busy) return;
  const pending = addBubble({ role: "user", content: text });
  $("input").value = "";
  runTurn("chat", { message: text, conversation_id: state.conversationId }, pending);
}

function initiate() {
  if (!state.busy) runTurn("chat/initiate", { conversation_id: state.conversationId });
}

function resetMemoryForm() {
  state.editing = null;
  $("memory-form").reset();
  $("memory-save").textContent = "Добавить";
  $("memory-cancel").hidden = true;
}

async function loadMemories() {
  const memories = await api("memory");
  if (!memories.length) {
    $("memories").replaceChildren(element("li", "Пока ничего. Факты появятся из разговоров или добавь их сам."));
    return;
  }
  $("memories").replaceChildren(...memories.map((memory) => {
    const item = element("li");
    item.append(
      element("small", `${CATEGORIES[memory.category]} · ${memory.origin === "chat" ? "из разговора" : "вручную"}`),
      element("div", memory.content),
      button("Изменить", () => {
        state.editing = memory.id;
        $("memory-category").value = memory.category;
        $("memory-content").value = memory.content;
        $("memory-save").textContent = "Сохранить";
        $("memory-cancel").hidden = false;
        $("memory-content").focus();
      }),
      button("Удалить", guard(async () => {
        await api(`memory/${memory.id}`, "DELETE");
        if (state.editing === memory.id) resetMemoryForm();
        await loadMemories();
      })),
    );
    return item;
  }));
}

function fillPreferences(preferences) {
  for (const [key, value] of Object.entries(preferences)) {
    $("preferences").elements[key].value = value;
  }
}

async function loadReal(path, render, target = "news") {
  $(target).replaceChildren(element("li", "Загружаю…"));
  try {
    $(target).replaceChildren(...render(await api(path)));
  } catch (error) {
    const item = element("li", error.message);
    item.append(button("Повторить", () => loadReal(path, render, target), "ghost"));
    $(target).replaceChildren(item);
  }
}

$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage();
});
$("input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    sendMessage();
  }
});
$("initiate").addEventListener("click", initiate);
$("new-chat").addEventListener("click", startNew);
$("retry").addEventListener("click", () => state.retry?.());
document.querySelectorAll("[data-toggle]").forEach((toggle) => {
  toggle.addEventListener("click", () => $(toggle.dataset.toggle).classList.toggle("shown"));
});

$("memory-category").append(...Object.entries(CATEGORIES).map(([value, label]) => new Option(label, value)));
$("memory-cancel").addEventListener("click", resetMemoryForm);
$("memory-form").addEventListener("submit", (event) => {
  event.preventDefault();
  guard(async () => {
    const body = { category: $("memory-category").value, content: $("memory-content").value };
    await api(state.editing ? `memory/${state.editing}` : "memory", state.editing ? "PUT" : "POST", body);
    resetMemoryForm();
    await loadMemories();
  })();
});

$("preferences").addEventListener("submit", (event) => {
  event.preventDefault();
  guard(async () => {
    const body = Object.fromEntries(new FormData($("preferences")));
    fillPreferences(await api("preferences", "PATCH", body));
  })();
});
$("load-weather").addEventListener("click", () => loadReal("weather", (w) => {
  const item = element("li", `${w.city}: ${w.temperature} °C, ${w.description}, ветер ${w.wind} км/ч`);
  item.append(sourceLink({ title: "Источник", url: w.url, source: w.source, date: w.date }));
  return [item];
}));
$("load-news").addEventListener("click", () => {
  const city = $("preferences").elements.city.value.trim();
  loadReal(`news?query=${encodeURIComponent(city)}`, (items) => {
    if (!items.length) return [element("li", "Свежих новостей не найдено.")];
    return items.map((entry) => {
      const item = element("li");
      item.append(sourceLink(entry));
      return item;
    });
  });
});
$("reset-mood").addEventListener("click", guard(async () => showMood(await api("mood", "DELETE"))));

document.querySelectorAll("[data-tab]").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll("[data-tab]").forEach((other) => {
      other.classList.toggle("active", other === tab);
      $(`tab-${other.dataset.tab}`).hidden = other !== tab;
    });
  });
});

$("advance").addEventListener("click", guard(async () => {
  $("advance").disabled = true;
  $("advance").textContent = "Aimi вспоминает день…";
  try {
    showMood((await api("life/advance", "POST")).mood);
    await loadLife();
  } finally {
    $("advance").disabled = false;
    $("advance").textContent = "Что нового у Aimi?";
  }
}));

$("reset-adaptation").addEventListener("click", guard(async () => {
  showAdaptation(await api("adaptation", "DELETE"));
  if (state.conversationId) await openConversation(state.conversationId);
}));

$("load-aimi-news").addEventListener("click", () => loadReal("news/aimi", (items) => {
  if (!items.length) return [element("li", "Свежих новостей не найдено.")];
  return items.map((entry) => {
    const item = element("li");
    item.append(sourceLink(entry), button("Обсудить с Aimi", () => discuss(entry), "ghost"));
    return item;
  });
}, "aimi-news"));

function discuss(entry) {
  if (state.busy) return;
  const message = `Что думаешь про новость «${entry.title.slice(0, 300)}»?`;
  const pending = addBubble({ role: "user", content: message });
  $("panel").classList.remove("shown");
  runTurn("chat", { message, conversation_id: state.conversationId, news_url: entry.url }, pending);
}

async function comeBack() {
  setBusy(true);
  try {
    const result = await api("chat/return", "POST", { conversation_id: state.conversationId });
    if (result.message) {
      addBubble(result.message);
      await loadLife();
    }
    showMood(result.mood);
  } finally {
    setBusy(false);
  }
}

guard(async () => {
  showEmpty();
  const status = await api("status");
  if (!status.ai_configured) {
    $("banner").textContent = "AI-модель не настроена. Добавь AI_API_KEY в файл .env и перезапусти сервер (инструкция в README).";
    $("banner").hidden = false;
  }
  showMood(await api("mood"));
  fillPreferences(await api("preferences"));
  await loadMemories();
  const list = await loadConversations();
  await Promise.all([loadProfile(), loadLife()]);
  showAdaptation(await api("adaptation"));
  if (list.length) {
    await openConversation(list[0].id);
    await comeBack();
  }
})();
