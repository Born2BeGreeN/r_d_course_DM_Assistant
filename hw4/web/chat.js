const stages = new Map([
  ["accepted", "Запит прийнято"],
  ["model_started", "Модель опрацьовує запит"],
  ["first_model_content_token", "Модель почала відповідати"],
  ["model_finished", "Модель завершила крок"]
]);
const statuses = new Map([
  ["answer", "Відповідь"],
  ["abstain", "Недостатньо відомостей"],
  ["clarify", "Потрібне уточнення"],
  ["denied", "Запит відхилено"],
  ["pending_approval", "Очікує підтвердження"]
]);
const errors = new Map([
  ["invalid_credentials", "Ключ недійсний. Підключіться знову."],
  ["invalid_request", "Перевірте текст і розмір запитання."],
  ["scope_denied", "Немає доступу до цієї кампанії або сесії."],
  ["controls_unavailable", "Перевірка лімітів тимчасово недоступна."],
  ["provider_transport", "Сервер втратив зв’язок із моделлю."],
  ["provider_protocol", "Модель надіслала некоректну відповідь."],
  ["provider_5xx", "Сервіс моделі тимчасово недоступний."],
  ["untrusted_input", "Запитання не пройшло перевірку безпеки."],
  ["untrusted_retrieval", "Знайдені матеріали не пройшли перевірку безпеки."],
  ["output_rejected", "Відповідь не пройшла перевірку безпеки."],
  ["daily_token_limit", "Вичерпано добовий ліміт токенів."],
  ["cost_budget", "Вичерпано ліміт обробки запиту."],
  ["capacity_exhausted", "Сервіс зайнятий."],
  ["request_cancelled", "Сервер скасував запит."],
  ["provider_timeout", "Модель не відповіла вчасно."],
  ["model_call_timeout", "Модель не відповіла вчасно."],
  ["runtime_deadline", "Час обробки запиту вичерпано."]
]);

class ChatError extends Error {
  constructor(message, trace, retry = 0) {
    super(message);
    this.trace = trace;
    this.retry = retry;
  }
}

function serverError(data, status, retry, trace, streamed = false) {
  const message = errors.get(data?.error) || (status === 429 ? "Забагато запитів." :
    "Сервіс не зміг виконати запит.");
  const seconds = Number(retry);
  const label = streamed ? "Помилка потоку · " : "HTTP ";
  return new ChatError(message + " (" + label + status + ")", data?.trace_id ?? trace,
    Number.isSafeInteger(seconds) && seconds > 0 ? seconds : 0);
}

function invalidStream() {
  return new ChatError("Не вдалося прочитати відповідь сервера.");
}

// Decode complete lines only. A CR and its LF, or bytes of one letter, may arrive separately.
async function* frames(stream) {
  const reader = stream.getReader();
  const decoder = new TextDecoder("utf-8", {fatal: true});
  let buffer = "";
  let event = "";
  let data = [];
  try {
    while (true) {
      const {done, value} = await reader.read();
      buffer += decoder.decode(value, {stream: !done});
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const raw of lines) {
        const line = raw.endsWith("\r") ? raw.slice(0, -1) : raw;
        if (line === "") {
          if (data.length && ["progress", "result", "error"].includes(event)) {
            let payload;
            try {
              payload = JSON.parse(data.join("\n"));
            } catch {
              throw invalidStream();
            }
            if (!payload || typeof payload !== "object") throw invalidStream();
            yield {event, payload};
          }
          event = "";
          data = [];
        } else if (line.startsWith("event:")) {
          event = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          data.push(line.slice(5).replace(/^ /, ""));
        }
      }
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }
}

async function ask(session, question, request, progress) {
  const chat = session.chat;
  const payload = chat.mode === "public_lookup"
    ? {mode: "public_lookup", question}
    : {mode: "campaign", question, campaign: chat.campaign, session_id: chat.session_id};
  const response = await fetch("/v1/ask/stream", {
    method: "POST", mode: "same-origin", credentials: "omit", redirect: "error",
    cache: "no-store", referrerPolicy: "no-referrer", signal: request.controller.signal,
    headers: {"X-API-Key": session.key, "Content-Type": "application/json", Accept: "text/event-stream"},
    body: JSON.stringify(payload)
  });
  request.trace = response.headers.get("X-Trace-ID");
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const retry = response.headers.get("Retry-After");
    const delay = retry && !/^\d+$/.test(retry) ? Math.ceil((Date.parse(retry) - Date.now()) / 1000) : retry;
    throw serverError(data, response.status, delay, request.trace);
  }
  if (!response.body || !/^text\/event-stream(?:;|$)/i.test(response.headers.get("Content-Type"))) {
    throw invalidStream();
  }
  for await (const {event, payload: data} of frames(response.body)) {
    if (request.controller.signal.aborted) return;
    request.trace = data.trace_id ?? request.trace;
    if (event === "error") {
      if (!Number.isInteger(data.http_status)) throw invalidStream();
      throw serverError(data, data.http_status, data.retry_after_seconds, request.trace, true);
    }
    if (event === "result") {
      if (!statuses.has(data.status) || typeof data.answer !== "string" || !data.answer ||
          !Array.isArray(data.sources) || !data.sources.every(s => typeof s?.document_id === "string" &&
            Array.isArray(s.pages) && s.pages.every(Number.isInteger))) throw invalidStream();
      return data;
    }
    if (stages.has(data.stage)) progress(stages.get(data.stage));
  }
  throw new ChatError("Потік завершився без остаточної відповіді.");
}

function locationText(source) {
  const parts = [source.document_id];
  if (source.version) parts.push("версія " + source.version);
  if (source.pages.length) parts.push("с. " + source.pages.join(", "));
  if (source.section) parts.push("розділ «" + source.section + "»");
  if (source.anchor) parts.push("#" + source.anchor);
  return parts.join(" · ");
}

function node(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function action(label, handler) {
  const button = node("button", label, "plain");
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}

function details(trace, locations, elapsed) {
  const panel = node("details", "");
  panel.append(node("summary", "Деталі" + (locations.length ? " · Джерела (" + locations.length + ")" : "")));
  if (locations.length) {
    const list = node("ol", "");
    for (const location of locations) list.append(node("li", location));
    const copy = action("Копіювати джерела", async () => {
      try {
        await navigator.clipboard.writeText(locations.join("\n"));
        copy.textContent = "Джерела скопійовано";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(list);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        copy.textContent = "Скопіюйте виділений текст вручну";
      }
    });
    panel.append(list, copy);
  }
  panel.append(node("p", "Час запиту · " + elapsed));
  if (typeof trace === "string" && /^[a-f0-9]{32}$/.test(trace)) {
    panel.append(node("p", "Ідентифікатор запиту · " + trace, "trace"));
  }
  return panel;
}

export function setupChat(getSession, toDraft, approvals) {
  const form = document.getElementById("composer");
  const input = document.getElementById("question");
  const send = document.getElementById("send");
  const cancel = document.getElementById("cancel-chat");
  const messages = document.getElementById("messages");
  const welcome = document.querySelector(".welcome");
  const waiting = document.getElementById("waiting");
  const stage = document.getElementById("stage");
  const elapsed = document.getElementById("elapsed");
  const hint = document.getElementById("chat-hint");

  let active = null;
  let retryUntil = 0;
  let timer;

  function update() {
    const retry = Math.ceil((retryUntil - Date.now()) / 1000);
    const tooLong = new TextEncoder().encode(input.value).length > 8000;
    const session = getSession();
    const hasKey = session && input.value.includes(session.key);
    send.disabled = Boolean(active || !session || !input.value.trim() || tooLong || hasKey || retry > 0);
    hint.textContent = retry > 0 ? "Повторити можна через " + retry + " с." :
      hasKey ? "Видаліть ключ доступу із запитання." :
      tooLong ? "Скоротіть запитання до 8000 байтів у UTF-8." : "";
    hint.hidden = !hint.textContent;
    if (active) elapsed.textContent = duration(active);
    else if (retry <= 0) clearInterval(timer);
  }

  function duration(request) {
    return ((performance.now() - request.started) / 1000).toFixed(1).replace(".", ",") + " с";
  }

  function message(label, text, kind) {
    const article = node("article", "", "message " + kind);
    article.append(node("h3", label), node("p", text, "message-text"));
    messages.append(article);
    messages.scrollTop = messages.scrollHeight;
    return article;
  }

  function display(result, request) {
    const article = message(statuses.get(result.status), result.answer, result.status);
    if (result.status === "pending_approval") {
      if (getSession().mode === "campaign") {
        approvals.staged();
        const review = action("Переглянути запити", approvals.review);
        review.disabled = !getSession().context.persist_notes;
        article.append(review);
      }
    }
    const locations = result.sources.map(locationText);
    if (result.status === "answer") {
      const draft = [result.answer];
      if (locations.length) draft.push("Джерела\n" + locations.join("\n"));
      article.append(action("До чернетки", () => toDraft(draft.join("\n\n"))));
    }
    article.append(details(result.trace_id, locations, duration(request)));
    // Keep the start of long answers visible without moving keyboard focus.
    messages.scrollTop = article.offsetTop - 10;
  }

  function failure(error, request) {
    const article = message("Запит не завершено", error.message, "failed");
    article.append(action("Повернути запитання", () => {
      if (input.value && !window.confirm("Замінити текст запитання?")) return;
      input.value = request.question;
      update();
      input.focus();
    }));
    article.append(details(error.trace ?? request.trace, [], duration(request)));
    if (error.retry) retryUntil = Date.now() + error.retry * 1000;
    messages.scrollTop = messages.scrollHeight;
  }

  function stop() {
    const request = active;
    active = null;
    request?.controller.abort();
    waiting.hidden = true;
    update();
    return request;
  }

  cancel.addEventListener("click", () => {
    const request = stop();
    if (request) failure(new ChatError("Запит скасовано."), request);
    input.focus();
  });
  input.addEventListener("input", update);
  input.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (!event.repeat && !send.disabled) form.requestSubmit();
    }
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    update();
    if (active || send.disabled) return;
    const request = {controller: new AbortController(), question: input.value, started: performance.now()};
    active = request;
    input.value = "";
    welcome.hidden = true;
    messages.hidden = waiting.hidden = false;
    stage.textContent = "Надсилання запиту";
    update();
    timer = setInterval(update, 250);
    message("Ви", request.question, "user");
    input.focus();
    try {
      const result = await ask(getSession(), request.question, request, text => {
        if (active === request) stage.textContent = text;
      });
      if (active === request) display(result, request);
    } catch (error) {
      if (active !== request) return;
      request.controller.abort();
      failure(error instanceof ChatError ? error :
        new ChatError("З’єднання перервано. Перевірте мережу."), request);
    } finally {
      if (active === request) {
        active = null;
        waiting.hidden = true;
        update();
      }
    }
  });

  return {
    reset() {
      retryUntil = 0;
      input.value = "";
      stop();
      messages.replaceChildren();
      messages.hidden = true;
      welcome.hidden = false;
    }
  };
}
