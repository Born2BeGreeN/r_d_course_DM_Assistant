"""Dev-only Chrome smoke checks using the HW4 ASGI factory, offline model and real MCP."""
import json
import unittest
from urllib.parse import unquote_plus

from playwright.async_api import expect

from hw4.http_contracts import Grant
from hw4.tests.browser_chat import BrowserCase
from hw4.tests.test_public_policy import Script
from hw4.tests.test_v1 import ALICE, BOB, HUMAN, PUBLIC


class DeskSmoke(BrowserCase):
    def grants(self):
        return {**super().grants(), HUMAN: Grant('alice', ('A',), can_confirm=True),
                BOB: Grant('bob', ('A',))}

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.page.set_default_timeout(18000)
        self.urls, self.console, self.tokens, self.events = [], [], [], []
        self.page.on('request', lambda request: self.urls.append(unquote_plus(request.url)))
        self.page.on('console', lambda message: self.console.append(message.text))

    async def respond(self, route, path, response):
        if path == '/v1/ask/stream' and response.status_code == 200:
            for frame in response.text.strip().split('\n\n'):
                fields = dict(line.split(': ', 1) for line in frame.splitlines() if not line.startswith(':'))
                self.events.append((fields['event'], json.loads(fields['data'])))
        if path == '/v1/approvals' and response.is_success:
            self.tokens.extend(item['preview_token'] for item in response.json()['previews'])
        await super().respond(route, path, response)

    async def layout(self, width, height):
        await self.page.set_viewport_size(dict(width=width, height=height))
        self.assertTrue(await self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        await self.screenshot(f'smoke-{width}')

    async def test_public_stream_to_draft(self):
        self.model.achat = Script().achat
        await self.login(PUBLIC, scripted=False)
        await self.send('Where does Nell work?')
        await expect(self.el('.answer')).to_be_visible()
        self.assertEqual(('progress', 'accepted'), (self.events[0][0], self.events[0][1]['stage']))
        self.assertEqual(['result'], [name for name, _ in self.events if name != 'progress'])
        answer = self.events[-1][1]
        self.assertTrue(all(data['trace_id'] == answer['trace_id'] for _, data in self.events))
        await self.el('summary').press('Enter')
        await expect(self.el('.trace')).to_contain_text(answer['trace_id'])
        await expect(self.el('.answer ol')).to_contain_text('#meeting-nell')
        await self.layout(1366, 768)
        await self.page.get_by_text('До чернетки').press('Enter')
        self.assertIn(answer['answer'], await self.page.input_value('#body'))
        self.assertIn('#meeting-nell', await self.page.input_value('#body'))
        await self.page.fill('#title', 'Місце роботи')
        await expect(self.el('#save')).to_be_disabled()
        await expect(self.el('#draft-info')).to_contain_text('ключем кампанії')
        self.assertEqual(['/v1/ask/stream'], self.posts)

    async def test_signed_records_and_restart(self):
        title = 'Брама Верболозу'
        texts = ['Срібний човен біля причалу.', 'Інша варта\n<img src=x>']
        with self.assertLogs(level='INFO') as logs, self.assertLogs('hw4.spans', level='INFO') as spans:
            await self.login(scripted=False)
            await self.layout(1366, 768)
            for text in texts:
                await self.page.fill('#title', title)
                await self.page.fill('#body', text)
                await self.el('#save').dblclick()
                await self.page.fill('#human-key', HUMAN)
                await self.el('#human-key').press('Enter')
                await expect(self.el('#preview-body')).to_have_text(text)
                await self.el('#confirm-note').dblclick()
                await expect(self.el('#detail-body')).to_have_text(text)
                await expect(self.el('#detail-body img')).to_have_count(0)
            self.assertEqual(2, self.posts.count('/v1/notes/proposals'))
            self.assertEqual(2, sum(p.endswith('/confirm') for p in self.posts))
            self.assertEqual(2, len(self.tokens))
            await self.page.click('#refresh')
            await expect(self.el('#notes button')).to_have_count(2)
            await self.page.click('#disconnect')
            await self.login(scripted=False)
            await self.page.click('#new-chat')
            await expect(self.el('#notes button')).to_have_count(2)
            self.assertFalse(self.model.calls)
            await self.page.click('#disconnect')
            await self.start_app()
            await self.login(scripted=False)
            await expect(self.el('#notes button')).to_have_count(2)
            ids = await self.el('#notes button').evaluate_all('items => items.map(i=>i.dataset.noteId)')
            self.assertEqual(2, len(set(ids)))
            opened = []
            for row in await self.el('#notes button').all():
                await row.press('Enter')
                await expect(self.el('#copy-note')).to_be_enabled()
                opened.append(await self.el('#detail-body').text_content())
                await self.page.click('#back')
            self.assertCountEqual(texts, opened)
            await self.page.select_option('#campaign', 'B')
            await expect(self.el('#list-status')).to_contain_text('ще немає')
            await self.page.click('#disconnect')
            await self.login(BOB, scripted=False)
            await expect(self.el('#list-status')).to_contain_text('ще немає')
            for campaign, status in [('A', 404), ('B', 403)]:
                code = await self.page.evaluate("""async ([id,campaign,key]) => (await fetch(
                    '/v1/notes/'+id+'?campaign='+campaign, {headers:{'X-API-Key':key}})).status""",
                                                [ids[0], campaign, BOB])
                self.assertEqual(status, code)
            self.assertFalse(self.model.calls)
        observed = '\n'.join(self.urls + self.console + logs.output + spans.output)
        for marker in [*self.grants(), *self.tokens, title, *texts]:
            self.assertFalse(marker in observed, 'Private value in URL or telemetry')
        self.assertTrue(await self.page.evaluate("""async () => !localStorage.length && !sessionStorage.length
            && !document.cookie && !(await indexedDB.databases()).length && !(await caches.keys()).length"""))
        self.assertFalse(await self.page.context.cookies())

    async def test_mobile_keyboard_and_unavailable(self):
        await self.login(scripted=False)
        await self.layout(390, 844)
        await self.el('#tab-chat').press('ArrowRight')
        await expect(self.el('#tab-editor')).to_be_focused()
        await self.page.fill('#body', 'Не втрачати')
        await self.el('#tab-editor').press('ArrowRight')
        await expect(self.el('#library')).to_be_visible()
        await self.el('#tab-library').press('Home')
        await expect(self.el('#chat')).to_be_visible()
        self.controls.available = False
        await self.send()
        await expect(self.el('.failed')).to_contain_text('503')
        await self.el('#tab-chat').press('ArrowRight')
        await expect(self.el('#body')).to_have_value('Не втрачати')
        self.assertFalse(self.model.calls)


if __name__ == '__main__':
    unittest.main()
