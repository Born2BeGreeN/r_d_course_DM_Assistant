// A draft is bound only by the operation ID returned by the proposal route.
// After a lost acknowledgement only the same signed operation can settle the result.
const byId = id => document.getElementById(id);
const validId = value => typeof value === "string" && /^[a-f0-9]{32}$/.test(value);
const validPreview = (item, campaign) =>
  validId(item?.operation_id) && item.payload?.campaign === campaign &&
  typeof item.payload.title === "string" && typeof item.payload.body === "string" &&
  Number.isSafeInteger(item.expires_at) && typeof item.preview_token === "string" &&
  /^[a-f0-9]{48}$/.test(item.preview_token);

function validate(draft, session) {
  if (!draft.title.trim()) return "Введіть назву нотатки.";
  if (!draft.body.trim()) return "Введіть текст нотатки.";
  if (Array.from(draft.title).length > 200) return "Скоротіть назву до 200 символів.";
  if (Array.from(draft.body).length > 8000) return "Скоротіть текст до 8000 символів.";
  if (draft.title.includes(session.key) || draft.body.includes(session.key)) return "Видаліть ключ доступу з нотатки.";
  const bytes = new TextEncoder().encode(JSON.stringify({campaign: session.campaign, ...draft})).length;
  if (bytes > 16384) return "Зменште розмір нотатки. У UTF-8 використано " + bytes + " із 16 384 байтів.";
  return "";
}

class ApiError extends Error {
  constructor(status, code) {
    const messages = {
      401: "Ключ недійсний.",
      403: "Немає доступу. Перевірте власника, кампанію та права ключа.",
      409: "Запит змінився або рішення вже прийнято.",
      410: "Строк підтвердження минув.",
      422: "Перевірте назву, текст і розмір нотатки.",
      429: "Забагато запитів. Спробуйте пізніше.",
      503: "Сервіс тимчасово недоступний."
    };
    super(code === "untrusted_input" ? "Видаліть секретні дані або небезпечні інструкції." :
      messages[status] || "Сервер не зміг виконати запит.");
    this.status = status;
    this.code = code;
  }
}

async function request(path, key, controller, body) {
  const headers = {"X-API-Key": key, Accept: "application/json"};
  if (body) headers["Content-Type"] = "application/json";
  const timer = setTimeout(() => controller.abort(), 30000);
  try {
    const response = await fetch(path, {
      method: body ? "POST" : "GET", headers, body: body && JSON.stringify(body),
      mode: "same-origin", credentials: "omit", redirect: "error", cache: "no-store",
      referrerPolicy: "no-referrer", signal: controller.signal
    });
    const data = await response.json();
    if (!response.ok) throw new ApiError(response.status, data?.error);
    if (response.status !== (path === "/v1/notes/proposals" ? 202 : 200)) throw new Error();
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export function setupApprovals(getSession, reconcile) {
  const title = byId("title");
  const body = byId("body");
  const save = byId("save");
  const requests = byId("requests");
  const dialog = byId("approval");
  const form = byId("human-form");
  const keyField = byId("human-key");
  const choices = byId("choices");
  const preview = byId("preview");
  const confirm = byId("confirm-note");
  const cancel = byId("cancel-note");
  const close = byId("close-approval");
  const status = byId("approval-status");
  const hint = byId("draft-info");
  let active = null;
  let manual = null;
  let revision = 0;
  const pendingIds = new Set();
  let missingId = false;
  let target = null;
  let human = "";
  let selected = null;
  let retry = null;
  let expiryTimer;
  let notice = "";

  const draft = () => ({title: title.value, body: body.value});
  const enabled = () => getSession()?.mode === "campaign" && getSession().context.persist_notes;
  const scope = () => {
    const {campaign, session_id} = getSession().chat;
    return {campaign, session_id};
  };
  const matches = item => manual && manual.id === item.operation_id;
  const unchanged = () => manual.revision === revision && manual.draft.title === title.value && manual.draft.body === body.value;

  function update() {
    const session = getSession();
    const invalid = enabled() && validate(draft(), session);
    byId("title-count").textContent = Array.from(title.value).length + " / 200";
    byId("count").textContent = Array.from(body.value).length + " / 8000";
    save.disabled = !enabled() || Boolean(invalid || active || manual || retry || missingId);
    const pending = Boolean(manual || pendingIds.size || missingId || retry);
    requests.disabled = !enabled() || !pending || Boolean(active);
    requests.textContent = retry ? "Повторити дію" : pending ? "Запити •" : "Запити";
    hint.classList.toggle("error", Boolean(invalid && (title.value || body.value) && !notice));
    if (!session) hint.textContent = "Підключіться, щоб створити чернетку.";
    else if (!session.context.persist_notes) hint.textContent = "Постійне сховище вимкнено. Чернетка лише в цій вкладці.";
    else if (session.mode !== "campaign") hint.textContent = session.context.campaigns.length
      ? "Для збереження виберіть «Приватний чат». Спершу скопіюйте чернетку."
      : "Для збереження підключіться ключем кампанії. Спершу скопіюйте чернетку.";
    else hint.textContent = notice || (retry ? "Результат невідомий. Виберіть «Повторити дію»." :
      manual || missingId ? "Є подана нотатка. Відкрийте «Запити»." :
      invalid || "Для запису потрібне окреме підтвердження.");
    save.title = hint.textContent;
  }

  function edited() {
    revision++;
    notice = "";
    update();
  }
  for (const field of [title, body]) field.addEventListener("input", edited);

  function lock(controller) {
    active = controller;
    for (const element of [keyField, byId("inspect"), close, confirm, cancel]) element.disabled = Boolean(active);
    update();
  }

  function clearView() {
    human = keyField.value = "";
    selected = null;
    status.textContent = "";
    form.hidden = choices.hidden = preview.hidden = true;
    choices.replaceChildren();
    for (const id of ["preview-title", "preview-body", "preview-meta", "operation"]) byId(id).textContent = "";
    if (!retry) clearTimeout(expiryTimer);
  }

  function dismiss() {
    clearView();
    if (dialog.open) dialog.close();
    update();
  }
  close.addEventListener("click", dismiss);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    if (!active) dismiss();
  });

  function promptKey(message) {
    clearView();
    status.textContent = message || (target ? "Перевірте подану нотатку перед записом." :
      "Оберіть запит цієї сесії після перевірки ключа.");
    form.hidden = false;
    if (!dialog.open) dialog.showModal();
    keyField.focus();
  }

  function review() {
    if (!enabled() || active || dialog.open) return;
    target = null;
    if (retry) {
      promptKey("Попереднє рішення не підтверджено сервером. Можна повторити лише ту саму дію.");
    } else promptKey();
  }
  requests.addEventListener("click", review);

  save.addEventListener("click", async () => {
    update();
    if (save.disabled) return;
    const snapshot = {draft: draft(), revision};
    const controller = new AbortController();
    notice = "Подання нотатки…";
    lock(controller);
    try {
      const data = await request("/v1/notes/proposals", getSession().key, controller, {...scope(), ...snapshot.draft});
      if (active !== controller) return;
      if (data?.status !== "pending_approval" || !validId(data.operation_id)) throw new Error();
      manual = {...snapshot, id: data.operation_id};
      target = manual.id;
      notice = "";
      lock(null);
      promptKey();
    } catch (error) {
      if (active !== controller) return;
      missingId = !(error instanceof ApiError) || error.status >= 500;
      notice = missingId ? "Подання не підтверджено. Перевірте «Запити» перед повторним поданням." : error.message;
      lock(null);
    }
  });

  function expire(item) {
    if (active || (selected !== item && retry?.item !== item)) return;
    if (matches(item)) manual = null;
    pendingIds.delete(item.operation_id);
    const uncertain = Boolean(retry);
    retry = null;
    notice = uncertain ? "Строк повтору минув. Результат невідомий. Перевірте збережені нотатки."
      : "Строк підтвердження минув. Нотатку не підтверджено.";
    if (dialog.open) {
      clearView();
      status.textContent = notice;
      close.focus();
    }
    update();
  }

  function display(item) {
    selected = item;
    form.hidden = choices.hidden = true;
    choices.replaceChildren();
    preview.hidden = false;
    const {payload, expires_at, operation_id} = item;
    const expiry = new Date(expires_at * 1000).toLocaleString("uk-UA");
    byId("preview-meta").textContent = "Кампанія " + payload.campaign + " · Діє до " + expiry;
    byId("operation").textContent = "Операція · " + operation_id;
    let masked = false;
    for (const field of ["title", "body"]) {
      const output = byId("preview-" + field);
      output.textContent = payload[field];
      const changed = Boolean(matches(item) && payload[field] !== manual.draft[field]);
      output.classList.toggle("masked", changed);
      masked ||= changed;
    }
    byId("mask-warning").hidden = !masked;
    const stale = matches(item) && !unchanged() && !retry;
    status.textContent = retry ? "Результат невідомий. Перевірте вміст перед повтором тієї самої операції." :
      stale ? "Чернетку змінено. Скасуйте попередню пропозицію перед новим поданням." :
      "Перевірте точний вміст нотатки. Підтвердження створить новий запис.";
    confirm.disabled = Boolean(stale);
    confirm.hidden = retry?.action === "cancel";
    cancel.hidden = retry?.action === "confirm";
    confirm.textContent = retry ? "Повторити підтвердження" : "Підтвердити";
    cancel.textContent = retry ? "Повторити скасування" : "Скасувати";
    clearTimeout(expiryTimer);
    const remaining = expires_at * 1000 - Date.now();
    if (remaining <= 0) return expire(item);
    expiryTimer = setTimeout(() => expire(item), remaining);
    dialog.scrollTop = 0;
    close.focus({preventScroll: true});
  }

  function choose(items) {
    form.hidden = true;
    choices.hidden = false;
    status.textContent = "Оберіть конкретний запит для перевірки.";
    for (const item of items) {
      const button = document.createElement("button");
      button.type = "button";
      const summary = document.createElement("strong");
      summary.textContent = item.payload.title;
      const excerpt = document.createElement("span");
      excerpt.textContent = Array.from(item.payload.body).slice(0, 100).join("");
      const id = document.createElement("small");
      id.textContent = "Операція · " + item.operation_id;
      button.append(summary, excerpt, id);
      button.addEventListener("click", () => display(item));
      choices.append(button);
    }
    choices.firstChild.focus();
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (active || !enabled() || form.hidden) return;
    const key = keyField.value.trim();
    keyField.value = "";
    if (!key || key === getSession().key) return promptKey("Введіть окремий ключ підтвердження.");
    const controller = new AbortController();
    lock(controller);
    status.textContent = "Перевірка прав і запитів…";
    try {
      const query = new URLSearchParams(scope());
      const data = await request("/v1/approvals?" + query, key, controller);
      if (active !== controller) return;
      if (!Array.isArray(data?.previews) || !data.previews.every(item => validPreview(item, scope().campaign))) {
        throw new Error();
      }
      const items = data.previews;
      pendingIds.clear();
      for (const item of items) pendingIds.add(item.operation_id);
      missingId = false;
      notice = "";
      if (!retry && manual && !items.some(matches)) manual = null;
      lock(null);
      human = key;
      // Approved operations disappear from the pending list. A retry must reuse
      // the original preview and token, even if other operations are now pending.
      if (retry) return display(retry.item);
      if (!target && items.length) return choose(items);
      const item = items.find(entry => entry.operation_id === target);
      if (item) return display(item);
      clearView();
      status.textContent = target ? "Цей запит недоступний або його строк минув." : "Немає запитів для підтвердження.";
      close.focus();
    } catch (error) {
      if (active !== controller) return;
      lock(null);
      promptKey(error instanceof ApiError ? error.message : "Не вдалося отримати запити. Перевірте з’єднання.");
    }
  });

  async function decide(action) {
    const item = selected;
    if (active || !human || !item || !enabled() || item.payload.campaign !== scope().campaign) return;
    if (retry && (retry.item !== item || action !== retry.action)) return;
    if (Date.now() >= item.expires_at * 1000) return expire(item);
    if (!retry && action === "confirm" && matches(item) && !unchanged()) return;
    const controller = new AbortController();
    lock(controller);
    const key = human;
    human = "";
    status.textContent = "Очікуємо на рішення сервера…";
    const decision = {...scope(), payload: item.payload, preview_token: item.preview_token};
    let result;
    try {
      result = await request("/v1/approvals/" + item.operation_id + "/" + action, key, controller, decision);
      if (active !== controller) return;
      if (result?.operation_id !== item.operation_id ||
          (action === "confirm" ? result.status !== "committed" || !validId(result.note_id)
                                : result.status !== "cancelled")) throw new Error();
    } catch (error) {
      if (active !== controller) return;
      lock(null);
      if (!(error instanceof ApiError) || error.status >= 500 || error.code === "unknown_write") {
        retry = {item, action};
        notice = "Результат невідомий. Перевірте список перед повтором тієї самої дії.";
        dismiss();
        if (Date.now() >= item.expires_at * 1000) expire(item);
        reconcile(null, action);
      } else if (error.status === 410) {
        expire(item);
      } else {
        if (error.status === 409) {
          retry = null;
          if (matches(item)) manual = null;
        }
        promptKey(error.message);
      }
      return;
    }
    const isManual = matches(item);
    pendingIds.delete(item.operation_id);
    const clearDraft = isManual && unchanged() && action === "confirm";
    if (isManual) manual = null;
    if (clearDraft) {
      title.value = body.value = "";
      revision++;
    }
    retry = null;
    notice = action === "cancel" ? "Запит скасовано. Текст чернетки не змінено." : "";
    lock(null);
    dismiss();
    if (action === "confirm") reconcile(result.note_id);
  }

  confirm.addEventListener("click", () => decide("confirm"));
  cancel.addEventListener("click", () => decide("cancel"));

  return {
    staged() {
      pendingIds.add(null); // Chat responses do not identify the staged operation.
      update();
    },
    review,
    get pending() { return Boolean(active || manual || pendingIds.size || retry || missingId); },
    reset() {
      active?.abort();
      retry = manual = target = null;
      pendingIds.clear();
      missingId = false;
      notice = "";
      lock(null);
      dismiss();
    }
  };
}
