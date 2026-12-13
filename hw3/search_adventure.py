import os
from pathlib import Path
import queue
import subprocess
import threading

from hw3.contracts import (ROOT, MAX_OUTPUT_BYTES, decode, encode, failure, validate)
from hw3.search_worker import SETUP


class SearchAdventure:
    worker_module = 'hw3.search_worker'
    worker_frame_limit = MAX_OUTPUT_BYTES

    def worker_environment(self, env):
        return env

    def __init__(self, root: Path = ROOT, timeout: float = 120):
        self.root = root.resolve()
        self.timeout = timeout
        self.process = None
        self.messages = queue.Queue()
        self.lock = threading.Lock()

    def _start(self):
        executable = self.root / ('hw2/.venv/Scripts/python.exe' if os.name == 'nt' else 'hw2/.venv/bin/python')
        if not executable.is_file():
            return failure('SETUP_REQUIRED', SETUP)
        env = {k: v for k, v in os.environ.items() if k.upper() not in
               {'PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV'}}
        env['PYTHONNOUSERSITE'] = '1'
        env['PYTHONUTF8'] = '1'
        self.process = subprocess.Popen(
            [str(executable), '-s', '-m', self.worker_module], cwd=self.root,
            env=self.worker_environment(env), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            shell=False, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        self.messages = queue.Queue()
        threading.Thread(target=self._read, args=(self.process.stdout, self.messages), daemon=True).start()

    @classmethod
    def _read(cls, stream, messages):
        try:
            while True:
                raw = stream.readline(cls.worker_frame_limit + 2)
                messages.put(raw)
                if not raw or len(raw) > cls.worker_frame_limit + 1:
                    break
        except (OSError, ValueError):
            messages.put(b'')

    def decode_worker_result(self, raw):
        return validate('search_adventure', 'output', decode(raw))

    def search_adventure(self, arguments):
        try:
            validate('search_adventure', 'input', arguments)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            return failure('INVALID_INPUT', 'Request does not match search_adventure input v1.0.0.')
        with self.lock:
            try:
                if self.process is None:
                    error = self._start()
                    if error:
                        return error
                self.process.stdin.write(encode(arguments) + b'\n')
                self.process.stdin.flush()
                raw = self.messages.get(timeout=self.timeout)
                if not raw:
                    self.close()
                    return failure('WORKER_FAILED', SETUP)
                if len(raw) > self.worker_frame_limit + 1 or not raw.endswith(b'\n'):
                    raise ValueError('Invalid worker frame')
                return self.decode_worker_result(raw)
            except queue.Empty:
                self.abort()
                return failure('WORKER_TIMEOUT', 'Local search timed out; worker stopped, no automatic retry.')
            except (ValueError, TypeError, UnicodeError, RecursionError):
                self.close()
                return failure('INVALID_OUTPUT', 'Worker returned an invalid response.')
            except OSError:
                self.close()
                return failure('WORKER_FAILED', SETUP)

    def abort(self):
        process, self.process = self.process, None
        if process is not None:
            try:
                process.kill()
            except OSError:
                pass
            def reap():
                process.wait()
                process.stdin.close()
                process.stdout.close()
            threading.Thread(target=reap, daemon=True).start()

    def close(self):
        process, self.process = self.process, None
        if process is not None:
            try:
                process.stdin.close()
                process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                process.kill()
                process.wait()
            finally:
                process.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


if __name__ == '__main__':
    import sys
    from hw3.contracts import MAX_INPUT_BYTES
    raw = sys.stdin.buffer.readline(MAX_INPUT_BYTES + 2)
    try:
        if len(raw) > MAX_INPUT_BYTES + 1:
            raise ValueError('Input too large')
        with SearchAdventure() as tool:
            result = tool.search_adventure(decode(raw))
    except (ValueError, UnicodeError, RecursionError):
        result = failure('INVALID_INPUT', 'Invalid input JSON.')
    print(encode(result).decode('utf-8'))
    raise SystemExit(0 if result['status'] == 'ok' else 1)
