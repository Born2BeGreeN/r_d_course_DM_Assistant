"""Record the live local HW4 workflow. Run from the checkout with ui_tests' Python."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import random
import re
import secrets
import sys
from tempfile import mkdtemp
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui_tests.live import MODEL, ROOT, DemoError, check, live_app
from ui_tests.recording import SIZE, STEM, finish_recording, git_state, write_reports

WHERE = "In the adventure sources, where does Nell work?"
BIRTH = "What is Nell Vey's exact date of birth?"
TITLE = "Redwater - наступна ігрова сесія"
EXTRA = "Запитати Нелл про квадратну позначку в журналі переправи."
STREAM = "/v1/ask/stream"
HEX = re.compile("[0-9a-f]{32}")
STEPS = [
    "open", "login", "desk", "public_lookup", "type_question", "submit", "stream",
    "references", "verify_source", "draft", "title", "append", "proposal", "preview",
    "confirm", "single_commit", "list", "select", "detail", "reconnect", "ask_birth", "abstain",
]


def verify_source(result):
    """Conservative location check from the checked-out document, never a model input."""
    path = ROOT / "data/hw2/html/redwater-nell-vey.html"
    check(path.is_file(), "Nell document missing")
    html = path.read_text(encoding="utf-8")
    section = re.search(r'<h2 id="meeting-nell">([^<]+)</h2>(.*?)</section>', html, re.S)
    check(section, "meeting-nell section missing")
    heading, passage = section.groups()
    location = heading.partition(" at the ")[2].casefold()
    check(location and location in passage.casefold() and "Nell Vey" in passage,
          "location not established by meeting-nell")
    check(any(s["document_id"] == "dm_redwater_nell_vey" and s["anchor"] == "meeting-nell"
              and s["section"] == heading and f'content="{s["version"]}"' in html
              for s in result["sources"]), "missing matching meeting-nell reference")
    answer = result["answer"].casefold()
    check(re.search(r"\b" + re.escape(location) + r"\b", answer)
          and not re.search(r"\b(not|never|isn't|doesn't|unknown|east)\b", answer),
          "answer does not clearly establish the document location")


def parse_stream(text):
    events = []
    for frame in text.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in frame.splitlines() if line and not line.startswith(":"))
        if fields:
            events.append((fields["event"], json.loads(fields["data"])))
    check(events and events[-1][0] in ("result", "error")
          and all(name == "progress" for name, _ in events[:-1]), "missing or ambiguous SSE terminal")
    return events


def reason(exc):
    if isinstance(exc, DemoError):
        return str(exc)
    # A Playwright traceback can contain credential arguments. Keep just the call site.
    frame = exc.__traceback__
    line = 0
    while frame:
        if frame.tb_frame.f_code.co_filename == __file__:
            line = frame.tb_lineno
        frame = frame.tb_next
    return f"{type(exc).__name__} at line {line}"


def http(response, status=200):
    if response.status != status:
        code = ""
        if "application/json" in response.headers.get("content-type", ""):
            code = response.json().get("error", "")
        raise DemoError(f"HTTP {response.status} " + (code if re.fullmatch("[a-z_0-9]+", code) else ""))


def preflight(pw, origin, campaign, human):
    """Use only the disposable project. Never forward a credential to a redirect."""
    client = pw.request.new_context(base_url=origin)
    try:
        for path in ("/healthz", "/ui/"):
            http(client.get(path, max_redirects=0))
        check(campaign != human, "distinct credentials required")
        for key, confirm in ((campaign, False), (human, True)):
            context = client.get("/v1/ui/context", headers={"X-API-Key": key}, max_redirects=0)
            http(context)
            grant = context.json()
            check(grant["campaigns"] == ["A"] and grant["can_confirm"] is confirm
                  and not grant["can_observe"] and grant["persist_notes"], "unexpected demo grant")
        notes = client.get("/v1/notes?campaign=A", headers={"X-API-Key": campaign}, max_redirects=0)
        http(notes)
        check(notes.json() == {"items": [], "next_cursor": None}, "demo notebook not empty")
        print("Isolated UI, synthetic roles and empty notebook verified", flush=True)
    finally:
        client.dispose()


class Demo:
    def __init__(self, page, origin, model_calls, campaign, human, report):
        self.page, self.origin, self.model_calls = page, origin, model_calls
        self.campaign, self.human = campaign, human
        self.report = report
        self.current = None
        self.allowed = None
        self.posts = []
        self.pointer = (120, 110)
        page.add_init_script(path=ROOT / "ui_tests/presentation.js")
        page.set_default_timeout(15000)
        page.on("request", lambda r: self.posts.append(urlsplit(r.url).path) if r.method == "POST" else None)
        page.route("**/v1/approvals/**", self.guard_decision)

    def guard_decision(self, route):
        # Fail closed even if the client sends a different operation after the visual checks.
        permit, self.allowed = self.allowed, None
        req = route.request
        if (permit and req.method == "POST" and req.url == self.origin + permit[0]
                and req.headers.get("x-api-key") == self.human
                and req.post_data_json == permit[1] and time.time() < permit[2]):
            route.continue_()
        else:
            route.abort()

    def step(self, number):
        if self.current:
            self.report["steps"][self.current] = "passed"
        self.current = STEPS[number - 1]
        print(number, self.current, flush=True)

    def attempt(self, action):
        try:
            action()
            self.report["steps"][self.current] = "passed"
        except Exception as exc:
            self.report["steps"][self.current] = "failed"
            self.report["errors"][self.current] = reason(exc)
        finally:
            self.current = None

    def button(self, label):
        return self.page.get_by_role("button", name=label, exact=True)

    def screenshot(self, name):
        # All content is synthetic. Exclude credential controls and transient identifiers.
        page = self.page
        check(not page.locator('input[type="password"]:visible').count(), "credential form visible")
        visible = page.locator("body").inner_text()
        check(self.campaign not in visible and self.human not in visible, "unexpected credential")
        filename = name + ".png"
        page.screenshot(path=ROOT / "artifacts/demo" / self.report["run_id"] / filename,
                        mask=[page.locator(".trace:visible, #operation:visible")], mask_color="#405b51")
        self.report.setdefault("screenshots", []).append(filename)

    def move(self, x, y):
        x0, y0 = self.pointer
        count = int(min(42, 12 + math.hypot(x - x0, y - y0) / 43))
        for i in range(1, count + 1):
            t = (1 - math.cos(math.pi * i / count)) / 2
            self.page.mouse.move(x0 + (x - x0) * t, y0 + (y - y0) * t)
        self.pointer = x, y

    def point(self, target):
        target.wait_for(state="visible")
        target.evaluate("""el => el.scrollIntoView({behavior:'smooth', block:'nearest', inline:'nearest'})""")
        self.page.wait_for_timeout(380)
        box = target.bounding_box()
        check(box, "invisible pointer target")
        self.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        self.page.wait_for_timeout(220)

    def click(self, target):
        self.point(target)
        target.click()

    def type_text(self, field, text, *, append=False):
        if not append:
            self.click(field)
        for char in text:
            self.page.keyboard.insert_text(char)
            self.page.wait_for_timeout(random.randint(60, 100))
        self.page.wait_for_timeout(480)

    def read_panel(self, panel, delay):
        """Make the last lines of a long preview or saved note readable as well."""
        panel.evaluate("el => el.scrollTo({top:0, behavior:'smooth'})")
        self.page.wait_for_timeout(delay)
        if panel.evaluate("el => el.scrollHeight > el.clientHeight + 2"):
            panel.evaluate("el => el.scrollTo({top:el.scrollHeight, behavior:'smooth'})")
            self.page.wait_for_timeout(2300)

    def response(self, path, timeout=15000):
        return self.page.expect_response(lambda r: r.url.split("?")[0] == self.origin + path, timeout=timeout)

    def credential(self, field, button, key):
        # Neither the login nor approval credential stays in a painted frame.
        control = self.page.get_by_label(field, exact=True)
        expect(control).to_have_attribute("type", "password")
        self.click(control)
        self.page.wait_for_timeout(520)
        submit = self.button(button)
        self.point(submit)
        submit.evaluate("""(button, key) => {
            const input = button.form.querySelector('input[type=password]');
            input.value = key;
            try { button.click(); } finally { input.value = ""; }
        }""", key)
        expect(control).to_have_value("")

    def login(self):
        with self.response("/v1/notes") as listing:
            with self.response("/v1/ui/context") as context:
                self.credential("Ключ API", "Підключитися", self.campaign)
        http(context.value)
        grant = context.value.json()
        check(grant["campaigns"] == ["A"] and grant["persist_notes"] and not grant["can_confirm"],
              "unexpected demo scope")
        expect(self.page.locator("#connection")).to_have_text("Підключено")
        expect(self.page.get_by_role("combobox", name="Кампанія")).to_have_value("A")
        http(listing.value)
        return listing.value.json()

    def public(self):
        mode = self.page.get_by_role("combobox", name="Режим")
        self.point(mode)
        mode.select_option(label="Матеріали пригоди · без пам’яті")
        self.page.wait_for_timeout(1150)
        expect(mode).to_have_value("public_lookup")
        expect(self.page.locator("#campaign")).to_be_hidden()
        expect(self.button("Зберегти")).to_be_disabled()

    def ask(self, question, first):
        page = self.page
        field = page.get_by_label("Запитання до асистента")
        self.type_text(field, question)
        expect(field).to_have_value(question)
        if first:
            self.step(6)
        with self.response(STREAM, 240000) as stream:
            self.click(self.button("Надіслати запитання"))
        response = stream.value
        http(response)
        check(response.request.post_data_json == {"mode": "public_lookup", "question": question},
              "unexpected public request")
        if first:
            self.step(7)
        article = page.locator("#messages .message:not(.user)")
        article.wait_for(state="visible", timeout=240000)
        elapsed = page.evaluate("window.demoResponseMs")
        check(isinstance(elapsed, int) and elapsed > 0, "missing browser response timing")
        self.report["response_ms"]["lookup" if first else "birth"] = elapsed
        events = parse_stream(response.text())
        terminal, data = events[-1]
        stages = [item["stage"] for _, item in events[:-1]]
        trace = data["trace_id"]
        check(HEX.fullmatch(trace) and all(item["trace_id"] == trace for _, item in events),
              "trace mismatch")
        info = self.report["lookup" if first else "birth"] = {
            "trace_id": trace, "progress": stages, "terminal": terminal, "status": data.get("status"),
        }
        if terminal == "error":
            raise DemoError("SSE error " + data["error"])
        info.update(answer=data["answer"], sources=data["sources"])
        info["ollama_http_200"] = self.model_calls(trace)
        check(stages and stages[0] == "accepted" and "model_started" in stages and info["ollama_http_200"],
              "no verified local inference for this stream")
        check(article.locator(".message-text").text_content() == data["answer"], "UI and SSE text differ")
        expect(article).to_have_class(re.compile(r"\b" + data["status"] + r"\b"))
        page.wait_for_timeout(max(4200, min(10000, len(data["answer"]) * 58)))
        return article, data

    def scenario(self):
        page = self.page
        self.step(1)
        http(page.goto(self.origin + "/ui/"))
        check(page.viewport_size == SIZE, "unexpected viewport")
        expect(page.locator("h1")).to_have_text("Adventure Assistant")
        expect(page.locator("#health")).to_have_text("Сервіс доступний")
        page.wait_for_timeout(2100)
        self.step(2)
        check(self.login() == {"items": [], "next_cursor": None}, "not a fresh notebook")
        self.step(3)
        expect(page.locator("#list-status")).to_contain_text("ще немає збережених нотаток")
        self.screenshot("01-desk")
        page.wait_for_timeout(3200)
        self.step(4)
        self.public()
        self.step(5)
        article, result = self.ask(WHERE, True)
        self.step(8)
        self.click(article.locator("summary"))
        expect(article.locator(".trace")).to_contain_text(result["trace_id"])
        check(result["status"] == "answer", "location result: " + result["status"])
        refs = article.locator("ol li")
        expect(refs).to_have_count(len(result["sources"]))
        locations = refs.all_text_contents()
        check(locations and any("dm_redwater_nell_vey" in line and "#meeting-nell" in line
                                for line in locations), "Nell section not shown")
        self.read_panel(page.locator("#messages"), 4200)
        self.step(9)
        verify_source(result)
        self.screenshot("02-sources")
        self.step(10)
        self.click(self.button("До чернетки"))
        body = page.get_by_label("Текст нотатки")
        draft = body.input_value()
        check(draft == result["answer"] + "\n\nДжерела\n" + "\n".join(locations),
              "answer or citations lost in transfer")
        self.read_panel(body, 1900)
        # The UI intentionally clears drafts on scope changes. Keep only the explicitly
        # transferred public text in memory and paste it into the authorized editor.
        page.once("dialog", lambda d: d.accept() if d.type == "confirm" and
                  "Незбережений текст" in d.message else d.dismiss())
        mode = page.get_by_role("combobox", name="Режим")
        self.point(mode)
        with self.response("/v1/notes") as listing:
            mode.select_option(label="Приватний чат")
        http(listing.value)
        check(listing.value.json() == {"items": [], "next_cursor": None}, "unexpected existing records")
        expect(page.get_by_role("combobox", name="Кампанія")).to_have_value("A")
        expect(body).to_have_value("")
        self.click(body)
        body.fill(draft)
        page.wait_for_timeout(700)
        self.step(11)
        title = page.get_by_role("textbox", name=re.compile("^Назва"))
        self.type_text(title, TITLE)
        expect(title).to_have_value(TITLE)
        self.step(12)
        self.click(body)
        body.evaluate("el => el.scrollTo({top:el.scrollHeight, behavior:'smooth'})")
        page.wait_for_timeout(550)
        body.press("Control+End")
        body.press("Enter")
        body.press("Enter")
        self.type_text(body, EXTRA, append=True)
        payload = {"campaign": "A", "title": TITLE, "body": draft + "\n\n" + EXTRA}
        check(body.input_value() == payload["body"], "edited draft mismatch")
        self.screenshot("03-draft")
        page.wait_for_timeout(1200)
        self.step(13)
        with self.response("/v1/notes/proposals") as proposed:
            self.click(self.button("Зберегти"))
        http(proposed.value, 202)
        sent, accepted = proposed.value.request.post_data_json, proposed.value.json()
        session = sent["session_id"]
        operation = accepted["operation_id"]
        check(HEX.fullmatch(operation) and HEX.fullmatch(session)
              and accepted["status"] == "pending_approval" and sent == dict(payload, session_id=session),
              "proposal mismatch")
        self.step(14)
        expect(page.locator("#approval")).to_be_visible()
        page.wait_for_timeout(2200)
        with self.response("/v1/approvals") as fetched:
            self.credential("Окремий ключ підтвердження", "Переглянути запит", self.human)
        http(fetched.value)
        check(parse_qs(urlsplit(fetched.value.url).query) == {"campaign": ["A"], "session_id": [session]},
              "preview scope mismatch")
        previews = fetched.value.json()["previews"]
        matches = [p for p in previews if p["operation_id"] == operation]
        check(len(matches) == len(previews) == 1 and matches[0]["payload"] == payload,
              "missing, ambiguous or changed approval preview")
        preview, = matches
        expect(page.locator("#preview")).to_be_visible()
        expect(page.locator("#mask-warning")).to_be_hidden()
        self.move(1270, 760)
        self.read_panel(page.locator("#preview-body"), 6400)
        check(page.locator("#preview-title").text_content() == TITLE
              and page.locator("#preview-body").text_content() == payload["body"]
              and page.locator("#operation").text_content() == "Операція · " + operation
              and page.locator("#preview-meta").text_content().startswith("Кампанія A · Діє до ")
              and preview["expires_at"] > time.time() + 3
              and body.input_value() == payload["body"] and title.input_value() == TITLE,
              "stale or different on-screen preview")
        self.screenshot("04-approval")
        self.step(15)
        self.expected_note = payload
        path = f"/v1/approvals/{operation}/confirm"
        self.allowed = (path, {"campaign": "A", "session_id": session, "payload": payload,
                               "preview_token": preview["preview_token"]}, preview["expires_at"])
        with self.response(path, 30000) as decision:
            self.click(self.button("Підтвердити"))
        http(decision.value)
        receipt = decision.value.json()
        note = receipt["note_id"]
        check(receipt["status"] == "committed" and receipt["operation_id"] == operation and HEX.fullmatch(note),
              "no matching commit receipt")
        self.step(16)
        expect(page.locator("#save-status")).to_have_text("Нотатку збережено.")
        expect(self.button("Створити копію")).to_be_enabled(timeout=30000)
        check(self.posts.count("/v1/notes/proposals") == self.posts.count(path) == 1,
              "unexpected write count")
        self.report["note_id"] = note
        self.single_row(note)
        self.read_panel(page.locator(".shelf"), 3100)
        self.step(17)
        self.click(self.button("До списку"))
        expect(page.locator("#notes")).to_be_visible()
        page.wait_for_timeout(1600)
        self.step(18)
        self.click(self.single_row(note))
        self.step(19)
        self.detail(payload)
        self.step(20)
        http(page.reload())
        self.pointer = (120, 110)
        page.wait_for_timeout(1200)
        expect(page.locator("#key")).to_be_visible()
        saved = self.login()
        check(saved == {"items": [{"title": TITLE, "note_id": note}], "next_cursor": None},
              "unexpected notebook after reconnect")
        page.wait_for_timeout(1300)
        self.click(self.single_row(note))
        self.detail(payload)
        self.screenshot("05-reconnected")

    def single_row(self, note):
        expect(self.page.locator("#notes button")).to_have_count(1)
        expect(self.button("Показати ще")).to_be_hidden()
        row = self.page.locator(f'#notes button[data-note-id="{note}"]')
        expect(row).to_have_text(TITLE)
        return row

    def detail(self, payload):
        expect(self.button("Створити копію")).to_be_enabled(timeout=30000)
        check(self.page.locator("#detail-title").text_content() == payload["title"]
              and self.page.locator("#detail-body").text_content() == payload["body"],
              "saved record does not match confirmed payload")
        self.read_panel(self.page.locator(".shelf"), 3500)

    def birth(self):
        self.step(21)
        if self.report["errors"]:
            # Start independently after a failed prerequisite. Never retry a write.
            self.allowed = None
            self.page.once("dialog", lambda d: d.accept() if d.type == "beforeunload" else d.dismiss())
            http(self.page.goto(self.origin + "/ui/"))
            saved = self.login()
            if any(path.endswith("/confirm") for path in self.posts):
                # Reconcile a possible commit before this disposable server goes away.
                # Never issue another proposal or decision, even after a lost response.
                self.report["reconciliation"] = "unresolved"
                if len(saved["items"]) == 1 and saved["next_cursor"] is None:
                    note = saved["items"][0]["note_id"]
                    self.click(self.single_row(note))
                    self.detail(self.expected_note)
                    self.report.update(note_id=note, reconciliation="one_matching_record")
        self.public()
        article, result = self.ask(BIRTH, False)
        self.step(22)
        self.click(article.locator("summary"))
        self.page.wait_for_timeout(3500)
        check(result["status"] == "abstain" and not result["sources"],
              "expected an unsupported-question abstention, got " + result["status"])
        expect(article.locator("h3")).to_have_text("Недостатньо відомостей")
        self.screenshot("06-abstention")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--headed", action="store_true")
    mode.add_argument("--headless", action="store_false", dest="headed")
    parser.add_argument("--image", default="dm-web-ui-api:latest", help="Previously built local HW4 image")
    args = parser.parse_args()
    for name in ("DEBUG", "NODE_DEBUG", "PWDEBUG"):
        os.environ.pop(name, None)
    root = ROOT / "artifacts/demo"
    started = datetime.now(timezone.utc)
    root.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix=started.strftime("%Y%m%dT%H%M%SZ-"), dir=root))
    print(directory, flush=True)
    campaign, human = secrets.token_hex(32), secrets.token_hex(32)
    report = {"model": MODEL, "steps": dict.fromkeys(STEPS, "skipped"), "errors": {},
              "run_id": directory.name, "started": started.isoformat(timespec="seconds"),
              "headed": args.headed, "response_ms": {}, "recordings": {}}
    stage = "git"
    path = directory / (STEM + ".webm")
    try:
        report.update(git_state())
        stage = "start_compose"
        with live_app(campaign, human, args.image) as (origin, calls), sync_playwright() as pw:
            stage = "preflight"
            preflight(pw, origin, campaign, human)
            stage = "browser"
            browser = pw.chromium.launch(headless=not args.headed)
            try:
                context = browser.new_context(viewport=SIZE, record_video_dir=directory,
                                              record_video_size=SIZE, device_scale_factor=1,
                                              service_workers="block")
                video = None
                try:
                    page = context.new_page()
                    video = page.video
                    demo = Demo(page, origin, calls, campaign, human, report)
                    demo.attempt(demo.scenario)
                    demo.attempt(demo.birth)
                finally:
                    context.close()
                    if video:
                        video.path().rename(path)
                        report["video_bytes"] = path.stat().st_size
                        check(report["video_bytes"] > 0, "empty WebM")
            finally:
                browser.close()
            stage = "stop_compose"
    except Exception as exc:
        report["errors"][stage] = reason(exc)
    finally:
        try:
            if path.is_file():
                finish_recording(path, report)
        except Exception as exc:
            report["errors"]["video"] = reason(exc)
        finally:
            write_reports(directory, report, (campaign, human))
        print(report["status"])
    return int(report["status"] != "passed")


if __name__ == "__main__":
    sys.exit(main())
