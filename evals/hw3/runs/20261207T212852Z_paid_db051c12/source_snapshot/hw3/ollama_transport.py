import json
import sys
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Redirect disabled')


def main():
    request = json.loads(sys.stdin.buffer.read(262145))
    path = request['path']
    if path not in ('/api/chat', '/api/tags', '/api/version', '/api/show'):
        raise ValueError('Invalid endpoint')
    body = request.get('body')
    data = None if body is None else json.dumps(body).encode('utf-8')
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(Request('http://127.0.0.1:11434' + path, data=data,
                             headers={'Content-Type': 'application/json'}), timeout=request['timeout']) as response:
        raw = response.read(131073)
    if len(raw) > 131072:
        raise ValueError('Response too large')
    value = json.loads(raw)
    # Never relay hidden reasoning or raw server errors to the parent process.
    if path == '/api/chat':
        message = value.get('message', {})
        value = {k: value[k] for k in ('done', 'done_reason', 'prompt_eval_count', 'eval_count') if k in value}
        value['message'] = {k: message[k] for k in ('role', 'content', 'tool_calls') if k in message}
    sys.stdout.write(json.dumps(value, ensure_ascii=True))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.stdout.write('{"transport_error":true}')
        raise SystemExit(1)
