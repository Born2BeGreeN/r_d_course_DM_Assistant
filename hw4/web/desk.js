import {setupChat} from "./chat.js";
import {setupApprovals} from "./approvals.js";

const byId = id => document.getElementById(id);
const login = byId("login");
const keyInput = byId("key");
const connect = byId("connect");
const disconnect = byId("disconnect");
const mode = byId("mode");
const publicMode = mode.options[0].text;
const campaign = byId("campaign");
const question = byId("question");
const title = byId("title");
const body = byId("body");
const refresh = byId("refresh");
const more = byId("more");
const notes = byId("notes");
const shelf = document.querySelector(".shelf");
const tabs = [...document.querySelectorAll('[role="tab"]')];
const compact = matchMedia("(max-width: 900px)");
const hexId = /^[a-f0-9]{32}$/;

class DeskError extends Error {}

// Only the current request may update the desk, even if an aborted fetch resolves.
let session = null;
let pending = null;
let healthRequest = null;
let cursor = null;
let selectedNote = null;
let record = null;

function signal(element, text, state = "") {
  element.textContent = text;
  element.dataset.state = state;
}

function clearRequest() {
  pending?.abort();
  pending = null;
}

function apiPath(resource, params) {
  if (resource === "health") return "/healthz";
  if (resource === "context") return "/v1/ui/context";
  const query = new URLSearchParams({campaign: params.campaign});
  if (resource === "notes") {
    if (params.cursor) query.set("cursor", params.cursor);
    return "/v1/notes?" + query;
  }
  if (resource === "detail" && hexId.test(params.id)) return "/v1/notes/" + params.id + "?" + query;
  throw new DeskError("Невідомий запит.");
}

async function getJson(resource, controller, key, params = {}) {
  const path = apiPath(resource, params);
  const headers = {Accept: "application/json"};
  if (resource !== "health") headers["X-API-Key"] = key;
  const timeout = setTimeout(() => controller.abort("timeout"), 20000);
  try {
    const response = await fetch(path, {
      headers, signal: controller.signal, mode: "same-origin", credentials: "omit",
      redirect: "error", cache: "no-store", referrerPolicy: "no-referrer"
    });
    if (!response.ok) {
      const messages = {
        401: "Ключ недійсний. Перевірте його та підключіться знову.",
        403: "Доступ до цих даних обмежено.",
        404: "Нотатку не знайдено.",
        429: "Забагато запитів. Спробуйте трохи пізніше.",
        503: "Сервіс тимчасово недоступний. Спробуйте ще раз."
      };
      throw new DeskError(messages[response.status] || "Не вдалося виконати запит. Спробуйте ще раз.");
    }
    return await response.json();
  } finally {
    clearTimeout(timeout);
  }
}

// Keep transport errors and server response bodies out of the interface.
function errorMessage(error, controller) {
  if (controller.signal.reason === "timeout") return "Час очікування вичерпано. Спробуйте ще раз.";
  return error instanceof DeskError ? error.message : "Немає відповіді сервера. Перевірте з’єднання.";
}

async function checkHealth() {
  healthRequest?.abort();
  const request = healthRequest = new AbortController();
  const health = byId("health");
  try {
    const result = await getJson("health", request);
    if (request !== healthRequest) return;
    if (result.status !== "ok") throw new DeskError();
    signal(health, "Сервіс доступний", "ok");
  } catch {
    if (request === healthRequest) signal(health, "Сервіс недоступний", "error");
  }
}

function activateTab(tab) {
  for (const item of tabs) {
    const active = item === tab;
    const panel = byId(item.getAttribute("aria-controls"));
    item.tabIndex = active ? 0 : -1;
    item.setAttribute("aria-selected", String(active));
    panel.classList.toggle("current", active);
    if (compact.matches) panel.setAttribute("role", "tabpanel");
    else panel.removeAttribute("role");
  }
}

for (const tab of tabs) {
  tab.addEventListener("click", () => activateTab(tab));
  tab.addEventListener("keydown", event => {
    const index = tabs.indexOf(tab);
    const target = {Home: 0, End: tabs.length - 1, ArrowRight: (index + 1) % tabs.length,
                    ArrowLeft: (index + tabs.length - 1) % tabs.length}[event.key];
    if (target === undefined) return;
    event.preventDefault();
    activateTab(tabs[target]);
    tabs[target].focus();
  });
}
compact.addEventListener("change", () => activateTab(tabs.find(tab => tab.tabIndex === 0)));

function hasDraft() {
  return Boolean(title.value || body.value || question.value);
}

const approvals = setupApprovals(() => session, reconcile);
const chat = setupChat(() => session, text => {
  if (body.value && !window.confirm("Замінити текст чернетки відповіддю та джерелами?")) return;
  body.value = text;
  body.dispatchEvent(new Event("input"));
  activateTab(tabs[1]);
  body.focus();
  body.setSelectionRange(0, 0);
}, approvals);

function canDiscard(onlyChat = false) {
  const warnings = [];
  if (approvals.pending) warnings.push("У чаті є запит на підтвердження. Після зміни сесії ви втратите до нього доступ.");
  if (onlyChat ? question.value : hasDraft()) warnings.push("Незбережений текст буде втрачено.");
  return !warnings.length || window.confirm([...warnings, "Продовжити?"].join("\n"));
}

function resetDrafts() {
  title.value = body.value = question.value = "";
  byId("count").textContent = "0 / 8000";
  byId("count").classList.remove("error");
}

function showListStatus(message, failed = false) {
  const status = byId("list-status");
  status.textContent = message;
  status.classList.toggle("error", failed);
  byId("empty").hidden = !message;
}

function closeDetail() {
  record = null;
  byId("copy-note").disabled = true;
  byId("detail").hidden = true;
  byId("detail-title").textContent = "";
  byId("detail-body").textContent = "";
  byId("catalog").hidden = false;
}

function resetNotebook() {
  clearRequest();
  closeDetail();
  notes.replaceChildren();
  cursor = selectedNote = null;
  more.hidden = true;
  refresh.disabled = true;
  shelf.scrollTop = 0;
}

function sessionId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
}

function createChat() {
  chat.reset();
  if (session) {
    session.chat = session.mode === "campaign"
      ? {mode: "campaign", campaign: session.campaign, session_id: sessionId()}
      : {mode: "public_lookup"};
  }
  approvals.reset();
}

function showDesk() {
  showReceipt("");
  resetNotebook();
  resetDrafts();
  createChat();
  const connected = Boolean(session);
  const privateMode = session?.mode === "campaign";
  const canBrowse = privateMode && session.context.persist_notes;
  mode.value = session?.mode || "public_lookup";
  mode.disabled = !session?.context.campaigns.length;
  campaign.disabled = !privateMode;
  byId("campaign-picker").hidden = !privateMode;
  if (privateMode) campaign.value = session.campaign;
  login.hidden = byId("key-hint").hidden = connected;
  byId("login-error").hidden = true;
  byId("login-error").textContent = "";
  connect.disabled = false;
  disconnect.disabled = byId("new-chat").disabled = !connected;
  question.disabled = !connected;
  title.disabled = body.disabled = !connected;
  byId("greeting").textContent = connected ? "Почнімо нову пригоду" : "Вітаю, Майстре!";
  byId("intro").textContent = connected
    ? (privateMode ? "Запитайте про пригоду або події кампанії."
      : "Кожне запитання обробляється окремо, без історії чату й нотаток.")
    : "Введіть публічний ключ API або ключ кампанії.";
  signal(byId("connection"), connected ? "Підключено" : "Не підключено", connected ? "ok" : "");
  if (!connected) showListStatus("Підключіться до кампанії, щоб переглянути нотатки.");
  else if (!privateMode) showListStatus("У публічному режимі збережені нотатки недоступні.");
  else if (!canBrowse) showListStatus("Постійне сховище нотаток вимкнено на сервері.");
  else loadNotes();
}

function forget() {
  clearRequest();
  healthRequest?.abort();
  healthRequest = null;
  session = null;
  keyInput.value = "";
  mode.replaceChildren(new Option(publicMode, "public_lookup"));
  campaign.replaceChildren();
  showDesk();
  activateTab(tabs[0]);
}

login.addEventListener("submit", async event => {
  event.preventDefault();
  const key = keyInput.value.trim();
  if (session) return;
  if (!key) {
    keyInput.value = "";
    byId("login-error").textContent = "Введіть ключ API.";
    byId("login-error").hidden = false;
    keyInput.focus();
    return;
  }
  clearRequest();
  const request = pending = new AbortController();
  keyInput.value = "";
  connect.disabled = true;
  disconnect.disabled = false;
  byId("login-error").hidden = true;
  signal(byId("connection"), "Підключення…");
  try {
    const context = await getJson("context", request, key);
    if (pending !== request) return;
    if (context.can_confirm) throw new DeskError("Для підключення скористайтеся ключем кампанії замість ключа підтвердження.");
    if (!Array.isArray(context.campaigns) || !context.campaigns.every(c => c === "A" || c === "B")
        || typeof context.persist_notes !== "boolean" || context.can_confirm !== false) throw new DeskError("Не вдалося перевірити права доступу.");
    const allowed = context.campaigns;
    if (allowed.length) mode.add(new Option("Приватний чат", "campaign"));
    for (const label of allowed) campaign.add(new Option("Кампанія " + label, label));
    session = {key, context, mode: allowed.length ? "campaign" : "public_lookup", campaign: allowed[0]};
    showDesk();
    question.focus({preventScroll: true});
    checkHealth();
  } catch (error) {
    if (pending !== request) return;
    pending = null;
    connect.disabled = false;
    disconnect.disabled = true;
    signal(byId("connection"), "Не підключено", "error");
    byId("login-error").textContent = errorMessage(error, request);
    byId("login-error").hidden = false;
    keyInput.focus();
    checkHealth();
  }
});

keyInput.addEventListener("input", () => {
  if (!session && pending) {
    clearRequest();
    connect.disabled = false;
    disconnect.disabled = true;
    signal(byId("connection"), "Не підключено");
  }
  byId("login-error").hidden = true;
});

disconnect.addEventListener("click", () => {
  if (!canDiscard()) return;
  forget();
  keyInput.focus();
  checkHealth();
});

function changeScope() {
  if (!session) return;
  if (!canDiscard()) {
    mode.value = session.mode;
    campaign.value = session.campaign || "";
    return;
  }
  session.mode = mode.value;
  session.campaign = campaign.value;
  showDesk();
}
mode.addEventListener("change", changeScope);
campaign.addEventListener("change", changeScope);
byId("new-chat").addEventListener("click", () => {
  if (!canDiscard(true)) return;
  createChat();
  activateTab(tabs[0]);
  question.focus();
});
byId("copy-note").addEventListener("click", () => {
  if (!record || session?.mode !== "campaign") return;
  if ((title.value || body.value) && !window.confirm("Замінити чернетку копією нотатки? Оригінал залишиться без змін.")) return;
  title.value = record.title;
  body.value = record.body;
  body.dispatchEvent(new Event("input"));
  activateTab(tabs[1]);
  title.focus();
});

async function loadNotes(append = false) {
  if (session?.mode !== "campaign" || !session.context.persist_notes) return;
  if (!append) resetNotebook();
  clearRequest();
  const request = pending = new AbortController();
  refresh.disabled = more.disabled = true;
  showListStatus("Завантаження нотаток…");
  try {
    const page = await getJson("notes", request, session.key, {campaign: session.campaign, cursor});
    if (pending !== request) return;
    if (!Array.isArray(page.items) || !page.items.every(item => hexId.test(item.note_id) && typeof item.title === "string")
        || !(page.next_cursor === null || hexId.test(page.next_cursor))) {
      throw new DeskError("Не вдалося прочитати список нотаток.");
    }
    const previous = notes.children.length;
    for (const item of page.items) {
      const row = document.createElement("li");
      const button = document.createElement("button");
      button.textContent = item.title;
      button.dataset.noteId = item.note_id;
      button.dataset.shortId = item.note_id.slice(-8);
      button.setAttribute("aria-label", item.title + " · " + item.note_id);
      button.addEventListener("click", () => openNote(item.note_id, button));
      row.append(button);
      notes.append(row);
    }
    cursor = page.next_cursor;
    more.hidden = !cursor;
    showListStatus(notes.children.length ? "" : "У цій кампанії ще немає збережених нотаток.");
    if (append) notes.children[previous]?.firstChild.focus();
    return true;
  } catch (error) {
    if (pending === request) {
      showListStatus(errorMessage(error, request), true);
      return false;
    }
  } finally {
    if (pending === request) {
      pending = null;
      refresh.disabled = more.disabled = false;
    }
  }
}

async function openNote(id, button) {
  if (session?.mode !== "campaign" || !session.context.persist_notes) return;
  clearRequest();
  closeDetail();
  const request = pending = new AbortController();
  selectedNote = button;
  byId("catalog").hidden = true;
  byId("detail").hidden = false;
  byId("detail-title").textContent = button?.textContent || "Збережена нотатка";
  byId("detail-body").textContent = "Завантаження…";
  byId("detail-title").focus({preventScroll: true});
  shelf.scrollTop = 0;
  try {
    const note = await getJson("detail", request, session.key, {campaign: session.campaign, id});
    if (pending !== request) return;
    if (note.note_id !== id || note.campaign !== session.campaign || typeof note.title !== "string" || typeof note.body !== "string") {
      throw new DeskError("Не вдалося прочитати нотатку.");
    }
    byId("detail-title").textContent = note.title;
    byId("detail-body").textContent = note.body;
    record = note;
    byId("copy-note").disabled = false;
  } catch (error) {
    if (pending === request) byId("detail-body").textContent = errorMessage(error, request);
  } finally {
    if (pending === request) pending = null;
  }
}

function showReceipt(message) {
  byId("save-status").textContent = message;
  byId("save-status").hidden = !message;
}

async function reconcile(noteId, action) {
  const saved = "Нотатку збережено.";
  const uncertain = (action === "cancel" ? "Результат скасування невідомий." : "Результат запису невідомий.") +
    " Перевірте список. У розділі «Нова нотатка» можна повторити ту саму дію, доки запит чинний.";
  showReceipt(noteId ? saved : uncertain);
  activateTab(tabs[2]);
  const refreshed = await loadNotes();
  if (refreshed === undefined) return; // Selection or credentials changed.
  if (!refreshed) showReceipt((noteId ? saved : uncertain) + " Не вдалося оновити список.");
  if (noteId) {
    const row = notes.querySelector('[data-note-id="' + noteId + '"]');
    await openNote(noteId, row);
  }
}

byId("back").addEventListener("click", () => {
  clearRequest();
  showReceipt("");
  closeDetail();
  refresh.disabled = more.disabled = false;
  if (notes.children.length) showListStatus("");
  (selectedNote || refresh).focus();
});
refresh.addEventListener("click", () => {
  showReceipt("");
  loadNotes();
});
more.addEventListener("click", () => loadNotes(true));
window.addEventListener("beforeunload", event => {
  if (hasDraft() || approvals.pending) {
    event.preventDefault();
    event.returnValue = true;
  }
});
window.addEventListener("pagehide", forget);
window.addEventListener("pageshow", checkHealth);
window.addEventListener("online", checkHealth);
window.addEventListener("offline", checkHealth);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) checkHealth();
});
forget();
