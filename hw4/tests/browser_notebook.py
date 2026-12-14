"""Offline browser checks against the real approval routes and private MCP child.

Run python -m hw4.tests.browser_notebook with Playwright and Chrome.
"""
import time
import unittest
from unittest.mock import patch

from playwright.async_api import expect

from hw3.notes_client import NotesClient
from hw4.http_contracts import Grant
from hw4.service import Principal, open_campaign_store
from hw4.tests.browser_chat import BrowserCase
from hw4.tests.test_v1 import BOB, HUMAN


PROPOSE = '/v1/notes/proposals'
TITLE = 'Варта'
BODY = 'Вежа <img src=x>\nБрама'


class BrowserNotebook(BrowserCase):
    drop = None
    fail_list = False
    expire_soon = False
    omit_note_id = False

    def grants(self):
        return {**super().grants(), HUMAN: Grant('alice', ('A',), can_confirm=True),
                BOB: Grant('bob', ('A',), can_confirm=True)}

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.page.set_default_timeout(18000)
        self.paths = []
        self.decisions = []

    async def respond(self, route, path, response):
        self.paths.append(path)
        key = route.request.headers.get('x-api-key')
        if key in (HUMAN, BOB) and not path.startswith('/v1/approvals'):
            self.errors.append('human credential outside approvals')
        if path.endswith(('/confirm', '/cancel')):
            self.decisions.append(route.request.post_data_json)
            if self.omit_note_id and response.is_success:
                self.omit_note_id = False
                data = response.json()
                data.pop('note_id')
                return await route.fulfill(json=data)
        if self.drop and path.endswith(self.drop):
            self.drop = None
            return await route.abort()
        if path == '/v1/notes' and self.fail_list:
            self.fail_list = False
            return await route.fulfill(status=503, json={'error': 'notebook_unavailable'})
        if path == '/v1/approvals' and self.expire_soon:
            data = response.json()
            for item in data['previews']:
                item['expires_at'] = int(time.time()) + 2
            return await route.fulfill(json=data)
        if path == '/v1/approvals' and response.is_success:
            data = response.json()
            # Put the manual proposal between two chat results to catch positional matches.
            if len(data['previews']) == 3:
                data['previews'].insert(1, data['previews'].pop())
                return await route.fulfill(json=data)
        await super().respond(route, path, response)

    async def draft(self, title=TITLE, body=BODY):
        await self.page.fill('#title', title)
        await self.page.fill('#body', body)

    async def unlock(self, key=HUMAN):
        await self.page.fill('#human-key', key)
        await self.page.click('#inspect')
        await expect(self.el('#human-key')).to_have_value('')

    async def propose(self):
        await self.page.evaluate("for (let i=0;i<2;i++) document.getElementById('save').click()")
        await expect(self.el('#human-key')).to_be_visible()

    async def test_manual_masking_denial_and_commit_without_chat(self):
        await self.login(scripted=False)
        await expect(self.el('#list-status')).to_contain_text('ще немає')
        await self.draft('   ')
        await expect(self.el('#save')).to_be_disabled()
        await self.draft('я' * 201)
        await expect(self.el('#draft-info')).to_contain_text('200 символів')
        await self.draft(TITLE, 'а' * 8001)
        await expect(self.el('#draft-info')).to_contain_text('8000 символів')
        await self.draft('я' * 200, 'я' * 8000)
        await expect(self.el('#draft-info')).to_contain_text('16 384')
        await self.draft('Варта scout@example.test')
        await self.propose()
        await self.unlock(BOB)
        await expect(self.el('#approval-status')).to_contain_text('Немає доступу')
        await expect(self.el('#title')).to_have_value('Варта scout@example.test')
        await self.unlock()
        await expect(self.el('#preview-title')).to_have_text('Варта [REDACTED_EMAIL]')
        await expect(self.el('#mask-warning')).to_be_visible()
        self.assertEqual(BODY, await self.el('#preview-body').text_content())
        self.assertEqual(0, await self.el('#preview img').count())
        await expect(self.el('#preview-meta')).to_contain_text('Кампанія A · Діє до')
        self.assertEqual([PROPOSE], self.posts)
        self.assertFalse(self.model.calls)
        await self.screenshot('notebook-preview')
        await self.page.set_viewport_size(dict(width=360, height=760))
        self.assertTrue(await self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        await self.screenshot('notebook-mobile')
        await self.page.evaluate("for (let i=0;i<2;i++) document.getElementById('confirm-note').click()")
        await expect(self.el('#save-status')).to_contain_text('Нотатку збережено')
        await expect(self.el('#detail-body')).to_have_text(BODY)
        await expect(self.el('#body')).to_have_value('')
        self.assertEqual(2, len(self.posts))
        self.assertEqual(1, len(self.decisions))
        self.assertEqual({'campaign', 'session_id', 'payload', 'preview_token'}, set(self.decisions[0]))
        self.assertEqual('Варта [REDACTED_EMAIL]', self.decisions[0]['payload']['title'])
        self.assertFalse(self.model.calls)
        self.assertNotIn(self.decisions[0]['preview_token'], await self.page.content())
        self.assertTrue(await self.page.evaluate('!localStorage.length && !sessionStorage.length'))
        await self.screenshot('notebook-detail')

    async def test_cancel_expire_and_stale_draft(self):
        await self.login()
        await self.draft()
        await self.propose()
        await self.page.keyboard.press('Escape')
        await self.page.fill('#body', 'Інша чернетка')
        await self.page.click('#requests')
        await self.unlock()
        await self.page.click('#choices button')
        await expect(self.el('#confirm-note')).to_be_disabled()
        await self.page.click('#cancel-note')
        await expect(self.el('#draft-info')).to_contain_text('скасовано')
        await expect(self.el('#body')).to_have_value('Інша чернетка')
        self.expire_soon = True
        await self.propose()
        await self.unlock()
        await expect(self.el('#approval-status')).to_contain_text('Строк підтвердження минув')
        await expect(self.el('#confirm-note')).to_be_hidden()
        await expect(self.el('#body')).to_have_value('Інша чернетка')
        self.assertFalse(any(p.endswith('/confirm') for p in self.posts))
        self.assertFalse(self.model.calls)

    async def test_unknown_write_and_lost_ack_retry_exact_operation(self):
        await self.login()
        await self.draft()
        await self.propose()
        await self.unlock()
        with patch.object(NotesClient, 'save_approved', side_effect=RuntimeError('offline test')):
            await self.page.click('#confirm-note')
            await expect(self.el('#save-status')).to_contain_text('невідомий')
        await expect(self.el('#body')).to_have_value(BODY)
        await expect(self.el('#save')).to_be_disabled()
        await self.page.click('#requests')
        await self.unlock()
        await expect(self.el('#confirm-note')).to_have_text('Повторити підтвердження')
        self.drop = '/confirm'
        await self.page.click('#confirm-note')
        await expect(self.el('#notes button')).to_have_count(1)
        await expect(self.el('#save-status')).to_contain_text('невідомий')
        await expect(self.el('#body')).to_have_value(BODY)
        await self.page.click('#requests')
        await self.unlock()
        await expect(self.el('#confirm-note')).to_have_text('Повторити підтвердження')
        self.fail_list = True
        await self.page.click('#confirm-note')
        await expect(self.el('#save-status')).to_contain_text('Нотатку збережено. Не вдалося оновити список')
        await expect(self.el('#detail-body')).to_have_text(BODY)
        await self.page.click('#refresh')
        await expect(self.el('#notes button')).to_have_count(1)
        self.assertEqual(1, self.posts.count(PROPOSE))
        self.assertEqual(3, len(self.decisions))
        self.assertEqual(1, len(set(self.posts[1:])))
        self.assertTrue(all(d == self.decisions[0] for d in self.decisions))
        self.assertFalse(self.model.calls)

    async def test_agent_choice_and_manual_id_are_independent(self):
        self.model.write = True
        await self.login(scripted=False)
        for index in (1, 2):
            self.model.payload = dict(campaign='A', title=TITLE, body=f'З чату {index}')
            await self.send('Збережи нотатку')
            await expect(self.el('.pending_approval')).to_have_count(index)
        await self.draft()
        await self.propose()
        await self.unlock()
        await expect(self.el('#preview-body')).to_have_text(BODY)
        await self.page.click('#cancel-note')
        await self.el('.pending_approval button').last.click()
        await self.unlock()
        await expect(self.el('#choices button')).to_have_count(2)
        await expect(self.el('#confirm-note')).to_be_hidden()
        await self.el('#choices button').first.click()
        await expect(self.el('#preview-body')).to_have_text('З чату 1')
        await self.page.click('#confirm-note')
        await expect(self.el('#detail-body')).to_have_text('З чату 1')
        await expect(self.el('#body')).to_have_value(BODY)
        self.assertEqual(self.decisions[0]['session_id'], self.decisions[1]['session_id'])
        self.assertEqual(1, self.posts.count(PROPOSE))

    async def test_incomplete_commit_does_not_erase_new_draft(self):
        await self.login()
        await self.draft()
        await self.propose()
        await self.unlock()
        self.omit_note_id = True
        await self.page.click('#confirm-note')
        await expect(self.el('#save-status')).to_contain_text('невідомий')
        await expect(self.el('#notes button')).to_have_count(1)
        await expect(self.el('#body')).to_have_value(BODY)
        await self.draft('Ще одна', 'Інший текст')
        await self.page.click('#requests')
        await self.unlock()
        await expect(self.el('#preview-body')).to_have_text(BODY)
        await self.page.click('#confirm-note')
        await expect(self.el('#detail-body')).to_have_text(BODY)
        await expect(self.el('#title')).to_have_value('Ще одна')
        await expect(self.el('#body')).to_have_value('Інший текст')
        self.assertEqual(1, self.posts.count(PROPOSE))
        self.assertEqual(self.decisions[0], self.decisions[1])

    async def test_pagination_duplicates_copy_and_scope(self):
        def seed():
            store = open_campaign_store(self.app.state.settings.state_dir, Principal('alice', 'A'))
            with store.connection() as db:
                db.executemany('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                               [('A', f'{i:032x}', 'alice', TITLE, f'Запис {i}') for i in range(53)])
        await self.app.state.sessions.blocking.run(seed)
        await self.login(scripted=False)
        await expect(self.el('#notes button')).to_have_count(25)
        await self.page.click('#more')
        await expect(self.el('#notes button')).to_have_count(50)
        await self.page.click('#more')
        await expect(self.el('#notes button')).to_have_count(53)
        await expect(self.el('#more')).to_be_hidden()
        await self.draft()
        await self.el('#notes button').last.click()
        await expect(self.el('#detail-body')).to_have_text('Запис 52')
        await expect(self.el('#body')).to_have_value(BODY)
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        await self.page.click('#copy-note')
        await expect(self.el('#body')).to_have_value(BODY)
        self.page.once('dialog', lambda dialog: dialog.accept())
        await self.page.click('#copy-note')
        await expect(self.el('#body')).to_have_value('Запис 52')
        self.assertEqual(1, self.paths.count('/v1/notes/' + f'{52:032x}'))
        self.page.once('dialog', lambda dialog: dialog.accept())
        await self.page.select_option('#mode', 'public_lookup')
        await expect(self.el('#detail-body')).to_be_empty()
        await expect(self.el('#notes button')).to_have_count(0)
        await expect(self.el('#save')).to_be_disabled()
        await expect(self.el('#requests')).to_be_disabled()
        await expect(self.el('#draft-info')).to_contain_text('Приватний чат')
        await expect(self.el('#copy-note')).to_be_disabled()
        self.assertFalse(self.posts)
        self.assertFalse(self.model.calls)

    async def test_late_detail_and_lost_proposal(self):
        await self.login()
        await self.draft()
        self.drop = PROPOSE
        await self.propose_lost()
        await self.page.click('#requests')
        await self.unlock()
        await self.page.click('#choices button')
        await self.page.click('#confirm-note')
        await expect(self.el('#detail-body')).to_have_text(BODY)
        # No ID reached the editor, so this operation must never clear a draft by title.
        await expect(self.el('#body')).to_have_value(BODY)
        await self.page.click('#back')
        await self.page.evaluate("""() => {
          const original = fetch;
          window.fetch = (url, init) => url.startsWith('/v1/notes/') ?
            new Promise(resolve => window.finish = () => resolve(new Response(JSON.stringify({
              note_id: url.split('/')[3].split('?')[0], campaign:'A', title:'old', body:'stale'
            })))) : original(url, init);
        }""")
        await self.page.click('#notes button')
        await self.page.click('#back')
        await self.page.evaluate('finish()')
        await expect(self.el('#detail-body')).to_be_empty()
        await expect(self.el('#copy-note')).to_be_disabled()
        self.assertEqual(1, self.posts.count(PROPOSE))

    async def propose_lost(self):
        await self.page.click('#save')
        await expect(self.el('#draft-info')).to_contain_text('Подання не підтверджено')
        await expect(self.el('#save')).to_be_disabled()
        await expect(self.el('#body')).to_have_value(BODY)


if __name__ == '__main__':
    unittest.main()
