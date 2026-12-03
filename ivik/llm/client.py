"""Controller-side transport to the broker process (not copied into it)."""

import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import sys
import sysconfig
import tempfile
import time

PROXY_VARIABLES = ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'ALL_PROXY',
                   'http_proxy', 'https_proxy', 'no_proxy', 'all_proxy')
SETUP_SECONDS = 30
GRACE_SECONDS = 10


class BrokerError(RuntimeError):
    """The restricted broker could not be established (fail closed)."""


class _Lost(Exception):
    def __init__(self, outcome, message):
        super().__init__(message)
        self.outcome = outcome


def _runtime_paths():
    import ssl
    verify = ssl.get_default_verify_paths()
    paths = [sysconfig.get_path('stdlib'), sysconfig.get_path('platstdlib'),
             '/lib', '/lib64', '/usr/lib', '/etc',
             '/usr/share/ca-certificates', '/usr/local/share/ca-certificates',
             verify.openssl_cafile, verify.openssl_capath,
             # often a symlink out of /etc; needed for name resolution
             os.path.realpath('/etc/resolv.conf')]
    return sorted({p for p in paths if p and os.path.exists(p)})


class Broker:
    def __init__(self, provider='mock', mock_script=None, forbidden=(),
                 api_key=None, endpoint=None):
        """``forbidden`` paths must lie outside everything the broker may read.

        ``api_key`` is handed to the broker over stdin and nowhere else; the
        broker scrubs it from every reply it sends back.
        """
        self.provider = provider
        self.mock_script = mock_script
        self.api_key = api_key or ''
        self.endpoint = endpoint
        self.forbidden = [os.path.realpath(p) for p in forbidden]
        self.calls = 0
        self.process = None
        self.temp = None
        self._start()

    def _start(self):
        try:
            self.temp = tempfile.TemporaryDirectory(prefix='ivik-broker-')
            code = Path(self.temp.name) / 'code'
            source = Path(__file__).resolve().parent
            shutil.copytree(source, code / 'llm', ignore=shutil.ignore_patterns(
                '__pycache__', '*.pyc', 'client.py'))
            shutil.copy2(source.parent / 'runner' / 'os_sandbox.py', code / 'os_sandbox.py')
            runtime = _runtime_paths()
            read_paths = [str(code)] + runtime  # code holds only the copies above
            for allowed in map(os.path.realpath, runtime):
                for private in self.forbidden:
                    if os.path.commonpath([allowed, private]) in (allowed, private):
                        raise BrokerError('private path overlaps broker access: %s' % private)
            env = {k: os.environ[k] for k in PROXY_VARIABLES if k in os.environ}
            self.process = subprocess.Popen(
                [sys.executable, '-I', '-S', '-B', str(code / 'llm' / 'broker.py')],
                cwd=code, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True,
                env=env, bufsize=0)
            self._buffer = b''
            reply = self._exchange({'read_paths': read_paths, 'provider': self.provider,
                                    'mock_script': self.mock_script,
                                    'calls': self.calls, 'api_key': self.api_key,
                                    'endpoint': self.endpoint}, SETUP_SECONDS)
            if reply.get('ok') is not True:
                raise BrokerError('inference broker isolation failed: %s'
                                  % reply.get('error', 'invalid reply'))
            self.security = {'backend': reply['security']['backend'],
                             'established': True, 'fail_closed': True}
        except BrokerError:
            self.close()
            raise
        except (OSError, KeyError, TypeError, _Lost) as exc:
            self.close()
            raise BrokerError('inference broker isolation failed: %s' % exc) from exc

    def _exchange(self, message, seconds):
        deadline = time.monotonic() + seconds
        try:
            view = memoryview((json.dumps(message) + '\n').encode())
            while view:
                view = view[self.process.stdin.write(view):]
            with selectors.DefaultSelector() as selector:
                selector.register(self.process.stdout, selectors.EVENT_READ)
                chunks = [self._buffer]
                while b'\n' not in chunks[-1]:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise _Lost('timeout', 'broker deadline exceeded')
                    if selector.select(min(remaining, 3600)):
                        chunk = os.read(self.process.stdout.fileno(), 65536)
                        if not chunk:
                            raise _Lost('provider_error', 'broker exited')
                        chunks.append(chunk)
            line, self._buffer = b''.join(chunks).split(b'\n', 1)
            reply = json.loads(line)
            if not isinstance(reply, dict):
                raise ValueError('not an object')
            return reply
        except (OSError, ValueError) as exc:
            raise _Lost('provider_error', 'broker transport failed: %s' % exc) from exc

    def call(self, request, timeout):
        """Return ``{response, outcome, error, latency_ms}``; never retries."""
        if self.process is None:
            self._start()
        self.calls += 1
        started = time.perf_counter()
        try:
            return self._exchange({'op': 'call', 'request': request, 'timeout': timeout},
                                  timeout + GRACE_SECONDS)
        except _Lost as exc:
            self.close()  # a fresh broker serves the next call
            return {'response': None, 'outcome': exc.outcome, 'error': str(exc),
                    'latency_ms': (time.perf_counter() - started) * 1000}

    def probe(self, paths):
        return self._exchange({'op': 'probe', 'paths': [str(p) for p in paths]}, SETUP_SECONDS)

    def close(self):
        if self.process is not None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.process.wait(timeout=5)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None
        if self.temp is not None:
            self.temp.cleanup()
            self.temp = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
