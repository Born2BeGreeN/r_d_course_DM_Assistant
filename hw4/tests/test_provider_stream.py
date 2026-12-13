"""Native Ollama wire-level streaming with bounded, controlled offline peers."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
import unittest

import httpx

from hw3.model_call import ModelCall
from hw4.api import Settings, create_app
from hw4.progress import observe_progress
from hw4.provider import AsyncOllama, OllamaOptions, ProviderProtocolError
from hw4.service import Principal
from hw4.tests.test_async_seam import EmptyNative
from hw4.tests.fake_redis import use_fake_controls


def frame(content='', done=False, *, thinking='', calls=(), **stats):
    message = {'role': 'assistant', 'content': content}
    if thinking:
        message['thinking'] = thinking
    if calls:
        message['tool_calls'] = list(calls)
    return (json.dumps({'message': message, 'done': done, **stats},
                       ensure_ascii=False) + '\n').encode('utf-8')


class Wire(httpx.AsyncByteStream):
    def __init__(self, parts):
        self.parts = parts
        self.closed = False

    async def __aiter__(self):
        for part in self.parts:
            if isinstance(part, asyncio.Event):
                await part.wait()
            else:
                yield part

    async def aclose(self):
        self.closed = True


class NativeStreamTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.options = OllamaOptions()
        self.call = ModelCall([{'role': 'user', 'content': 'hello'}], [], 32, 4096, 3)

    async def test_first_content_precedes_completion_and_excludes_thinking_and_tools(self):
        allow_content = asyncio.Event()
        allow_final = asyncio.Event()
        content_seen = asyncio.Event()
        stages = []
        bodies = []
        tool = {'id': 'abc', 'type': 'function', 'function': {'name': 'search_adventure',
                                                             'arguments': {'query': 'private'}}}
        content = frame('ї')
        split = content.index('ї'.encode()) + 1
        wire = Wire([frame(thinking='private reasoning') + frame(calls=[tool]), allow_content,
                     content[:split], content[split:], allow_final,
                     frame('!', True, done_reason='length', eval_count=2, prompt_eval_count=4)])

        def handler(request):
            bodies.append(json.loads(request.content))
            return httpx.Response(200, stream=wire)

        def record(stage):
            stages.append(stage)
            if stage == 'first_model_content_token':
                content_seen.set()

        async with httpx.AsyncClient(base_url='http://ollama', transport=httpx.MockTransport(handler)) as client:
            provider = AsyncOllama(client)
            with observe_progress(record):
                task = asyncio.create_task(provider.chat(self.call, self.options))
                await asyncio.sleep(0)
                self.assertEqual(['model_started'], stages)
                allow_content.set()
                await asyncio.wait_for(content_seen.wait(), 2)
                self.assertFalse(task.done())
                allow_final.set()
                result = await task

        self.assertTrue(wire.closed)
        self.assertTrue(bodies[0]['stream'])
        self.assertEqual(['model_started', 'first_model_content_token', 'model_finished'], stages)
        self.assertEqual({'role': 'assistant', 'content': 'ї!', 'thinking': 'private reasoning',
                          'tool_calls': [tool]}, result['message'])
        self.assertEqual((2, 4, 'length'),
                         (result['eval_count'], result['prompt_eval_count'], result['done_reason']))
        self.assertLessEqual(result['_transport']['first_content_s'], result['_transport']['elapsed_s'])

    async def test_cancel_closes_waiting_request_but_leaves_pool_usable(self):
        content_seen = asyncio.Event()
        first = Wire([frame('pending'), asyncio.Event()])
        second = Wire([frame('ready', done=True)])
        wires = iter((first, second))
        transport = httpx.MockTransport(lambda _: httpx.Response(200, stream=next(wires)))
        async with httpx.AsyncClient(base_url='http://ollama', transport=transport) as client:
            provider = AsyncOllama(client)
            stages = []

            def observe(stage):
                stages.append(stage)
                if stage == 'first_model_content_token':
                    content_seen.set()

            with observe_progress(observe):
                task = asyncio.create_task(provider.chat(self.call, self.options))
                await asyncio.wait_for(content_seen.wait(), 2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(first.closed)
                self.assertFalse(client.is_closed)
                result = await provider.chat(self.call, self.options)
            self.assertEqual('ready', result['message']['content'])
            self.assertEqual(1, stages.count('first_model_content_token'))
            self.assertEqual(1, stages.count('model_finished'))

    async def test_missing_done_malformed_frame_and_in_stream_failure_are_typed(self):
        for body in [frame('partial'), b'{"error":"PRIVATE"}\n', b'not json\n',
                     frame('complete', True) + frame('unexpected', True)]:
            with self.subTest(body=body):
                wire = Wire([body])
                transport = httpx.MockTransport(lambda _: httpx.Response(200, stream=wire))
                async with httpx.AsyncClient(base_url='http://ollama', transport=transport) as client:
                    with observe_progress(lambda _: None), self.assertRaises(ProviderProtocolError) as error:
                        await AsyncOllama(client).chat(self.call, self.options)
                self.assertTrue(wire.closed)
                self.assertEqual('provider_protocol', str(error.exception))

    async def test_late_protocol_error_retains_observed_terminal_usage_and_http_status(self):
        stream = Wire([frame('complete', True, prompt_eval_count=8, eval_count=3), b'not-json\n'])
        transport = httpx.MockTransport(lambda _: httpx.Response(200, stream=stream))
        async with httpx.AsyncClient(base_url='http://ollama', transport=transport) as client:
            with observe_progress(lambda _: None), self.assertRaises(ProviderProtocolError) as error:
                await AsyncOllama(client).chat(self.call, self.options)
        signal = error.exception.signal
        self.assertEqual((200, 8, 3), (signal['status'], signal['input_tokens'], signal['output_tokens']))


class StreamPeer:
    """An in-process ASGI 2.4 client. Response frames arrive before the request ends."""
    key = 'x' * 24
    path = '/v1/ask/stream'

    def __init__(self, app):
        self.inbound = asyncio.Queue()
        self.outbound = asyncio.Queue()
        self.frames = []
        self.status = None
        body = json.dumps({'mode': 'public_lookup', 'question': 'Hello'}).encode()
        self.inbound.put_nowait({'type': 'http.request', 'body': body, 'more_body': False})
        scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'},
                 'scheme': 'http', 'method': 'POST', 'http_version': '1.1',
                 'path': self.path, 'raw_path': self.path.encode(), 'query_string': b'',
                 'headers': [(b'content-type', b'application/json'), (b'x-api-key', self.key.encode())],
                 'client': ('127.0.0.1', 1), 'server': ('test', 80)}
        self.task = asyncio.create_task(app(scope, self.inbound.get, self.outbound.put))

    async def next_frame(self):
        while True:
            event = await asyncio.wait_for(self.outbound.get(), 5)
            if event['type'] == 'http.response.start':
                self.status = event['status']
                assert b'text/event-stream' in dict(event['headers'])[b'content-type']
            elif event.get('body'):
                frame_text = event['body'].decode('utf-8')
                self.frames.append(frame_text)
                fields = dict(line.split(':', 1) for line in frame_text.splitlines() if ':' in line)
                return fields['event'].strip(), json.loads(fields['data'])

    async def close(self):
        if not self.task.done():
            self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)


@asynccontextmanager
async def wire_app(wire):
    def handler(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [
                {'name': 'qwen3:4b', 'digest': 'a' * 64, 'size': 2000000}]})
        assert request.url.path == '/api/chat' and json.loads(request.content)['stream'] is True
        return httpx.Response(200, stream=wire)
    client = httpx.AsyncClient(base_url='http://ollama', transport=httpx.MockTransport(handler))
    with tempfile.TemporaryDirectory() as directory:
        app = create_app(Settings(api_keys={StreamPeer.key: Principal('alice', 'A')},
                                  state_dir=Path(directory)), client_factory=lambda _: client,
                         search_factory=EmptyNative)
        use_fake_controls(app)
        async with app.router.lifespan_context(app):
            peer = StreamPeer(app)
            try:
                yield app, peer
            finally:
                await peer.close()


class LiveASGIStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_progress_arrives_during_generation_and_only_final_text_is_published(self):
        allow_text, allow_final = asyncio.Event(), asyncio.Event()
        wire = Wire([frame(thinking='PRIVATE_HIDDEN'), allow_text,
                     frame('{"status":"abstain","answer":"Не знаю.'), allow_final,
                     frame('","citations":[]}', done=True, done_reason='stop')])
        async with wire_app(wire) as (_, peer):
            stages = []
            times = []
            while 'model_started' not in stages:
                event, data = await peer.next_frame()
                self.assertEqual('progress', event)
                stages.append(data['stage'])
                times.append(data['elapsed_ms'])
            self.assertEqual('accepted', stages[0])
            self.assertEqual(200, peer.status)
            allow_text.set()
            event, data = await peer.next_frame()
            self.assertEqual(('progress', 'first_model_content_token'), (event, data['stage']))
            times.append(data['elapsed_ms'])
            self.assertFalse(wire.closed)
            self.assertFalse(peer.task.done())
            self.assertNotIn('Не знаю', ''.join(peer.frames))
            allow_final.set()
            while True:
                event, result = await peer.next_frame()
                if event == 'result':
                    break
                self.assertEqual('progress', event)
                times.append(result['elapsed_ms'])
            self.assertEqual({'answer', 'status', 'sources', 'response_id', 'trace_id'}, set(result))
            self.assertEqual('abstain', result['status'])
            prefix = ': first_answer_text_ms='
            self.assertTrue(peer.frames[-1].startswith(prefix))
            times.append(float(peer.frames[-1].splitlines()[0].removeprefix(prefix)))
            self.assertEqual(sorted(times), times)
            await asyncio.wait_for(peer.task, 3)
            self.assertTrue(wire.closed)
            while not peer.outbound.empty():
                self.assertFalse(peer.outbound.get_nowait().get('body'))
            self.assertNotIn('PRIVATE_HIDDEN', ''.join(peer.frames))

    async def test_disconnect_cancels_blocked_provider_without_waiting_for_another_chunk(self):
        wire = Wire([frame('private partial model output'), asyncio.Event()])
        async with wire_app(wire) as (app, peer):
            while True:
                event, data = await peer.next_frame()
                if event == 'progress' and data['stage'] == 'first_model_content_token':
                    break
            self.assertFalse(wire.closed)
            await peer.inbound.put({'type': 'http.disconnect'})
            await asyncio.wait_for(peer.task, 3)
            self.assertTrue(wire.closed)
            self.assertFalse(app.state.sessions.active)
            self.assertFalse(app.state.provider_client.is_closed)
            spans = app.state.observability.trace(data['trace_id'])
            self.assertEqual(['cancelled'], [s['outcome'] for s in spans if s['stage'] == 'model'])
            self.assertFalse(any(s['stage'] == 'first_answer_text' for s in spans))
            self.assertNotIn('private partial model output', ''.join(peer.frames))

    async def test_post_headers_provider_error_terminates_once_without_leaking_output(self):
        wire = Wire([frame('private partial model output'), b'{"error":"provider private error"}\n'])
        async with wire_app(wire) as (_, peer):
            while True:
                event, payload = await peer.next_frame()
                if event == 'error':
                    break
                self.assertEqual('progress', event)
            self.assertEqual(200, peer.status)
            self.assertIn('provider_protocol', json.dumps(payload))
            await asyncio.wait_for(peer.task, 3)
            while not peer.outbound.empty():
                self.assertFalse(peer.outbound.get_nowait().get('body'))
            self.assertNotIn('private partial model output', ''.join(peer.frames))
            self.assertNotIn('provider private error', ''.join(peer.frames))

    async def test_disconnect_after_terminal_frame_settles_observed_tokens(self):
        wire = Wire([frame('buffered', True, prompt_eval_count=8, eval_count=3), asyncio.Event()])
        async with wire_app(wire) as (app, peer):
            while True:
                name, payload = await peer.next_frame()
                if name == 'progress' and payload['stage'] == 'first_model_content_token':
                    break
            await peer.inbound.put({'type': 'http.disconnect'})
            await asyncio.wait_for(peer.task, 3)
            spans = app.state.observability.trace(payload['trace_id'])
            model, = [s for s in spans if s['stage'] == 'model']
            self.assertEqual(('cancelled', 200, 8, 3), (model['outcome'], model['provider_status'],
                                                       model['input_tokens'], model['output_tokens']))
            self.assertEqual([11], list(app.state.controls.budgets.values()))
            self.assertNotIn('buffered', ''.join(peer.frames))
