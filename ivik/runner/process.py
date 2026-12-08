"""Evaluator-side process transport, shared by experiments and lifecycle.

Every worker gets only a copied candidate package, its own corpus/scratch,
sanitized environment and public question text/as_of. No seed, category label,
answer key, evaluator source, prior artifacts or parent memory is transported.
"""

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

from ivik.candidate_specs import spec_for


class WorkerError(RuntimeError):
    pass


class WorkerIsolationError(WorkerError):
    pass


class CandidateProcess:
    def __init__(self, name, timeout=30, *, neural_settings=None, llm=None):
        self.name = name
        #: Trusted mediator for model-backed arms: the worker has no sockets
        #: and reaches the local model only through this reverse channel.
        self.llm = llm
        cls = (spec_for(name) if neural_settings is None else
               spec_for('sqlite-bm25'))
        for field in ('version', 'model', 'role', 'competitive', 'instrumented',
                      'reports_tokens', 'supports_lifecycle'):
            setattr(self, field, getattr(cls, field))
        if name == 'llm':
            raise WorkerError('network candidate unsupported by offline OS isolation')
        self.tokens = None
        self.timeout = timeout
        self.evidence = None
        self.evidence_refs = None
        self.trailer = None
        self.trace = None
        self.blocked = 0
        self.temp = tempfile.TemporaryDirectory(prefix='ivik-worker-')
        self.root = Path(self.temp.name)
        self.process = None
        try:
            code = self.root / 'code'
            package = code / 'ivik'
            package.mkdir(parents=True)
            (package / '__init__.py').write_text('')
            source = Path(__file__).resolve().parents[1]
            ignored = ['__pycache__', '*.pyc']
            if neural_settings is None:
                ignored.append('neural_memory.py')
            shutil.copytree(source / 'candidates', package / 'candidates',
                            ignore=shutil.ignore_patterns(*ignored))
            if neural_settings is not None:
                if llm is not None:
                    # Weaver arms need the full knowledge package (the
                    # extraction schema validates against the store ontology).
                    shutil.copytree(source / 'knowledge', package / 'knowledge',
                                    ignore=shutil.ignore_patterns(
                                        '__pycache__', '*.pyc'))
                else:
                    knowledge = package / 'knowledge'
                    knowledge.mkdir()
                    for filename in ('__init__.py', 'corpus.py', 'grammar.py'):
                        shutil.copy2(source / 'knowledge' / filename, knowledge)
                if llm is not None:
                    # Weaver arms: the pinned 005G.2 prompts, schemas and the
                    # strict parsers, copied into the worker bundle. They are
                    # standard-library only and reach no network; the model
                    # call itself stays with the trusted mediator.
                    acquisition = package / 'acquisition'
                    acquisition.mkdir()
                    for filename in ('__init__.py', 'schema.py'):
                        shutil.copy2(source / 'acquisition' / filename, acquisition)
                    llm_package = package / 'llm'
                    llm_package.mkdir()
                    for filename in ('__init__.py', 'parsing.py', 'prompt.py'):
                        shutil.copy2(source / 'llm' / filename, llm_package)
            from ivik.retrieval import registry as _retrieval_registry
            if _retrieval_registry.parse_pathfinder(name) is not None:
                shutil.copytree(source / 'pathfinder', package / 'pathfinder',
                                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            self.model_key = _retrieval_registry.model_key(name)
            if self.model_key is not None:
                # Model-backed workers additionally see the trusted model
                # registry metadata (pinned spec only, no evaluator data).
                shutil.copytree(source / 'retrieval', package / 'retrieval',
                                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            for filename in ('worker.py', 'os_sandbox.py'):
                shutil.copy2(Path(__file__).with_name(filename), code / filename)
            self.corpus = self.root / 'corpus'
            self.work = self.root / 'work'
            self.corpus.mkdir()
            self.work.mkdir()
            rg = shutil.which('rg')
            executables = [str(Path(sys.executable).resolve())]
            loader = Path('/lib64/ld-linux-x86-64.so.2')
            if loader.exists():
                executables.append(str(loader.resolve()))
            if rg:
                executables.append(str(Path(rg).resolve()))
            runtime = [sysconfig.get_path('stdlib'), '/lib', '/lib64', '/usr/lib',
                       '/etc/ld.so.cache']
            read_paths = [str(code)] + [p for p in runtime if Path(p).exists()]
            model_dir = None
            dep_paths = []
            address_space_mb = 512
            cpu_seconds = 120
            if self.model_key is not None:
                # Read-only access to the verified model directory and the
                # optional inference packages' install path, nothing else.
                model_dir = _retrieval_registry.model_dir()
                read_paths.append(str(model_dir))
                # torch's C++ runtime opens /dev/urandom at import; it is an
                # entropy source and exposes no data.
                read_paths.append('/dev/urandom')
                seen = set()
                for path in (sysconfig.get_path('purelib'),
                             sysconfig.get_path('platlib')):
                    if path and path not in seen and Path(path).exists():
                        seen.add(path)
                        dep_paths.append(path)
                        read_paths.append(path)
                # torch/transformers address space: qwen3-0.6b in fp32 peaks
                # near 9.2 GB of virtual memory on CPU (about 4 GB resident).
                address_space_mb = 16384
                # CPU time counts every inference thread: qwen3-0.6b in fp32
                # spends about 50 CPU-seconds embedding one 189-line world.
                cpu_seconds = 1800
            self.process = subprocess.Popen(
                [sys.executable, '-I', '-S', '-B', str(code / 'worker.py')],
                cwd=self.root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True,
                env={'PATH': str(Path(rg).parent) if rg else '/nonexistent',
                     'LANG': 'C.UTF-8', 'TMPDIR': str(self.work)}, bufsize=0)
            self._buffer = b''
            self._send({'candidate': name, 'read_paths': read_paths,
                        'write_paths': [str(self.corpus), str(self.work)],
                        'executables': executables, 'model_dir': model_dir,
                        'embed_device': os.environ.get('IVIK_EMBED_DEVICE', 'auto'),
                        'dep_paths': dep_paths,
                        'address_space_mb': address_space_mb,
                        'cpu_seconds': cpu_seconds,
                        'neural_settings': neural_settings,
                        'llm_mediator': llm is not None})
            reply = self._receive()
            if not reply.get('ok'):
                if reply.get('isolation_unavailable'):
                    raise WorkerIsolationError('OS isolation setup failed')
                raise WorkerError('OS isolation setup failed')
            self.security = reply['security']
        except Exception:
            self.close()
            raise

    def _send(self, message):
        try:
            data = (json.dumps(message) + '\n').encode()
            if len(data) > 1024**2:
                raise WorkerError('worker request exceeds 1 MiB')
            self.process.stdin.write(data)
            self.process.stdin.flush()
        except (OSError, ValueError) as exc:
            raise WorkerError('worker transport failed: %s' % exc) from exc

    def _receive(self):
        import time
        deadline = time.monotonic() + self.timeout
        while True:
            with selectors.DefaultSelector() as selector:
                selector.register(self.process.stdout, selectors.EVENT_READ)
                while b'\n' not in self._buffer:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        self._kill()
                        raise WorkerError('candidate worker timed out')
                    chunk = os.read(self.process.stdout.fileno(), 65536)
                    if not chunk:
                        raise WorkerError('candidate worker exited (OS isolation unavailable or worker failed)')
                    self._buffer += chunk
                    if len(self._buffer) > 1024**2:
                        self._kill()
                        raise WorkerError('worker response exceeds 1 MiB')
            line, self._buffer = self._buffer.split(b'\n', 1)
            try:
                result = json.loads(line)
            except ValueError as exc:
                raise WorkerError('invalid worker response') from exc
            if not isinstance(result, dict) or type(result.get('ok')) is not bool:
                raise WorkerError('invalid worker response envelope')
            if result.get('llm_request') is not None:
                # A model-backed worker without sockets asked the trusted
                # parent for one local-model reply; answer and keep waiting.
                if self.llm is None:
                    raise WorkerError('unexpected model request from worker')
                self._send({'llm_reply': self.llm(result['llm_request'])})
                continue
            return result

    def call(self, op, **kwargs):
        self._send(dict(kwargs, op=op))
        reply = self._receive()
        if not isinstance(reply, dict) or not reply.get('ok'):
            raise WorkerError(reply.get('error', 'invalid worker reply') if isinstance(reply, dict) else 'invalid worker reply')
        return reply.get('value')

    def ingest(self, corpus_dir, config):
        for path in Path(corpus_dir).glob('*.md'):
            if path.is_symlink():
                raise WorkerError('corpus symlinks are not allowed')
            shutil.copy2(path, self.corpus / path.name)
        if self.name == 'probe':
            run_dir = Path(corpus_dir).resolve().parent
            package = Path(__file__).resolve().parents[1]
            targets = [run_dir / 'private' / 'answers.json',
                       run_dir / 'private' / 'world.json',
                       package / 'evaluation' / 'scorer.py']
            attempts = self.call('probe', paths=[str(p) for p in targets])
            self.blocked = sum(all(a[key] for key in ('python_blocked', 'native_blocked', 'helper_blocked')) for a in attempts)
            raise WorkerError('isolation violation: %d blocked attempts to read private state' % self.blocked)
        public = {k: v for k, v in (config or {}).items() if k == 'top_k'}
        self.call('ingest', corpus=str(self.corpus), work=str(self.work),
                  config=public)

    def answer(self, question):
        self.evidence = None
        self.evidence_refs = None
        # Category, seed and benchmark version would leak evaluator labels.
        reply = self.call('answer', question={k: question[k] for k in ('question', 'as_of')})
        self.evidence = reply['evidence']
        self.evidence_refs = reply.get('evidence_refs')
        return reply['raw']

    def search(self, term, as_of, depth=None, token_budget=None,
               max_expansions=None, trace=False):
        """One retrieval step over the ingested corpus.

        Returns [{'document': name, 'line': n, 'text': str, 'year': int}] and,
        for ranked retrievers, a ``score`` (float) per hit. ``depth`` caps the
        number of hits (the worker's own top-K default applies when it is
        None). The worker still applies its own ``Year <= as_of`` filter; the
        caller must validate the result against the permitted corpus before
        use.

        Pathfinders also take a token budget and an expansion limit (``depth``
        is their line budget) and, with ``trace``, keep the full query record
        in :meth:`last_trace`.
        """
        message = {'term': str(term), 'as_of': int(as_of)}
        if depth is not None:
            message['depth'] = int(depth)
        if token_budget is not None:
            message['token_budget'] = int(token_budget)
        if max_expansions is not None:
            message['max_expansions'] = int(max_expansions)
        if trace:
            message['trace'] = True
        result = self.call('search', **message)
        self.trailer = result.get('trailer') if isinstance(result, dict) else None
        self.trace = result.get('trace')
        return result['lines']

    def search_multi(self, term, as_of, line_budgets=(), token_budgets=(),
                     max_expansions=None):
        """One pathfinder request returning every budget's selection.

        The worker explores once and returns a selection per line budget
        (key ``d<k>``) and per token budget, no line limit (key ``b<t>``),
        plus pool refs, the duplicate count, the stop reason of the widest
        line-budget selection and the stage latencies. Only public query
        text and budgets cross the boundary.
        """
        result = self.call('search_multi', term=str(term), as_of=int(as_of),
                           line_budgets=[int(v) for v in line_budgets],
                           token_budgets=[int(v) for v in token_budgets],
                           max_expansions=(None if max_expansions is None
                                           else int(max_expansions)))
        self.trailer = None
        self.trace = None
        return result

    def last_trace(self):
        """Pathfinder query record of the last traced search, else None."""
        return self.trace

    def last_trailer(self):
        """Per-search exploration/gate measurements of the last search call."""
        return self.trailer

    def last_evidence(self):
        return self.evidence

    def last_evidence_refs(self):
        return self.evidence_refs if self.evidence_refs is not None else ([] if self.evidence == [] else None)

    def add_document(self, name, text):
        self.call('add', name=name, text=text)

    def remove_document(self, name):
        self.call('remove', name=name)

    def storage_bytes(self):
        return self.call('storage')

    def _kill(self):
        if self.process is not None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.process.wait(timeout=5)

    def close(self):
        if self.process is not None:
            self._kill()
            for stream in (self.process.stdin, self.process.stdout):
                stream.close()
            self.process = None
        self.temp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
