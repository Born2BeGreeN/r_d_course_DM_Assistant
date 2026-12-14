"""Exercise the static mount and the protected API on the same offline app."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx

from hw4.api import Settings, create_app
from hw4.http_contracts import Grant
from hw4.tests.fake_redis import use_fake_controls
from hw4.tests.test_public_policy import Native
from hw4.tests.test_v1 import ALICE, PUBLIC, Model


class DeskTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        settings = Settings({PUBLIC: Grant('reader'), ALICE: Grant('alice', ('A',))},
                            state_dir=root, persist_notes=True)
        self.model = Model()
        app = create_app(settings, model_factory=lambda _: self.model, search_factory=Native)
        self.controls = use_fake_controls(app)
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.http = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url='http://test'))

    async def asyncTearDown(self):
        self.assertFalse(self.model.calls)
        self.assertFalse(self.controls.budgets)
        self.assertFalse(self.controls.cache)

    async def test_public_shell_and_assets(self):
        redirect = await self.http.get('/ui')
        self.assertEqual(307, redirect.status_code)
        self.assertEqual('http://test/ui/', redirect.headers['location'])
        page = await self.http.get('/ui/')
        self.assertIn('lang="uk"', page.text)
        self.assertIn('type="password"', page.text)
        self.assertNotIn(ALICE, page.text)
        module = await self.http.get('/ui/desk.js')
        for asset, mime in [('', 'text/html'), ('desk.css', 'text/css'), ('compass.svg', 'image/svg+xml'),
                            ('desk.js', 'javascript'), ('art.js', 'javascript'), ('chat.js', 'javascript'),
                            ('approvals.js', 'javascript')]:
            with self.subTest(asset=asset):
                response = await self.http.get('/ui/' + asset)
                if asset in ('chat.js', 'approvals.js'):
                    self.assertIn(f'"./{asset}"', module.text)
                elif asset:
                    self.assertIn(f'"./{asset}"', page.text)
                self.assertEqual(200, response.status_code)
                self.assertIn(mime, response.headers['content-type'])
                self.assertEqual('no-store', response.headers['cache-control'])
                self.assertEqual('nosniff', response.headers['x-content-type-options'])
                self.assertEqual('no-referrer', response.headers['referrer-policy'])
                policy = response.headers['content-security-policy']
                for directive in ("default-src 'none'", "script-src 'self'", "style-src 'self'",
                                  "connect-src 'self'", "frame-ancestors 'none'",
                                  "base-uri 'none'", "form-action 'none'"):
                    self.assertIn(directive, policy.split('; '))
                self.assertNotIn('unsafe-', policy)
                self.assertNotIn('set-cookie', response.headers)
                self.assertRegex(response.headers['x-trace-id'], '^[0-9a-f]{32}$')
        self.assertEqual({'status': 'ok'}, (await self.http.get('/healthz')).json())

    async def test_only_web_directory_is_public(self):
        for path in ('api.py', 'runtime/', 'hw4/api.py', '%2e%2e/api.py', '%2e%2e/%2e%2e/Dockerfile'):
            with self.subTest(path=path):
                self.assertEqual(404, (await self.http.get('/ui/' + path)).status_code)
        self.assertEqual(405, (await self.http.post('/ui/desk.js')).status_code)

    async def test_data_stays_protected(self):
        for method, path in [('GET', '/v1/ui/context'), ('GET', '/v1/notes?campaign=A'),
                             ('GET', '/v1/notes/' + '0' * 32 + '?campaign=A'),
                             ('POST', '/v1/notes/proposals'), ('POST', '/v1/ask'),
                             ('POST', '/v1/ask/stream'), ('GET', '/v1/approvals')]:
            with self.subTest(path=path):
                denied = await self.http.request(method, path)
                self.assertEqual(401, denied.status_code)
                self.assertEqual('invalid_credentials', denied.json()['error'])
        for key, allowed in [(PUBLIC, []), (ALICE, ['A'])]:
            headers = {'X-API-Key': key}
            context = await self.http.get('/v1/ui/context', headers=headers)
            self.assertEqual('private, no-store', context.headers['cache-control'])
            self.assertEqual(allowed, context.json()['campaigns'])
            notes = await self.http.get('/v1/notes?campaign=A', headers=headers)
            self.assertEqual(200 if allowed else 403, notes.status_code)
