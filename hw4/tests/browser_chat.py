"""Optional offline UI checks. Run python -m hw4.tests.browser_chat with Playwright and Chrome.

All browser traffic is routed to the in-process ASGI app. The stream fixture
controls byte boundaries and can intentionally ignore cancellation.
"""
import os
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlsplit

import httpx
from playwright.async_api import async_playwright, expect

from hw4.api import Settings, create_app
from hw4.http_contracts import Grant
from hw4.public_output import public_corpus
from hw4.service import Principal, open_campaign_store
from hw4.tests.fake_redis import use_fake_controls
from hw4.tests.test_public_policy import Native, Script
from hw4.tests.test_v1 import ALICE, PUBLIC, Model
from hw4.v1 import event


ORIGIN = 'http://127.0.0.1:8787'
TRACE = 'd' * 32
SOURCE = dict(document_id='Вежа <img src=x>', version='1.2', pages=[4, 6],
              section='Кімната', anchor='хід')
ANSWER = 'Їжак 🦔 <script>window.unsafe = true</script>'
STREAM = """
const original = window.fetch;
window.calls = [];
window.fetch = async (path, init) => {
  if (path !== '/v1/ask/stream') return original(path, init);
  const call = {body: JSON.parse(init.body), signal: init.signal, method: init.method,
                type: init.headers['Content-Type'], authenticated: !!init.headers['X-API-Key']};
  calls.push(call);
  if (window.httpError) {
    return new Response(JSON.stringify(window.httpError), {
      status: window.httpError.http_status, headers: {'Retry-After': '2'}
    });
  }
  return new Response(new ReadableStream({start(controller) { call.controller = controller; }}),
                      {headers: {'Content-Type': 'text/event-stream; charset=utf-8'}});
};
Object.defineProperty(navigator, 'clipboard', {value: {
  writeText: async value => { window.copied = value; }
}});
"""


def result(status='answer', text=ANSWER):
    return event('result', dict(status=status, answer=text, sources=[SOURCE] if status == 'answer' else [],
                                trace_id=TRACE, response_id='1' * 32), comment='first_answer_text_ms=10.1')


class BrowserCase(unittest.IsolatedAsyncioTestCase):
    def grants(self):
        return {PUBLIC: Grant('reader'), ALICE: Grant('alice', ('A', 'B'))}

    async def start_app(self):
        await self.lifespan.aclose()
        settings = Settings(self.grants(), state_dir=self.root, persist_notes=True)
        self.model = Model()
        self.search = Native()
        self.app = create_app(settings, model_factory=lambda _: self.model, search_factory=lambda: self.search)
        self.controls = use_fake_controls(self.app)
        await self.lifespan.enter_async_context(self.app.router.lifespan_context(self.app))
        self.client = await self.lifespan.enter_async_context(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN))

    async def asyncSetUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.lifespan = await self.enterAsyncContext(AsyncExitStack())
        await self.start_app()
        pw = await self.enterAsyncContext(async_playwright())
        browser = await pw.chromium.launch(channel=os.getenv('CHAT_BROWSER', 'chrome'), headless=True)
        self.addAsyncCleanup(browser.close)
        self.page = await browser.new_page(service_workers='block')
        self.errors = []
        self.posts = []
        self.page.on('pageerror', lambda e: self.errors.append(type(e).__name__))
        await self.page.route('**/*', self.route)
        self.page.set_default_timeout(6000)
        self.el = self.page.locator

    async def screenshot(self, name):
        if os.getenv('CHAT_SCREEN_DIR'):
            # Mask visible drafts, approvals, answers and private records, including
            # the editor behind an open modal. Never persist the unmasked image.
            fields = self.el('input:visible, textarea:visible, #messages:visible, #choices:visible, '
                             '#preview:visible, #catalog:visible, #detail:visible')
            await self.page.screenshot(path=Path(os.environ['CHAT_SCREEN_DIR']) / f'{name}.png',
                                       mask=[fields], mask_color='#405b51')

    async def route(self, route):
        req = route.request
        if not req.url.startswith(ORIGIN + '/'):
            self.errors.append('off-origin')
            return await route.abort()
        path = urlsplit(req.url).path
        if req.method == 'POST':
            self.posts.append(path)
        response = await self.client.request(req.method, req.url, headers=req.headers, content=req.post_data_buffer)
        await self.respond(route, path, response)

    async def respond(self, route, path, response):
        await route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)

    async def asyncTearDown(self):
        self.assertFalse(self.errors)
        self.assertNotIn('/v1/ask', self.posts)

    async def login(self, key=ALICE, scripted=True):
        if scripted:
            await self.page.add_init_script(STREAM)
        await self.page.goto(ORIGIN + '/ui/')
        await self.page.fill('#key', key)
        await self.page.click('#connect')
        await expect(self.el('#connection')).to_have_text('Підключено')

    async def send(self, text='Де шукати?'):
        await self.page.fill('#question', text)
        await self.page.press('#question', 'Enter')

    async def emit(self, frame, *, split=False, index=-1):
        await self.page.evaluate("""([frame,split,i]) => {
            const bytes = new TextEncoder().encode(frame);
            const {controller} = calls.at(i);
            if (split) for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
            else controller.enqueue(bytes);
        }""", [frame, split, index])


class BrowserChat(BrowserCase):
    async def test_actual_fastapi_frames_with_offline_model(self):
        self.search.hit = next(row for row in public_corpus()[1].values()
                               if row['document_id'] == 'dm_redwater_nell_vey'
                               and any(s['anchor'] == 'second-bell-crossing' for s in row['sections']))
        script = Script()
        script.answer = 'Квадрат означає вантаж.'
        self.model.achat = script.achat
        await self.login(PUBLIC, scripted=False)
        await self.send('Що означає квадратна позначка в журналі Nell Vey?')
        await expect(self.el('.answer .message-text')).to_have_text(script.answer)
        await self.page.click('summary')
        await expect(self.el('.answer ol')).to_contain_text('#second-bell-crossing')
        self.assertEqual(['/v1/ask/stream'], self.posts)

    async def test_framing_public_payload_draft_and_markup(self):
        await self.login(PUBLIC)
        await expect(self.el('#mode option')).to_have_text('Матеріали пригоди · без пам’яті')
        await self.page.fill('#body', 'Чернетка')
        await self.page.fill('#question', 'Перше')
        await self.page.press('#question', 'Shift+Enter')
        await self.page.keyboard.insert_text('Друге')
        await self.page.press('#question', 'Enter')
        await self.page.evaluate("document.querySelector('#send').click()")
        await self.page.fill('#question', 'Наступне')
        await self.page.press('#question', 'Enter')
        await self.page.evaluate("document.querySelector('#composer').requestSubmit()")
        self.assertEqual([dict(mode='public_lookup', question='Перше\nДруге')],
                         await self.page.evaluate('calls.map(c=>c.body)'))
        self.assertTrue(await self.page.evaluate("""calls.every(c=>c.authenticated &&
            c.method==='POST' && c.type==='application/json')"""))
        progress = event('progress', dict(stage='accepted', trace_id=TRACE, elapsed_ms=1))
        progress += event('progress', dict(stage='first_model_content_token', answer='Приховано', elapsed_ms=8))
        await self.emit(': heartbeat\n\n' + progress)
        await expect(self.el('#stage')).to_have_text('Модель почала відповідати')
        await expect(self.el('#elapsed')).to_contain_text(' с')
        self.assertNotIn('Приховано', await self.el('#messages').text_content())
        await self.emit(result().replace('data: {', 'data: {\ndata: ').replace('\n', '\r\n'), split=True)
        await expect(self.el('.answer .message-text')).to_have_text(ANSWER)
        await expect(self.el('#question')).to_have_value('Наступне')
        await self.page.click('summary')
        self.assertEqual(0, await self.el('#messages img, #messages script, #messages a').count())
        await expect(self.el('.trace')).to_contain_text(TRACE)
        await self.page.get_by_text('Копіювати джерела').click()
        location = 'Вежа <img src=x> · версія 1.2 · с. 4, 6 · розділ «Кімната» · #хід'
        self.assertEqual(location, await self.page.evaluate('window.copied'))
        for width in [1280, 390, 320]:
            await self.page.set_viewport_size(dict(width=width, height=800))
            self.assertTrue(await self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            await self.screenshot(f'chat-{width}')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        await self.page.get_by_text('До чернетки').click()
        await expect(self.el('#body')).to_have_value('Чернетка')
        self.page.once('dialog', lambda dialog: dialog.accept())
        await self.page.get_by_text('До чернетки').click()
        await expect(self.el('#body')).to_be_visible()
        await expect(self.el('#body')).to_have_value(ANSWER + '\n\nДжерела\n' + location)
        self.assertFalse(self.posts)
        self.assertEqual(1, await self.page.evaluate('calls.length'))

    async def test_sessions_modes_and_pending_warning(self):
        def seed_note():
            store = open_campaign_store(self.app.state.settings.state_dir, Principal('alice', 'A'))
            with store.connection() as db:
                db.execute('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                           ('A', '9' * 32, 'alice', 'Сторожка', 'Особиста нотатка'))

        await self.app.state.sessions.blocking.run(seed_note)
        await self.login()
        await self.page.click('#notes button')
        await expect(self.el('#detail-body')).to_have_text('Особиста нотатка', timeout=18000)
        await self.page.fill('#body', 'Приватна чернетка')
        for status in ('abstain', 'clarify', 'denied', 'pending_approval'):
            await self.send(status)
            await self.emit(result(status))
            await expect(self.el('.' + status)).to_be_visible()
        bodies = await self.page.evaluate('calls.map(c=>c.body)')
        first = bodies[0]['session_id']
        self.assertRegex(first, '^[a-f0-9]{32}$')
        self.assertEqual([dict(mode='campaign', campaign='A', session_id=first, question=status)
                          for status in ('abstain', 'clarify', 'denied', 'pending_approval')], bodies)
        await self.page.fill('#body', '')
        for target in ('#new-chat', '#disconnect', '#campaign', '#mode'):
            self.page.once('dialog', lambda dialog: dialog.dismiss())
            async with self.page.expect_event('dialog') as dialog:
                if target in ('#campaign', '#mode'):
                    await self.page.select_option(target, 'B' if target == '#campaign' else 'public_lookup')
                else:
                    await self.page.click(target)
            self.assertIn('підтвердження', (await dialog.value).message)
            await expect(self.el('.pending_approval')).to_be_visible()
        await self.page.fill('#body', 'Залишити')
        self.page.once('dialog', lambda dialog: dialog.accept())
        await self.page.click('#new-chat')
        await expect(self.el('.message')).to_have_count(0)
        await expect(self.el('#body')).to_have_value('Залишити')
        await expect(self.el('#detail-body')).to_have_text('Особиста нотатка')
        await self.send()
        self.assertNotEqual(first, await self.page.evaluate('calls.at(-1).body.session_id'))
        self.page.once('dialog', lambda dialog: dialog.accept())
        await self.page.select_option('#campaign', 'B')
        await self.send()
        await self.emit(result(text='Стара відповідь'), index=-2)
        await self.emit(result(text='Відповідь B'))
        await expect(self.el('.answer .message-text')).to_have_text('Відповідь B')
        self.assertTrue(await self.page.evaluate('calls.at(-2).signal.aborted'))
        self.assertEqual('B', await self.page.evaluate('calls.at(-1).body.campaign'))
        await self.page.select_option('#mode', 'public_lookup')
        await self.send()
        self.assertEqual(dict(mode='public_lookup', question='Де шукати?'),
                         await self.page.evaluate('calls.at(-1).body'))
        await self.page.click('#disconnect')
        await self.emit(result())
        await expect(self.el('.message')).to_have_count(0)
        self.assertTrue(await self.page.evaluate('calls.at(-1).signal.aborted'))
        self.assertFalse(self.posts)

    async def test_errors_cancel_and_retry(self):
        await self.login()
        await self.page.fill('#question', 'ї' * 4001)
        await expect(self.el('#send')).to_be_disabled()
        await expect(self.el('#chat-hint')).to_contain_text('8000 байтів')
        await self.send()
        await self.page.click('#cancel-chat')
        self.assertTrue(await self.page.evaluate('calls[0].signal.aborted'))
        await self.emit(result())
        await expect(self.el('.failed')).to_contain_text('скасовано')
        await self.page.get_by_text('Повернути запитання').click()
        await expect(self.el('#question')).to_have_value('Де шукати?')
        await self.page.click('#send')
        await self.emit(event('progress', dict(stage='model_started')))
        await self.page.evaluate('calls.at(-1).controller.close()')
        await expect(self.el('.failed').last).to_contain_text('без остаточної відповіді')
        await self.send()
        await self.page.evaluate("calls.at(-1).controller.error(new Error('private network error'))")
        await expect(self.el('.failed').last).to_contain_text('З’єднання перервано')
        await self.send()
        await self.emit('event: result\ndata: bad\n\n')
        await expect(self.el('.failed').last).to_contain_text('прочитати відповідь')
        await self.send()
        await self.emit(event('error', dict(error='provider_429', http_status=429,
                                             trace_id=TRACE, retry_after_seconds=1)))
        await expect(self.el('.failed').last).to_contain_text('Помилка потоку · 429')
        await expect(self.el('#chat-hint')).to_contain_text('через 1 с')
        await self.page.fill('#question', 'Ще одне')
        await expect(self.el('#send')).to_be_disabled()
        await expect(self.el('#send')).to_be_enabled()
        await self.page.evaluate("window.httpError = {http_status:429, error:'rate_limited', trace_id:'" + TRACE + "'}")
        await self.page.click('#send')
        await expect(self.el('#chat-hint')).to_contain_text('через 2 с')
        await expect(self.el('.failed').last).to_contain_text('HTTP 429')
        await expect(self.el('.failed').last.locator('.trace')).to_contain_text(TRACE)
        await expect(self.el('#chat-hint')).to_be_hidden()
        self.assertEqual(6, await self.page.evaluate('calls.length'))
        self.assertFalse(self.posts)
        self.assertNotIn('private network error', await self.el('#messages').text_content())
        await expect(self.el('.answer')).to_have_count(0)


if __name__ == '__main__':
    unittest.main()
